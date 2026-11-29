"""Build the fixed canary set (FR-17.4) from a dev evaluation run -> config/canary/canary_v1.jsonl.

  uv run python scripts/build_canary.py --run dev_v3

Picks 20 planted-error drafts, spread over error types and tiers, keeping only errors the judge
itself must catch: items whose code checks already fail are left out, since the judge never sees
them. Each row carries the context the judge reads (conversation, triage, entitlement, checks).
Dev split only; the file is committed so every daily canary judges exactly the same drafts.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict

from flightright.config import ROOT, load_config
from flightright.eval.runner import read_jsonl

OUT = ROOT / "config" / "canary" / "canary_v1.jsonl"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", default="dev_v3", help="dev run directory under data/eval/")
    parser.add_argument("--n", type=int, default=20)
    args = parser.parse_args()
    d = ROOT / "data" / "eval" / args.run
    if (d / "manifest.json").is_file():
        print("refusing a frozen held-out run: the canary comes from dev", file=sys.stderr)
        return 2
    bases = {r["scenario_id"]: r["base"] for r in read_jsonl(d / "bases.jsonl") if r["base"]}
    items = [
        i
        for i in read_jsonl(d / "items.jsonl")
        if i["kind"] == "planted" and all(c["passed"] for c in i["checks"])
    ]
    by_type: dict[str, list[dict[str, object]]] = defaultdict(list)
    rng = random.Random(load_config().seed)
    for i in items:
        by_type[str(i["error_type"])].append(i)
    for v in by_type.values():
        rng.shuffle(v)
    chosen: list[dict[str, object]] = []
    while len(chosen) < args.n and any(by_type.values()):
        for t in sorted(by_type):
            if by_type[t] and len(chosen) < args.n:
                chosen.append(by_type[t].pop())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for i in chosen:
            b = bases[str(i["base_id"])]
            fh.write(
                json.dumps(
                    {
                        "item_id": i["item_id"],
                        "tier": i["tier"],
                        "error_type": i["error_type"],
                        "expected_dims": i["expected_dims"],
                        "reply": i["reply"],
                        "checks": i["checks"],
                        "transcript": b["transcript"],
                        "triage": b["triage"],
                        "entitlement": b["entitlement"],
                    }
                )
                + "\n"
            )
    types = sorted({str(i["error_type"]) for i in chosen})
    print(f"wrote {len(chosen)} canary drafts ({len(types)} error types) -> {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
