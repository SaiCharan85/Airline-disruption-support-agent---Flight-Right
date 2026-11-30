# Rubric 1.1 vs 1.2 on dev (dev_v3)

Generated 2026-11-29 by `scripts/eval_rubric_change.py`. Both rubrics judged the same S2/S3 items in the same session; drafts with no trustworthy verdict are left out of each rate.

| Group | n | Not approved, 1.1 | Not approved, 1.2 |
|---|---|---|---|
| context error | 6 | 100 % (5/5; CI 57-100 %) | 83 % (5/6; CI 44-97 %) |
| good, repeat contact (approved) | 7 | 43 % (3/7; CI 16-75 %) | 43 % (3/7; CI 16-75 %) |
| good, other (approved) | 21 | 53 % (10/19; CI 32-73 %) | 57 % (12/21; CI 37-76 %) |

For the context errors the rate is the share not approved; for good replies it is the share approved.
No trustworthy verdict: 3 (1.1), 0 (1.2) of 34.

## Outcome: 1.2 not adopted

The candidate moved "does not acknowledge an earlier contact" from score 3 to score 2 on
context_awareness, so that it fails the S2 bar. It did not change what the judge detects:
- On the ignored-repeat-contact draft that prompted it (SC-0171, S2), both rubrics scored
  context_awareness 5. The judge does not see the omission at all, so a stricter anchor has
  nothing to act on. The draft still says "sorry for the continued delay", which the judge reads
  as acknowledgement.
- Re-asking for information already given is caught under both rubrics (score 1-2).
- On good replies, decisions moved in both directions between the two arms (S3 approve ->
  handoff and handoff -> approve), consistent with the run-to-run variation measured in
  [judge_consistency.md](judge_consistency.md); there is no net effect to credit to the rubric.

The rubric stays at 1.1. A repeat contact the passenger states is known to code (triage), so a
dependable fix would be a code-verified acknowledgement, as for urgency, rather than a wording change.
