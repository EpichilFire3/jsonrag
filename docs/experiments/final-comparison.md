# Final comparison: does jsonrag beat a standard pipeline tuned the same way?

Phase 4, December 2026. Record: [`experiments/phase_4/final-comparison/`](../../experiments/phase_4/final-comparison/) (the verdict is
[`VERDICT.md`](../../experiments/phase_4/final-comparison/VERDICT.md), every table is in
[`report.md`](../../experiments/phase_4/final-comparison/report.md)).

## Question

Does jsonrag, tuned by the same rule as a standard text-splitting retrieval pipeline, let a model answer more questions about a JSON document correctly than that pipeline does?

## Design

Six formats, two answering models (DeepSeek V4.1 Flash and gpt-oss-20b) and seven columns: standard default, standard tuned, jsonrag default, jsonrag tuned, jsonrag tuned with tools, a jq agent and the whole document. Both sides were tuned on the tuning set by the retrieval every-field score at 8,000 tokens; each reply was graded by a script and by a judge model.

## Pilot run

The pilot run of 2026-12-07 and 08 led to a redesign. Only the standard pipeline had been tuned, the model's tools left out the
one built for counting, and the script grade asked for whole JSON objects on some OpenAPI questions, so it and the judge often
disagreed. It also showed faults in jsonrag, since fixed: a context did not say where each part sits and stopped at
10 results, and the tools refused ids that models sent. Run 1 tuned both sides by one rule, measured each at default and
tuned settings (jsonrag also with its tools), added FHIR and used 167 new questions. Every jsonrag answer in it is new; 856 answers of
three comparison columns were carried over and regraded ([#181](https://github.com/EpichilFire3/jsonrag/issues/181)).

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
10.1 points (95 percent interval, drawn by document, 3.8 to 15.1). It is largest on counting and listing questions (46.1 percent against
22.1) and on large OpenAPI descriptions (72.7 against 47.0).

Without tools the two tuned sides tie over the six formats, 59.2 percent against 57.9 (interval of the gap -3.9 to +4.9). On the four
formats both sides were tuned on, OpenAPI small and large, CRD and CycloneDX, jsonrag tuned leads by 5.9 points (1.4 to 10.5). That subset was reported
apart after the results were seen. On FHIR it loses, 25.3 percent against 40.7, for a reason not yet traced.

The tools take about four times the tokens and 2.6 times the cost per answer: two to three times the tokens on five formats and about ten times on FHIR. The tokens are a cost, not a win. 198 of the questions came from the pilot
run. On the 167 new ones the lead with tools is 10.5 points (2.3 to 17.7). The documents of the 109 CRD and CycloneDX questions are listed, with their source URLs, versions, licences and sha256, in [the source list](../../eval/corpus/crd_cyclonedx_sources.lock.json) and described in [the corpus README](../../eval/corpus/README.md#the-crd-and-cyclonedx-documents-of-the-final-comparison). All the GeoJSON questions are on one file, CycloneDX's on two
and OpenAPI large's on three. The jq agent, a reference point that needs a terminal-style setup with the whole document on the
machine, scored 67.5 percent.

Three of these results went against expectation and have entries in the [findings log](../FINDINGS.md): the jq agent's tie (F16), a
lead over an untuned pipeline that tuning mostly removes (F17), and a retrieval score that did not say which side would answer better
(F18).

## What it changed

It changed nothing in the product's defaults. The agent preset stays the retrieved context plus tools, which this run is the
first to measure on the product's own retriever and beyond OpenAPI. It sets the claim: with tools jsonrag beats a tuned
pipeline. Its retrieval alone does too on OpenAPI, CRD and CycloneDX, though not on FHIR. The run used the evaluation package's own tool loop, not the LangChain or MCP integration.
