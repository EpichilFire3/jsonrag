# Hybrid on converge's tasks (Addendum 11)

Asked for by the user on 2026-11-30 after the recorded run completed, so the second reading (repair parser and grader
fixes, Addendum 11) has a converge over its screen lead, hybrid. hybrid, unquoted, ran on converge's 200 tasks on the
three converge models (600 rows) at 8cea3e5, through the run's machinery: the free run-start checks before any paid
call, its own cost log under its own cap of USD 1.00, the run's stage limits, no pause. Sent by
`python -m p3_agent.follow_up hybrid-converge` (supervised by ~/p3-run/supervise_hybrid.sh); gemma on Crusoe at any
quantization (Addendum 11, requirement 93), deepseek on DeepInfra fp8 and gpt-oss on Groq as in the run.

- `graded_rows.jsonl`: the rows, graded by the run's grader (the first reading); `../results/second_reading.jsonl`
  holds their second reading. The first reading's decision never reads them.
- `cost_log.tsv`: USD 0.3890, equal to the OpenRouter balance's fall; `manifest.json` holds the balance either side and
  `byok`: gemma billed USD 0.6592 to the user's own Crusoe key (OpenRouter's byok_usage over the follow-up).
- `response_cache.jsonl.gz`: the 1,734 replies, one line per cached reply, its id the cache key.
- `stages/`: the step's rows, cost and seconds.

The verdict reports this follow-up in `../results/VERDICT.md` (Dual verdict; Second reading).
