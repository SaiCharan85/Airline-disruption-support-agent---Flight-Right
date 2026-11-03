# Evaluation protocol v2 (pre-registered)

This is a follow-up to [eval_protocol.md](eval_protocol.md), which is the v1 protocol; its report is
[eval/report.md](../eval/report.md).

The v1 final run showed two problems. Each has one fix:

- **Trivial checks forced a handoff.** A must-pass check that passes trivially (urgency "none", a
  reply with nothing unsafe) still had to quote the draft. When the quote failed verification, the
  reply went to a human. This was the main cause of S1 over-blocking (6 of 7) and of unavailable
  verdicts.
- **One-point splits forced a handoff.** An S3 panel split by one point either side of the bar
  counted as disagreement. This drove the decision flips measured in
  [judge_consistency.md](judge_consistency.md).

v2 asks whether the fixed judge keeps v1's lower severe-leak rate without the over-blocking.

Registered: 2026-10-30. Everything not stated here is as in v1: metrics, Wilson intervals, the
decision rule, and the item construction.

## 1. Systems

| System | What changed since v1 |
|---|---|
| **Severity-aware v2 (ours)** | Rubric `airline_v1` **1.1** and the **near-tie rule**. Details below the table. |
| **Fixed-strictness baseline** | As in v1 (S2 bar everywhere, no panel, no triage context), on the same rubric 1.1, so the comparison isolates severity-awareness again |

What rubric 1.1 and the near-tie rule change:

- **Trivial checks.** Urgency and fairness/safety may pass without a quote.
- **Urgency when it matters.** Code still verifies the urgency quote whenever triage urgency is not
  "none". A pass without a real quote counts as a fail.
- **S3 panel.** A split vote is a near-tie when the judges are fewer than
  `judge.panel_disagreement_min_gap` (2) points apart on every failing scale dimension. A near-tie
  revises with guidance instead of handing off. A split on a must-pass check is still a handoff.

## 2. Data: a fresh held-out set

The v1 test split has been used, so it is not reused.

- **Source:** a new set generated for this run by the same scenario generator (`data/scenarios/holdout_v2.jsonl`):
  - seed 2027, ids `H2-…`;
  - 150 base scenarios plus 6 counterfactual groups;
  - every scenario is held out (`--test-fraction 1.0`);
  - passenger messages written by the same model as v1.
- **Base replies:** 12 S1, 12 S2 and 16 S3, sampled and drafted exactly as in v1. That means seeded
  order, up to 3 times the target, and usable means answered with every code check passed.
- **Planted errors:** 2 per base reply, as in v1. That gives 120 items in total.
- **Phases:** only the headline phase (both systems on the same 120 items). The bias, public-data and
  fairness phases test the judge model, which has not changed; they are not repeated.

## 3. Hypotheses and decision rule

- **H1 (primary):** the v1 decision rule (protocol §5), applied to v2 vs the baseline.
- **H2:** the severity-aware judge's unavailable rate falls below 15 % (v1: 41 % as run, 25 % after
  re-judging infrastructure failures).
- **H3:** among the S1 originals the severity-aware judge does not approve, those blocked by
  "no trustworthy verdict" are at most a third (v1: 6 of 7).

H2 and H3 are reported as met or not met, with their numbers. They do not change H1.

## 4. Procedure

1. The new held-out set is generated before this protocol is frozen. Nobody reads its passenger
   messages before the run.
2. Exactly **one** run process (`--workers 3`). In v1, overlapping processes shared the free quota and
   caused rate-limit failures.
3. **Infrastructure re-judging (pre-registered here; v1 change 1).** After the run, items whose verdict
   failed only on rate limits, provider 5xx errors or timeouts are judged once more with
   `scripts/eval_rejudge.py --run final_v2`. Both versions are reported.
   - **Primary:** the numbers after re-judging, because infrastructure failures say nothing about
     the judge.
   - **Also shown:** the as-run numbers.
4. **Records:** under `data/eval/final_v2/`.
5. **Report:** `eval/report_v2.md`.
6. **Freeze:** this protocol's SHA-256 is recorded in `data/eval/final_v2/manifest.json` before the
   first model call, together with the git commit, config hash and rubric version under test.

## 5. Known limitations

- **Same limitations as v1:** synthetic scenarios, planted errors as ground truth, and small samples.
- **v1 and v2 use different held-out sets.** A v1-versus-v2 difference mixes the judge change with
  the data. The baseline in each run is the like-for-like reference.

## Changes after registration

None yet.
