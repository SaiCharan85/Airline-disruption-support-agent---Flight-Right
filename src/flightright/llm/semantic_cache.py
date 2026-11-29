"""Fact-locked semantic cache for first-turn reply drafts.

A cached draft is reused only when two things match:

1. **The facts**: a fingerprint of everything the agent saw besides the passenger's wording
   (entitlement, severity, urgency, special needs, repeat contact, disruption type, the care
   actions taken, the rebooking options, guardrail flags). Different facts never share an entry.
2. **The meaning of the question**: cosine similarity between local embeddings of the two
   messages (Ollama, EmbeddingGemma 2) at or above a threshold.

Only replies that passed code checks and the judge are stored, with passenger-specific values
(voucher and refund references, the passenger's name, the booking reference) replaced by
placeholders and filled in again for the next passenger. A reused draft still goes through code
checks, the claim audit and the judge: the cache saves the drafting call, never a judgement.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import httpx


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class OllamaEmbedder:
    """Local embeddings through Ollama's /api/embed (free, no data leaves the machine)."""

    def __init__(
        self,
        model: str,
        base_url: str = "http://localhost:11434",
        prefix: str = "",
        timeout_s: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model, self.prefix = model, prefix
        self._http = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        r = self._http.post(
            "/api/embed", json={"model": self.model, "input": [self.prefix + t for t in texts]}
        )
        r.raise_for_status()
        return [list(map(float, e)) for e in r.json()["embeddings"]]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
    return dot / norm if norm else 0.0


REF = re.compile(r"\(ref ([A-Z]{1,3}[0-9A-F]{6,})\)")


def fact_fingerprint(facts: dict[str, Any]) -> str:
    """Stable hash of the case facts; reference codes are stripped so two passengers with the
    same situation share a fingerprint."""

    def scrub(x: Any) -> Any:
        if isinstance(x, str):
            return REF.sub("(ref)", x)
        if isinstance(x, dict):
            return {k: scrub(v) for k, v in sorted(x.items())}
        if isinstance(x, list):
            return [scrub(v) for v in x]
        return x

    blob = json.dumps(scrub(facts), sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:32]


@dataclass(frozen=True)
class Personal:
    """Passenger-specific values that a stored draft must not carry to the next passenger."""

    refs: tuple[str, ...]
    name: str = ""
    booking_ref: str = ""

    @classmethod
    def from_actions(cls, actions: Sequence[str], name: str, booking_ref: str) -> Personal:
        return cls(tuple(m for a in actions for m in REF.findall(a)), name, booking_ref)

    def to_template(self, text: str) -> str:
        for i, ref in enumerate(self.refs, 1):
            text = text.replace(ref, f"{{{{REF_{i}}}}}")
        if self.booking_ref:
            text = text.replace(self.booking_ref, "{{BOOKING}}")
        if self.name:
            text = text.replace(self.name, "{{NAME}}")
            first = self.name.split()[0]
            text = re.sub(rf"\b{re.escape(first)}\b", "{{FIRST}}", text)
        return text

    def fill(self, template: str) -> str | None:
        """The template with this passenger's values, or None if it needs values we lack."""
        text = template.replace("{{BOOKING}}", self.booking_ref)
        text = text.replace("{{NAME}}", self.name).replace(
            "{{FIRST}}", self.name.split()[0] if self.name else ""
        )
        for i, ref in enumerate(self.refs, 1):
            text = text.replace(f"{{{{REF_{i}}}}}", ref)
        return None if "{{" in text else text


@dataclass(frozen=True)
class CacheHit:
    text: str
    similarity: float
    entry_id: int


class SemanticCache:
    def __init__(
        self,
        path: Path | str,
        embedder: Embedder,
        threshold: float = 0.90,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._db.executescript(
            "CREATE TABLE IF NOT EXISTS entries (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " fingerprint TEXT, question TEXT, embedding TEXT, template TEXT,"
            " hits INTEGER DEFAULT 0, created_at TEXT);"
            "CREATE INDEX IF NOT EXISTS e_fp ON entries (fingerprint);"
            "CREATE TABLE IF NOT EXISTS stats (key TEXT PRIMARY KEY, value INTEGER);"
        )
        self.embedder, self.threshold, self.clock = embedder, threshold, clock

    def _bump(self, key: str) -> None:
        self._db.execute(
            "INSERT INTO stats VALUES (?, 1) ON CONFLICT (key) DO UPDATE SET value = value + 1",
            (key,),
        )

    def lookup(self, fingerprint: str, question: str, personal: Personal) -> CacheHit | None:
        """Best stored draft for these facts if the question means the same; records hit/miss."""
        with self._lock:
            rows = self._db.execute(
                "SELECT id, embedding, template FROM entries WHERE fingerprint = ?", (fingerprint,)
            ).fetchall()
        best: tuple[float, int, str] | None = None
        if rows:
            q = self.embedder.embed([question])[0]
            for entry_id, emb, template in rows:
                score = cosine(q, json.loads(emb))
                if best is None or score > best[0]:
                    best = (score, entry_id, template)
        text = personal.fill(best[2]) if best and best[0] >= self.threshold else None
        with self._lock, self._db:
            if best is None or text is None:
                self._bump("misses")
                return None
            self._bump("hits")
            self._db.execute("UPDATE entries SET hits = hits + 1 WHERE id = ?", (best[1],))
        return CacheHit(text=text, similarity=best[0], entry_id=best[1])

    def store(self, fingerprint: str, question: str, draft: str, personal: Personal) -> None:
        emb = self.embedder.embed([question])[0]
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO entries (fingerprint, question, embedding, template, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    fingerprint,
                    question,
                    json.dumps(emb),
                    personal.to_template(draft),
                    self.clock().isoformat(),
                ),
            )

    def question(self, entry_id: int) -> str | None:
        """The passenger message an entry was stored under (for audits and the experiment)."""
        with self._lock:
            row = self._db.execute(
                "SELECT question FROM entries WHERE id = ?", (entry_id,)
            ).fetchone()
        return str(row[0]) if row else None

    def stats(self) -> dict[str, Any]:
        with self._lock:
            s = dict(self._db.execute("SELECT key, value FROM stats").fetchall())
            entries = self._db.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        hits, misses = int(s.get("hits", 0)), int(s.get("misses", 0))
        return {
            "entries": int(entries),
            "hits": hits,
            "misses": misses,
            "hit_rate": hits / (hits + misses) if hits + misses else None,
            "threshold": self.threshold,
        }
