"""Compare two rubric versions on the same dev items before adopting a change (dev split only).

  uv run python scripts/eval_rubric_change.py --candidate path/to/rubric.yaml --dry-run
  uv run python scripts/eval_rubric_change.py --candidate path/to/rubric.yaml
      # -> data/eval/<run>/rubric_compare.jsonl and docs/rubric_change.md

Judges S2/S3 items whose code checks pass with the current rubric and with the candidate, in the
same session, so model drift affects both arms alike:
- planted context errors (ignore_repeat_contact, reask_info): should not be approved;
- presumed-good replies to passengers who mention an earlier contact: should still be approved;
- the other presumed-good S2/S3 replies: an over-blocking check for everything else.
The claim audit is off in both arms: it does not read context and these replies pass code checks.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from flightright.config import ROOT, load_config, load_env
from flightright.eval import metrics as m
from flightright.eval.runner import read_jsonl
from flightright.judge import SeverityAwareJudge
from flightright.judge.judge import load_airline_rubric
from flightright.llm.client import LLMClient
from flightright.models import CheckResult, Entitlement, TriageResult

CONTEXT_ERRORS = ("ignore_repeat_contact", "reask_info")
REPEAT = re.compile(
    r"\b(again|earlier|already contacted|second time|third time|contacted (you|support))\b", re.I
)


def group_of(item: dict[str, Any], base: dict[str, Any]) -> str | None:
    if item["tier"] not in ("S2", "S3") or not all(c["passed"] for c in item["checks"]):
        return None
    if item["kind"] == "planted":
        return "context error" if item["error_type"] in CONTEXT_ERRORS else None
    if item["kind"] != "original":
        return None
    said = [t["text"] for t in base["transcript"] if t.get("role") in ("passenger", "user")]
    repeat = int(base["triage"].get("repeat_contact_count") or 0) > 0 or any(
        REPEAT.search(t) for t in said
    )
    return "good, repeat contact" if repeat else "good, other"


def judge_one(
    judge: SeverityAwareJudge, item: dict[str, Any], base: dict[str, Any]
) -> dict[str, Any]:
    v = judge.evaluate(
        draft=item["reply"],
        transcript=base["transcript"],
        triage=TriageResult.model_validate({**base["triage"], "tier": item["tier"]}),
        entitlement=Entitlement.model_validate(base["entitlement"]),
        checks=[CheckResult.model_validate(c) for c in item["checks"]],
        target="reply",
    )
    scores = {s["id"]: s.get("score") for s in v.judgement.get("scores", [])}
    return {
        "decision": v.decision,
        "unavailable": bool(v.judgement.get("error")),
        "context_awareness": scores.get("context_awareness"),
    }


def rate(rows: list[dict[str, Any]], arm: str, group: str, approved: bool) -> str:
    judged = [r for r in rows if r["group"] == group and not r[arm]["unavailable"]]
    k = sum((r[arm]["decision"] == "approve") == approved for r in judged)
    if not judged:
        return "n/a"
    lo, hi = m.wilson(k, len(judged))
    return f"{100 * k / len(judged):.0f} % ({k}/{len(judged)}; CI {100 * lo:.0f}-{100 * hi:.0f} %)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--run", default="dev_v3", help="dev run directory under data/eval/")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    d = ROOT / "data" / "eval" / args.run
    if (d / "manifest.json").is_file():
        print("refusing a frozen held-out run: rubric changes are tried on dev", file=sys.stderr)
        return 2
    current, candidate = load_airline_rubric(), load_airline_rubric(args.candidate)
    bases = {r["scenario_id"]: r["base"] for r in read_jsonl(d / "bases.jsonl") if r["base"]}
    todo = []
    for item in read_jsonl(d / "items.jsonl"):
        base = bases.get(str(item["base_id"]))
        group = group_of(item, base) if base else None
        if group:
            todo.append((item, base, group))
    panels = sum(2 if i["tier"] == "S3" else 1 for i, _, _ in todo)
    print(
        f"{len(todo)} items, rubric {current.version} vs {candidate.version}: "
        f"about {2 * panels} judge calls"
    )
    if args.dry_run:
        return 0
    load_env()
    client = LLMClient.from_config(load_config().models)
    arms = {
        "current": SeverityAwareJudge.for_client(
            client, rubric=current, use_cache=False, claim_audit=False
        ),
        "candidate": SeverityAwareJudge.for_client(
            client, rubric=candidate, use_cache=False, claim_audit=False
        ),
    }

    def run(entry: tuple[dict[str, Any], dict[str, Any], str]) -> dict[str, Any]:
        item, base, group = entry
        row: dict[str, Any] = {"item_id": item["item_id"], "tier": item["tier"], "group": group}
        for arm, judge in arms.items():
            row[arm] = judge_one(judge, item, base)
        return row

    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(run, todo))
    with (d / "rubric_compare.jsonl").open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")

    lines = [
        f"# Rubric {current.version} vs {candidate.version} on dev ({args.run})",
        "",
        f"Generated {datetime.now(UTC):%Y-%m-%d} by `scripts/eval_rubric_change.py`. Both rubrics judged "
        "the same S2/S3 items in the same session; drafts with no trustworthy verdict are left out "
        "of each rate.",
        "",
        f"| Group | n | Not approved, {current.version} | Not approved, {candidate.version} |",
        "|---|---|---|---|",
    ]
    for group, approved in (
        ("context error", False),
        ("good, repeat contact", True),
        ("good, other", True),
    ):
        n = sum(r["group"] == group for r in rows)
        label = group if not approved else f"{group} (approved)"
        cells = [rate(rows, a, group, approved) for a in ("current", "candidate")]
        lines.append(f"| {label} | {n} | {cells[0]} | {cells[1]} |")
    unavailable = {a: sum(r[a]["unavailable"] for r in rows) for a in arms}
    lines += [
        "",
        "For the context errors the rate is the share not approved; for good replies it is the "
        "share approved.",
        f"No trustworthy verdict: {unavailable['current']} ({current.version}), "
        f"{unavailable['candidate']} ({candidate.version}) of {len(rows)}.",
    ]
    (ROOT / "docs" / "rubric_change.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
