# Pooled analysis of the three held-out runs

Generated 2026-11-29 by `scripts/eval_pooled.py`. **Exploratory, not pre-registered.** Each run's own report and decision rule stay the registered results ([v1](../eval/report.md), [v2](../eval/report_v2.md), [v3](../eval/report_v3.md)).

Each run judged the same items with the severity-aware judge and the fixed-strictness baseline. On the severe (S3) planted errors this gives paired outcomes, and the discordant pairs are the cases where exactly one of the two judges caught the error. The exact McNemar test pools those across runs. The severity-aware judge changed between runs (rubric 1.0, then rubric 1.1 with the near-tie rule, then the claim audit as well), so this asks whether the severity-aware design beats the fixed baseline across its versions. Numbers are after re-judging infrastructure failures, as in each report.

| Run | Severe leaks, ours | Severe leaks, baseline | Caught by ours only | Caught by baseline only | McNemar p (run) | S1 blocked, ours | S1 blocked, baseline |
|---|---|---|---|---|---|---|---|
| v1 | 5/32 | 10/32 | 6 | 1 | 0.125 | 7/12 | 3/12 |
| v2 | 2/32 | 8/32 | 7 | 1 | 0.070 | 4/12 | 4/12 |
| v3 | 1/32 | 6/32 | 5 | 0 | 0.062 | 5/12 | 5/12 |

**Pooled:** the severity-aware judge caught 18 severe errors the baseline missed; the baseline caught 2 that it missed. Exact McNemar p = **0.0004** (two-sided, 20 discordant pairs).

Severe leak rate over all three runs: ours 8 % (8/96; 95 % CI 4-16 %), baseline 25 % (24/96; 95 % CI 17-35 %).

Good S1 replies not approved over all three runs: ours 44 % (16/36; 95 % CI 30-60 %), baseline 33 % (12/36; 95 % CI 20-50 %). Pooled, the severity-aware judge blocks more good simple replies than the baseline (v1 accounts for the gap; v2 and v3 are level), so simple-case strictness remains the open issue.

Caveats: the three runs use different held-out sets and different judge versions, the scenarios are synthetic, and the ground truth is planted errors.

Known label error: before v3 the generator could plant "extraordinary circumstances, so no compensation is due" in a case where the rules engine itself found extraordinary circumstances, making the sentence true. One severe (S3) item in v1 is such a case (SC-0316); both judges approved it, so it is a concordant pair and the McNemar result does not change. Without it, v1's severe leaks are 4/31 (ours) and 9/31 (baseline). The one v2 case (H2-0088) is S1 and outside these counts. v3 used the fixed generator.
