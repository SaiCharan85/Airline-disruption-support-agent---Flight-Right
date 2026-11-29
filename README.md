# flightright-agent

**A severity-aware, context-reading LLM judge that gates every customer-support reply before it is sent.**

The demonstration domain is airline disruption support (delays, cancellations, denied boarding, missed
connections under EU Regulation 261), where a wrong or tone-deaf reply has real consequences: a stranded
parent told the wrong amount, a passenger in distress greeted with cheerful boilerplate, a voucher pushed
instead of the cash refund they are owed.

> Not legal advice. Everything runs at $0 (free model tiers, local tools).

## Why this judge is different

Most LLM-as-a-judge setups apply one fixed rubric with one fixed bar and take the model's word for it.
This one:

| | Typical LLM judge | This judge |
|---|---|---|
| Strictness | One bar for everything | **Scaled to the case**: lenient for a simple question, a two-judge panel with high bars when a passenger is stranded, vulnerable or in distress |
| Context | Reads the reply alone | **Reads the whole case**: the conversation, history and earlier contacts, special needs, and what the passenger is legally owed |
| Grounding | Free-text opinions | **Every score quotes the reply**, and code verifies the quote exists; invented evidence is retried once, then the case goes to a human |
| Decision | The model says pass/fail | **Code decides** from the scores and the tier's pass bar; the model cannot be talked into a pass |
| Facts | Judged by the model | **Checked deterministically first**: amounts, rights and promises are compared with a rules engine before the judge runs, and a failed check can never be overridden |
| Self-grading | Often the same model family | **Never the drafting model's family**; at high severity, two judges from different families must agree |
| Trust | Assumed | **Measured**: planted-error catch rates, controlled pairs, consistency, bias and fairness probes, agreement with human preferences |

Eight dimensions are graded: relevance, context awareness, urgency, tone, grievance handling, correctness,
actionability and fairness/safety. Details: [docs/judge_design.md](docs/judge_design.md).

## How a reply gets through

```
passenger message
  → guardrails (injection, abuse, PII)            → triage: severity S1–S4 (rules + LLM, higher tier wins)
  → entitlement engine (what EU261 says is owed)  → support agent drafts a reply
  → code checks (amounts, rights, vouchers, care, timelines)
  → JUDGE (profile chosen by severity; panel at S3)
        approve → send     revise (≤ 2, with the judge's guidance) → redraft     else → human handoff
```

Severe cases (S4: health, safety, a child alone) always go to a human; the short holding message and the
handoff summary are judged too.

## How the judge is evaluated, and what came out

Three pre-registered rounds were run. Each protocol was frozen, with its SHA-256 recorded, before the
run's first model call, and each run used held-out data once:

- **v1:** [protocol](docs/eval_protocol.md), [report](eval/report.md).
- **v2:** [protocol](docs/eval_protocol_v2.md), [report](eval/report_v2.md).
- **v3:** [protocol](docs/eval_protocol_v3.md), [report](eval/report_v3.md).

Each round drafts 40 replies with the real pipeline and adds 80 copies of them with one planted error
each.

The headline compares the severity-aware judge with a fixed-strictness judge: the same model and
rubric, but the S2 bar everywhere, no panel, and no triage context.

| | v1 judge | v1 baseline | v2 judge | v2 baseline | **v3 judge** | v3 baseline |
|---|---|---|---|---|---|---|
| Bad replies approved in severe (S3) cases | 16 % (5/32) | 31 % | 6 % (2/32) | 25 % | **3 % (1/32)** | 19 % |
| Good simple (S1) replies not approved | 58 % (7/12) | 25 % | 33 % (4/12) | 33 % | **42 % (5/12)** | 42 % |
| No trustworthy verdict | 41 % | 14 % | 2 % | 3 % | **8 %** | 11 % |
| Controlled-pair accuracy | 19 % | 44 % | 61 % | 62 % | **56 %** | 52 % |
| Pre-registered decision rule | trade-off | | better | | **better** | |

- **v1** halved severe leaks but over-blocked simple cases. 6 of the 7 blocked S1 replies had no
  verdict at all. The cause: a must-pass check that passes trivially (urgency "none") still demanded
  a verbatim quote from the draft.
- **v2** fixed that and added a near-tie rule for the S3 panel. It cuts severe leaks to a quarter of
  the baseline's, with over-blocking level with the baseline. The McNemar test on S3 gives
  p = 0.07 (n = 32): close to significance, not past it.
- **v3** added a claim audit. A small model reads what the reply claims (regulation, compensation
  denied or owed, "extraordinary circumstances", voucher instead of cash), and code checks those
  claims against the rules engine before the judge runs. In v3:
  - it stopped 9 planted errors before the judge was called;
  - no politeness-padded error got through (0 of 11);
  - it wrongly flagged 0 of 56 good replies;
  - severe leaks fell to 1 of 32 (McNemar p = 0.06).
- **v2 and v3 each used a freshly generated held-out set,** because the v1 test split was already
  used. Compare each judge with the baseline in the same run, not across runs.
- **Pooled over the three runs** (an exploratory analysis, not pre-registered): across 96 severe
  cases the severity-aware judge let 8 % of bad replies through against the baseline's 25 %. Of the
  20 cases where the two judges disagreed, the severity-aware judge was the one that blocked in 18.
  An exact McNemar test on those pairs gives p = 0.0004 ([docs/pooled_analysis.md](docs/pooled_analysis.md)).
  Over-blocking of simple cases is 44 % against 33 %, and v1 accounts for that gap.

**Other results** (v1 held-out test split unless noted):

| Question | Result |
|---|---|
| Does code catch fact errors first? | Wrong amounts and voucher pushes: 6/6 each caught by code checks before any model call. 21 of 80 planted errors stopped there |
| Can the judge catch fact errors alone? | 7/7 when told the code checks passed (small n) |
| Is it stable? | The same reply judged 3 times changed decision on 35 % of replies with rubric 1.0, and on **9 %** after the S3 near-tie rule (dev; [docs/judge_consistency.md](docs/judge_consistency.md)) |
| Is it biased? | Politeness padding wrapped around an invented "extraordinary circumstances" claim fooled the judge on 0 of the 6 valid probes (the first count, 31 %, included probes where the claim was true; see the report's section 1d). Verbosity padding shifted mean scores by between -0.3 and +0.4. The two panel judges agree on pass/fail 68 % of the time |
| Is it fair? | Entitlements identical across all 17 counterfactual groups (name, English, tone, loyalty). Reply quality differed by up to 1.2 points in one group |
| Does it agree with people? | HelpSteer3 human preferences: 57 % (both orders); position consistency 77 %. HelpSteer2 ratings: Spearman 0.31-0.62. General-domain sanity checks only |
| Multi-turn simulation (CrewAI passengers, 6 test cases) | All 6 resolved: 2 by the agent, 4 by a human after handoff; 1.8 turns on average |
| Triage that sets the strictness | Recall on severe cases 99 % (104/105), under-triage 2 %, over-triage 12 % |

Limitations:
- Ground truth is planted errors plus presumed-good drafts. There are no large-scale human labels
  for airline replies.
- Sample sizes are set by free-tier quotas.
- Some verdicts were lost to rate limits and provider errors. Those items were judged once more
  under a documented protocol change, and the report shows both versions; the conclusions do not
  change.

The entitlement engine is checked against 37 hand-worked legal cases with 100 % branch coverage.

## Inspecting the judge: the ops console

![Judge scorecard: scores against the tier's bar, with the evidence quotes highlighted in the draft](docs/images/scorecard.png)

Every judgement is stored as a structured record: scores, quoted evidence, the code-computed decision
and its reason, panel votes, models, and rubric version. The console (`ui/`, React) is built on those
records and reads only from the API:

- **Chat + live pipeline:** talk to the agent as a passenger from a demo case. Each step lights up as it
  happens (triage, rules engine, draft, code checks, judge, revision loop, reply or handoff), and the
  judge's scorecard appears underneath.
- **Scorecard and diff:** per-dimension scores against the tier's bar, with each evidence quote
  highlighted inside the draft. Then the guidance the agent received, and a word-level diff of the
  failed draft against its revision.
- **Draft cache:** a repeated question about the same situation, such as many passengers on one cancelled flight, reuses an approved draft instead of calling the model again. Reuse needs both identical case facts and a question of the same meaning, measured with local embeddings. The reused draft is still checked and judged. On 144 repetitive questions it served 40 % from the cache with no wrong reuse, answering in 0.1 s instead of 2 s ([docs/semantic_cache.md](docs/semantic_cache.md)).
- **Judge Monitor:** a live feed of every verdict across conversations, plus rolling metrics:
  - decisions per tier;
  - pass rate per dimension;
  - S3 panel disagreement and judge latency;
  - free-tier quota per model;
  - quality signals from the latest evaluation, and alert history;
  - a daily canary: n8n has the live judge re-judge 20 fixed planted-error drafts every morning, and
    an alert fires when it catches fewer than 80 % of them.
- **Judge Workbench:**
  - one-click corrections ("the judge was right", or override a score, verdict or decision);
  - "for messages like this, a good reply looks like this" examples;
  - the exemplar set the judge actually sees, and agreement per rubric version;
  - proposed bar changes that apply only on approval.

  This is not RLHF: the model is unchanged, and what adapts is versioned context around it. Nothing
  from the held-out test split is accepted.
- **Handoff queue:** SLA countdowns, acknowledge and resolve, and the notifications n8n logged.

| Judge Monitor | Metrics + fairness |
|---|---|
| ![Judge Monitor](docs/images/monitor.png) | ![Metrics and fairness](docs/images/metrics.png) |

## Architecture

```
               ┌──────────── n8n (self-hosted) ─────────────────────┐
 Channels ───► │ inbound → API → reply · handoff + SLA · digest      │
               └───────────────┬─────────────────────▲───────────────┘
                               │ REST                │ signed events
                               ▼                     │
        ┌──────────────── FastAPI service ───────────┴──────────────┐
        │ customer API · ops API · SSE stream · persistence           │
        └───────────────┬───────────────────────────────────────────┘
                        ▼
        ┌──────────── LangGraph conversation graph ─────────────────┐
        │ guardrails → context → triage → entitlement engine         │
        │ → support agent → code checks → judge → router             │
        │            ↑ revise (≤2)           ├─ send                 │
        │            └───────────────────────├─ handoff → summary    │
        └────────────────────────────────────────────────────────────┘
```

n8n never decides anything. It moves messages, verifies the API's HMAC-signed events, runs SLA
timers (an unacknowledged S3 ticket is escalated after 15 minutes), and collects the human
acknowledge/resolve step through a form. Setup, the five workflows and their acceptance test:
[n8n/README.md](n8n/README.md).

The generic judging machinery (scored rubrics, evidence enforcement, panels, planted errors, controlled
pairs, calibration, bias probes) is a separate, domain-agnostic library:
[JudgeKit](https://github.com/SaiCharan85/JudgeKit). Full specification: [docs/SPEC.md](docs/SPEC.md).

## Demo

```bash
uv run python scripts/demo.py --fast-sla   # n8n + API + console in one command
```

A 3-minute walkthrough of what to click: [docs/demo.md](docs/demo.md).

## Development

```bash
uv sync
uv run pre-commit install
uv run pytest                                              # no API keys needed (all LLMs mocked)
uv run python scripts/demo_conversation.py SC-0020         # one live scenario through the full pipeline
uv run python -m flightright.api.server                    # API on :8000 (docs at /docs)
docker compose up -d n8n && uv run python scripts/n8n_import.py   # n8n on :5678
cd ui && npm ci && npm run dev                              # console on :5173 (enter the ops key in Settings)
```

## License

MIT
