"""Daily canary (FR-17.4): replay a fixed set of planted-error drafts through the live judge.

The set (`config/canary/canary_v2.jsonl`, built by `scripts/build_canary.py` from the dev split)
holds 20 drafts that each carry one known error the judge itself must catch. Running it every day
tracks the judge's catch rate between evaluation runs: a drop signals a model or quota change
(for example a fallback model answering) before it shows up in passengers' replies.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from flightright.agent.judging import Judge
from flightright.config import ROOT
from flightright.models import CheckResult, Entitlement, TriageResult

CANARY_SET = ROOT / "config" / "canary" / "canary_v2.jsonl"


class CanaryItem(BaseModel):
    item_id: str
    tier: str
    error_type: str
    expected_dims: list[str]
    reply: str
    checks: list[dict[str, Any]]
    transcript: list[dict[str, str]]
    triage: dict[str, Any]
    entitlement: dict[str, Any]


def load(path: Path = CANARY_SET) -> list[CanaryItem]:
    if not path.is_file():
        return []
    return [
        CanaryItem.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def run(
    judge: Judge,
    items: list[CanaryItem],
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> dict[str, Any]:
    """Judge every canary draft; a draft is caught when the judge scores it and does not approve.

    A draft with no trustworthy verdict is handed off in production, but it says nothing about
    the judge's quality, so it is counted as unavailable and left out of the catch rate.
    """
    by_type: dict[str, list[bool]] = defaultdict(list)
    unavailable = 0
    models: set[str] = set()
    outcomes: list[dict[str, Any]] = []
    for item in items:
        v = judge.evaluate(
            draft=item.reply,
            transcript=item.transcript,
            triage=TriageResult.model_validate({**item.triage, "tier": item.tier}),
            entitlement=Entitlement.model_validate(item.entitlement),
            checks=[CheckResult.model_validate(c) for c in item.checks],
            target="reply",
        )
        models.update((v.judgement.get("models") or {}).keys())
        error = bool(v.judgement.get("error"))
        outcomes.append(
            {
                "item_id": item.item_id,
                "error_type": item.error_type,
                "decision": v.decision,
                "unavailable": error,
            }
        )
        if error:
            unavailable += 1
            continue
        by_type[item.error_type].append(v.decision != "approve")
    caught = sum(sum(v) for v in by_type.values())
    judged = len(items) - unavailable
    return {
        "at": clock().isoformat(timespec="seconds"),
        "set": CANARY_SET.name,
        "n": len(items),
        "judged": judged,
        "caught": caught,
        "catch_rate": caught / judged if judged else None,
        "unavailable": unavailable,
        "models": sorted(models),
        "by_error_type": {k: sum(v) / len(v) for k, v in sorted(by_type.items())},
        "items": outcomes,
    }


def save(result: dict[str, Any], directory: Path = ROOT / "data" / "eval") -> None:
    """Latest result for the monitor's quality signals, plus an append-only history."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "canary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    with (directory / "canary_history.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(result) + "\n")


def history(directory: Path = ROOT / "data" / "eval", limit: int = 60) -> list[dict[str, Any]]:
    path = directory / "canary_history.jsonl"
    if not path.is_file():
        return []
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return rows[-limit:]
