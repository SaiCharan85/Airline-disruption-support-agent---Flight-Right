"""Fact-locked semantic cache (llm/semantic_cache.py) and its use in the conversation graph."""

import json
import math
import re
from collections.abc import Sequence

import httpx

from flightright.agent.testing import GOOD_DRAFT, NOW, build_harness, case
from flightright.llm.semantic_cache import (
    OllamaEmbedder,
    Personal,
    SemanticCache,
    cosine,
    fact_fingerprint,
)
from flightright.models import Booking
from flightright.rules.engine import EntitlementEngine


class WordEmbedder:
    """Deterministic stand-in for a real embedding model: a bag of word stems."""

    VOCAB = ("flight", "cancel", "owe", "compens", "entitl", "hotel", "luggage", "dog", "get")

    def __init__(self) -> None:
        self.calls = 0

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls += 1
        out = []
        for t in texts:
            words = re.findall(r"[a-z]+", t.lower())
            out.append([float(sum(w.startswith(v) for w in words)) + 1e-6 for v in self.VOCAB])
        return out


def cache(threshold: float = 0.8) -> tuple[SemanticCache, WordEmbedder]:
    e = WordEmbedder()
    return SemanticCache(":memory:", e, threshold=threshold, clock=lambda: NOW), e


ME = Personal(refs=("V1A2B3C4D",), name="Anna Schmidt", booking_ref="ABC123")


def test_cosine() -> None:
    assert math.isclose(cosine([1, 0], [1, 0]), 1.0)
    assert math.isclose(cosine([1, 0], [0, 1]), 0.0)


def test_hit_needs_same_facts_and_similar_meaning() -> None:
    c, _ = cache()
    assert c.lookup("fp1", "My flight was cancelled, what am I owed?", ME) is None  # empty
    c.store("fp1", "My flight was cancelled, what am I owed?", "You are owed EUR 400.", ME)
    hit = c.lookup("fp1", "Flight got cancelled - what am I owed?", ME)
    assert hit is not None and hit.text == "You are owed EUR 400." and hit.similarity > 0.8
    assert c.lookup("fp1", "Where is my luggage?", ME) is None  # different question
    assert c.lookup("fp2", "My flight was cancelled, what am I owed?", ME) is None  # other facts
    s = c.stats()
    assert (s["hits"], s["misses"], s["entries"]) == (1, 3, 1) and s["hit_rate"] == 0.25


def test_personal_values_are_templated_and_refilled() -> None:
    c, _ = cache()
    draft = "Hello Anna, booking ABC123: your meal voucher (ref V1A2B3C4D) is ready, Anna Schmidt."
    c.store("fp", "flight cancelled, what am I owed", draft, ME)
    ben = Personal(refs=("V9F8E7D6C",), name="Ben Ortiz", booking_ref="XYZ789")
    hit = c.lookup("fp", "flight cancelled, what am I owed", ben)
    assert hit is not None
    assert (
        hit.text
        == "Hello Ben, booking XYZ789: your meal voucher (ref V9F8E7D6C) is ready, Ben Ortiz."
    )
    assert "Anna" not in hit.text and "V1A2B3C4D" not in hit.text


def test_missing_personal_value_is_a_miss() -> None:
    c, _ = cache()
    c.store("fp", "flight cancelled, what am I owed", "Voucher (ref V1A2B3C4D).", ME)
    no_voucher = Personal(refs=(), name="Ben Ortiz", booking_ref="XYZ789")
    assert c.lookup("fp", "flight cancelled, what am I owed", no_voucher) is None


def test_fingerprint_ignores_reference_codes_only() -> None:
    a = fact_fingerprint({"actions": ["meal voucher EUR 20 issued (ref V1A2B3C4D)"], "tier": "S2"})
    b = fact_fingerprint({"actions": ["meal voucher EUR 20 issued (ref V9F8E7D6C)"], "tier": "S2"})
    c = fact_fingerprint({"actions": ["meal voucher EUR 30 issued (ref V9F8E7D6C)"], "tier": "S2"})
    assert a == b != c


def test_ollama_embedder_uses_the_embed_endpoint() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2], [0.3, 0.4]]})

    e = OllamaEmbedder(
        "embeddinggemma-2:270m", prefix="q: ", transport=httpx.MockTransport(handler)
    )
    assert e.embed(["a", "b"]) == [[0.1, 0.2], [0.3, 0.4]]
    assert seen == {"model": "embeddinggemma-2:270m", "input": ["q: a", "q: b"]}


def _events(h, cid: str) -> list[dict]:  # type: ignore[no-untyped-def]
    return [e for e in h.service.state(cid)["events"] if e["event"] == "draft.created"]


def test_graph_reuses_an_approved_draft_for_a_second_passenger_with_the_same_facts(
    engine: EntitlementEngine,
) -> None:
    c, _ = cache()
    h = build_harness(engine, [GOOD_DRAFT], semantic_cache=c)
    h.airline.register_booking(
        Booking(
            booking_ref="DEF456",
            passenger_ref="P2",
            passenger_name="Ben Ortiz",
            fare_eur=250,
            case=case(),
        )
    )
    first = h.start("ABC123")
    h.service.handle_message(first, "My flight is delayed, what compensation do I get?", "m1")
    assert _events(h, first)[0]["payload"]["cache"] == "miss" and c.stats()["entries"] == 1

    second = h.start("DEF456")
    out = h.service.handle_message(second, "Delayed flight: what compensation do I get?", "m2")
    payload = _events(h, second)[0]["payload"]
    assert payload["cache"] == "hit" and payload["model"] == "semantic-cache"
    assert out.status == "answered" and out.reply_text == GOOD_DRAFT
    assert len(h.provider.requests) == 1  # the drafting model was called once, for passenger 1
    assert c.stats()["entries"] == 1  # a reused draft is not stored again


def test_graph_without_cache_reports_nothing(engine: EntitlementEngine) -> None:
    h = build_harness(engine, [GOOD_DRAFT])
    cid = h.start()
    h.service.handle_message(cid, "My flight is delayed, what now?", "m1")
    assert "cache" not in _events(h, cid)[0]["payload"]
