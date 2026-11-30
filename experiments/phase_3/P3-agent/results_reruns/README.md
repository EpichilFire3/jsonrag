# Diagnostic re-runs R1 to R3 (Addendum 11)

Asked for by the user on 2026-11-30 "solely for understanding": they decide nothing and no table of the verdict counts
them but their own. Sent at a91915d by `python -m p3_agent.follow_up reruns`, under their own cap of USD 0.04 inside
the diagnostics budget.

- R1: the two gpt-oss screen replies that stopped at max_tokens 4,096 (implicit guru-71-03, hybrid guru-14-03). Each
  task was replayed from the run's own cached replies (the cut reply answered from the cache proves the request is the
  run's own) and the cut reply sent again at 16,384 tokens.
- R2: the two gpt-oss screen tasks whose tool call the provider rejected (retriever-tool guru-77-03,
  explicit-pointers guru-13-03), replayed the same way and the rejected call sent again unchanged.
- R3: posterity's two rows its wall clock cut (deepseek, implicit with 16k lists, big-stripe-057 and big-stripe-015).

| re-run | task | in the run | re-run |
|---|---|---|---|
| R1 | gpt-oss hybrid guru-14-03 | cut at 4,096, failure | finishes at 4,360 tokens, success |
| R1 | gpt-oss implicit guru-71-03 | cut at 4,096, failure | finishes at 3,076 tokens, failure |
| R2 | gpt-oss retriever-tool guru-77-03 | tool call rejected | rejected again |
| R2 | gpt-oss explicit-pointers guru-13-03 | tool call rejected | accepted; plan after 12 tool calls, failure |
| R3 | deepseek posterity big-stripe-057, big-stripe-015 | no row | both plans fail (posterity 27 of 50) |

- `graded_rows.jsonl`: the six rows, graded by the run's grader. `cost_log.tsv`: USD 0.0041.
- `response_cache.jsonl.gz`: the 9 replies the re-runs paid for; the run's replies seeded for the replay were removed.
