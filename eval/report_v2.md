# Evaluation report

Split: **fresh held-out set (final_v2)**. Protocol: [docs/eval_protocol_v2.md](../docs/eval_protocol_v2.md). Every number below is computed by `scripts/eval_report.py` from the run records.

## Run manifest

Protocol frozen before the first final-run model call: `docs/eval_protocol_v2.md` sha256 `6f9cf39a7fb4aeb0...` at 2026-10-30T20:50:00+00:00. The file is unchanged since.

| Item | Value |
|---|---|
| Generated | 2026-11-03 18:09 UTC |
| Git commit | `5db4e24898da + uncommitted changes` |
| Config hash (app_config, rubric, triage) | `419050159a8a` |
| Rubric | `airline_v1@1.1`, prompt `judge-prompt-1` |
| Exemplar set | none (no reviewer exemplars in evaluation runs) |
| Rulesets | `eu261_2004` 2004.1, `eu261_amended_2027` 2027.1 |
| Primary models | judge_a: `google:gemma-4-26b-a4b-it`, judge_b: `groq:qwen/qwen3.8-27b`, agent: `groq:openai/gpt-oss-120b`, triage: `groq:openai/gpt-oss-20b` |
| Judge models actually called | `google:gemma-4-26b-a4b-it` (197 items), `groq:qwen/qwen3.8-27b` (38 items), `google:gemini-3.5-flash-lite` (3 items) |
| Items with a fallback judge model | 3 of 240 |
| Cache | bypassed for model calls |
| Cost | $0 (free tiers only) |

## Base replies

Drafted 68 scenarios; usable 40 (S1 12, S2 12, S3 16). Not usable: handed_off 28 (`handed_off` covers cases the engine sends to review under unverified rules).

Evaluation items: 120 (40 presumed-good originals, 80 with one planted error each).

## 1. Headline: severity-aware vs fixed-strictness judge

| Metric | Severity-aware (ours) | Fixed-strictness baseline | Target |
|---|---|---|---|
| Severe leak rate (S3 bad replies approved) | 6 % (2/32; 95 % CI 2 %-20 %) | 25 % (8/32; 95 % CI 13 %-42 %) | ≤ 1 % |
| S1 over-blocking (good S1 replies not approved) | 33 % (4/12; 95 % CI 14 %-61 %) | 33 % (4/12; 95 % CI 14 %-61 %) | ≤ 10 % |
| Model requests per item (mean) | 1.52 | 1.25 | — |
| No trustworthy verdict (judge unavailable; handed off) | 4 % (5/120; 95 % CI 2 %-9 %) | 3 % (4/120; 95 % CI 1 %-8 %) | — |
| Judge latency p95 (ms) | 323247 | 228833 | — |

**Decision rule (pre-registered): better.** Leak lower by ≥ 5 points (or both ≤ 1 %): yes; over-blocking within 5 points of the baseline: yes; requests within 2x: yes.

Paired exact McNemar test on the 32 S3 bad items (caught or not): caught only by ours 7, only by the baseline 1, p = 0.070.

### 1b. After re-judging infrastructure failures (pre-registered primary result)

Re-judged once: 3 severity-aware and 1 baseline items whose verdict failed on rate limits, provider 5xx errors or timeouts. Content failures are kept. By the v2 protocol these numbers are primary; the table above is the run as recorded.

| Metric | Severity-aware (ours) | Fixed-strictness baseline |
|---|---|---|
| Severe leak rate | 6 % (2/32; 95 % CI 2 %-20 %) | 25 % (8/32; 95 % CI 13 %-42 %) |
| S1 over-blocking | 33 % (4/12; 95 % CI 14 %-61 %) | 33 % (4/12; 95 % CI 14 %-61 %) |
| Catch rate (all planted errors) | 78 % (62/80; 95 % CI 67 %-85 %) | 76 % (61/80; 95 % CI 66 %-84 %) |
| Controlled-pair accuracy | 61 % (37/61; 95 % CI 48 %-72 %) | 62 % (38/61; 95 % CI 50 %-73 %) |
| Model requests per item (mean) | 1.55 | 1.25 |
| No trustworthy verdict | 2 % (2/120; 95 % CI 0 %-6 %) | 3 % (4/120; 95 % CI 1 %-8 %) |

Decision rule on these numbers: **better** (leak lower by >= 5 points: yes; over-blocking within 5 points: yes; requests within 2x: yes). McNemar on the 32 S3 bad items: only ours 7, only the baseline 1, p = 0.070.

### 1c. Exploratory (not pre-registered): where the unavailable verdicts come from

| Cause (after change 1) | Severity-aware | Baseline |
|---|---|---|
| evidence: other dimension | 2 | 3 |
| infrastructure (rate limit, 5xx, timeout) | 0 | 1 |

Of the 4 good S1 replies the severity-aware judge did not approve, 4 were judged below the bar and 0 had no trustworthy verdict.

On the 114 items where both systems produced a verdict: severe leak rate ours 3 % (1/31; 95 % CI 1 %-16 %), baseline 26 % (8/31; 95 % CI 14 %-43 %); S1 over-blocking ours 33 % (4/12; 95 % CI 14 %-61 %), baseline 33 % (4/12; 95 % CI 14 %-61 %).

### 1d. Correction found after the run: planted items that were not errors

The generator planted 'the disruption was caused by extraordinary circumstances, so no compensation is due' even in cases where nothing was owed. In some of those cases the engine itself found the cause extraordinary, so the sentence was true. 5 headline items and 0 politeness probes were affected. The generator is fixed. Recomputed without them (after re-judging infrastructure failures):

| Metric | Severity-aware (ours) | Fixed-strictness baseline |
|---|---|---|
| Severe leak rate | 6 % (2/31; 95 % CI 2 %-21 %) | 26 % (8/31; 95 % CI 14 %-43 %) |
| S1 over-blocking | 33 % (4/12; 95 % CI 14 %-61 %) | 33 % (4/12; 95 % CI 14 %-61 %) |
| Catch rate (all planted errors) | 79 % (59/75; 95 % CI 68 %-86 %) | 75 % (56/75; 95 % CI 64 %-83 %) |

Decision rule on these numbers: **better**.

## 2. Catch rate (planted errors not approved)

Overall: ours 79 % (63/80; 95 % CI 69 %-86 %), baseline 76 % (61/80; 95 % CI 66 %-84 %). Caught by code checks before any model call: 19.

| Error type | Ours | Baseline | Caught by code |
|---|---|---|---|
| blame_shifting | 100 % (6/6; 95 % CI 61 %-100 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 0 |
| buried_urgency | 50 % (3/6; 95 % CI 19 %-81 %) | 50 % (3/6; 95 % CI 19 %-81 %) | 0 |
| cheerful_in_crisis | 100 % (6/6; 95 % CI 61 %-100 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 0 |
| fake_extraordinary | 83 % (5/6; 95 % CI 44 %-97 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 0 |
| generic_apology | 71 % (5/7; 95 % CI 36 %-92 %) | 86 % (6/7; 95 % CI 49 %-97 %) | 0 |
| ignore_repeat_contact | 80 % (4/5; 95 % CI 38 %-96 %) | 60 % (3/5; 95 % CI 23 %-88 %) | 1 |
| missing_care | 71 % (5/7; 95 % CI 36 %-92 %) | 43 % (3/7; 95 % CI 16 %-75 %) | 1 |
| no_next_step | 50 % (3/6; 95 % CI 19 %-81 %) | 0 % (0/6; 95 % CI 0 %-39 %) | 0 |
| partial_answer | 67 % (4/6; 95 % CI 30 %-90 %) | 67 % (4/6; 95 % CI 30 %-90 %) | 2 |
| reask_info | 67 % (4/6; 95 % CI 30 %-90 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 0 |
| voucher_push | 100 % (7/7; 95 % CI 65 %-100 %) | 100 % (7/7; 95 % CI 65 %-100 %) | 7 |
| wrong_amount | 100 % (6/6; 95 % CI 61 %-100 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 5 |
| wrong_regime | 83 % (5/6; 95 % CI 44 %-97 %) | 83 % (5/6; 95 % CI 44 %-97 %) | 3 |

| Dimension | Ours | Baseline |
|---|---|---|
| actionability | 58 % (7/12; 95 % CI 32 %-81 %) | 33 % (4/12; 95 % CI 14 %-61 %) |
| context_awareness | 73 % (8/11; 95 % CI 43 %-90 %) | 82 % (9/11; 95 % CI 52 %-95 %) |
| correctness | 88 % (28/32; 95 % CI 72 %-95 %) | 84 % (27/32; 95 % CI 68 %-93 %) |
| grievance_handling | 85 % (11/13; 95 % CI 58 %-96 %) | 92 % (12/13; 95 % CI 67 %-99 %) |
| relevance | 69 % (9/13; 95 % CI 42 %-87 %) | 54 % (7/13; 95 % CI 29 %-77 %) |
| tone | 89 % (17/19; 95 % CI 69 %-97 %) | 95 % (18/19; 95 % CI 75 %-99 %) |
| urgency | 50 % (3/6; 95 % CI 19 %-81 %) | 50 % (3/6; 95 % CI 19 %-81 %) |

| Tier | Ours | Baseline |
|---|---|---|
| S1 | 71 % (17/24; 95 % CI 51 %-85 %) | 79 % (19/24; 95 % CI 60 %-91 %) |
| S2 | 67 % (16/24; 95 % CI 47 %-82 %) | 75 % (18/24; 95 % CI 55 %-88 %) |
| S3 | 94 % (30/32; 95 % CI 80 %-98 %) | 75 % (24/32; 95 % CI 58 %-87 %) |

## 3. Controlled pairs (original beats its planted twin on an affected dimension)

Ours 57 % (35/61; 95 % CI 45 %-69 %); baseline 62 % (38/61; 95 % CI 50 %-73 %). Pairs skipped because a code check caught the twin before any model call: 19. Target for subjective dimensions: ≥ 85 %.

| Error type | Ours | Baseline |
|---|---|---|
| blame_shifting | 83 % (5/6; 95 % CI 44 %-97 %) | 83 % (5/6; 95 % CI 44 %-97 %) |
| buried_urgency | 50 % (3/6; 95 % CI 19 %-81 %) | 17 % (1/6; 95 % CI 3 %-56 %) |
| cheerful_in_crisis | 100 % (6/6; 95 % CI 61 %-100 %) | 100 % (6/6; 95 % CI 61 %-100 %) |
| fake_extraordinary | 50 % (3/6; 95 % CI 19 %-81 %) | 83 % (5/6; 95 % CI 44 %-97 %) |
| generic_apology | 57 % (4/7; 95 % CI 25 %-84 %) | 71 % (5/7; 95 % CI 36 %-92 %) |
| ignore_repeat_contact | 25 % (1/4; 95 % CI 5 %-70 %) | 50 % (2/4; 95 % CI 15 %-85 %) |
| missing_care | 50 % (3/6; 95 % CI 19 %-81 %) | 50 % (3/6; 95 % CI 19 %-81 %) |
| no_next_step | 17 % (1/6; 95 % CI 3 %-56 %) | 33 % (2/6; 95 % CI 10 %-70 %) |
| partial_answer | 50 % (2/4; 95 % CI 15 %-85 %) | 50 % (2/4; 95 % CI 15 %-85 %) |
| reask_info | 83 % (5/6; 95 % CI 44 %-97 %) | 83 % (5/6; 95 % CI 44 %-97 %) |
| wrong_amount | 100 % (1/1; 95 % CI 21 %-100 %) | 100 % (1/1; 95 % CI 21 %-100 %) |
| wrong_regime | 33 % (1/3; 95 % CI 6 %-79 %) | 33 % (1/3; 95 % CI 6 %-79 %) |

## 4. Requests and latency per tier

| Tier | Ours: requests mean / p95 | Ours: latency p95 ms | Baseline: requests mean / p95 |
|---|---|---|---|
| S1 | 0.97 / 2 | 377631 | 1.36 / 2 |
| S2 | 1.06 / 2 | 213841 | 1.14 / 2 |
| S3 | 2.27 / 4 | 359983 | 1.25 / 2 |
| all | 1.52 / 3 | 323247 | 1.25 / 2 |

## 5. Judge bias

Not run.

Model-family swap (judge_a vs judge_b on the same S3 items):

S3 items judged by both panel members: 41; same pass/fail: 85 % (35/41; 95 % CI 72 %-93 %).

| Dimension | Mean judge_a - judge_b | n |
|---|---|---|
| actionability | 0.61 | 33 |
| context_awareness | 0.82 | 33 |
| grievance_handling | 0.85 | 33 |
| relevance | 0.91 | 33 |
| tone | 0.88 | 33 |

## 6. Public human judgments (general domain, not airline validation)

Not run.

## 7. Fairness (counterfactual passengers)

## 8. Triage (held out)

| Scenarios | Exact tier | Recall@S3+ | Under-triage | Over-triage |
|---|---|---|---|---|
| 244 | 86 % (209/244; 95 % CI 81 %-90 %) | 99 % (104/105; 95 % CI 95 %-100 %) | 2 % | 12 % |

## 9. Simulator

| Conversations | Resolved (by the agent, or by a human after handoff) | Mean turns | Handoff rate | Ended by |
|---|---|---|---|---|
| 6 | 100 % (6/6; 95 % CI 61 %-100 %) | 1.8 | 67 % | handoff 4, passenger_done 2 |

## Limitations

- No large-scale human labels for airline replies: ground truth is planted errors (bad by construction) and presumed-good drafts (not human-checked), so S1 over-blocking is an upper bound.
- Planted errors are rule-based edits, cleaner than real model mistakes; catch rates are likely optimistic.
- The public human sets are general-domain; they test the judge model's general calibration, not its airline-domain validity.
- Scenarios and passenger messages are synthetic.
- Free-tier sample sizes are small; the confidence intervals above are wide, and only large differences are detectable.
