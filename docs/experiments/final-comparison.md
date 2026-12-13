# Final comparison: does jsonrag beat what you would build yourself?

Phase 4, December 2026. Record: [`experiments/phase_4/final-comparison/`](../../experiments/phase_4/final-comparison/) (the verdict is
[`VERDICT.md`](../../experiments/phase_4/final-comparison/VERDICT.md), every table is in
[`report.md`](../../experiments/phase_4/final-comparison/report.md)).

## Question

Does jsonrag, tuned by the same rule as a standard retrieval pipeline, let a model answer more questions about a JSON document correctly than that pipeline does?

## Design

Six formats, two answering models (DeepSeek V4.1 Flash and gpt-oss-20b) and seven columns: standard default, standard tuned, jsonrag default, jsonrag tuned, jsonrag tuned with tools, a jq agent and the whole document. Both sides were tuned on the tuning set by the retrieval every-field score at 8,000 tokens; each reply was graded by a script and by a judge model.

## Result

| format | jsonrag tuned with tools right | jsonrag tuned with tools tokens per answer | standard tuned right | standard tuned tokens per answer | standard default right | standard default tokens per answer |
|---|---|---|---|---|---|---|
| openapi-small | [60.3%](../../experiments/phase_4/final-comparison/report.md) | 15.9k | [58.7%](../../experiments/phase_4/final-comparison/report.md) | 7.8k | [52.4%](../../experiments/phase_4/final-comparison/report.md) | 7.8k |
| openapi-large | [53.8%](../../experiments/phase_4/final-comparison/report.md) | 24.5k | [31.8%](../../experiments/phase_4/final-comparison/report.md) | 8.3k | [29.5%](../../experiments/phase_4/final-comparison/report.md) | 8.3k |
| crd | [69.8%](../../experiments/phase_4/final-comparison/report.md) | 15.9k | [61.3%](../../experiments/phase_4/final-comparison/report.md) | 7.3k | [54.7%](../../experiments/phase_4/final-comparison/report.md) | 7.4k |
| cyclonedx | [72.3%](../../experiments/phase_4/final-comparison/report.md) | 22.8k | [67.0%](../../experiments/phase_4/final-comparison/report.md) | 8.4k | [28.6%](../../experiments/phase_4/final-comparison/report.md) | 8.4k |
| fhir | [32.7%](../../experiments/phase_4/final-comparison/report.md) | 82.2k | [29.3%](../../experiments/phase_4/final-comparison/report.md) | 8.2k | [31.3%](../../experiments/phase_4/final-comparison/report.md) | 8.1k |
| geojson | [76.9%](../../experiments/phase_4/final-comparison/report.md) | 16.5k | [58.7%](../../experiments/phase_4/final-comparison/report.md) | 8.2k | [52.9%](../../experiments/phase_4/final-comparison/report.md) | 8.1k |

The table is the script grade, averaged over the two models. A judge model graded the same replies: over all 365 questions jsonrag
tuned with tools was right on 68.1 percent, standard tuned on 57.9 and standard default on 46.7. The lead over standard tuned is
10.1 points (95 percent interval 6.0 to 14.4), and the same size on the 167 questions an earlier pilot run had not used. It is
largest on counting and listing questions (46.1 percent against 22.1) and on large OpenAPI descriptions (72.7 against 47.0).

Without tools the two tuned sides tie: jsonrag tuned 59.2 percent, standard tuned 57.9 (interval of the gap -3.0 to +5.5). With no
tuning and no tools jsonrag was right on 58.1 percent, 11.4 points above standard default.

The tools take about four times the tokens and 2.6 times the cost per answer. Without them jsonrag lost on FHIR, 25.3 percent
against 40.7. The jq agent, a reference point that needs a terminal-style setup with the whole document on the machine, scored
67.5 percent.

## What it changed

Nothing in the product's defaults: the agent preset stays the retrieved context plus tools, which this run is the first to measure on
what ships and beyond OpenAPI. It narrows the claim: against a pipeline that has been tuned, the gain is the tools', not the
retrieval's. The run used the evaluation package's own tool loop, not the LangChain or MCP integration.
