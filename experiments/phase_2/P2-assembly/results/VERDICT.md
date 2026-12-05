# VERDICT: P2-assembly

Run complete at commit `43e994b985ce4599b013cee6cc53e3ad5838e2e2`, logged cost USD 1.0351.
The user's Gate 2 chooses; this verdict reports what the rule found and what it cannot claim.

- Default: `inline-stub + unquoted`.
- Second configuration for small models: none.
- Default budget: 4k; 4k's accuracy is untested.
- Eliminated (clearly worse on DeepSeek or Gemma): `pointers + minified`, `budgeted-1k + minified`.
- Policy winner `inline-stub + minified`; serialisation winner `inline-stub + unquoted`; convergence cell none.

Each cell against the anchor, paired by task, per model and metric. Request validity is decided on the llm-style request tasks. Points are percentage points; `p` is Holm-corrected for the six-cell stage and uncorrected for the convergence cell.

| model | metric | cell | tasks | difference | 95% interval | p | outcome |
|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash | request validity | `pointers + minified` | 92 | -10.9 | [-18.5, -4.3] | 0.0317 | clearly worse |
| deepseek-v4.1-flash | request validity | `budgeted-1k + minified` | 92 | -5.4 | [-10.9, -1.1] | 0.2500 | unresolved |
| deepseek-v4.1-flash | request validity | `inline-stub + pretty` | 92 | +1.1 | [+0.0, +3.3] | 1.0000 | unresolved |
| deepseek-v4.1-flash | request validity | `inline-stub + unquoted` | 92 | +1.1 | [+0.0, +3.3] | 1.0000 | unresolved |
| deepseek-v4.1-flash | request validity | `inline-stub + yaml` | 92 | +1.1 | [+0.0, +3.3] | 1.0000 | unresolved |
| deepseek-v4.1-flash | factual accuracy | `pointers + minified` | 150 | -24.0 | [-31.3, -17.3] | 0.0000 | clearly worse |
| deepseek-v4.1-flash | factual accuracy | `budgeted-1k + minified` | 150 | -6.7 | [-10.7, -2.7] | 0.0078 | clearly worse |
| deepseek-v4.1-flash | factual accuracy | `inline-stub + pretty` | 150 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| deepseek-v4.1-flash | factual accuracy | `inline-stub + unquoted` | 150 | -2.0 | [-4.7, +0.0] | 0.7500 | unresolved |
| deepseek-v4.1-flash | factual accuracy | `inline-stub + yaml` | 150 | -0.7 | [-2.0, +0.0] | 1.0000 | equivalent |
| gemma-4-31b-it | request validity | `pointers + minified` | 92 | -28.3 | [-38.0, -19.6] | 0.0000 | clearly worse |
| gemma-4-31b-it | request validity | `budgeted-1k + minified` | 92 | -7.6 | [-13.0, -2.2] | 0.0625 | unresolved |
| gemma-4-31b-it | request validity | `inline-stub + pretty` | 92 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| gemma-4-31b-it | request validity | `inline-stub + unquoted` | 92 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| gemma-4-31b-it | request validity | `inline-stub + yaml` | 92 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| gemma-4-31b-it | factual accuracy | `pointers + minified` | 150 | -53.3 | [-61.3, -45.3] | 0.0000 | clearly worse |
| gemma-4-31b-it | factual accuracy | `budgeted-1k + minified` | 150 | -20.7 | [-27.3, -14.0] | 0.0000 | clearly worse |
| gemma-4-31b-it | factual accuracy | `inline-stub + pretty` | 150 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| gemma-4-31b-it | factual accuracy | `inline-stub + unquoted` | 150 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| gemma-4-31b-it | factual accuracy | `inline-stub + yaml` | 150 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| gpt-oss-20b | request validity | `pointers + minified` | 92 | -19.6 | [-30.4, -8.7] | 0.0072 | clearly worse |
| gpt-oss-20b | request validity | `budgeted-1k + minified` | 92 | -5.4 | [-13.0, +2.2] | 0.8005 | unresolved |
| gpt-oss-20b | request validity | `inline-stub + pretty` | 92 | +7.6 | [+1.1, +15.2] | 0.2617 | unresolved |
| gpt-oss-20b | request validity | `inline-stub + unquoted` | 92 | -1.1 | [-7.6, +5.4] | 1.0000 | unresolved |
| gpt-oss-20b | request validity | `inline-stub + yaml` | 92 | +2.2 | [-4.3, +8.7] | 1.0000 | unresolved |
| gpt-oss-20b | factual accuracy | `pointers + minified` | 150 | -26.0 | [-33.3, -19.3] | 0.0000 | clearly worse |
| gpt-oss-20b | factual accuracy | `budgeted-1k + minified` | 150 | -11.3 | [-16.7, -6.7] | 0.0001 | clearly worse |
| gpt-oss-20b | factual accuracy | `inline-stub + pretty` | 150 | -1.3 | [-5.3, +2.0] | 1.0000 | unresolved |
| gpt-oss-20b | factual accuracy | `inline-stub + unquoted` | 150 | -2.0 | [-5.3, +1.3] | 1.0000 | unresolved |
| gpt-oss-20b | factual accuracy | `inline-stub + yaml` | 150 | -0.7 | [-4.0, +2.7] | 1.0000 | unresolved |

## The A/A repeat

The anchor sent a second time as its own call, per model: the difference between two identical cells is the noise floor.

| model | tasks | anchor | anchor repeat | tasks that differ | difference, points |
|---|---|---|---|---|---|
| deepseek-v4.1-flash | request validity (llm-style) | 95.7% (88/92) | 96.7% (89/92) | 1 | +1.1 |
| deepseek-v4.1-flash | human-style requests | 100.0% (24/24) | 100.0% (24/24) | 0 | +0.0 |
| deepseek-v4.1-flash | factual accuracy | 100.0% (150/150) | 100.0% (150/150) | 0 | +0.0 |
| gemma-4-31b-it | request validity (llm-style) | 96.7% (89/92) | 96.7% (89/92) | 0 | +0.0 |
| gemma-4-31b-it | human-style requests | 100.0% (24/24) | 100.0% (24/24) | 0 | +0.0 |
| gemma-4-31b-it | factual accuracy | 100.0% (150/150) | 100.0% (150/150) | 0 | +0.0 |
| gpt-oss-20b | request validity (llm-style) | 82.6% (76/92) | 84.8% (78/92) | 4 | +2.2 |
| gpt-oss-20b | human-style requests | 95.8% (23/24) | 100.0% (24/24) | 1 | +4.2 |
| gpt-oss-20b | factual accuracy | 97.3% (146/150) | 96.0% (144/150) | 2 | -1.3 |

## Breakdowns

Strict scores. Request tasks by the deepest `$ref` chain on the request side, llm-style only (these decide):

| model | cell | depth 1 (n=46) | depth 2 (n=21) | depth 3 or more (n=25) |
|---|---|---|---|---|
| deepseek-v4.1-flash | inline-stub + minified | 97.8% (45/46) | 85.7% (18/21) | 100.0% (25/25) |
| deepseek-v4.1-flash | pointers + minified | 84.8% (39/46) | 81.0% (17/21) | 88.0% (22/25) |
| deepseek-v4.1-flash | budgeted-1k + minified | 93.5% (43/46) | 85.7% (18/21) | 88.0% (22/25) |
| deepseek-v4.1-flash | inline-stub + pretty | 100.0% (46/46) | 85.7% (18/21) | 100.0% (25/25) |
| deepseek-v4.1-flash | inline-stub + unquoted | 100.0% (46/46) | 85.7% (18/21) | 100.0% (25/25) |
| deepseek-v4.1-flash | inline-stub + yaml | 100.0% (46/46) | 85.7% (18/21) | 100.0% (25/25) |
| gemma-4-31b-it | inline-stub + minified | 100.0% (46/46) | 85.7% (18/21) | 100.0% (25/25) |
| gemma-4-31b-it | pointers + minified | 84.8% (39/46) | 42.9% (9/21) | 60.0% (15/25) |
| gemma-4-31b-it | budgeted-1k + minified | 95.7% (44/46) | 85.7% (18/21) | 80.0% (20/25) |
| gemma-4-31b-it | inline-stub + pretty | 100.0% (46/46) | 85.7% (18/21) | 100.0% (25/25) |
| gemma-4-31b-it | inline-stub + unquoted | 100.0% (46/46) | 85.7% (18/21) | 100.0% (25/25) |
| gemma-4-31b-it | inline-stub + yaml | 100.0% (46/46) | 85.7% (18/21) | 100.0% (25/25) |
| gpt-oss-20b | inline-stub + minified | 100.0% (46/46) | 61.9% (13/21) | 68.0% (17/25) |
| gpt-oss-20b | pointers + minified | 76.1% (35/46) | 42.9% (9/21) | 56.0% (14/25) |
| gpt-oss-20b | budgeted-1k + minified | 93.5% (43/46) | 52.4% (11/21) | 68.0% (17/25) |
| gpt-oss-20b | inline-stub + pretty | 100.0% (46/46) | 81.0% (17/21) | 80.0% (20/25) |
| gpt-oss-20b | inline-stub + unquoted | 100.0% (46/46) | 47.6% (10/21) | 76.0% (19/25) |
| gpt-oss-20b | inline-stub + yaml | 97.8% (45/46) | 71.4% (15/21) | 72.0% (18/25) |

Factual tasks by reference depth:

| model | cell | depth 0 (n=50) | depth 1 (n=50) | depth 2 or more (n=50) |
|---|---|---|---|---|
| deepseek-v4.1-flash | inline-stub + minified | 100.0% (50/50) | 100.0% (50/50) | 100.0% (50/50) |
| deepseek-v4.1-flash | pointers + minified | 100.0% (50/50) | 64.0% (32/50) | 64.0% (32/50) |
| deepseek-v4.1-flash | budgeted-1k + minified | 100.0% (50/50) | 98.0% (49/50) | 82.0% (41/50) |
| deepseek-v4.1-flash | inline-stub + pretty | 100.0% (50/50) | 100.0% (50/50) | 100.0% (50/50) |
| deepseek-v4.1-flash | inline-stub + unquoted | 94.0% (47/50) | 100.0% (50/50) | 100.0% (50/50) |
| deepseek-v4.1-flash | inline-stub + yaml | 98.0% (49/50) | 100.0% (50/50) | 100.0% (50/50) |
| gemma-4-31b-it | inline-stub + minified | 100.0% (50/50) | 100.0% (50/50) | 100.0% (50/50) |
| gemma-4-31b-it | pointers + minified | 100.0% (50/50) | 26.0% (13/50) | 14.0% (7/50) |
| gemma-4-31b-it | budgeted-1k + minified | 100.0% (50/50) | 88.0% (44/50) | 50.0% (25/50) |
| gemma-4-31b-it | inline-stub + pretty | 100.0% (50/50) | 100.0% (50/50) | 100.0% (50/50) |
| gemma-4-31b-it | inline-stub + unquoted | 100.0% (50/50) | 100.0% (50/50) | 100.0% (50/50) |
| gemma-4-31b-it | inline-stub + yaml | 100.0% (50/50) | 100.0% (50/50) | 100.0% (50/50) |
| gpt-oss-20b | inline-stub + minified | 96.0% (48/50) | 98.0% (49/50) | 98.0% (49/50) |
| gpt-oss-20b | pointers + minified | 96.0% (48/50) | 64.0% (32/50) | 54.0% (27/50) |
| gpt-oss-20b | budgeted-1k + minified | 96.0% (48/50) | 94.0% (47/50) | 68.0% (34/50) |
| gpt-oss-20b | inline-stub + pretty | 94.0% (47/50) | 94.0% (47/50) | 100.0% (50/50) |
| gpt-oss-20b | inline-stub + unquoted | 92.0% (46/50) | 96.0% (48/50) | 98.0% (49/50) |
| gpt-oss-20b | inline-stub + yaml | 92.0% (46/50) | 98.0% (49/50) | 100.0% (50/50) |

### Human-style request tasks

Reported apart and not used by the rule.

| model | cell | human-style requests (n=24) |
|---|---|---|
| deepseek-v4.1-flash | inline-stub + minified | 100.0% (24/24) |
| deepseek-v4.1-flash | pointers + minified | 91.7% (22/24) |
| deepseek-v4.1-flash | budgeted-1k + minified | 100.0% (24/24) |
| deepseek-v4.1-flash | inline-stub + pretty | 100.0% (24/24) |
| deepseek-v4.1-flash | inline-stub + unquoted | 100.0% (24/24) |
| deepseek-v4.1-flash | inline-stub + yaml | 100.0% (24/24) |
| gemma-4-31b-it | inline-stub + minified | 100.0% (24/24) |
| gemma-4-31b-it | pointers + minified | 79.2% (19/24) |
| gemma-4-31b-it | budgeted-1k + minified | 95.8% (23/24) |
| gemma-4-31b-it | inline-stub + pretty | 100.0% (24/24) |
| gemma-4-31b-it | inline-stub + unquoted | 100.0% (24/24) |
| gemma-4-31b-it | inline-stub + yaml | 95.8% (23/24) |
| gpt-oss-20b | inline-stub + minified | 95.8% (23/24) |
| gpt-oss-20b | pointers + minified | 66.7% (16/24) |
| gpt-oss-20b | budgeted-1k + minified | 87.5% (21/24) |
| gpt-oss-20b | inline-stub + pretty | 100.0% (24/24) |
| gpt-oss-20b | inline-stub + unquoted | 91.7% (22/24) |
| gpt-oss-20b | inline-stub + yaml | 95.8% (23/24) |

## Phase 0's C1 contrast

Operations where both inlining rules give identical text, by workload: w-guru 58.5%, w-big 35.2%. The contrast is `pointers + minified` against the anchor on the 2b tasks whose operation is one of them (108 tasks). Descriptive; no decision reads it.

| model | metric | pointers + minified against the anchor |
|---|---|---|
| deepseek-v4.1-flash | request validity | -13.0 points [-23.9, -4.3] (n=46) |
| deepseek-v4.1-flash | factual accuracy | -16.1 points [-25.8, -8.1] (n=62) |
| gemma-4-31b-it | request validity | -21.7 points [-34.8, -10.9] (n=46) |
| gemma-4-31b-it | factual accuracy | -27.4 points [-38.7, -16.1] (n=62) |
| gpt-oss-20b | request validity | -23.9 points [-37.0, -10.9] (n=46) |
| gpt-oss-20b | factual accuracy | -21.0 points [-32.3, -11.3] (n=62) |

## Tasks whose texts differ

Per contrast, how many tasks' texts differ between the cell and the anchor, and the same contrast over those tasks only. Descriptive; no decision reads it. The convergence cell is not in the plan's render hashes: its text differs from the anchor's on every task with a render, so its figure is the whole contrast over the tasks it ran on.

| cell | metric | tasks that differ | model | over those tasks only |
|---|---|---|---|---|
| `pointers + minified` | request validity | 92 of 92 | deepseek-v4.1-flash | -10.9 points [-18.5, -4.3] (n=92) |
| `pointers + minified` | request validity | 92 of 92 | gemma-4-31b-it | -28.3 points [-38.0, -19.6] (n=92) |
| `pointers + minified` | request validity | 92 of 92 | gpt-oss-20b | -19.6 points [-30.4, -8.7] (n=92) |
| `pointers + minified` | factual accuracy | 137 of 150 | deepseek-v4.1-flash | -26.3 points [-33.6, -19.0] (n=137) |
| `pointers + minified` | factual accuracy | 137 of 150 | gemma-4-31b-it | -58.4 points [-66.4, -50.4] (n=137) |
| `pointers + minified` | factual accuracy | 137 of 150 | gpt-oss-20b | -28.5 points [-36.5, -21.2] (n=137) |
| `budgeted-1k + minified` | request validity | 51 of 92 | deepseek-v4.1-flash | -9.8 points [-17.6, -2.0] (n=51) |
| `budgeted-1k + minified` | request validity | 51 of 92 | gemma-4-31b-it | -13.7 points [-23.5, -5.9] (n=51) |
| `budgeted-1k + minified` | request validity | 51 of 92 | gpt-oss-20b | -9.8 points [-23.5, +3.9] (n=51) |
| `budgeted-1k + minified` | factual accuracy | 77 of 150 | deepseek-v4.1-flash | -13.0 points [-20.8, -6.5] (n=77) |
| `budgeted-1k + minified` | factual accuracy | 77 of 150 | gemma-4-31b-it | -40.3 points [-50.6, -29.9] (n=77) |
| `budgeted-1k + minified` | factual accuracy | 77 of 150 | gpt-oss-20b | -22.1 points [-31.2, -13.0] (n=77) |
| `inline-stub + pretty` | request validity | 92 of 92 | deepseek-v4.1-flash | +1.1 points [+0.0, +3.3] (n=92) |
| `inline-stub + pretty` | request validity | 92 of 92 | gemma-4-31b-it | +0.0 points [+0.0, +0.0] (n=92) |
| `inline-stub + pretty` | request validity | 92 of 92 | gpt-oss-20b | +7.6 points [+1.1, +15.2] (n=92) |
| `inline-stub + pretty` | factual accuracy | 150 of 150 | deepseek-v4.1-flash | +0.0 points [+0.0, +0.0] (n=150) |
| `inline-stub + pretty` | factual accuracy | 150 of 150 | gemma-4-31b-it | +0.0 points [+0.0, +0.0] (n=150) |
| `inline-stub + pretty` | factual accuracy | 150 of 150 | gpt-oss-20b | -1.3 points [-5.3, +2.0] (n=150) |
| `inline-stub + unquoted` | request validity | 92 of 92 | deepseek-v4.1-flash | +1.1 points [+0.0, +3.3] (n=92) |
| `inline-stub + unquoted` | request validity | 92 of 92 | gemma-4-31b-it | +0.0 points [+0.0, +0.0] (n=92) |
| `inline-stub + unquoted` | request validity | 92 of 92 | gpt-oss-20b | -1.1 points [-7.6, +5.4] (n=92) |
| `inline-stub + unquoted` | factual accuracy | 150 of 150 | deepseek-v4.1-flash | -2.0 points [-4.7, +0.0] (n=150) |
| `inline-stub + unquoted` | factual accuracy | 150 of 150 | gemma-4-31b-it | +0.0 points [+0.0, +0.0] (n=150) |
| `inline-stub + unquoted` | factual accuracy | 150 of 150 | gpt-oss-20b | -2.0 points [-5.3, +1.3] (n=150) |
| `inline-stub + yaml` | request validity | 92 of 92 | deepseek-v4.1-flash | +1.1 points [+0.0, +3.3] (n=92) |
| `inline-stub + yaml` | request validity | 92 of 92 | gemma-4-31b-it | +0.0 points [+0.0, +0.0] (n=92) |
| `inline-stub + yaml` | request validity | 92 of 92 | gpt-oss-20b | +2.2 points [-4.3, +8.7] (n=92) |
| `inline-stub + yaml` | factual accuracy | 150 of 150 | deepseek-v4.1-flash | -0.7 points [-2.0, +0.0] (n=150) |
| `inline-stub + yaml` | factual accuracy | 150 of 150 | gemma-4-31b-it | +0.0 points [+0.0, +0.0] (n=150) |
| `inline-stub + yaml` | factual accuracy | 150 of 150 | gpt-oss-20b | -0.7 points [-4.0, +2.7] (n=150) |

## A cheaper unresolved cell

The default, `inline-stub + unquoted`, is cheaper than the anchor (2918 against 3241 o200k_base tokens at p95) and unresolved on 4 contrast(s). A loss smaller than the run can detect has not been ruled out: its widest interval reaches -7.6 points.

## Pre-registered hypotheses

Each is judged by the contrast it names, with no test beyond the decision rule's own. Any outcome the condition does not meet is unresolved. The depth-restricted contrasts are exploratory, not Holm-corrected. No hypothesis changes the default.

1. deref-control exceeds 16,000 tokens at p95 on Stripe (stripe_spec3.json), and inline-stub is smaller there: **unresolved**. Stage 2a's per-document table has no p95 on pretty for both policies on stripe_spec3.json (no rows, or every render of one had no text).

Per-document size on pretty, in o200k_base tokens. The shares are over every operation, over-cap and library-failure ones included; the statistics are over every render with a count, renders over the line included and over-cap renders not.

| document | policy | operations | sendable | over the line | over cap | library failures | median | p95 | max |
|---|---|---|---|---|---|---|---|---|---|
| github_api.github.com.json | deref-control | 1272 | 0.9992 | 0.0008 | 0 | 0 | 1512 | 24878 | 173727 |
| github_api.github.com.json | inline-stub | 1272 | 1.0000 | 0.0000 | 0 | 0 | 1428 | 15591 | 54376 |
| kubernetes_swagger.json | deref-control | 1172 | 0.9497 | 0.0435 | 0 | 8 | 7431 | 118583 | 512563 |
| kubernetes_swagger.json | inline-stub | 1172 | 1.0000 | 0.0000 | 0 | 0 | 5664 | 46856 | 55691 |
| stripe_spec3.json | deref-control | 612 | 0.0000 | 0.0000 | 612 | 0 |  |  |  |
| stripe_spec3.json | inline-stub | 612 | 0.0000 | 1.0000 | 0 | 0 | 330599 | 365843 | 402846 |
2. Minified and the best of ts-like, yaml and flat-paths (`inline-stub + yaml`) save tokens against pretty with no clearly worse result on DeepSeek or Gemma: **supported**. p95 tokens, pretty 4871.399999999999, minified 3241.149999999998, sixth 3703.1999999999994; minified clearly worse than pretty on a large model: False; the sixth clearly worse: False. Ts-like is a TypeScript object literal and differs from Maninger's type-declaration format, which was not measured.
3. Unquoted costs gpt-oss-20b more accuracy than the larger models: **unresolved** (`inline-stub + unquoted` clearly worse on gpt-oss-20b: False; on DeepSeek or Gemma: False).
4. Pointers is clearly worse on factual tasks at reference depth 1 or more: **supported** (holds on deepseek-v4.1-flash, gemma-4-31b-it).
    - deepseek-v4.1-flash: -36.0 points [-46.0, -27.0], p 0.0000, clearly worse (n=100)
    - gemma-4-31b-it: -80.0 points [-87.0, -72.0], p 0.0000, clearly worse (n=100)
    - gpt-oss-20b: -39.0 points [-49.0, -30.0], p 0.0000, clearly worse (n=100)
5. Budgeted-1k loses factual accuracy as reference depth grows (clearly worse at depth 2 or more, not at depth 0): **supported** (holds on deepseek-v4.1-flash, gemma-4-31b-it).
    - deepseek-v4.1-flash, depth 2 or more: -18.0 points [-30.0, -8.0], p 0.0039, clearly worse (n=50); depth 0: +0.0 points [+0.0, +0.0], p 1.0000, equivalent (n=50)
    - gemma-4-31b-it, depth 2 or more: -50.0 points [-64.0, -36.0], p 0.0000, clearly worse (n=50); depth 0: +0.0 points [+0.0, +0.0], p 1.0000, equivalent (n=50)
    - gpt-oss-20b, depth 2 or more: -30.0 points [-42.0, -18.0], p 0.0001, clearly worse (n=50); depth 0: +0.0 points [+0.0, +0.0], p 1.0000, equivalent (n=50)

## Stage 2a

Per workload and policy on minified: p95 o200k_base tokens, inlined coverage (weighted by field count, the unweighted mean over operations) and the renders with no text.

| workload | policy | operations | no text | p95 tokens | coverage mean | coverage operations |
|---|---|---|---|---|---|---|
| w-big | budgeted-16k | 3056 | 0 | 14589 | 0.8262 | 2647 |
| w-big | budgeted-1k | 3056 | 0 | 1044 | 0.2032 | 2647 |
| w-big | budgeted-4k | 3056 | 0 | 3853 | 0.6131 | 2647 |
| w-big | deref-control | 3056 | 620 | 35304 | 1.0000 | 1979 |
| w-big | inline-stub | 3056 | 0 | 223640 | 1.0000 | 2036 |
| w-big | pointers | 3056 | 0 | 1044 | 0.0000 | 2647 |
| w-guru | budgeted-16k | 723 | 0 | 3838 | 1.0000 | 588 |
| w-guru | budgeted-1k | 723 | 0 | 1196 | 0.6001 | 588 |
| w-guru | budgeted-4k | 723 | 0 | 3384 | 0.9679 | 588 |
| w-guru | deref-control | 723 | 13 | 6364 | 1.0000 | 580 |
| w-guru | inline-stub | 723 | 0 | 3838 | 1.0000 | 588 |
| w-guru | pointers | 723 | 0 | 1196 | 0.0000 | 588 |

The `x-` share, the unweighted per-operation mean on the anchor render (inline-stub + minified):

| workload | operations | over the node cap | x- token share |
|---|---|---|---|
| w-guru | 723 | 0 | 0.0754 |
| w-big | 3056 | 0 | 0.0859 |

Gold fields visible in their operation's render, on minified (renders with no text and renders over the line counted apart):

| workload | policy | pointers | visible | visible share | over the line | no text |
|---|---|---|---|---|---|---|
| w-big | budgeted-16k | 60 | 60 | 1.0000 | 0 | 0 |
| w-big | budgeted-1k | 60 | 27 | 0.4500 | 0 | 0 |
| w-big | budgeted-4k | 60 | 54 | 0.9000 | 0 | 0 |
| w-big | deref-control | 39 | 39 | 1.0000 | 1 | 20 |
| w-big | inline-stub | 40 | 40 | 1.0000 | 20 | 0 |
| w-big | pointers | 60 | 12 | 0.2000 | 0 | 0 |
| w-guru | budgeted-16k | 180 | 180 | 1.0000 | 0 | 0 |
| w-guru | budgeted-1k | 180 | 156 | 0.8667 | 0 | 0 |
| w-guru | budgeted-4k | 180 | 180 | 1.0000 | 0 | 0 |
| w-guru | deref-control | 176 | 176 | 1.0000 | 0 | 4 |
| w-guru | inline-stub | 180 | 180 | 1.0000 | 0 | 0 |
| w-guru | pointers | 180 | 70 | 0.3889 | 0 | 0 |

Baseline defect: deref-control, the library's output, failed on 21 operation(s) (w-big 8, w-guru 13), 0 in Stripe's document; 612 render(s) were over the node cap. Both are reported apart from the token statistics.

Stage 2a's ceiling was not measured: the estimator was skipped (--no-estimator), and stage 2a ran under its 300-minute maximum, at commit `2c14b88bdf5c6de5068ffbda2f9b613431656161`. Stage 2b's ceiling: 230 minutes from an estimate of 11497 s.

The sixth cell: the plan names yaml; stage 2a's rows name yaml (same). Convergence cell: none.

## Task set

116 request tasks (the card counted 116): 92 llm-style, 24 human-style. Factual tasks by reference depth: depth 0 50, depth 1 50, depth 2 or more 50 (150 in all).

## Limits

What this run does not show (the spec's out-of-scope section):

- The carried LLMs and phase 0's findings stand as recorded and were not re-tested.
- Accuracy above 6,000 tokens or on W-BIG: large operations were left out of stage 2b.
- Accuracy of the 4k and 16k budgets: under the size limit they cut almost nothing.
- TSCG, multi-operation tasks, retrieval, agent loops and frontier models.
- Accuracy inside a real result list: each task supplies the right operation alone, so stage 2b is an upper bound on what a ten-result list delivers.
- A list-level token budget and how it is divided: P3-agent sets these.
- Comparing Sonnet 5 with gpt-oss-20b from phase 0's rows: descriptive analysis with no new calls, changing no P2 decision.
- The paper's section on result assembly must separately state that the measured renders keep `x-` keys, carry no breadcrumb line and use per-result budgets.

Precision of each pinned endpoint (Groq does not disclose it):

| model | provider | precision |
|---|---|---|
| deepseek-v4.1-flash | DeepInfra | fp8 |
| gemma-4-31b-it | Novita | bf16 |
| gpt-oss-20b | Groq | undisclosed |

## Providers

Stage 2b rows by the model and provider that served them.

| model | pinned provider | served by | rows |
|---|---|---|---|
| deepseek/deepseek-v4.1-flash | DeepInfra | DeepInfra | 1862 |
| google/gemma-4-31b-it | Novita | Novita | 1862 |
| openai/gpt-oss-20b | Groq | Groq | 1862 |

Rows served by another provider than their pin: 0.

## Truncated replies

Stage 2b rows whose reply stopped at max_tokens (1,024), by task and model. They are scored as they arrived.

| task | model | rows |
|---|---|---|
| guru-09-01 | deepseek/deepseek-v4.1-flash | 7 |
| guru-09-01 | google/gemma-4-31b-it | 7 |
| guru-09-01 | openai/gpt-oss-20b | 6 |
| guru-09-04 | deepseek/deepseek-v4.1-flash | 7 |
| guru-09-04 | google/gemma-4-31b-it | 7 |
| guru-09-04 | openai/gpt-oss-20b | 6 |
| guru-22-02 | openai/gpt-oss-20b | 1 |

Truncated rows: 41 of 5586.

## Stage 2a

Stage 2a was not run again: its tables are the ones a stopped run measured at 2c14b88bdf5c6de5068ffbda2f9b613431656161, reused under Addendum 13.

## Bridge check

Added by hand after the run (Addendum 14). The bridge check measured validity at 35/40 through OpenRouter to Groq against 33/40 in phase 0's first sample, 5 points apart, over requirement 37's 3, and the run stopped. The two tasks that differ, guru-08-06 and guru-54-07, were invalid in phase 0 and valid through OpenRouter; none went the other way. The user accepted the result on 2026-11-23 and the same run resumed at stage 2b at the same commit. `bridge_check.json` keeps every row and the original stop under its `accepted` field; the stopped manifest is kept outside the repository's results.

## The 1,024-token limit: truncated replies again at 4,096

Added after the run (Addendum 15). Stage 2b's fixed max_tokens of 1,024 cut off 41 of its 5,586 rows (the "Truncated replies" table above). The user had them sent again with max_tokens 4,096 and nothing else changed: each rebuilt request was first matched exactly against the run's own cached request at 1,024. The replies, costs and grades are in `results_max_tokens_4096/` (35 calls sent, 6 rows sharing a request; USD 0.0406), sent by `scripts/rerun_truncated.py`. The decision above is computed on the rows as recorded and reads none of these.

| task | model | rows | valid at 1,024 | valid at 4,096 | finished on their own at 4,096 |
|---|---|---|---|---|---|
| guru-09-01 | deepseek-v4.1-flash | 7 | 0 | 7 | 7 |
| guru-09-01 | gemma-4-31b-it | 7 | 0 | 7 | 7 |
| guru-09-01 | gpt-oss-20b | 6 | 0 | 2 | 6 |
| guru-09-04 | deepseek-v4.1-flash | 7 | 0 | 7 | 7 |
| guru-09-04 | gemma-4-31b-it | 7 | 0 | 7 | 7 |
| guru-09-04 | gpt-oss-20b | 6 | 0 | 0 | 6 |
| guru-22-02 | gpt-oss-20b | 1 | 0 | 0 | 0 |

- guru-09-01 and guru-09-04 carry a long base64 example that every model copies verbatim; given room, the replies finish at about 2,470 to 2,580 output tokens. The limit, not the models, failed these rows on DeepSeek and Gemma.
- On DeepSeek and Gemma all 28 rows become valid, in every cell and the A/A repeat alike, so every paired contrast on those models is unchanged.
- On gpt-oss-20b 11 of the 12 guru-09 rows finish and are still invalid: a malformed request, not a cut-off. guru-22-02 is a repetition loop that reaches 4,096 too.
- With the 4,096 replies in place of the truncated ones, the decision rule gives the same default (`inline-stub + unquoted`), no second configuration and the same outcome on all 30 contrasts. Only four gpt-oss-20b request-validity differences move, by 1.1 points each:

| model | metric | cell | as recorded | with the 4,096 replies |
|---|---|---|---|---|
| gpt-oss-20b | request validity | `pointers + minified` | clearly worse, -19.6 [-30.4, -8.7] | clearly worse, -20.7 [-31.5, -9.8] |
| gpt-oss-20b | request validity | `budgeted-1k + minified` | unresolved, -5.4 [-13.0, +2.2] | unresolved, -6.5 [-14.1, +1.1] |
| gpt-oss-20b | request validity | `inline-stub + pretty` | unresolved, +7.6 [+1.1, +15.2] | unresolved, +6.5 [+0.0, +14.1] |
| gpt-oss-20b | request validity | `inline-stub + yaml` | unresolved, +2.2 [-4.3, +8.7] | unresolved, +1.1 [-6.5, +7.6] |

## Checks after the run

Local, with no calls. Every planned row is present once (5,586 of 5,586: 266 tasks, six cells and the repeat, three models). The cost log, the manifest and the settled balance agree at USD 1.0351 (stage 2b USD 1.0238, the dry run and the bridge check the rest). 1,011 rows share a reply with another cell's identical text; none was answered from the cache. 305 rows needed more than one attempt, at most 7 of the 8. 17 gpt-oss-20b request rows are valid only after closing brackets are appended; the rule scores strictly. `--verify` reproduces the decision from the recorded tables, with the response caches packed into `*_cache.jsonl.gz` (one line per cached reply, its id the cache key).

Three further checks, also local:

- The grader, by eye. 20 rows drawn at random (seed 20261123) from the rows that were not truncated: 18 graded correct and 2 incorrect, and every grade matches a reading of the reply against the operation or the answer (the 2 incorrect are Gemma answering `null` to a declared maximum the pointers render does not show). The 17 gpt-oss-20b rows valid only after closing brackets are appended end one brace short; they are malformed replies, and strict scoring is right to fail them.
- The default against the A/A floor, in tasks that differ from the anchor (gained and lost). DeepSeek: request +1 −0 (repeat +1 −0), factual +0 −3 (repeat +0 −0); Gemma: none on either metric, as for the repeat; gpt-oss-20b: request +5 −7 (repeat +4 −1), factual +2 −5 (repeat +0 −2). DeepSeek's three factual losses are depth-0 questions (a minimum, a type and a default) whose unquoted render it misreads; on gpt-oss-20b the default's changes are of the order of its own repeat's. This is the "cheaper unresolved cell" above, task by task.
- Human-style requests for the default (not read by the rule). Only gpt-oss-20b fails any: 2 of 24 on `inline-stub + unquoted` (guru-39-16, guru-43-19) against 1 on the anchor (guru-40-05) and 0 on its repeat.

10 gpt-oss-20b replies (all Groq, all factual, finish reason stop) arrived with empty content after 21 to 40 output tokens, most of them reasoning: 4 on `inline-stub + pretty`, 3 on `inline-stub + unquoted`, 2 on `inline-stub + yaml`, 1 on the anchor. An arrived reply is never retried (requirement 35), so they are scored invalid as they arrived.

## Gate 2 (2026-11-24)

The user's ruling on this verdict:

- Default: `inline-stub + unquoted`, as the decision rule chose.
- Second configuration for small models: none.
- Default budget: 4k, as a per-result size limit; its accuracy stays untested here.
- P3-agent carries `inline-stub + minified` as a comparison arm beside the default.

Why: the rule was fixed before the run, and its default is about 10% smaller than the anchor at p95 (2,918 against 3,241 o200k_base tokens). Its doubts are unresolved, not losses: DeepSeek's three depth-0 factual misses beyond its A/A floor, gpt-oss-20b at request depth 2, and an interval reaching -7.6 points. P3 tests full result lists at scale, where minified beside unquoted settles them.

Edit: `json-rag -> jsonrag for consistency` (in preflight.json)
