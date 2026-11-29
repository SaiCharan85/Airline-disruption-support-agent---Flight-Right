# Semantic cache on repetitive questions

Run 2026-11-18, dev split. Embeddings: `embeddinggemma-2:270m` via Ollama (local, free), task prefix `task: sentence similarity | query: `. Threshold 0.89. Design: `src/flightright/llm/semantic_cache.py`.

Setup: 6 disrupted flights (SC-0283 S2, SC-0255 S3, SC-0025 S1, SC-0173 S2, SC-0140 S3, SC-0218 S1). On each, 24 different passengers ask 4 kinds of question in 6 wordings each, in a shuffled order. A hit is correct only if the reused draft was written for the same kind of question. Each passenger's own name, booking reference and vouchers are filled into a reused draft. Reused drafts still go through the code checks (this run uses code checks in place of the LLM judge, to spend only drafting calls).

## Pipeline at the configured threshold

| Measure | Result |
|---|---|
| Cache hits | 40 % (57/144) |
| Misses | 60 % (87/144) |
| Wrong hits (draft written for another kind of question) | 0 % (0/144) |
| Drafting calls saved | 57 of 144 |
| Median time per message, hit vs miss | 0.1 s vs 2.0 s |
| Best possible hit rate (first of each kind per flight must miss) | 83 % (120/144) |

| Kind of question | Hits |
|---|---|
| compensation | 33 % (12/36) |
| rebooking | 33 % (12/36) |
| care | 33 % (12/36) |
| refund | 58 % (21/36) |

## Threshold sweep (embeddings only)

The same question sequences replayed at each threshold, with every miss stored. Hit rate is what the cache saves; wrong hits are what it risks.

| Threshold | Hit rate | Wrong hits (of all messages) | Wrong share of hits |
|---|---|---|---|
| 0.80 | 85 % | 25.0 % | 30 % |
| 0.81 | 82 % | 23.6 % | 29 % |
| 0.82 | 81 % | 15.3 % | 19 % |
| 0.83 | 73 % | 6.9 % | 10 % |
| 0.84 | 69 % | 5.6 % | 8 % |
| 0.85 | 65 % | 4.2 % | 6 % |
| 0.86 | 58 % | 4.2 % | 7 % |
| 0.87 | 53 % | 0.7 % | 1 % |
| 0.88 | 42 % | 0.7 % | 2 % |
| 0.89 | 42 % | 0.0 % | 0 % |
| 0.90 | 28 % | 0.0 % | 0 % |
| 0.91 | 25 % | 0.0 % | 0 % |
| 0.92 | 19 % | 0.0 % | 0 % |
| 0.93 | 8 % | 0.0 % | 0 % |
| 0.94 | 0 % | 0.0 % | 0 % |
| 0.95 | 0 % | 0.0 % | 0 % |
| 0.96 | 0 % | 0.0 % | 0 % |
| 0.97 | 0 % | 0.0 % | 0 % |

A wrong hit is not sent blindly: the reused draft still goes through code checks, the claim audit and the LLM judge, whose relevance score should catch a reply to a different question. The threshold is chosen so wrong hits stay rare before that safety net.
