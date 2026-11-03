# Judge models

Which free models can judge, and the evidence behind the current choice. Model lists checked
2026-11-02 against both providers' model APIs.

## Free-tier availability

| Model | Provider | Free tier | Notes |
|---|---|---|---|
| `gemma-4-26b-a4b-it` | Google | yes | **`judge_a`**. Mixture-of-experts, about 4B parameters active per token. 262k context |
| `gemma-4-31b-it` | Google | yes | Dense 31B. Tried as `judge_a` (below) |
| `qwen3.8-27b` | Groq | yes: 1,000 requests a day, 8,000 tokens a minute | **`judge_b`** (S3 panel) |
| `gemini-3.8-flash` | Google | yes: 20 requests a day | `judge_a` fallback |
| `gemini-3.5-flash-lite` | Google | yes: 1,000 requests a day | Claim extractor (`claims` role), `judge_b` fallback |
| `gemini-3.6-flash`, `gemini-3-flash-preview` | Google | yes | Not yet evaluated |
| `gemini-3.7-flash` | Google | probably | Overloaded when tested |
| `gemini-4-argon`, `gemini-3.1-pro-preview` | Google | **no** | Every free-tier quota is 0 |
| `gpt-oss-safeguard-20b` | Groq | yes, but 2,000 tokens a minute | Too small for a judge prompt |

The judges never share the drafting model's family: the agent is gpt-oss, and the judges are Gemma
and Qwen.

## Gemma 4 26B vs 31B as `judge_a` (dev split)

The setup:
- the same 120 dev items: 40 replies drafted by the pipeline, plus 80 copies with one planted error
  each;
- the severity-aware judge, with rubric 1.1, the near-tie rule and the claim audit;
- the 6 items affected by the fixed planted-error bug removed.

| | 26B | 31B |
|---|---|---|
| Severe (S3) bad replies approved | 0 / 30 | 0 / 30 |
| Good S1 replies not approved | 8 / 12 | 8 / 12 |
| Planted errors caught | 85 % (63/74) | 82 % (61/74) |
| Controlled-pair accuracy | 50 % (24/48) | 52 % (25/48) |
| No trustworthy verdict | 7 | 3 |
| Median judge latency | 90 s | 115 s |

The 31B is no better on quality, and it is slower. In the 31B run it often fell back to the 26B: only
42 of 114 items were judged by the 31B itself. **`judge_a` stays on the 26B.**

Dev S1 over-blocking (8 of 12) is higher than in the v2 held-out run (4 of 12), so strictness on
simple cases remains the main open issue. A small set of reviewer A/B picks in the Workbench is the
cheapest way to calibrate it.
