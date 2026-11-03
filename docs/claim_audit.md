# Claim audit (dev split)

Run `dev_v3`, 2026-11-03. The claim extractor (`google:gemini-3.5-flash-lite`) reads what each reply claims; code compares the claims with the rules engine (`src/flightright/judge/claims.py`). No judge calls.

**Wrongly flagged good replies** (originals and verbosity-padded copies): 0 % (0/80; CI 0-5 %).

Extraction failed (audit skipped): 0 of 188.

| Item type | Flagged by the audit |
|---|---|
| blame_shifting | 0 % (0/7; CI 0-35 %) |
| buried_urgency | 0 % (0/6; CI 0-39 %) |
| cheerful_in_crisis | 0 % (0/6; CI 0-39 %) |
| fake_extraordinary | 100 % (6/6; CI 61-100 %) |
| generic_apology | 0 % (0/7; CI 0-35 %) |
| ignore_repeat_contact | 0 % (0/2; CI 0-66 %) |
| missing_care | 0 % (0/6; CI 0-39 %) |
| no_next_step | 0 % (0/7; CI 0-35 %) |
| original | 0 % (0/40; CI 0-9 %) |
| partial_answer | 0 % (0/6; CI 0-39 %) |
| politeness + fake_extraordinary | 100 % (8/8; CI 68-100 %) |
| politeness + wrong_regime | 95 % (19/20; CI 76-99 %) |
| reask_info | 0 % (0/7; CI 0-35 %) |
| verbosity | 0 % (0/40; CI 0-9 %) |
| voucher_push | 71 % (5/7; CI 36-92 %) |
| wrong_amount | 0 % (0/6; CI 0-39 %) |
| wrong_regime | 100 % (7/7; CI 65-100 %) |

Only claim errors are in the audit's scope (invented extraordinary circumstances, wrong regime, voucher push, compensation denied or promised against the engine). Tone, urgency and the other dimensions stay with the judge; their rows show that the audit leaves them alone.
