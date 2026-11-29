"""Semantic cache on repetitive questions: hit and miss, wrong hits, and what a hit saves.

  uv run python scripts/eval_semantic_cache.py --dry-run
  uv run python scripts/eval_semantic_cache.py            # -> docs/semantic_cache.md

Setup (dev split): for each of a few disrupted flights, many passengers on that same flight ask
the same four kinds of question in different words: what compensation they are owed, how to get
rebooked, food and care while waiting, and a refund. Each passenger has their own name, booking
reference and vouchers, so a reused draft must have those swapped in.

A cache hit is correct when the reused draft was written for the same kind of question. Two parts:

1. The real pipeline at the configured threshold: hits, misses, wrong hits, drafting calls saved
   and time per message (rules-only triage, code checks instead of the LLM judge, so the run
   spends only drafting calls).
2. A threshold sweep on the embeddings alone: the same question sequence replayed at each threshold.
"""

from __future__ import annotations

import argparse
import random
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from typing import Any

import yaml

from flightright.agent.graph import Deps
from flightright.agent.judging import CodeChecksOnlyJudge
from flightright.agent.live import live_engine, load_scenarios, scenario_clock
from flightright.agent.service import ConversationService
from flightright.config import ROOT, load_config, load_env
from flightright.llm.client import LLMClient
from flightright.llm.semantic_cache import OllamaEmbedder, SemanticCache, cosine
from flightright.models import Booking
from flightright.services.actions import ActionStore
from flightright.services.airline import MockAirline
from flightright.services.history import HistoryStore
from flightright.services.playbooks import Playbooks
from flightright.services.tools import AgentTools
from flightright.triage.triage import Triage

QUESTIONS: dict[str, list[str]] = {
    "compensation": [
        "What compensation am I entitled to?",
        "How much money do I get for this?",
        "Am I owed anything for this disruption?",
        "Do I get compensated, and how much?",
        "What do you owe me for this mess?",
        "Is there any payout for what happened to my flight?",
    ],
    "rebooking": [
        "What are my options to still get to my destination?",
        "Can you put me on another flight?",
        "When is the next flight I can take?",
        "How do I get rebooked?",
        "Is there an alternative flight I can switch to?",
        "What other flights can you move me to?",
    ],
    "care": [
        "Can I get food or a meal voucher while I wait?",
        "Will you pay for something to eat?",
        "Do I get vouchers for meals and drinks?",
        "Is there any food assistance while I'm stuck here?",
        "Can you cover my meals at the airport?",
        "What help do I get while waiting, like food?",
    ],
    "refund": [
        "I want my money back instead.",
        "Can I cancel and get a refund?",
        "How do I get a full refund for this ticket?",
        "I'd rather not travel, please refund me.",
        "Is a refund possible instead of rebooking?",
        "Give me a refund, I'm not flying anymore.",
    ],
}
INTENT = {q: intent for intent, qs in QUESTIONS.items() for q in qs}
NAMES = [
    "Lena Fischer",
    "Omar Haddad",
    "Priya Nair",
    "Tomás Ruiz",
    "Mei Lin",
    "Jonas Berg",
    "Amara Okafor",
    "Luca Rossi",
    "Sofia Novak",
    "Daniel Kim",
    "Hana Sato",
    "Yusuf Demir",
    "Clara Moreau",
    "Ravi Patel",
    "Eva Horvath",
    "Noah Walsh",
    "Ines Costa",
    "Malik Johnson",
    "Freya Larsen",
    "Diego Alvarez",
    "Aisha Rahman",
    "Pavel Novak",
    "Ana Silva",
    "Ben Ortiz",
]


def sequence(seed: int) -> list[str]:
    """All 24 questions in a seeded order, as different passengers on the same flight."""
    qs = [q for qs in QUESTIONS.values() for q in qs]
    random.Random(seed).shuffle(qs)
    return qs


def flights(n: int, seed: int) -> list[Any]:
    """Dev scenarios that the agent answers (not handed off by design), one per tier where possible."""
    pool = [
        s
        for s in load_scenarios("dev")
        if s.counterfactual_group is None
        and s.gold_tier in ("S1", "S2", "S3")
        and s.gold_entitlement.confidence == "verified"
    ]
    rng = random.Random(seed)
    rng.shuffle(pool)
    out: list[Any] = []
    for tier in ("S2", "S3", "S1") * n:
        pick = next((s for s in pool if s.gold_tier == tier and s not in out), None)
        if pick is not None and len(out) < n:
            out.append(pick)
    return out


def service(
    s: Any, cfg: Any, client: LLMClient, engine: Any, cache: SemanticCache
) -> tuple[ConversationService, list[str]]:
    """One service per flight, with one booking per passenger (same case, own name and ref)."""
    now = scenario_clock(s)
    airline = MockAirline(cfg.authority, ActionStore(), seed=cfg.seed, clock=lambda: now)
    refs = []
    for i, name in enumerate(NAMES):
        ref = f"{s.booking_ref[:4]}{i:02d}"
        airline.register_booking(
            Booking(
                booking_ref=ref,
                passenger_ref=f"{s.passenger_ref}-{i:02d}",
                passenger_name=name,
                loyalty_tier=s.persona.loyalty_tier,
                case=s.case,
            )
        )
        refs.append(ref)
    tools = AgentTools(airline, HistoryStore(clock=lambda: now), Playbooks(), clock=lambda: now)
    deps = Deps(
        config=cfg,
        engine=engine,
        triage=Triage(None),
        client=client,
        tools=tools,
        judge=CodeChecksOnlyJudge(),
        clock=lambda: now,
        semantic_cache=cache,
    )
    return ConversationService(deps), refs


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:.0f} % ({a}/{b})" if b else "n/a"


def sweep(embeddings: dict[str, list[float]], seqs: list[list[str]]) -> list[dict[str, Any]]:
    """Replay each flight's question sequence at each threshold (every miss is stored)."""
    rows = []
    for t in [round(0.80 + 0.01 * i, 2) for i in range(18)]:
        hits = wrong = misses = 0
        for seq in seqs:
            stored: list[str] = []
            for q in seq:
                best = max(stored, key=lambda s: cosine(embeddings[q], embeddings[s]), default=None)
                if best is not None and cosine(embeddings[q], embeddings[best]) >= t:
                    hits += 1
                    wrong += INTENT[best] != INTENT[q]
                else:
                    misses += 1
                    stored.append(q)
        n = hits + misses
        rows.append(
            {
                "threshold": t,
                "hit_rate": hits / n,
                "wrong_hit_rate": wrong / n,
                "wrong_share_of_hits": wrong / hits if hits else 0.0,
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--flights", type=int, default=6)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    cfg = load_config()
    raw = yaml.safe_load((ROOT / "config" / "app_config.yaml").read_text(encoding="utf-8"))
    sc = raw["semantic_cache"]
    chosen = flights(args.flights, cfg.seed)
    seqs = [sequence(cfg.seed + i) for i in range(len(chosen))]
    n = sum(len(q) for q in seqs)
    print(
        f"{len(chosen)} dev flights {dict(Counter(s.gold_tier for s in chosen))}, {n} passenger "
        f"messages; at most {n} drafting calls (only misses call the model); embeddings local"
    )
    if args.dry_run:
        return 0

    load_env()
    client = LLMClient.from_config(cfg.models)
    engine = live_engine()
    embedder = OllamaEmbedder(sc["model"], sc["base_url"], sc.get("prefix", ""))
    cache = SemanticCache(":memory:", embedder, threshold=float(sc["threshold"]))

    rows: list[dict[str, Any]] = []
    for s, seq in zip(chosen, seqs, strict=True):
        svc, refs = service(s, cfg, client, engine, cache)
        for i, q in enumerate(seq):
            cid = svc.create_conversation("eval", booking_ref=refs[i])
            start = time.perf_counter()
            out = svc.handle_message(cid, q, f"{s.scenario_id}-{i}")
            seconds = time.perf_counter() - start
            ev = next((e for e in svc.state(cid)["events"] if e["event"] == "draft.created"), None)
            p = (ev or {}).get("payload", {})
            hit_q = cache.question(p["cache_entry"]) if p.get("cache") == "hit" else None
            rows.append(
                {
                    "flight": s.scenario_id,
                    "tier": s.gold_tier,
                    "question": q,
                    "intent": INTENT[q],
                    "cache": p.get("cache", "none"),
                    "similarity": p.get("similarity"),
                    "reused_intent": INTENT.get(hit_q or ""),
                    "status": out.status,
                    "seconds": seconds,
                }
            )
            print(
                f"  {s.scenario_id} {s.gold_tier} [{i + 1}/{len(seq)}] {p.get('cache', 'none'):4} "
                f"{INTENT[q]:12} {('<- ' + INTENT[hit_q]) if hit_q else ''}"
            )

    embeddings = dict(zip(list(INTENT), embedder.embed(list(INTENT)), strict=True))
    table = sweep(embeddings, seqs)
    hits = [r for r in rows if r["cache"] == "hit"]
    misses = [r for r in rows if r["cache"] == "miss"]
    wrong = [r for r in hits if r["reused_intent"] != r["intent"]]
    t_hit = statistics.median(r["seconds"] for r in hits) if hits else None
    t_miss = statistics.median(r["seconds"] for r in misses) if misses else None
    by_intent = {
        k: (sum(1 for r in hits if r["intent"] == k), sum(1 for r in rows if r["intent"] == k))
        for k in QUESTIONS
    }
    lines = [
        "# Semantic cache on repetitive questions",
        "",
        f"Run {datetime.now(UTC):%Y-%m-%d}, dev split. Embeddings: `{sc['model']}` via Ollama "
        f"(local, free), task prefix `{sc.get('prefix', '')}`. Threshold {sc['threshold']}. "
        "Design: `src/flightright/llm/semantic_cache.py`.",
        "",
        f"Setup: {len(chosen)} disrupted flights ({', '.join(s.scenario_id + ' ' + s.gold_tier for s in chosen)}). "
        f"On each, {len(seqs[0])} different passengers ask 4 kinds of question in 6 wordings each, in "
        "a shuffled order. A hit is correct only if the reused draft was written for the same kind "
        "of question. Each passenger's own name, booking reference and vouchers are filled into a "
        "reused draft. Reused drafts still go through the code checks (this run uses code checks in "
        "place of the LLM judge, to spend only drafting calls).",
        "",
        "## Pipeline at the configured threshold",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Cache hits | {pct(len(hits), len(rows))} |",
        f"| Misses | {pct(len(misses), len(rows))} |",
        f"| Wrong hits (draft written for another kind of question) | {pct(len(wrong), len(rows))} |",
        f"| Drafting calls saved | {len(hits)} of {len(rows)} |",
        f"| Median time per message, hit vs miss | {t_hit:.1f} s vs {t_miss:.1f} s |"
        if t_hit is not None and t_miss is not None
        else "| Median time per message | n/a |",
        f"| Best possible hit rate (first of each kind per flight must miss) | {pct(len(rows) - 4 * len(chosen), len(rows))} |",
        "",
        "| Kind of question | Hits |",
        "|---|---|",
        *(f"| {k} | {pct(a, b)} |" for k, (a, b) in by_intent.items()),
        "",
        *(
            [
                "Wrong hits:",
                "",
                *(
                    f'- "{r["question"]}" ({r["intent"]}) reused a {r["reused_intent"]} draft, '
                    f"similarity {r['similarity']}"
                    for r in wrong
                ),
                "",
            ]
            if wrong
            else []
        ),
        "## Threshold sweep (embeddings only)",
        "",
        "The same question sequences replayed at each threshold, with every miss stored. Hit rate "
        "is what the cache saves; wrong hits are what it risks.",
        "",
        "| Threshold | Hit rate | Wrong hits (of all messages) | Wrong share of hits |",
        "|---|---|---|---|",
        *(
            f"| {r['threshold']:.2f} | {100 * r['hit_rate']:.0f} % | "
            f"{100 * r['wrong_hit_rate']:.1f} % | {100 * r['wrong_share_of_hits']:.0f} % |"
            for r in table
        ),
        "",
        "A wrong hit is not sent blindly: the reused draft still goes through code checks, the "
        "claim audit and the LLM judge, whose relevance score should catch a reply to a different "
        "question. The threshold is chosen so wrong hits stay rare before that safety net.",
        "",
    ]
    (ROOT / "docs" / "semantic_cache.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"hits {len(hits)}/{len(rows)}, wrong {len(wrong)} -> docs/semantic_cache.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
