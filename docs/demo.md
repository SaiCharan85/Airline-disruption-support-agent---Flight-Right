# Demo walkthrough (about 3 minutes)

```bash
uv run python scripts/demo.py --fast-sla     # n8n + API + console; tickets escalate after 10 s
```

Open http://127.0.0.1:5173. On the first visit, paste `OPS_API_KEY` into **Settings**.

## 1. A stranded parent (S3) — Chat + pipeline (60 s)

- **Pick the case.** In **Chat + pipeline**, choose tier **S3**. Pick a case "at airport" whose
  message mentions a baby or a repeat contact, and send its opening message.
- **Watch the pipeline.** The steps light up as the server streams them:
  1. Triage: S3.
  2. Rules engine: for example Brussels → Hamburg, 488 km, cancelled at short notice → €250 plus
     meals.
  3. Vouchers issued.
  4. The draft.
  5. Code checks: every amount is compared with the engine's.
  6. The judge: two models from different families.
  7. The reply.
- **The point:** the agent never states an amount the rules engine did not produce. And the judge
  cannot be talked into a pass, because code decides from the scores.

## 2. Why the judge decided — Scorecard (45 s)

- **Open the scorecard.** Under **Latest judgement**, hover a dimension: its evidence quote lights
  up inside the draft.
- **Show the decision.** It reads "Decided by code: meets the tier's bar". For S3 that bar is 4/5 on
  every scored dimension, and the panel shows both judges' votes.
- **Open Diff** if the reply was revised. It shows the guidance the agent got and a word-level diff
  of the failed draft against the revision.

## 3. Correcting the judge — Workbench (30 s)

- **Correct one score.** In **Judge Workbench → Review**, open a judgement. In **Correct the
  judge**, lower one score, add a reason, and save.
- **Show where it goes.** **Corrections + agreement** shows the correction in the exemplar set the
  judge sees next time.
- **Show what consistent corrections do.** They create a proposed bar change under **Proposed
  changes**. It applies only when you click **Apply**.
- **The point:** this is not RLHF. The model is unchanged; versioned context around it adapts.

## 4. A human takes over — Handoff + n8n (30 s)

- **Trigger a handoff.** Start a new case and write "I want to speak to a human agent."
- **Watch the queue.** In **Handoff queue**, the ticket appears with its SLA countdown. n8n has
  verified the signed event and logged the notice on the right.
- **Let it escalate.** Wait 10 s: n8n escalates the unacknowledged ticket.
- **Resolve it.** Resolve the ticket in the console, or through the n8n form at
  http://localhost:5678/form/handoff-action. The outcome is stored with the passenger's history.

## 5. Is the judge any good? — Monitor + metrics (15 s)

- **Judge Monitor:** a live feed of every verdict, decisions per tier, pass rate per dimension,
  free-tier quota, and alerts.
- **Metrics + fairness:** the held-out evaluation shows severity-awareness halving severe leaks.
  It also shows the over-blocking that rubric 1.1 addresses, and entitlements that are identical
  across counterfactual passengers.
