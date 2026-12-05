# P3-agent verdict

Run complete at commit `e998bc1c5fc2d3ba304dd8a105c3fc7030c984e8`. The user's Gate 2 decides P3; this verdict reports what the rules chose. Both query styles decide, and every decision and results table shows the per-style split. P3 measured the cells in its own tool-call loop, not through LangChain. Eight tool calls is an analysis limit; the run stops an agent at 15. P3 has no W-REST confirmation: the eligibility rule (requirement 15) leaves only 2 eligible W-REST queries, too few to draw a confirmation set, so the paper's claims about the chosen configuration rest on W-GURU and W-BIG only.

## Decision

- Screen lead: `implicit` (primary success pooled over both screen models: implicit 53.3%, retriever-tool 48.7%, hybrid 48.3%, card+tools 31.7%, explicit 26.0%).
- Eliminated (clearly worse than the lead on both screen models): card+tools, explicit.
- Runner-up: `retriever-tool`.

Screen: each cell against the lead, paired by task, Holm-corrected within one model. The `all` rows decide; the per-style rows are reported beside them.

| style | model | contrast | tasks | difference, points | 95% interval | p | outcome |
|---|---|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | `card+tools` - `implicit` | 150 | -18.7 | [-27.3, -9.3] | 0.0007 | clearly worse |
| all | deepseek-v4.1-flash | `explicit` - `implicit` | 150 | -31.3 | [-40.7, -22.0] | 0.0000 | clearly worse |
| all | deepseek-v4.1-flash | `hybrid` - `implicit` | 150 | -12.7 | [-21.3, -4.0] | 0.0198 | clearly worse |
| all | deepseek-v4.1-flash | `retriever-tool` - `implicit` | 150 | -5.3 | [-11.3, +0.7] | 0.2676 | unresolved |
| all | deepseek-v4.1-flash | `whole-spec` - `implicit` | 62 | +0.0 | [-11.3, +11.3] | 1.0000 | unresolved |
| all | gpt-oss-20b | `card+tools` - `implicit` | 150 | -24.7 | [-33.3, -16.0] | 0.0000 | clearly worse |
| all | gpt-oss-20b | `explicit` - `implicit` | 150 | -23.3 | [-32.0, -14.7] | 0.0000 | clearly worse |
| all | gpt-oss-20b | `hybrid` - `implicit` | 150 | +2.7 | [-4.0, +9.3] | 0.7232 | unresolved |
| all | gpt-oss-20b | `retriever-tool` - `implicit` | 150 | -4.0 | [-11.3, +3.3] | 0.7232 | unresolved |
| all | gpt-oss-20b | `whole-spec` - `implicit` | 62 | -9.7 | [-22.6, +3.2] | 0.7137 | unresolved |
| llm | deepseek-v4.1-flash | `card+tools` - `implicit` | 67 | -25.4 | [-38.8, -11.9] | 0.0036 | clearly worse |
| llm | deepseek-v4.1-flash | `explicit` - `implicit` | 67 | -37.3 | [-49.3, -25.4] | 0.0000 | clearly worse |
| llm | deepseek-v4.1-flash | `hybrid` - `implicit` | 67 | -16.4 | [-29.9, -3.0] | 0.1041 | unresolved |
| llm | deepseek-v4.1-flash | `retriever-tool` - `implicit` | 67 | -7.5 | [-14.9, +0.0] | 0.2500 | unresolved |
| llm | deepseek-v4.1-flash | `whole-spec` - `implicit` | 19 | +0.0 | [-21.1, +21.1] | 1.0000 | unresolved |
| llm | gpt-oss-20b | `card+tools` - `implicit` | 67 | -29.9 | [-41.8, -17.9] | 0.0002 | clearly worse |
| llm | gpt-oss-20b | `explicit` - `implicit` | 67 | -29.9 | [-41.8, -17.9] | 0.0002 | clearly worse |
| llm | gpt-oss-20b | `hybrid` - `implicit` | 67 | -3.0 | [-13.4, +7.5] | 1.0000 | unresolved |
| llm | gpt-oss-20b | `retriever-tool` - `implicit` | 67 | -6.0 | [-16.4, +4.5] | 1.0000 | unresolved |
| llm | gpt-oss-20b | `whole-spec` - `implicit` | 19 | -5.3 | [-31.6, +21.1] | 1.0000 | unresolved |
| human | deepseek-v4.1-flash | `card+tools` - `implicit` | 83 | -13.3 | [-25.3, -1.2] | 0.2457 | unresolved |
| human | deepseek-v4.1-flash | `explicit` - `implicit` | 83 | -26.5 | [-39.8, -12.0] | 0.0034 | clearly worse |
| human | deepseek-v4.1-flash | `hybrid` - `implicit` | 83 | -9.6 | [-20.5, +1.2] | 0.4014 | unresolved |
| human | deepseek-v4.1-flash | `retriever-tool` - `implicit` | 83 | -3.6 | [-13.3, +4.8] | 1.0000 | unresolved |
| human | deepseek-v4.1-flash | `whole-spec` - `implicit` | 43 | +0.0 | [-14.0, +14.0] | 1.0000 | unresolved |
| human | gpt-oss-20b | `card+tools` - `implicit` | 83 | -20.5 | [-32.5, -8.4] | 0.0116 | clearly worse |
| human | gpt-oss-20b | `explicit` - `implicit` | 83 | -18.1 | [-30.1, -6.0] | 0.0237 | clearly worse |
| human | gpt-oss-20b | `hybrid` - `implicit` | 83 | +7.2 | [+0.0, +15.7] | 0.4380 | unresolved |
| human | gpt-oss-20b | `retriever-tool` - `implicit` | 83 | -2.4 | [-12.0, +7.2] | 0.8036 | unresolved |
| human | gpt-oss-20b | `whole-spec` - `implicit` | 43 | -11.6 | [-25.6, +2.3] | 0.4531 | unresolved |

explicit-pointers against explicit (reported, decides nothing):

| style | model | contrast | tasks | difference, points | 95% interval | p | outcome | tokens per task: pointers / explicit |
|---|---|---|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | `explicit-pointers` - `explicit` | 150 | +10.0 | [+1.3, +18.7] | 0.0357 | clearly better | 12163 / 12455 |
| all | gpt-oss-20b | `explicit-pointers` - `explicit` | 150 | -2.0 | [-5.3, +1.3] | 0.4531 | unresolved | 3221 / 3666 |
| llm | deepseek-v4.1-flash | `explicit-pointers` - `explicit` | 67 | +17.9 | [+4.5, +31.3] | 0.0227 | clearly better | 8613 / 10120 |
| llm | gpt-oss-20b | `explicit-pointers` - `explicit` | 67 | +0.0 | [-4.5, +4.5] | 1.0000 | unresolved | 3344 / 3369 |
| human | deepseek-v4.1-flash | `explicit-pointers` - `explicit` | 83 | +3.6 | [-7.2, +14.5] | 0.6636 | unresolved | 15028 / 14340 |
| human | gpt-oss-20b | `explicit-pointers` - `explicit` | 83 | -3.6 | [-9.6, +1.2] | 0.3750 | unresolved | 3122 / 3906 |

- Default configuration: `implicit`; serialisation unquoted stands
- Second configuration for small models: none.
- W-GURU ranking: `implicit`; out (clearly worse than the anchor): retriever-tool.
- W-BIG veto: not triggered.

Converge on W-GURU: minified and the runner-up against the anchor, paired by task, Holm-corrected within one model.

| style | model | contrast | tasks | difference, points | 95% interval | p | outcome |
|---|---|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | `implicit+minified` - `implicit` | 100 | +2.0 | [-3.0, +8.0] | 1.0000 | unresolved |
| all | deepseek-v4.1-flash | `retriever-tool` - `implicit` | 100 | -4.0 | [-13.0, +5.0] | 1.0000 | unresolved |
| all | gemma-4-31b-it | `implicit+minified` - `implicit` | 100 | +2.0 | [-2.0, +6.0] | 0.6250 | unresolved |
| all | gemma-4-31b-it | `retriever-tool` - `implicit` | 100 | -14.0 | [-23.0, -5.0] | 0.0087 | clearly worse |
| all | gpt-oss-20b | `implicit+minified` - `implicit` | 100 | +7.0 | [+0.0, +14.0] | 0.1846 | unresolved |
| all | gpt-oss-20b | `retriever-tool` - `implicit` | 100 | +4.0 | [-5.0, +13.0] | 0.5235 | unresolved |
| llm | deepseek-v4.1-flash | `implicit+minified` - `implicit` | 35 | +0.0 | [-8.6, +8.6] | 1.0000 | unresolved |
| llm | deepseek-v4.1-flash | `retriever-tool` - `implicit` | 35 | -5.7 | [-17.1, +5.7] | 1.0000 | unresolved |
| llm | gemma-4-31b-it | `implicit+minified` - `implicit` | 35 | +2.9 | [+0.0, +8.6] | 1.0000 | unresolved |
| llm | gemma-4-31b-it | `retriever-tool` - `implicit` | 35 | -14.3 | [-28.6, +0.0] | 0.2500 | unresolved |
| llm | gpt-oss-20b | `implicit+minified` - `implicit` | 35 | +11.4 | [+0.0, +25.7] | 0.4375 | unresolved |
| llm | gpt-oss-20b | `retriever-tool` - `implicit` | 35 | +8.6 | [-8.6, +25.7] | 0.5488 | unresolved |
| human | deepseek-v4.1-flash | `implicit+minified` - `implicit` | 65 | +3.1 | [-4.6, +10.8] | 1.0000 | unresolved |
| human | deepseek-v4.1-flash | `retriever-tool` - `implicit` | 65 | -3.1 | [-15.4, +9.2] | 1.0000 | unresolved |
| human | gemma-4-31b-it | `implicit+minified` - `implicit` | 65 | +1.5 | [-3.1, +7.7] | 1.0000 | unresolved |
| human | gemma-4-31b-it | `retriever-tool` - `implicit` | 65 | -13.8 | [-24.6, -3.1] | 0.0703 | unresolved |
| human | gpt-oss-20b | `implicit+minified` - `implicit` | 65 | +4.6 | [-3.1, +12.3] | 0.9062 | unresolved |
| human | gpt-oss-20b | `retriever-tool` - `implicit` | 65 | +1.5 | [-9.2, +10.8] | 1.0000 | unresolved |

W-BIG veto: the chosen-before-veto configuration against each other candidate.

| style | model | contrast | tasks | difference, points | 95% interval | p | outcome |
|---|---|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | `implicit` - `implicit+minified` | 100 | +1.0 | [-3.0, +5.0] | 1.0000 | unresolved |
| all | deepseek-v4.1-flash | `implicit` - `retriever-tool` | 100 | +10.0 | [+1.0, +19.0] | 0.1050 | unresolved |
| all | gemma-4-31b-it | `implicit` - `implicit+minified` | 100 | -2.0 | [-5.0, +0.0] | 0.5000 | unresolved |
| all | gemma-4-31b-it | `implicit` - `retriever-tool` | 100 | +8.0 | [-2.0, +18.0] | 0.3373 | unresolved |
| llm | deepseek-v4.1-flash | `implicit` - `implicit+minified` | 50 | +2.0 | [+0.0, +6.0] | 1.0000 | unresolved |
| llm | deepseek-v4.1-flash | `implicit` - `retriever-tool` | 50 | +10.0 | [+0.0, +20.0] | 0.2500 | unresolved |
| llm | gemma-4-31b-it | `implicit` - `implicit+minified` | 50 | -4.0 | [-10.0, +0.0] | 0.5000 | unresolved |
| llm | gemma-4-31b-it | `implicit` - `retriever-tool` | 50 | +14.0 | [+2.0, +26.0] | 0.1309 | unresolved |
| human | deepseek-v4.1-flash | `implicit` - `implicit+minified` | 50 | +0.0 | [-8.0, +8.0] | 1.0000 | unresolved |
| human | deepseek-v4.1-flash | `implicit` - `retriever-tool` | 50 | +10.0 | [-4.0, +24.0] | 0.6035 | unresolved |
| human | gemma-4-31b-it | `implicit` - `implicit+minified` | 50 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| human | gemma-4-31b-it | `implicit` - `retriever-tool` | 50 | +2.0 | [-14.0, +18.0] | 1.0000 | unresolved |

Small-model rule on W-GURU: the final configuration against each other candidate.

None.

A/A floor: the anchor repeated on its own tasks. A contrast inside it is not an effect. Never a candidate.

| style | model | tasks | tasks that differ | difference, points | 95% interval |
|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | 100 | 6 | +2.0 | [-3.0, +7.0] |
| all | gemma-4-31b-it | 100 | 1 | +1.0 | [+0.0, +3.0] |
| all | gpt-oss-20b | 100 | 3 | +1.0 | [-2.0, +5.0] |
| llm | deepseek-v4.1-flash | 42 | 1 | -2.4 | [-7.1, +0.0] |
| llm | gemma-4-31b-it | 42 | 0 | +0.0 | [+0.0, +0.0] |
| llm | gpt-oss-20b | 42 | 2 | +4.8 | [+0.0, +11.9] |
| human | deepseek-v4.1-flash | 58 | 5 | +5.2 | [-1.7, +13.8] |
| human | gemma-4-31b-it | 58 | 1 | +1.7 | [+0.0, +5.2] |
| human | gpt-oss-20b | 58 | 1 | -1.7 | [-5.2, +0.0] |

## Dual verdict

- A deployment that reads the final reply strictly (phase 0's parse and grader): `implicit`.
- A deployment that reads it through the repair parser (Addendum 11's second reading): `hybrid`.

The strict reading counts a plan whose JSON is wrapped in prose, left one bracket short or holding a bare placeholder as a failure; the second reading counts it as the plan it is, and keeps only failures of the plan itself. The gap between the two defaults is what a reply parser is worth to each cell: a cell that needs no tool loop writes clean JSON, the tool-calling cells mostly do not.

## List budgets

| size class | list budget | division rule | chosen by |
|---|---|---|---|
| small | 8k | rank-greedy | visibility rates |
| large | 8k | equal-split | visibility rates |

## Results: screen

Success at limit 8 per workload and query style (tasks).

| model | cell | w-big all | w-big llm | w-big human | w-guru all | w-guru llm | w-guru human |
|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash | `card+tools` | 21.3% (75) | 28.6% (42) | 12.1% (33) | 64.0% (75) | 68.0% (25) | 62.0% (50) |
| deepseek-v4.1-flash | `explicit` | 17.3% (75) | 16.7% (42) | 18.2% (33) | 42.7% (75) | 56.0% (25) | 36.0% (50) |
| deepseek-v4.1-flash | `explicit-pointers` | 38.7% (75) | 52.4% (42) | 21.2% (33) | 41.3% (75) | 44.0% (25) | 40.0% (50) |
| deepseek-v4.1-flash | `hybrid` | 38.7% (75) | 45.2% (42) | 30.3% (33) | 58.7% (75) | 64.0% (25) | 56.0% (50) |
| deepseek-v4.1-flash | `implicit` | 57.3% (75) | 64.3% (42) | 48.5% (33) | 65.3% (75) | 76.0% (25) | 60.0% (50) |
| deepseek-v4.1-flash | `retriever-tool` | 46.7% (75) | 57.1% (42) | 33.3% (33) | 65.3% (75) | 68.0% (25) | 64.0% (50) |
| deepseek-v4.1-flash | `whole-spec` | n/a | n/a | n/a | 69.4% (62) | 73.7% (19) | 67.4% (43) |
| gpt-oss-20b | `card+tools` | 26.7% (75) | 28.6% (42) | 24.2% (33) | 14.7% (75) | 16.0% (25) | 14.0% (50) |
| gpt-oss-20b | `explicit` | 34.7% (75) | 35.7% (42) | 33.3% (33) | 9.3% (75) | 4.0% (25) | 12.0% (50) |
| gpt-oss-20b | `explicit-pointers` | 30.7% (75) | 33.3% (42) | 27.3% (33) | 9.3% (75) | 8.0% (25) | 10.0% (50) |
| gpt-oss-20b | `hybrid` | 45.3% (75) | 50.0% (42) | 39.4% (33) | 50.7% (75) | 52.0% (25) | 50.0% (50) |
| gpt-oss-20b | `implicit` | 44.0% (75) | 54.8% (42) | 30.3% (33) | 46.7% (75) | 52.0% (25) | 44.0% (50) |
| gpt-oss-20b | `retriever-tool` | 30.7% (75) | 40.5% (42) | 18.2% (33) | 52.0% (75) | 60.0% (25) | 48.0% (50) |
| gpt-oss-20b | `whole-spec` | n/a | n/a | n/a | 41.9% (62) | 47.4% (19) | 39.5% (43) |

Success at limit 1 to 15 (percent), then the finished tasks by tool calls used (calls: tasks), per query style.

| model | cell | style | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash | `card+tools` | all | 0 | 2 | 27 | 35 | 36 | 37 | 41 | 43 | 43 | 44 | 44 | 44 | 44 | 44 | 45 | 2: 5, 3: 46, 4: 35, 5: 15, 6: 12, 7: 16, 8: 6, 9: 4, 10: 4, 12: 1, 13: 2, 14: 1, 15: 3 |
| deepseek-v4.1-flash | `card+tools` | llm | 0 | 1 | 22 | 31 | 33 | 36 | 40 | 43 | 43 | 43 | 43 | 43 | 43 | 43 | 43 | 2: 2, 3: 17, 4: 20, 5: 1, 6: 10, 7: 8, 8: 4, 9: 2, 10: 2, 13: 1 |
| deepseek-v4.1-flash | `card+tools` | human | 0 | 2 | 30 | 37 | 39 | 39 | 41 | 42 | 43 | 45 | 45 | 45 | 45 | 45 | 47 | 2: 3, 3: 29, 4: 15, 5: 14, 6: 2, 7: 8, 8: 2, 9: 2, 10: 2, 12: 1, 13: 1, 14: 1, 15: 3 |
| deepseek-v4.1-flash | `explicit` | all | 0 | 0 | 14 | 22 | 25 | 27 | 29 | 30 | 31 | 31 | 31 | 31 | 31 | 31 | 32 | 2: 2, 3: 36, 4: 35, 5: 18, 6: 18, 7: 12, 8: 9, 9: 7, 10: 5, 12: 1, 13: 1, 14: 2, 15: 4 |
| deepseek-v4.1-flash | `explicit` | llm | 0 | 0 | 16 | 22 | 27 | 30 | 31 | 31 | 33 | 33 | 33 | 33 | 33 | 33 | 33 | 2: 1, 3: 16, 4: 16, 5: 7, 6: 11, 7: 4, 8: 2, 9: 5, 10: 3, 14: 1, 15: 1 |
| deepseek-v4.1-flash | `explicit` | human | 0 | 0 | 12 | 22 | 24 | 24 | 27 | 29 | 29 | 29 | 29 | 29 | 29 | 29 | 31 | 2: 1, 3: 20, 4: 19, 5: 11, 6: 7, 7: 8, 8: 7, 9: 2, 10: 2, 12: 1, 13: 1, 14: 1, 15: 3 |
| deepseek-v4.1-flash | `explicit-pointers` | all | 0 | 1 | 9 | 22 | 29 | 35 | 38 | 40 | 41 | 41 | 42 | 42 | 43 | 43 | 43 | 2: 2, 3: 18, 4: 43, 5: 22, 6: 17, 7: 16, 8: 12, 9: 8, 10: 3, 11: 4, 12: 1, 13: 2, 14: 1, 15: 1 |
| deepseek-v4.1-flash | `explicit-pointers` | llm | 0 | 3 | 15 | 30 | 37 | 46 | 49 | 49 | 49 | 49 | 51 | 51 | 52 | 52 | 52 | 2: 2, 3: 12, 4: 21, 5: 8, 6: 9, 7: 5, 8: 2, 9: 3, 10: 2, 11: 1, 12: 1, 13: 1 |
| deepseek-v4.1-flash | `explicit-pointers` | human | 0 | 0 | 4 | 16 | 22 | 27 | 29 | 33 | 35 | 35 | 35 | 35 | 35 | 35 | 35 | 3: 6, 4: 22, 5: 14, 6: 8, 7: 11, 8: 10, 9: 5, 10: 1, 11: 3, 13: 1, 14: 1, 15: 1 |
| deepseek-v4.1-flash | `hybrid` | all | 11 | 16 | 31 | 41 | 43 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 0: 17, 1: 2, 2: 20, 3: 39, 4: 34, 5: 7, 6: 23, 7: 1, 8: 2, 10: 2, 11: 1, 12: 1, 15: 1 |
| deepseek-v4.1-flash | `hybrid` | llm | 21 | 27 | 34 | 43 | 43 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 0: 15, 1: 1, 2: 11, 3: 7, 4: 19, 5: 1, 6: 12, 10: 1 |
| deepseek-v4.1-flash | `hybrid` | human | 2 | 7 | 29 | 39 | 42 | 46 | 46 | 46 | 46 | 46 | 46 | 46 | 46 | 46 | 47 | 0: 2, 1: 1, 2: 9, 3: 32, 4: 15, 5: 6, 6: 11, 7: 1, 8: 2, 10: 1, 11: 1, 12: 1, 15: 1 |
| deepseek-v4.1-flash | `implicit` | all | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 0: 150 |
| deepseek-v4.1-flash | `implicit` | llm | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 0: 67 |
| deepseek-v4.1-flash | `implicit` | human | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 0: 83 |
| deepseek-v4.1-flash | `retriever-tool` | all | 22 | 51 | 56 | 56 | 56 | 56 | 56 | 56 | 56 | 56 | 56 | 56 | 56 | 56 | 56 | 1: 52, 2: 67, 3: 24, 4: 3, 5: 1, 6: 1, 8: 1, 9: 1 |
| deepseek-v4.1-flash | `retriever-tool` | llm | 33 | 55 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 1: 29, 2: 25, 3: 13 |
| deepseek-v4.1-flash | `retriever-tool` | human | 13 | 48 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 1: 23, 2: 42, 3: 11, 4: 3, 5: 1, 6: 1, 8: 1, 9: 1 |
| deepseek-v4.1-flash | `whole-spec` | all | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 69 | 0: 62 |
| deepseek-v4.1-flash | `whole-spec` | llm | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 0: 19 |
| deepseek-v4.1-flash | `whole-spec` | human | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 0: 43 |
| gpt-oss-20b | `card+tools` | all | 15 | 17 | 19 | 19 | 20 | 20 | 20 | 21 | 21 | 21 | 21 | 21 | 21 | 21 | 21 | 0: 9, 1: 66, 2: 23, 3: 24, 4: 11, 5: 3, 6: 1, 7: 4, 8: 2, 9: 1, 10: 2, 15: 2 |
| gpt-oss-20b | `card+tools` | llm | 18 | 19 | 22 | 22 | 22 | 22 | 22 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 25 | 0: 1, 1: 27, 2: 13, 3: 13, 4: 3, 7: 2, 8: 1, 9: 1, 10: 2, 15: 2 |
| gpt-oss-20b | `card+tools` | human | 12 | 14 | 16 | 17 | 18 | 18 | 18 | 18 | 18 | 18 | 18 | 18 | 18 | 18 | 18 | 0: 8, 1: 39, 2: 10, 3: 11, 4: 8, 5: 3, 6: 1, 7: 2, 8: 1 |
| gpt-oss-20b | `explicit` | all | 5 | 14 | 17 | 18 | 20 | 21 | 22 | 22 | 22 | 22 | 22 | 22 | 22 | 22 | 23 | 0: 3, 1: 29, 2: 54, 3: 23, 4: 16, 5: 7, 6: 3, 7: 1, 8: 2, 9: 1, 10: 3, 11: 1, 13: 1, 14: 1, 15: 5 |
| gpt-oss-20b | `explicit` | llm | 7 | 19 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 27 | 0: 2, 1: 15, 2: 26, 3: 12, 4: 4, 5: 1, 8: 1, 9: 1, 11: 1, 15: 4 |
| gpt-oss-20b | `explicit` | human | 2 | 10 | 11 | 13 | 17 | 19 | 20 | 20 | 20 | 20 | 20 | 20 | 20 | 20 | 20 | 0: 1, 1: 14, 2: 28, 3: 11, 4: 12, 5: 6, 6: 3, 7: 1, 8: 1, 10: 3, 13: 1, 14: 1, 15: 1 |
| gpt-oss-20b | `explicit-pointers` | all | 5 | 13 | 15 | 18 | 19 | 19 | 20 | 20 | 20 | 20 | 21 | 21 | 21 | 21 | 21 | 0: 2, 1: 28, 2: 55, 3: 22, 4: 20, 5: 9, 6: 1, 7: 4, 8: 1, 9: 2, 10: 1, 11: 2, 13: 1, 15: 1 |
| gpt-oss-20b | `explicit-pointers` | llm | 6 | 16 | 19 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 25 | 25 | 25 | 25 | 25 | 0: 1, 1: 13, 2: 26, 3: 12, 4: 7, 5: 1, 6: 1, 7: 1, 10: 1, 11: 2, 13: 1, 15: 1 |
| gpt-oss-20b | `explicit-pointers` | human | 4 | 11 | 12 | 13 | 14 | 14 | 17 | 17 | 17 | 17 | 17 | 17 | 17 | 17 | 17 | 0: 1, 1: 15, 2: 29, 3: 10, 4: 13, 5: 8, 7: 3, 8: 1, 9: 2 |
| gpt-oss-20b | `hybrid` | all | 47 | 47 | 47 | 48 | 48 | 48 | 48 | 48 | 48 | 49 | 49 | 49 | 49 | 49 | 49 | 0: 102, 1: 36, 2: 4, 3: 2, 4: 2, 10: 1, 11: 1, 14: 1, 15: 1 |
| gpt-oss-20b | `hybrid` | llm | 49 | 49 | 49 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 0: 46, 1: 16, 2: 3, 3: 1, 4: 1 |
| gpt-oss-20b | `hybrid` | human | 45 | 45 | 45 | 46 | 46 | 46 | 46 | 46 | 46 | 47 | 47 | 47 | 47 | 47 | 47 | 0: 56, 1: 20, 2: 1, 3: 1, 4: 1, 10: 1, 11: 1, 14: 1, 15: 1 |
| gpt-oss-20b | `implicit` | all | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 0: 150 |
| gpt-oss-20b | `implicit` | llm | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 0: 67 |
| gpt-oss-20b | `implicit` | human | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 0: 83 |
| gpt-oss-20b | `retriever-tool` | all | 37 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 1: 122, 2: 23, 3: 4 |
| gpt-oss-20b | `retriever-tool` | llm | 42 | 46 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 1: 51, 2: 13, 3: 3 |
| gpt-oss-20b | `retriever-tool` | human | 34 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 1: 71, 2: 10, 3: 1 |
| gpt-oss-20b | `whole-spec` | all | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 0: 62 |
| gpt-oss-20b | `whole-spec` | llm | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 0: 19 |
| gpt-oss-20b | `whole-spec` | human | 40 | 40 | 40 | 40 | 40 | 40 | 40 | 40 | 40 | 40 | 40 | 40 | 40 | 40 | 40 | 0: 43 |

Tokens, LLM calls and tool calls per task, then wall-clock seconds per task (p50 and p95 decide nothing: on hosted endpoints they mostly measure provider queues), per query style.

| model | cell | style | prompt tokens | output tokens | LLM calls | tool calls | operation selection | seconds p50 | seconds p95 |
|---|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash | `card+tools` | all | 12772.1 | 461.3 | 4.2 | 5.1 | 55.4% | 7.6 | 18.0 |
| deepseek-v4.1-flash | `card+tools` | llm | 9624.8 | 460.3 | 4.0 | 5.1 | 59.8% | 7.5 | 15.6 |
| deepseek-v4.1-flash | `card+tools` | human | 15312.7 | 462.0 | 4.4 | 5.2 | 50.5% | 7.6 | 18.8 |
| deepseek-v4.1-flash | `explicit` | all | 11966.3 | 488.9 | 4.5 | 5.5 | 45.1% | 8.3 | 19.4 |
| deepseek-v4.1-flash | `explicit` | llm | 9666.6 | 453.3 | 4.2 | 5.4 | 48.6% | 8.0 | 18.9 |
| deepseek-v4.1-flash | `explicit` | human | 13822.7 | 517.6 | 4.7 | 5.7 | 41.2% | 8.4 | 19.8 |
| deepseek-v4.1-flash | `explicit-pointers` | all | 11685.7 | 477.3 | 4.4 | 5.8 | 59.8% | 6.8 | 15.3 |
| deepseek-v4.1-flash | `explicit-pointers` | llm | 8201.0 | 412.5 | 3.9 | 5.3 | 70.1% | 5.8 | 9.5 |
| deepseek-v4.1-flash | `explicit-pointers` | human | 14498.6 | 529.6 | 4.8 | 6.2 | 48.5% | 8.1 | 15.7 |
| deepseek-v4.1-flash | `hybrid` | all | 22097.3 | 388.2 | 3.5 | 3.7 | 59.3% | 6.7 | 17.6 |
| deepseek-v4.1-flash | `hybrid` | llm | 18714.6 | 332.5 | 2.9 | 3.1 | 65.4% | 6.8 | 11.4 |
| deepseek-v4.1-flash | `hybrid` | human | 24828.0 | 433.2 | 3.9 | 4.1 | 52.6% | 6.7 | 20.3 |
| deepseek-v4.1-flash | `implicit` | all | 4771.7 | 129.1 | 1.0 | 0.0 | 89.2% | 1.9 | 12.5 |
| deepseek-v4.1-flash | `implicit` | llm | 4893.0 | 144.6 | 1.0 | 0.0 | 97.2% | 2.1 | 13.5 |
| deepseek-v4.1-flash | `implicit` | human | 4673.7 | 116.6 | 1.0 | 0.0 | 80.4% | 1.7 | 8.9 |
| deepseek-v4.1-flash | `retriever-tool` | all | 12087.7 | 221.5 | 2.2 | 2.0 | 85.8% | 4.5 | 15.3 |
| deepseek-v4.1-flash | `retriever-tool` | llm | 9502.0 | 214.0 | 2.1 | 1.8 | 93.5% | 4.5 | 12.8 |
| deepseek-v4.1-flash | `retriever-tool` | human | 14174.9 | 227.5 | 2.4 | 2.2 | 77.3% | 4.5 | 22.0 |
| deepseek-v4.1-flash | `whole-spec` | all | 11936.3 | 206.6 | 1.0 | 0.0 | 89.2% | 1.5 | 16.1 |
| deepseek-v4.1-flash | `whole-spec` | llm | 12853.6 | 214.2 | 1.0 | 0.0 | 100.0% | 1.3 | 4.3 |
| deepseek-v4.1-flash | `whole-spec` | human | 11531.0 | 203.3 | 1.0 | 0.0 | 84.1% | 1.5 | 15.6 |
| gpt-oss-20b | `card+tools` | all | 3360.0 | 303.2 | 3.5 | 2.5 | 52.9% | 1.9 | 7.8 |
| gpt-oss-20b | `card+tools` | llm | 4424.4 | 347.4 | 4.2 | 3.2 | 50.5% | 2.2 | 9.9 |
| gpt-oss-20b | `card+tools` | human | 2500.8 | 267.5 | 3.0 | 2.0 | 55.7% | 1.6 | 4.0 |
| gpt-oss-20b | `explicit` | all | 3340.7 | 325.2 | 4.3 | 3.3 | 57.8% | 2.0 | 8.2 |
| gpt-oss-20b | `explicit` | llm | 3044.4 | 324.2 | 4.2 | 3.2 | 57.9% | 1.8 | 9.5 |
| gpt-oss-20b | `explicit` | human | 3579.9 | 326.0 | 4.4 | 3.4 | 57.7% | 2.3 | 5.0 |
| gpt-oss-20b | `explicit-pointers` | all | 2913.3 | 307.7 | 4.0 | 3.0 | 56.4% | 1.9 | 6.7 |
| gpt-oss-20b | `explicit-pointers` | llm | 3022.7 | 320.8 | 4.1 | 3.1 | 58.9% | 1.7 | 7.2 |
| gpt-oss-20b | `explicit-pointers` | human | 2824.9 | 297.2 | 4.0 | 3.0 | 53.6% | 2.0 | 5.2 |
| gpt-oss-20b | `hybrid` | all | 8266.5 | 265.2 | 1.7 | 0.7 | 59.3% | 1.4 | 5.1 |
| gpt-oss-20b | `hybrid` | llm | 7071.2 | 244.9 | 1.4 | 0.4 | 62.6% | 1.4 | 4.7 |
| gpt-oss-20b | `hybrid` | human | 9231.4 | 281.6 | 2.0 | 1.0 | 55.7% | 1.3 | 9.7 |
| gpt-oss-20b | `implicit` | all | 4533.7 | 235.8 | 1.0 | 0.0 | 61.8% | 1.1 | 3.2 |
| gpt-oss-20b | `implicit` | llm | 4632.4 | 269.0 | 1.0 | 0.0 | 73.8% | 1.1 | 2.5 |
| gpt-oss-20b | `implicit` | human | 4454.0 | 209.0 | 1.0 | 0.0 | 48.5% | 1.1 | 3.3 |
| gpt-oss-20b | `retriever-tool` | all | 6626.5 | 274.8 | 2.2 | 1.2 | 54.9% | 2.5 | 9.1 |
| gpt-oss-20b | `retriever-tool` | llm | 7552.3 | 312.2 | 2.3 | 1.3 | 57.9% | 2.4 | 7.0 |
| gpt-oss-20b | `retriever-tool` | human | 5879.1 | 244.6 | 2.1 | 1.1 | 51.5% | 2.5 | 11.3 |
| gpt-oss-20b | `whole-spec` | all | 11195.1 | 229.1 | 1.0 | 0.0 | 52.3% | 1.4 | 3.0 |
| gpt-oss-20b | `whole-spec` | llm | 11889.2 | 299.1 | 1.0 | 0.0 | 57.1% | 1.1 | 2.5 |
| gpt-oss-20b | `whole-spec` | human | 10888.4 | 198.1 | 1.0 | 0.0 | 50.0% | 1.4 | 3.0 |

## Results: converge

Success at limit 8 per workload and query style (tasks).

| model | cell | w-big all | w-big llm | w-big human | w-guru all | w-guru llm | w-guru human |
|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash | `implicit` | 54.0% (100) | 72.0% (50) | 36.0% (50) | 64.0% (100) | 62.9% (35) | 64.6% (65) |
| deepseek-v4.1-flash | `implicit` (repeat) | 56.0% (50) | 75.0% (24) | 38.5% (26) | 68.0% (50) | 61.1% (18) | 71.9% (32) |
| deepseek-v4.1-flash | `implicit+minified` | 53.0% (100) | 70.0% (50) | 36.0% (50) | 66.0% (100) | 62.9% (35) | 67.7% (65) |
| deepseek-v4.1-flash | `retriever-tool` | 44.0% (100) | 62.0% (50) | 26.0% (50) | 60.0% (100) | 57.1% (35) | 61.5% (65) |
| gemma-4-31b-it | `implicit` | 56.0% (100) | 74.0% (50) | 38.0% (50) | 62.0% (100) | 65.7% (35) | 60.0% (65) |
| gemma-4-31b-it | `implicit` (repeat) | 52.0% (50) | 66.7% (24) | 38.5% (26) | 66.0% (50) | 66.7% (18) | 65.6% (32) |
| gemma-4-31b-it | `implicit+minified` | 58.0% (100) | 78.0% (50) | 38.0% (50) | 64.0% (100) | 68.6% (35) | 61.5% (65) |
| gemma-4-31b-it | `retriever-tool` | 48.0% (100) | 60.0% (50) | 36.0% (50) | 48.0% (100) | 51.4% (35) | 46.2% (65) |
| gpt-oss-20b | `implicit` | 38.0% (100) | 54.0% (50) | 22.0% (50) | 47.0% (100) | 42.9% (35) | 49.2% (65) |
| gpt-oss-20b | `implicit` (repeat) | 28.0% (50) | 54.2% (24) | 3.8% (26) | 52.0% (50) | 44.4% (18) | 56.2% (32) |
| gpt-oss-20b | `implicit+minified` | 40.0% (100) | 56.0% (50) | 24.0% (50) | 54.0% (100) | 54.3% (35) | 53.8% (65) |
| gpt-oss-20b | `retriever-tool` | 39.0% (100) | 56.0% (50) | 22.0% (50) | 51.0% (100) | 51.4% (35) | 50.8% (65) |

Success at limit 1 to 15 (percent), then the finished tasks by tool calls used (calls: tasks), per query style.

| model | cell | style | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash | `implicit` | all | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 0: 200 |
| deepseek-v4.1-flash | `implicit` | llm | 68 | 68 | 68 | 68 | 68 | 68 | 68 | 68 | 68 | 68 | 68 | 68 | 68 | 68 | 68 | 0: 85 |
| deepseek-v4.1-flash | `implicit` | human | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 0: 115 |
| deepseek-v4.1-flash | `implicit+minified` | all | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 0: 200 |
| deepseek-v4.1-flash | `implicit+minified` | llm | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 67 | 0: 85 |
| deepseek-v4.1-flash | `implicit+minified` | human | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 0: 115 |
| deepseek-v4.1-flash | `retriever-tool` | all | 24 | 48 | 50 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 1: 68, 2: 95, 3: 22, 4: 6, 5: 4, 6: 1, 7: 3, 10: 1 |
| deepseek-v4.1-flash | `retriever-tool` | llm | 35 | 55 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 1: 40, 2: 34, 3: 11 |
| deepseek-v4.1-flash | `retriever-tool` | human | 16 | 42 | 43 | 45 | 46 | 46 | 46 | 46 | 46 | 46 | 46 | 46 | 46 | 46 | 46 | 1: 28, 2: 61, 3: 11, 4: 6, 5: 4, 6: 1, 7: 3, 10: 1 |
| gemma-4-31b-it | `implicit` | all | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 59 | 0: 200 |
| gemma-4-31b-it | `implicit` | llm | 71 | 71 | 71 | 71 | 71 | 71 | 71 | 71 | 71 | 71 | 71 | 71 | 71 | 71 | 71 | 0: 85 |
| gemma-4-31b-it | `implicit` | human | 50 | 50 | 50 | 50 | 50 | 50 | 50 | 50 | 50 | 50 | 50 | 50 | 50 | 50 | 50 | 0: 115 |
| gemma-4-31b-it | `implicit+minified` | all | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 61 | 0: 200 |
| gemma-4-31b-it | `implicit+minified` | llm | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 74 | 0: 85 |
| gemma-4-31b-it | `implicit+minified` | human | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 0: 115 |
| gemma-4-31b-it | `retriever-tool` | all | 42 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 50 | 52 | 52 | 52 | 52 | 52 | 52 | 1: 142, 2: 22, 3: 4, 4: 3, 7: 1, 8: 1, 9: 4, 10: 4, 11: 2, 12: 2, 15: 15 |
| gemma-4-31b-it | `retriever-tool` | llm | 54 | 55 | 55 | 55 | 55 | 55 | 55 | 56 | 59 | 62 | 65 | 65 | 65 | 65 | 65 | 1: 66, 2: 3, 4: 2, 7: 1, 8: 1, 9: 2, 10: 3, 11: 2, 15: 5 |
| gemma-4-31b-it | `retriever-tool` | human | 32 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 43 | 43 | 43 | 43 | 43 | 43 | 43 | 1: 76, 2: 19, 3: 4, 4: 1, 9: 2, 10: 1, 12: 2, 15: 10 |
| gpt-oss-20b | `implicit` | all | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 42 | 0: 200 |
| gpt-oss-20b | `implicit` | llm | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 0: 85 |
| gpt-oss-20b | `implicit` | human | 37 | 37 | 37 | 37 | 37 | 37 | 37 | 37 | 37 | 37 | 37 | 37 | 37 | 37 | 37 | 0: 115 |
| gpt-oss-20b | `implicit+minified` | all | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 47 | 0: 200 |
| gpt-oss-20b | `implicit+minified` | llm | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 55 | 0: 85 |
| gpt-oss-20b | `implicit+minified` | human | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 41 | 0: 115 |
| gpt-oss-20b | `retriever-tool` | all | 38 | 44 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 45 | 1: 173, 2: 26, 3: 1 |
| gpt-oss-20b | `retriever-tool` | llm | 46 | 53 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 1: 75, 2: 9, 3: 1 |
| gpt-oss-20b | `retriever-tool` | human | 31 | 38 | 38 | 38 | 38 | 38 | 38 | 38 | 38 | 38 | 38 | 38 | 38 | 38 | 38 | 1: 98, 2: 17 |

Tokens, LLM calls and tool calls per task, then wall-clock seconds per task (p50 and p95 decide nothing: on hosted endpoints they mostly measure provider queues), per query style.

| model | cell | style | prompt tokens | output tokens | LLM calls | tool calls | operation selection | seconds p50 | seconds p95 |
|---|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash | `implicit` | all | 5088.0 | 112.7 | 1.0 | 0.0 | 85.0% | 1.7 | 10.2 |
| deepseek-v4.1-flash | `implicit` | llm | 5102.8 | 110.2 | 1.0 | 0.0 | 97.6% | 1.7 | 11.0 |
| deepseek-v4.1-flash | `implicit` | human | 5077.1 | 114.5 | 1.0 | 0.0 | 74.7% | 1.7 | 8.8 |
| deepseek-v4.1-flash | `implicit` (repeat) | all | 5252.4 | 104.8 | 1.0 | 0.0 | 85.7% | 1.7 | 4.6 |
| deepseek-v4.1-flash | `implicit` (repeat) | llm | 5149.6 | 115.5 | 1.0 | 0.0 | 94.9% | 1.7 | 5.3 |
| deepseek-v4.1-flash | `implicit` (repeat) | human | 5326.9 | 97.1 | 1.0 | 0.0 | 78.4% | 1.7 | 4.4 |
| deepseek-v4.1-flash | `implicit+minified` | all | 5231.2 | 101.4 | 1.0 | 0.0 | 87.2% | 1.3 | 2.2 |
| deepseek-v4.1-flash | `implicit+minified` | llm | 5215.5 | 109.4 | 1.0 | 0.0 | 98.4% | 1.3 | 2.0 |
| deepseek-v4.1-flash | `implicit+minified` | human | 5242.8 | 95.5 | 1.0 | 0.0 | 78.0% | 1.2 | 2.3 |
| deepseek-v4.1-flash | `retriever-tool` | all | 13583.4 | 229.1 | 2.3 | 2.0 | 82.8% | 4.4 | 16.7 |
| deepseek-v4.1-flash | `retriever-tool` | llm | 9095.6 | 204.1 | 2.1 | 1.7 | 93.5% | 4.2 | 11.1 |
| deepseek-v4.1-flash | `retriever-tool` | human | 16900.4 | 247.5 | 2.4 | 2.3 | 74.0% | 4.4 | 19.1 |
| gemma-4-31b-it | `implicit` | all | 5351.6 | 166.6 | 1.0 | 0.0 | 78.4% | 2.8 | 6.7 |
| gemma-4-31b-it | `implicit` | llm | 5333.5 | 157.9 | 1.0 | 0.0 | 91.9% | 2.6 | 5.5 |
| gemma-4-31b-it | `implicit` | human | 5364.9 | 173.1 | 1.0 | 0.0 | 67.3% | 2.8 | 7.3 |
| gemma-4-31b-it | `implicit` (repeat) | all | 5520.1 | 156.3 | 1.0 | 0.0 | 76.7% | 2.1 | 4.0 |
| gemma-4-31b-it | `implicit` (repeat) | llm | 5367.2 | 150.5 | 1.0 | 0.0 | 86.4% | 2.1 | 3.3 |
| gemma-4-31b-it | `implicit` (repeat) | human | 5630.7 | 160.6 | 1.0 | 0.0 | 68.9% | 2.2 | 5.0 |
| gemma-4-31b-it | `implicit+minified` | all | 5275.6 | 164.0 | 1.0 | 0.0 | 79.5% | 2.7 | 9.7 |
| gemma-4-31b-it | `implicit+minified` | llm | 5234.6 | 152.6 | 1.0 | 0.0 | 92.7% | 2.6 | 5.4 |
| gemma-4-31b-it | `implicit+minified` | human | 5305.8 | 172.5 | 1.0 | 0.0 | 68.7% | 2.7 | 11.3 |
| gemma-4-31b-it | `retriever-tool` | all | 8749.1 | 220.2 | 3.9 | 2.9 | 72.2% | 5.2 | 26.1 |
| gemma-4-31b-it | `retriever-tool` | llm | 7950.9 | 241.6 | 3.8 | 2.8 | 84.6% | 5.2 | 27.7 |
| gemma-4-31b-it | `retriever-tool` | human | 9339.1 | 204.3 | 3.9 | 2.9 | 62.0% | 5.3 | 22.3 |
| gpt-oss-20b | `implicit` | all | 4842.6 | 207.0 | 1.0 | 0.0 | 54.9% | 1.0 | 1.6 |
| gpt-oss-20b | `implicit` | llm | 4844.9 | 178.0 | 1.0 | 0.0 | 64.2% | 1.0 | 1.5 |
| gpt-oss-20b | `implicit` | human | 4840.8 | 228.4 | 1.0 | 0.0 | 47.3% | 1.1 | 1.6 |
| gpt-oss-20b | `implicit` (repeat) | all | 4995.1 | 209.1 | 1.0 | 0.0 | 51.1% | 1.0 | 1.4 |
| gpt-oss-20b | `implicit` (repeat) | llm | 4904.2 | 174.1 | 1.0 | 0.0 | 62.7% | 0.9 | 1.3 |
| gpt-oss-20b | `implicit` (repeat) | human | 5060.9 | 234.3 | 1.0 | 0.0 | 41.9% | 1.0 | 1.4 |
| gpt-oss-20b | `implicit+minified` | all | 4954.3 | 183.1 | 1.0 | 0.0 | 55.3% | 1.0 | 1.5 |
| gpt-oss-20b | `implicit+minified` | llm | 4917.7 | 182.8 | 1.0 | 0.0 | 65.0% | 1.0 | 1.4 |
| gpt-oss-20b | `implicit+minified` | human | 4981.4 | 183.4 | 1.0 | 0.0 | 47.3% | 1.0 | 1.5 |
| gpt-oss-20b | `retriever-tool` | all | 6101.1 | 228.4 | 2.1 | 1.1 | 54.6% | 2.2 | 5.9 |
| gpt-oss-20b | `retriever-tool` | llm | 6120.7 | 226.1 | 2.1 | 1.1 | 62.6% | 2.2 | 4.9 |
| gpt-oss-20b | `retriever-tool` | human | 6086.7 | 230.1 | 2.1 | 1.1 | 48.0% | 2.3 | 7.3 |

## Posterity (16k lists)

`implicit` on the same W-BIG converge tasks, DeepSeek only: 16k rank-greedy lists, then the chosen budget.

The posterity stage was cut short: 48 of 50 rows kept; paused (wall clock) while running posterity.

| lists | tasks | success at limit 8 | prompt tokens | cost, USD |
|---|---|---|---|---|
| 16k rank-greedy | 48 | 56.2% (48) | 8722 | 0.0572 |
| chosen budget | 48 | 52.1% (48) | 5162 | 0.0343 |

## Providers served and spend

| model | providers served (replies) |
|---|---|
| deepseek-v4.1-flash | DeepInfra: 1710 |
| gemma-4-31b-it | Crusoe: 700 |
| gpt-oss-20b | Groq: 1661 |

| stage | cost of the rows kept, USD |
|---|---|
| converge | 0.9104 |
| posterity | 0.0572 |
| screen | 1.3414 |

The run's cost log totals USD 2.4022 against the cap in force USD 8.50; the rows kept carry less, because replies from an off-pin provider are logged and their rows discarded. OpenRouter balance before the run USD 15.7353, after billing settled USD 13.3304: the balance fell by USD 2.4049, USD +0.0028 against the cost log.

| stage | gemma-4-31b-it billed to the user's own Crusoe key, USD |
|---|---|
| converge | 0.6700 |

gemma-4-31b-it ran on the user's own Crusoe key through OpenRouter (BYOK): USD 0.6700 billed there, outside the cost log and the balance, which log those calls at USD 0. The figure is OpenRouter's byok_usage for the run's API key read after the run (USD 0.67008820), less 3 diagnostic calls on the same key (USD 0.00006284); it equals the run's gemma tokens at Crusoe's list price (USD 0.14 and 0.40 per million prompt and output tokens) to within USD 0.00000000. One gemma call, served from OpenRouter's shared Crusoe capacity, is in the cost log at list price and not here. Its split over the stages is each row's tokens at Crusoe's listed price, scaled to that figure.

## Pre-registered hypotheses

| # | hypothesis | judgement | per model |
|---|---|---|---|
| 1 | hybrid beats implicit on multi-operation W-BIG tasks | unresolved | deepseek-v4.1-flash unresolved; gpt-oss-20b unresolved |
| 2 | on single-operation tasks implicit is within the margin of hybrid at fewer tokens and calls | unresolved | deepseek-v4.1-flash supported; gpt-oss-20b unresolved |
| 3 | card+tools trails hybrid on W-BIG but not on W-GURU | unresolved | deepseek-v4.1-flash supported; gpt-oss-20b not supported |
| 4 | explicit-pointers is not clearly worse than explicit and uses fewer tokens | unresolved | deepseek-v4.1-flash supported; gpt-oss-20b unresolved |
| 5 | retriever-tool is the weakest tool cell on multi-operation tasks | not supported | deepseek-v4.1-flash not supported; gpt-oss-20b not supported |
| 6 | gpt-oss-20b gains less from tools than DeepSeek (hybrid - implicit) | not supported | paired by task across the two models |
| 7 | success at limit 8 is within 3 points of success at limit 15 for every cell | unresolved | deepseek-v4.1-flash unresolved; gpt-oss-20b unresolved |
| 8 | whole-spec scores at least as well as implicit on specifications under 30k tokens | unresolved | deepseek-v4.1-flash unresolved; gpt-oss-20b unresolved |

Hypothesis 8 placement: the spec card and list are injected in the user message ahead of the task; whole-spec's specification goes in the system prompt.

## Second reading: repair parser and grader fixes (Addendum 11)

The first reading (the Decision above) is the pre-registered rule on phase 0's strict parse and grader. It decides for a deployment that reads a final reply strictly. This second reading tells a reply's syntax apart from its plan, as P2 reported a repaired reading beside its strict one: each final reply is read by a repair parser (the JSON is taken from the text around it, an open bracket is closed, a missing closer inserted, a bare placeholder quoted) and graded with two grader fixes (a gold path's query string may ride in the request's query; a placeholder stands for a value the task does not give). Addendum 11 wrote both down after the run's results were seen and before the hybrid converge follow-up was sent. On the run's own rows this reading is post hoc; on the follow-up's rows it was fixed before they existed. Neither reading changes a recorded row.

Of 4672 rows, 2480 fail the strict reading: 359 pass once the parser repairs their JSON (syntactic failures), 230 more once the grader is fixed (grader artefacts). Under the second reading 49 still fail on syntax (unparseable), 1780 on the plan (prose only 32, wrong or missing operation 905, invalid request 843), 4 give no plan, and 58 succeed only past 8 tool calls.

Success at limit 8 under each reading, and the second reading's failures by kind, per stage, cell and model:

| stage | cell | model | rows | strict | + parse repair, points | + grader fixes, points | second reading | prose only | unparseable | wrong or missing operation | invalid request | no plan | past 8 tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| converge | hybrid | deepseek-v4.1-flash | 200 | 42.0% | +27.5 | +3.5 | 73.0% | 0 | 0 | 15 | 37 | 0 | 2 |
| converge | hybrid | gemma-4-31b-it | 200 | 55.0% | +1.0 | +6.0 | 62.0% | 3 | 0 | 35 | 29 | 0 | 9 |
| converge | hybrid | gpt-oss-20b | 200 | 40.5% | +12.0 | +6.5 | 59.0% | 2 | 7 | 51 | 22 | 0 | 0 |
| converge | implicit | deepseek-v4.1-flash | 200 | 59.0% | +0.0 | +7.0 | 66.0% | 0 | 0 | 34 | 34 | 0 | 0 |
| converge | implicit | gemma-4-31b-it | 200 | 59.0% | +1.0 | +5.0 | 65.0% | 1 | 0 | 45 | 24 | 0 | 0 |
| converge | implicit | gpt-oss-20b | 200 | 42.5% | +7.5 | +5.0 | 55.0% | 0 | 5 | 67 | 18 | 0 | 0 |
| converge | implicit (repeat) | deepseek-v4.1-flash | 100 | 62.0% | +0.0 | +7.0 | 69.0% | 0 | 0 | 15 | 16 | 0 | 0 |
| converge | implicit (repeat) | gemma-4-31b-it | 100 | 59.0% | +1.0 | +6.0 | 66.0% | 0 | 0 | 23 | 11 | 0 | 0 |
| converge | implicit (repeat) | gpt-oss-20b | 100 | 40.0% | +8.0 | +5.0 | 53.0% | 0 | 5 | 30 | 12 | 0 | 0 |
| converge | implicit+minified | deepseek-v4.1-flash | 200 | 59.5% | +0.0 | +5.0 | 64.5% | 0 | 0 | 30 | 41 | 0 | 0 |
| converge | implicit+minified | gemma-4-31b-it | 200 | 61.0% | +0.5 | +5.5 | 67.0% | 1 | 0 | 43 | 22 | 0 | 0 |
| converge | implicit+minified | gpt-oss-20b | 200 | 47.0% | +6.0 | +3.5 | 56.5% | 0 | 4 | 66 | 17 | 0 | 0 |
| converge | retriever-tool | deepseek-v4.1-flash | 200 | 52.0% | +7.5 | +7.0 | 66.5% | 0 | 0 | 17 | 50 | 0 | 0 |
| converge | retriever-tool | gemma-4-31b-it | 200 | 48.0% | +1.0 | +3.5 | 52.5% | 6 | 2 | 43 | 35 | 0 | 9 |
| converge | retriever-tool | gpt-oss-20b | 200 | 45.0% | +9.0 | +5.5 | 59.5% | 1 | 2 | 59 | 19 | 0 | 0 |
| posterity | implicit | deepseek-v4.1-flash | 48 | 56.2% | +0.0 | +0.0 | 56.2% | 0 | 0 | 6 | 15 | 0 | 0 |
| screen | card+tools | deepseek-v4.1-flash | 150 | 42.7% | +24.0 | +5.3 | 72.0% | 0 | 0 | 9 | 24 | 0 | 9 |
| screen | card+tools | gpt-oss-20b | 150 | 20.7% | +2.0 | +2.0 | 24.7% | 1 | 4 | 44 | 61 | 2 | 1 |
| screen | explicit | deepseek-v4.1-flash | 150 | 30.0% | +31.3 | +2.7 | 64.0% | 0 | 0 | 10 | 35 | 0 | 9 |
| screen | explicit | gpt-oss-20b | 150 | 22.0% | +2.0 | +3.3 | 27.3% | 4 | 2 | 41 | 60 | 0 | 2 |
| screen | explicit-pointers | deepseek-v4.1-flash | 150 | 40.0% | +24.7 | +4.7 | 69.3% | 0 | 0 | 9 | 27 | 0 | 10 |
| screen | explicit-pointers | gpt-oss-20b | 150 | 20.0% | +2.0 | +4.0 | 26.0% | 8 | 3 | 40 | 58 | 1 | 1 |
| screen | hybrid | deepseek-v4.1-flash | 150 | 48.7% | +23.3 | +6.0 | 78.0% | 0 | 0 | 6 | 23 | 0 | 4 |
| screen | hybrid | gpt-oss-20b | 150 | 48.0% | +6.7 | +6.0 | 60.7% | 3 | 8 | 27 | 20 | 0 | 1 |
| screen | implicit | deepseek-v4.1-flash | 150 | 61.3% | +0.0 | +4.7 | 66.0% | 0 | 0 | 20 | 31 | 0 | 0 |
| screen | implicit | gpt-oss-20b | 150 | 45.3% | +5.3 | +4.0 | 54.7% | 0 | 3 | 41 | 24 | 0 | 0 |
| screen | retriever-tool | deepseek-v4.1-flash | 150 | 56.0% | +4.7 | +6.0 | 66.7% | 0 | 0 | 11 | 38 | 0 | 1 |
| screen | retriever-tool | gpt-oss-20b | 150 | 41.3% | +4.7 | +4.7 | 50.7% | 2 | 4 | 43 | 24 | 1 | 0 |
| screen | whole-spec | deepseek-v4.1-flash | 62 | 69.4% | +0.0 | +3.2 | 72.6% | 0 | 0 | 7 | 10 | 0 | 0 |
| screen | whole-spec | gpt-oss-20b | 62 | 41.9% | +12.9 | +6.5 | 61.3% | 0 | 0 | 18 | 6 | 0 | 0 |

How the repair parser read each final reply:

| model | as sent | closed | closer inserted | extracted | no reply | prose only | quoted | unparseable |
|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash | 1525 | 0 | 1 | 384 | 0 | 0 | 0 | 0 |
| gemma-4-31b-it | 865 | 0 | 17 | 5 | 0 | 11 | 0 | 2 |
| gpt-oss-20b | 1455 | 126 | 137 | 8 | 4 | 21 | 64 | 47 |

The hybrid converge follow-up is complete at commit `8cea3e5a39601cf1677e6aaf674dfba86e161866`: 600 rows, cost log USD 0.3890 under its cap USD 1.00; balance USD 13.3262 before and USD 12.9372 after.

| stage | gemma-4-31b-it billed to the user's own Crusoe key, USD |
|---|---|
| converge | 0.6592 |

gemma-4-31b-it ran on the user's own Crusoe key through OpenRouter (BYOK): USD 0.6592 billed there, outside the cost log and the balance, which log those calls at USD 0. The figure is OpenRouter's byok_usage for the API key read after the follow-up (USD 1.32925780) less its reading after the run (USD 0.67008820); it equals the follow-up's gemma tokens at Crusoe's list price (USD 0.14 and 0.40 per million prompt and output tokens) to within USD 0.00000000. Its split over the stages is each row's tokens at Crusoe's listed price, scaled to that figure.

The pre-registered rules on the second reading's grades. Its converge rule compares the second reading's lead and runner-up on converge's tasks with no minified challenger and no A/A floor of their own (the minified question and the floor are the first reading's: Addendum 11).

- Screen lead: `hybrid` (primary success pooled over both screen models: hybrid 69.3%, implicit 60.3%, retriever-tool 58.7%, card+tools 48.3%, explicit 45.7%).
- Eliminated (clearly worse than the lead on both screen models): explicit, retriever-tool.
- Runner-up: `implicit`.

Screen: each cell against the lead, paired by task, Holm-corrected within one model. The `all` rows decide; the per-style rows are reported beside them.

| style | model | contrast | tasks | difference, points | 95% interval | p | outcome |
|---|---|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | `card+tools` - `hybrid` | 150 | -6.0 | [-13.3, +1.3] | 0.2992 | unresolved |
| all | deepseek-v4.1-flash | `explicit` - `hybrid` | 150 | -14.0 | [-21.3, -6.7] | 0.0025 | clearly worse |
| all | deepseek-v4.1-flash | `implicit` - `hybrid` | 150 | -12.0 | [-19.3, -5.3] | 0.0084 | clearly worse |
| all | deepseek-v4.1-flash | `retriever-tool` - `hybrid` | 150 | -11.3 | [-18.7, -4.7] | 0.0100 | clearly worse |
| all | deepseek-v4.1-flash | `whole-spec` - `hybrid` | 62 | -8.1 | [-17.7, +1.6] | 0.2992 | unresolved |
| all | gpt-oss-20b | `card+tools` - `hybrid` | 150 | -36.0 | [-44.7, -27.3] | 0.0000 | clearly worse |
| all | gpt-oss-20b | `explicit` - `hybrid` | 150 | -33.3 | [-42.0, -24.7] | 0.0000 | clearly worse |
| all | gpt-oss-20b | `implicit` - `hybrid` | 150 | -6.0 | [-12.0, +0.0] | 0.1536 | unresolved |
| all | gpt-oss-20b | `retriever-tool` - `hybrid` | 150 | -10.0 | [-17.3, -2.7] | 0.0406 | clearly worse |
| all | gpt-oss-20b | `whole-spec` - `hybrid` | 62 | -12.9 | [-25.8, -1.6] | 0.1536 | unresolved |
| llm | deepseek-v4.1-flash | `card+tools` - `hybrid` | 67 | -7.5 | [-19.4, +3.0] | 0.8005 | unresolved |
| llm | deepseek-v4.1-flash | `explicit` - `hybrid` | 67 | -23.9 | [-35.8, -11.9] | 0.0020 | clearly worse |
| llm | deepseek-v4.1-flash | `implicit` - `hybrid` | 67 | -7.5 | [-17.9, +3.0] | 0.8005 | unresolved |
| llm | deepseek-v4.1-flash | `retriever-tool` - `hybrid` | 67 | -10.4 | [-19.4, -1.5] | 0.2617 | unresolved |
| llm | deepseek-v4.1-flash | `whole-spec` - `hybrid` | 19 | +0.0 | [-15.8, +15.8] | 1.0000 | unresolved |
| llm | gpt-oss-20b | `card+tools` - `hybrid` | 67 | -31.3 | [-44.8, -17.9] | 0.0002 | clearly worse |
| llm | gpt-oss-20b | `explicit` - `hybrid` | 67 | -29.9 | [-43.3, -16.4] | 0.0007 | clearly worse |
| llm | gpt-oss-20b | `implicit` - `hybrid` | 67 | -1.5 | [-10.4, +7.5] | 1.0000 | unresolved |
| llm | gpt-oss-20b | `retriever-tool` - `hybrid` | 67 | -3.0 | [-13.4, +7.5] | 1.0000 | unresolved |
| llm | gpt-oss-20b | `whole-spec` - `hybrid` | 19 | -10.5 | [-36.8, +15.8] | 1.0000 | unresolved |
| human | deepseek-v4.1-flash | `card+tools` - `hybrid` | 83 | -4.8 | [-14.5, +4.8] | 0.6035 | unresolved |
| human | deepseek-v4.1-flash | `explicit` - `hybrid` | 83 | -6.0 | [-14.5, +2.4] | 0.6035 | unresolved |
| human | deepseek-v4.1-flash | `implicit` - `hybrid` | 83 | -15.7 | [-25.3, -6.0] | 0.0221 | clearly worse |
| human | deepseek-v4.1-flash | `retriever-tool` - `hybrid` | 83 | -12.0 | [-21.7, -2.4] | 0.1656 | unresolved |
| human | deepseek-v4.1-flash | `whole-spec` - `hybrid` | 43 | -11.6 | [-23.3, +0.0] | 0.3750 | unresolved |
| human | gpt-oss-20b | `card+tools` - `hybrid` | 83 | -39.8 | [-51.8, -27.7] | 0.0000 | clearly worse |
| human | gpt-oss-20b | `explicit` - `hybrid` | 83 | -36.1 | [-47.0, -25.3] | 0.0000 | clearly worse |
| human | gpt-oss-20b | `implicit` - `hybrid` | 83 | -9.6 | [-18.1, -2.4] | 0.0771 | unresolved |
| human | gpt-oss-20b | `retriever-tool` - `hybrid` | 83 | -15.7 | [-26.5, -6.0] | 0.0216 | clearly worse |
| human | gpt-oss-20b | `whole-spec` - `hybrid` | 43 | -14.0 | [-27.9, +0.0] | 0.1094 | unresolved |

explicit-pointers against explicit (reported, decides nothing):

| style | model | contrast | tasks | difference, points | 95% interval | p | outcome | tokens per task: pointers / explicit |
|---|---|---|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | `explicit-pointers` - `explicit` | 150 | +5.3 | [-3.3, +14.0] | 0.2800 | unresolved | 12163 / 12455 |
| all | gpt-oss-20b | `explicit-pointers` - `explicit` | 150 | -1.3 | [-5.3, +2.0] | 0.7266 | unresolved | 3221 / 3666 |
| llm | deepseek-v4.1-flash | `explicit-pointers` - `explicit` | 67 | +11.9 | [-1.5, +25.4] | 0.1338 | unresolved | 8613 / 10120 |
| llm | gpt-oss-20b | `explicit-pointers` - `explicit` | 67 | +0.0 | [-4.5, +4.5] | 1.0000 | unresolved | 3344 / 3369 |
| human | deepseek-v4.1-flash | `explicit-pointers` - `explicit` | 83 | +0.0 | [-10.8, +10.8] | 1.0000 | unresolved | 15028 / 14340 |
| human | gpt-oss-20b | `explicit-pointers` - `explicit` | 83 | -2.4 | [-8.4, +3.6] | 0.6875 | unresolved | 3122 / 3906 |

- Default configuration: `hybrid`; serialisation unquoted stands
- Second configuration for small models: none.
- W-GURU ranking: `implicit`, `hybrid`; out (clearly worse than the anchor): none.
- W-BIG veto: triggered, implicit is clearly worse on W-BIG than hybrid.

Converge on W-GURU: minified and the runner-up against the anchor, paired by task, Holm-corrected within one model.

| style | model | contrast | tasks | difference, points | 95% interval | p | outcome |
|---|---|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | `implicit` - `hybrid` | 100 | -1.0 | [-9.0, +6.0] | 1.0000 | unresolved |
| all | gemma-4-31b-it | `implicit` - `hybrid` | 100 | +4.0 | [-2.0, +10.0] | 0.3438 | unresolved |
| all | gpt-oss-20b | `implicit` - `hybrid` | 100 | -10.0 | [-18.0, -2.0] | 0.0309 | clearly worse |
| llm | deepseek-v4.1-flash | `implicit` - `hybrid` | 35 | +2.9 | [-5.7, +11.4] | 1.0000 | unresolved |
| llm | gemma-4-31b-it | `implicit` - `hybrid` | 35 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| llm | gpt-oss-20b | `implicit` - `hybrid` | 35 | -5.7 | [-20.0, +8.6] | 0.6875 | unresolved |
| human | deepseek-v4.1-flash | `implicit` - `hybrid` | 65 | -3.1 | [-13.8, +7.7] | 0.7744 | unresolved |
| human | gemma-4-31b-it | `implicit` - `hybrid` | 65 | +6.2 | [-3.1, +15.4] | 0.3438 | unresolved |
| human | gpt-oss-20b | `implicit` - `hybrid` | 65 | -12.3 | [-23.1, -3.1] | 0.0386 | clearly worse |

W-BIG veto: the chosen-before-veto configuration against each other candidate.

| style | model | contrast | tasks | difference, points | 95% interval | p | outcome |
|---|---|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | `implicit` - `hybrid` | 100 | -13.0 | [-22.0, -4.0] | 0.0072 | clearly worse |
| all | gemma-4-31b-it | `implicit` - `hybrid` | 100 | +2.0 | [-4.0, +8.0] | 0.7539 | unresolved |
| llm | deepseek-v4.1-flash | `implicit` - `hybrid` | 50 | -6.0 | [-16.0, +2.0] | 0.3750 | unresolved |
| llm | gemma-4-31b-it | `implicit` - `hybrid` | 50 | +0.0 | [-6.0, +6.0] | 1.0000 | unresolved |
| human | deepseek-v4.1-flash | `implicit` - `hybrid` | 50 | -20.0 | [-34.0, -6.0] | 0.0213 | clearly worse |
| human | gemma-4-31b-it | `implicit` - `hybrid` | 50 | +4.0 | [-8.0, +16.0] | 0.7266 | unresolved |

Small-model rule on W-GURU: the final configuration against each other candidate.

| style | model | contrast | tasks | difference, points | 95% interval | p | outcome |
|---|---|---|---|---|---|---|---|
| all | deepseek-v4.1-flash | `hybrid` - `implicit` | 100 | +1.0 | [-7.0, +9.0] | 1.0000 | unresolved |
| all | gemma-4-31b-it | `hybrid` - `implicit` | 100 | -4.0 | [-10.0, +2.0] | 0.3438 | unresolved |
| all | gpt-oss-20b | `hybrid` - `implicit` | 100 | +10.0 | [+2.0, +18.0] | 0.0309 | clearly better |
| llm | deepseek-v4.1-flash | `hybrid` - `implicit` | 35 | -2.9 | [-11.4, +5.7] | 1.0000 | unresolved |
| llm | gemma-4-31b-it | `hybrid` - `implicit` | 35 | +0.0 | [+0.0, +0.0] | 1.0000 | equivalent |
| llm | gpt-oss-20b | `hybrid` - `implicit` | 35 | +5.7 | [-8.6, +20.0] | 0.6875 | unresolved |
| human | deepseek-v4.1-flash | `hybrid` - `implicit` | 65 | +3.1 | [-7.7, +13.8] | 0.7744 | unresolved |
| human | gemma-4-31b-it | `hybrid` - `implicit` | 65 | -6.2 | [-15.4, +3.1] | 0.3438 | unresolved |
| human | gpt-oss-20b | `hybrid` - `implicit` | 65 | +12.3 | [+3.1, +21.5] | 0.0386 | clearly better |

A/A floor: the anchor repeated on its own tasks. A contrast inside it is not an effect. Never a candidate.

None.

## Diagnostic re-runs (Addendum 11, counted nowhere)

Addendum 11's diagnostic re-runs, in results_reruns/: R1 the two screen replies that stopped at max_tokens 4,096, their tasks replayed from the run's own replies and the cut reply sent again at 16,384; R2 the two screen tasks whose tool call the provider rejected, replayed the same way and the rejected call sent again unchanged; R3 the posterity rows its wall clock cut. They decide nothing and no table above counts them.

| re-run | stage | cell | model | task | in the run | re-run (strict grade) | output tokens |
|---|---|---|---|---|---|---|---|
| R1 | screen | implicit | gpt-oss-20b | guru-71-03 | plan, failure | plan, failure | 3076 |
| R2 | screen | retriever-tool | gpt-oss-20b | guru-77-03 | no plan, failure | no plan, rejected, failure | 0 |
| R2 | screen | explicit-pointers | gpt-oss-20b | guru-13-03 | no plan, failure | plan, failure | 616 |
| R1 | screen | hybrid | gpt-oss-20b | guru-14-03 | plan, failure | plan, success | 4360 |
| R3 | posterity | implicit | deepseek-v4.1-flash | big-stripe-057 | no row | plan, failure | 131 |
| R3 | posterity | implicit | deepseek-v4.1-flash | big-stripe-015 | no row | plan, failure | 53 |

Cost log USD 0.0041 under the re-runs' own cap USD 0.04.

Edit: `json-rag -> jsonrag for consistency` (in row_resets.json)
