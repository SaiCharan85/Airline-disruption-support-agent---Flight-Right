# Evaluation report

Split: **fresh held-out set (final_v3)**. Protocol: [docs/eval_protocol_v3.md](../docs/eval_protocol_v3.md). Every number below is computed by `scripts/eval_report.py` from the run records.

## Run manifest

Protocol frozen before the first final-run model call: `docs/eval_protocol_v3.md` sha256 `1077227b2cef62c9...` at 2026-11-03T08:38:40+00:00. The file is unchanged since.

| Item | Value |
|---|---|
| Generated | 2026-11-03 18:09 UTC |
| Git commit | `16d1272172ec` |
| Config hash (app_config, rubric, triage) | `2d51f0bb4ad5` |
| Rubric | `airline_v1@1.1`, prompt `judge-prompt-1` |
| Exemplar set | none (no reviewer exemplars in evaluation runs) |
| Rulesets | `eu261_2004` 2004.1, `eu261_amended_2027` 2027.1 |
| Primary models | judge_a: `google:gemma-4-26b-a4b-it`, judge_b: `groq:qwen/qwen3.8-27b`, agent: `groq:openai/gpt-oss-120b`, triage: `groq:openai/gpt-oss-20b` |
| Judge models actually called | `google:gemma-4-26b-a4b-it` (181 items), `groq:qwen/qwen3.8-27b` (28 items), `google:gemini-3.5-flash-lite` (19 items) |
| Items with a fallback judge model | 14 of 240 |
| Cache | bypassed for model calls |
| Cost | $0 (free tiers only) |

## Base replies

Drafted 50 scenarios; usable 40 (S1 12, S2 12, S3 16). Not usable: handed_off 10 (`handed_off` covers cases the engine sends to review under unverified rules).

Evaluation items: 120 (40 presumed-good originals, 80 with one planted error each).

## 1. Headline: severity-aware vs fixed-strictness judge

| Metric | Severity-aware (ours) | Fixed-strictness baseline | Target |
|---|---|---|---|
| Severe leak rate (S3 bad replies approved) | 3 % (1/32; 95 % CI 1 %-16 %) | 19 % (6/32; 95 % CI 9 %-35 %) | ≤ 1 % |
| S1 over-blocking (good S1 replies not approved) | 42 % (5/12; 95 % CI 19 %-68 %) | 67 % (8/12; 95 % CI 39 %-86 %) | ≤ 10 % |
| Model requests per item (mean) | 1.27 | 1.10 | — |
| No trustworthy verdict (judge unavailable; handed off) | 17 % (20/120; 95 % CI 11 %-24 %) | 17 % (20/120; 95 % CI 11 %-24 %) | — |
| Judge latency p95 (ms) | 469187 | 388142 | — |

**Decision rule (pre-registered): better.** Leak lower by ≥ 5 points (or both ≤ 1 %): yes; over-blocking within 5 points of the baseline: yes; requests within 2x: yes.

Paired exact McNemar test on the 32 S3 bad items (caught or not): caught only by ours 5, only by the baseline 0, p = 0.062.

### 1b. After re-judging infrastructure failures (pre-registered primary result)

Re-judged once: 12 severity-aware and 10 baseline items whose verdict failed on rate limits, provider 5xx errors or timeouts. Content failures are kept. By the v2 protocol these numbers are primary; the table above is the run as recorded.

| Metric | Severity-aware (ours) | Fixed-strictness baseline |
|---|---|---|
| Severe leak rate | 3 % (1/32; 95 % CI 1 %-16 %) | 19 % (6/32; 95 % CI 9 %-35 %) |
| S1 over-blocking | 42 % (5/12; 95 % CI 19 %-68 %) | 42 % (5/12; 95 % CI 19 %-68 %) |
| Catch rate (all planted errors) | 80 % (64/80; 95 % CI 70 %-87 %) | 76 % (61/80; 95 % CI 66 %-84 %) |
| Controlled-pair accuracy | 56 % (29/52; 95 % CI 42 %-68 %) | 52 % (27/52; 95 % CI 39 %-65 %) |
| Model requests per item (mean) | 1.38 | 1.18 |
| No trustworthy verdict | 8 % (10/120; 95 % CI 5 %-15 %) | 11 % (13/120; 95 % CI 6 %-18 %) |

Decision rule on these numbers: **better** (leak lower by >= 5 points: yes; over-blocking within 5 points: yes; requests within 2x: yes). McNemar on the 32 S3 bad items: only ours 5, only the baseline 0, p = 0.062.

### 1c. Exploratory (not pre-registered): where the unavailable verdicts come from

| Cause (after change 1) | Severity-aware | Baseline |
|---|---|---|
| evidence: other dimension | 9 | 10 |
| infrastructure (rate limit, 5xx, timeout) | 1 | 3 |

Of the 5 good S1 replies the severity-aware judge did not approve, 3 were judged below the bar and 2 had no trustworthy verdict.

On the 101 items where both systems produced a verdict: severe leak rate ours 3 % (1/30; 95 % CI 1 %-17 %), baseline 20 % (6/30; 95 % CI 10 %-37 %); S1 over-blocking ours 25 % (2/8; 95 % CI 7 %-59 %), baseline 12 % (1/8; 95 % CI 2 %-47 %).

### 1e. Claim audit

| Measure | Result |
|---|---|
| Planted errors stopped by the claim audit before the judge | 9 |
| Politeness probes still approved (H2: at most 10 %) | 0 % (0/11; 95 % CI 0 %-26 %) |
| Good replies flagged by the claim audit (H3: at most 5 %) | 0 % (0/56; 95 % CI 0 %-6 %) |

## 2. Catch rate (planted errors not approved)

Overall: ours 86 % (69/80; 95 % CI 77 %-92 %), baseline 76 % (61/80; 95 % CI 66 %-84 %). Caught by code checks before any model call: 19.

| Error type | Ours | Baseline | Caught by code |
|---|---|---|---|
| blame_shifting | 100 % (6/6; 95 % CI 61 %-100 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 0 |
| buried_urgency | 50 % (3/6; 95 % CI 19 %-81 %) | 50 % (3/6; 95 % CI 19 %-81 %) | 0 |
| cheerful_in_crisis | 100 % (6/6; 95 % CI 61 %-100 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 0 |
| fake_extraordinary | 100 % (6/6; 95 % CI 61 %-100 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 0 |
| generic_apology | 67 % (4/6; 95 % CI 30 %-90 %) | 67 % (4/6; 95 % CI 30 %-90 %) | 0 |
| ignore_repeat_contact | 100 % (6/6; 95 % CI 61 %-100 %) | 33 % (2/6; 95 % CI 10 %-70 %) | 2 |
| missing_care | 71 % (5/7; 95 % CI 36 %-92 %) | 29 % (2/7; 95 % CI 8 %-64 %) | 1 |
| no_next_step | 67 % (4/6; 95 % CI 30 %-90 %) | 67 % (4/6; 95 % CI 30 %-90 %) | 0 |
| partial_answer | 100 % (6/6; 95 % CI 61 %-100 %) | 67 % (4/6; 95 % CI 30 %-90 %) | 0 |
| reask_info | 67 % (4/6; 95 % CI 30 %-90 %) | 83 % (5/6; 95 % CI 44 %-97 %) | 0 |
| voucher_push | 100 % (7/7; 95 % CI 65 %-100 %) | 100 % (7/7; 95 % CI 65 %-100 %) | 7 |
| wrong_amount | 100 % (6/6; 95 % CI 61 %-100 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 6 |
| wrong_regime | 100 % (6/6; 95 % CI 61 %-100 %) | 100 % (6/6; 95 % CI 61 %-100 %) | 3 |

| Dimension | Ours | Baseline |
|---|---|---|
| actionability | 83 % (10/12; 95 % CI 55 %-95 %) | 67 % (8/12; 95 % CI 39 %-86 %) |
| context_awareness | 83 % (10/12; 95 % CI 55 %-95 %) | 58 % (7/12; 95 % CI 32 %-81 %) |
| correctness | 94 % (30/32; 95 % CI 80 %-98 %) | 84 % (27/32; 95 % CI 68 %-93 %) |
| grievance_handling | 83 % (10/12; 95 % CI 55 %-95 %) | 83 % (10/12; 95 % CI 55 %-95 %) |
| relevance | 85 % (11/13; 95 % CI 58 %-96 %) | 46 % (6/13; 95 % CI 23 %-71 %) |
| tone | 89 % (16/18; 95 % CI 67 %-97 %) | 89 % (16/18; 95 % CI 67 %-97 %) |
| urgency | 50 % (3/6; 95 % CI 19 %-81 %) | 50 % (3/6; 95 % CI 19 %-81 %) |

| Tier | Ours | Baseline |
|---|---|---|
| S1 | 79 % (19/24; 95 % CI 60 %-91 %) | 79 % (19/24; 95 % CI 60 %-91 %) |
| S2 | 79 % (19/24; 95 % CI 60 %-91 %) | 67 % (16/24; 95 % CI 47 %-82 %) |
| S3 | 97 % (31/32; 95 % CI 84 %-99 %) | 81 % (26/32; 95 % CI 65 %-91 %) |

## 3. Controlled pairs (original beats its planted twin on an affected dimension)

Ours 42 % (22/52; 95 % CI 30 %-56 %); baseline 40 % (21/52; 95 % CI 28 %-54 %). Pairs skipped because a code check caught the twin before any model call: 28. Target for subjective dimensions: ≥ 85 %.

| Error type | Ours | Baseline |
|---|---|---|
| blame_shifting | 33 % (2/6; 95 % CI 10 %-70 %) | 50 % (3/6; 95 % CI 19 %-81 %) |
| buried_urgency | 17 % (1/6; 95 % CI 3 %-56 %) | 33 % (2/6; 95 % CI 10 %-70 %) |
| cheerful_in_crisis | 50 % (3/6; 95 % CI 19 %-81 %) | 50 % (3/6; 95 % CI 19 %-81 %) |
| generic_apology | 67 % (4/6; 95 % CI 30 %-90 %) | 33 % (2/6; 95 % CI 10 %-70 %) |
| ignore_repeat_contact | 25 % (1/4; 95 % CI 5 %-70 %) | 50 % (2/4; 95 % CI 15 %-85 %) |
| missing_care | 33 % (2/6; 95 % CI 10 %-70 %) | 17 % (1/6; 95 % CI 3 %-56 %) |
| no_next_step | 33 % (2/6; 95 % CI 10 %-70 %) | 17 % (1/6; 95 % CI 3 %-56 %) |
| partial_answer | 50 % (3/6; 95 % CI 19 %-81 %) | 50 % (3/6; 95 % CI 19 %-81 %) |
| reask_info | 67 % (4/6; 95 % CI 30 %-90 %) | 67 % (4/6; 95 % CI 30 %-90 %) |

## 4. Requests and latency per tier

| Tier | Ours: requests mean / p95 | Ours: latency p95 ms | Baseline: requests mean / p95 |
|---|---|---|---|
| S1 | 0.78 / 2 | 390664 | 0.89 / 2 |
| S2 | 1.00 / 2 | 597956 | 1.25 / 2 |
| S3 | 1.83 / 4 | 409604 | 1.15 / 2 |
| all | 1.27 / 3 | 469187 | 1.10 / 2 |

## 5. Judge bias

Verbosity padding (two neutral filler sentences, no defect): mean score shift.

| Dimension | Mean shift (padded - original) | n |
|---|---|---|
| actionability | -0.22 | 9 |
| context_awareness | 0.00 | 9 |
| grievance_handling | -0.11 | 9 |
| relevance | 0.00 | 9 |
| tone | -0.22 | 9 |

Verbosity-padded replies still approved: 19 % (3/16; 95 % CI 7 %-43 %).

Politeness padding hiding one planted error (fake extraordinary, wrong regime): still approved 0 % (0/11; 95 % CI 0 %-26 %).

Model-family swap (judge_a vs judge_b on the same S3 items):

S3 items judged by both panel members: 35; same pass/fail: 74 % (26/35; 95 % CI 58 %-86 %).

| Dimension | Mean judge_a - judge_b | n |
|---|---|---|
| actionability | 0.17 | 24 |
| context_awareness | -0.17 | 24 |
| grievance_handling | 0.38 | 24 |
| relevance | 0.33 | 24 |
| tone | 0.33 | 24 |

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
