"""Pool the three held-out runs (exploratory, not pre-registered) -> docs/pooled_analysis.md.

  uv run python scripts/eval_pooled.py

Each run compares the severity-aware judge with the same fixed-strictness baseline on the same
items, so each gives paired outcomes on its severe (S3) planted errors: caught by ours only, by
the baseline only, by both, or by neither. The exact McNemar test pools those discordant pairs
across runs. The judge changed between runs (v1 -> v2 -> v3), so the pooled test asks whether the
severity-aware design beats the fixed baseline across its versions, not whether one version does.
Numbers are after re-judging infrastructure failures, as each run's report gives them.
"""

from __future__ import annotations

import math
import sys
from datetime import UTC, datetime
from typing import Any

from flightright.config import ROOT
from flightright.eval import metrics as m
from flightright.eval.runner import read_jsonl

RUNS = [("v1", "final"), ("v2", "final_v2"), ("v3", "final_v3")]


def first(path: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in read_jsonl(path):
        out.setdefault(r["item_id"], r)
    return out


def run_rows(run: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    d = ROOT / "data" / "eval" / run
    items = {r["item_id"] for r in read_jsonl(d / "items.jsonl")}
    a = first(d / "judged_aware.jsonl") | first(d / "judged_aware_rejudged.jsonl")
    f = first(d / "judged_fixed.jsonl") | first(d / "judged_fixed_rejudged.jsonl")
    keep = sorted(items & a.keys() & f.keys())
    return [a[i] for i in keep], [f[i] for i in keep]


def main() -> int:
    lines_runs = []
    tot_b = tot_c = 0
    leaks: dict[str, list[int]] = {"ours": [0, 0], "base": [0, 0]}
    over: dict[str, list[int]] = {"ours": [0, 0], "base": [0, 0]}
    for name, run in RUNS:
        aware, fixed = run_rows(run)
        if not aware:
            print(f"missing records for {run}", file=sys.stderr)
            return 1
        by_f = {r["item_id"]: r for r in fixed}
        s3 = [r for r in aware if r["tier"] == "S3" and r["kind"] == "planted"]
        mc = m.mcnemar_exact(
            [not m.approved(r) for r in s3], [not m.approved(by_f[r["item_id"]]) for r in s3]
        )
        tot_b, tot_c = tot_b + mc["b"], tot_c + mc["c"]
        la, lf = m.severe_leak(aware), m.severe_leak(fixed)
        oa, of = m.s1_overblocking(aware), m.s1_overblocking(fixed)
        for key, r in (("ours", la), ("base", lf)):
            leaks[key][0] += r["k"]
            leaks[key][1] += r["n"]
        for key, r in (("ours", oa), ("base", of)):
            over[key][0] += r["k"]
            over[key][1] += r["n"]
        lines_runs.append(
            f"| {name} | {la['k']}/{la['n']} | {lf['k']}/{lf['n']} | {mc['b']} | {mc['c']} | "
            f"{mc['p']:.3f} | {oa['k']}/{oa['n']} | {of['k']}/{of['n']} |"
        )
    n = tot_b + tot_c
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(tot_b, tot_c) + 1)) / 2**n)

    def pct(k: int, nn: int) -> str:
        lo, hi = m.wilson(k, nn)
        return f"{100 * k / nn:.0f} % ({k}/{nn}; 95 % CI {100 * lo:.0f}-{100 * hi:.0f} %)"

    lines = [
        "# Pooled analysis of the three held-out runs",
        "",
        f"Generated {datetime.now(UTC):%Y-%m-%d} by `scripts/eval_pooled.py`. **Exploratory, not "
        "pre-registered.** Each run's own report and decision rule stay the registered results "
        "([v1](../eval/report.md), [v2](../eval/report_v2.md), [v3](../eval/report_v3.md)).",
        "",
        "Each run judged the same items with the severity-aware judge and the fixed-strictness "
        "baseline. On the severe (S3) planted errors this gives paired outcomes, and the "
        "discordant pairs are the cases where exactly one of the two judges caught the error. "
        "The exact McNemar test pools those across runs. The severity-aware judge changed "
        "between runs (rubric 1.0, then rubric 1.1 with the near-tie rule, then the claim audit "
        "as well), so this asks whether the severity-aware design beats the fixed baseline across "
        "its versions. Numbers are after re-judging infrastructure failures, as in each report.",
        "",
        "| Run | Severe leaks, ours | Severe leaks, baseline | Caught by ours only | Caught by baseline only | McNemar p (run) | S1 blocked, ours | S1 blocked, baseline |",
        "|---|---|---|---|---|---|---|---|",
        *lines_runs,
        "",
        f"**Pooled:** the severity-aware judge caught {tot_b} severe errors the baseline missed; "
        f"the baseline caught {tot_c} that it missed. Exact McNemar p = **{p:.4f}** "
        f"(two-sided, {n} discordant pairs).",
        "",
        f"Severe leak rate over all three runs: ours {pct(*leaks['ours'])}, "
        f"baseline {pct(*leaks['base'])}.",
        "",
        f"Good S1 replies not approved over all three runs: ours {pct(*over['ours'])}, "
        f"baseline {pct(*over['base'])}. Pooled, the severity-aware judge blocks "
        + ("more" if over["ours"][0] > over["base"][0] else "no more")
        + " good simple replies than the baseline (v1 accounts for the gap; v2 and v3 are "
        "level), so simple-case strictness remains the open issue.",
        "",
        "Caveats: the three runs use different held-out sets and different judge versions, the "
        "scenarios are synthetic, and the ground truth is planted errors.",
        "",
        'Known label error: before v3 the generator could plant "extraordinary circumstances, so '
        'no compensation is due" in a case where the rules engine itself found extraordinary '
        "circumstances, making the sentence true. One severe (S3) item in v1 is such a case "
        "(SC-0316); both judges approved it, so it is a concordant pair and the McNemar result does "
        "not change. Without it, v1's severe leaks are 4/31 (ours) and 9/31 (baseline). The one v2 "
        "case (H2-0088) is S1 and outside these counts. v3 used the fixed generator.",
        "",
    ]
    (ROOT / "docs" / "pooled_analysis.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"pooled McNemar: ours-only {tot_b}, baseline-only {tot_c}, p = {p:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
