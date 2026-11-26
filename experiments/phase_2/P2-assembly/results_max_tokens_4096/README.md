# Stage 2b's truncated replies at max_tokens 4096

Asked for by the user on 2026-11-23 after the recorded run at 43e994b completed (Addendum 15). The 41 stage 2b rows
whose reply stopped at max_tokens 1,024 (`finish_reason` length) were sent again with every other part of the request
unchanged: before sending, each rebuilt request was matched exactly against the run's own cached request at 1,024.
Sent by `scripts/rerun_truncated.py` (`--check` repeats the request match and sends nothing); cached in `response_cache.jsonl.gz` (one line per cached reply, its id the cache key), cost-logged in `costs.tsv` (35 calls sent, USD
0.0406; 6 rows share a request with another row), graded with the run's grader into `rows.jsonl`. No row of
`results/` changed and no decision reads these rows.

| task | model | rows | valid at 1,024 | valid at 4,096 | stopped on their own |
|---|---|---|---|---|---|
| guru-09-01 | deepseek-v4.1-flash | 7 | 0 | 7 | 7 |
| guru-09-01 | gemma-4-31b-it | 7 | 0 | 7 | 7 |
| guru-09-01 | gpt-oss-20b | 6 | 0 | 2 | 6 |
| guru-09-04 | deepseek-v4.1-flash | 7 | 0 | 7 | 7 |
| guru-09-04 | gemma-4-31b-it | 7 | 0 | 7 | 7 |
| guru-09-04 | gpt-oss-20b | 6 | 0 | 0 | 6 |
| guru-22-02 | gpt-oss-20b | 1 | 0 | 0 | 0 |

- guru-09-01 and guru-09-04 carry a long base64 example that the models copy verbatim; at 4,096 they finish at about
  2,470 to 2,540 output tokens. On DeepSeek and Gemma every truncated row becomes valid, in every cell and the A/A
  repeat alike, so those models' paired contrasts against the anchor are unchanged.
- gpt-oss-20b finishes these replies but most are still invalid (a malformed request shape, not a cut-off).
- guru-22-02 on gpt-oss-20b is a repetition loop (`8f8f…`) that reaches 4,096 too.
