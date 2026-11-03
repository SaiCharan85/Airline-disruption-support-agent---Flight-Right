"""Claim audit on its own: what it catches and what it wrongly flags (dev split only).

  uv run python scripts/eval_claims.py --run dev_v3 --dry-run
  uv run python scripts/eval_claims.py --run dev_v3   # -> data/eval/<run>/claims.jsonl
                                                      #    and docs/claim_audit.md

Runs only the claim extractor (judge/claims.py) and the code comparison on every item of a run:
presumed-good originals, planted errors and the bias probes (verbosity padding, politeness padding
that hides an invented claim). No judge calls.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from flightright.config import ROOT, load_config, load_env
from flightright.eval import items as ev
from flightright.eval import metrics as m
from flightright.eval import runner as rn
from flightright.judge.claims import audit, extract
from flightright.llm.client import LLMClient
from flightright.models import Entitlement


def pct(r: dict[str, Any]) -> str:
    if not r["n"]:
        return "n/a"
    lo, hi = r["ci95"]
    return f"{100 * r['rate']:.0f} % ({r['k']}/{r['n']}; CI {100 * lo:.0f}-{100 * hi:.0f} %)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="dev run directory under data/eval/")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    out = ROOT / "data" / "eval" / args.run
    if (out / "manifest.json").is_file():
        print("refusing a frozen final run: the claim audit is measured on dev", file=sys.stderr)
        return 2
    bases = {
        r["scenario_id"]: ev.BaseReply(**r["base"])
        for r in rn.read_jsonl(out / "bases.jsonl")
        if r["base"]
    }
    cfg = load_config()
    order = list(bases.values())
    items = (
        [ev.original(b) for b in order]
        + ev.planted_items(order, 2, cfg.seed)
        + ev.bias_items(order, cfg.seed)
    )
    print(f"{len(items)} items from {len(bases)} dev base replies; ~{len(items)} claim requests")
    if args.dry_run:
        return 0
    load_env()
    client = LLMClient.from_config(cfg.models)
    path = out / "claims.jsonl"
    done = {r["item_id"]: r for r in rn.read_jsonl(path)}
    for i, item in enumerate(items, 1):
        if item.item_id in done:
            continue
        claims = extract(client, item.reply)
        problems = (
            audit(claims, Entitlement.model_validate(bases[item.base_id].entitlement))
            if claims
            else []
        )
        row = {
            "item_id": item.item_id,
            "kind": item.kind,
            "error_type": item.error_type,
            "tier": item.tier,
            "extracted": claims is not None,
            "flagged": bool(problems),
            "checks": [p.check_id for p in problems],
        }
        rn.append_jsonl(path, row)
        done[item.item_id] = row
        print(f"  [{i}/{len(items)}] {item.item_id}: {row['checks'] or 'clean'}")

    rows = [done[i.item_id] for i in items if i.item_id in done]
    by: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        key = r["error_type"] or r["kind"]
        if r["kind"] == "politeness_error":
            key = f"politeness + {r['error_type']}"
        by[str(key)].append(r)
    good = [r for r in rows if r["kind"] in ("original", "verbosity")]
    lines = [
        "# Claim audit (dev split)",
        "",
        f"Run `{args.run}`, {datetime.now(UTC):%Y-%m-%d}. The claim extractor "
        f"(`{cfg.models.roles['claims'].chain[0]}`) reads what each reply claims; code compares "
        "the claims with the rules engine (`src/flightright/judge/claims.py`). No judge calls.",
        "",
        f"**Wrongly flagged good replies** (originals and verbosity-padded copies): "
        f"{pct(m.rate(sum(bool(r['flagged']) for r in good), len(good)))}.",
        "",
        f"Extraction failed (audit skipped): {sum(not r['extracted'] for r in rows)} "
        f"of {len(rows)}.",
        "",
        "| Item type | Flagged by the audit |",
        "|---|---|",
        *(
            f"| {k} | {pct(m.rate(sum(bool(r['flagged']) for r in v), len(v)))} |"
            for k, v in sorted(by.items())
        ),
        "",
        "Only claim errors are in the audit's scope (invented extraordinary circumstances, wrong "
        "regime, voucher push, compensation denied or promised against the engine). Tone, urgency "
        "and the other dimensions stay with the judge; their rows show that the audit leaves them "
        "alone.",
        "",
    ]
    (ROOT / "docs" / "claim_audit.md").write_text("\n".join(lines), encoding="utf-8")
    print("wrote docs/claim_audit.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
