# Final comparison, run 1: verdict

Run at commit `e3f8c1b3478d26d11c48cb3ec5271cdbe3de9d27`, 11 to 13 December 2026. Every table is in [report.md](report.md). The
gaps, their intervals and the agreement of the two grades are printed by [recompute.py](recompute.py) from the rows in
`results/held-out/`. Intervals are 95% and drawn by document, because questions on one document are alike. Figures are the judge
model's grade unless the script grade is named.

## Decision

**jsonrag with its tools beats a standard retrieval pipeline tuned by the same rule. Without its tools it ties with it over all six
formats.**

- The rule was fixed in code before the run (`WINS_NEEDED` in `eval/src/jsonrag_eval/rerun_report.py` at the run's commit): script
  grade, mean of the two models, ahead on at least 3 of 6 formats. jsonrag tuned with tools is ahead on 6 of 6. Two are thin, OpenAPI
  small by 1.6 points and FHIR by 3.3.
- Over all 365 questions 68.1% of its answers were right, against 57.9% for standard tuned: +10.1 points, interval +3.8 to +15.1. The
  script grade gives +9.6, +4.1 to +14.4.
- Retrieval alone ties: jsonrag tuned is 1.2 points above standard tuned, interval -3.9 to +4.9.
- Untuned against untuned, with no tools, jsonrag is 11.4 points ahead (58.1% against 46.7%), interval +3.0 to +19.2. It is ahead
  on every format but FHIR, where it loses, 25.3% against 33.3%.

## The four formats both sides were tuned on

OpenAPI small and large, Kubernetes CRDs and CycloneDX had a tuning score, so each side was tuned on them; which formats those are was
fixed before the run. On FHIR and GeoJSON each side used a setting chosen elsewhere. Reporting the four apart was decided after the
results were seen. They are 238 questions on 41 documents.

| against | gap, points | interval |
|---|---|---|
| jsonrag tuned with tools, over standard tuned (73.3% against 62.6%) | +10.7 | +4.0 to +17.1 |
| jsonrag tuned, over standard tuned (68.5% against 62.6%) | +5.9 | +1.4 to +10.5 |
| jsonrag default, over standard default (66.8% against 49.6%) | +17.2 | +7.7 to +27.0 |
| jsonrag tuned with tools, over the jq agent (73.3% against 67.9%) | +5.5 | +1.0 to +10.7 |

So the tie over six formats is a lead on these four and a loss on FHIR. The lead does not hold for every format the package ships a class
for: FHIR has one (`FHIRR4Retriever`), and over the five formats with a class (all but GeoJSON, which was read through a mapping derived
from its schema) jsonrag tuned is 0.8 points ahead, interval -4.8 to +5.0, a tie. With tools it is 8.6 ahead there, +2.3 to +14.3.

## Figures

"New" questions are the 167 the pilot never used; all 75 FHIR questions are among them. Tokens and cost are per answer, over answers
for which a call was made.

| column | all 365 | pilot's 198 | new 167 | DeepSeek V4.1 Flash | gpt-oss-20b | tokens | USD |
|---|---|---|---|---|---|---|---|
| jsonrag tuned with tools | 68.1% | 73.7% | 61.4% | 76.4% | 59.7% | 31.9k | 0.0033 |
| jq agent (reference) | 67.5% | 74.0% | 59.9% | 85.5% | 49.6% | 11.4k | 0.0010 |
| jsonrag tuned | 59.2% | 67.4% | 49.4% | 60.3% | 58.1% | 8.1k | 0.0012 |
| jsonrag default | 58.1% | 65.9% | 48.8% | 60.3% | 55.9% | 8.1k | 0.0012 |
| standard tuned | 57.9% | 63.9% | 50.9% | 62.2% | 53.7% | 8.1k | 0.0013 |
| standard default | 46.7% | 51.8% | 40.7% | 52.3% | 41.1% | 8.0k | 0.0013 |
| whole document | 34.8% | 46.2% | 21.3% | 37.5% | 32.1% | 22.5k | 0.0022 |

jsonrag's tuned setting differs from its default on two formats only, OpenAPI small and CRD, which is why the two rows are close. The
whole document fitted the window on no question of OpenAPI large, CycloneDX or FHIR, and those answers count as wrong.

## Where the gain comes from

- **Counting and listing.** With tools, 46.1% right against 22.1% for standard tuned, the largest gap of the five kinds. Joins follow,
  71.0% against 60.5%.
- **Large OpenAPI descriptions.** 72.7% against 47.0%, the largest gap of the six formats.
- **The stronger model.** DeepSeek gains 14.2 points over standard tuned. gpt-oss-20b gains 6.0, interval -0.3 to +11.7, and the tools
  add only 1.6 points to jsonrag tuned there.

## Where jsonrag loses

- **FHIR without tools.** 25.3% against 40.7%. The product refuses two patients just over its limit of 13,524 units (13,640 and
  14,140), which is 6 of the 75 questions, but that is not the cause: without them it is 27.5% against 41.3%. The loss is largest on
  finding a resource, 20.0% against 56.7%. Its cause has not been traced.
- **Small documents that can be pasted whole.** On GeoJSON the whole document got 89.4% right, above jsonrag with tools at 80.8%, for
  about the same tokens. On OpenAPI small the two are level, 73.8% against 75.4%.
- **Tokens and cost.** The tools take about four times the tokens and 2.6 times the cost per answer of standard tuned; on FHIR about
  ten times the tokens.
- **GeoJSON retrieval.** The setting in use held everything the answer needs on 65.3% of questions, against 87.8% for standard tuned's.
- **The jq agent.** Over six formats it ties with jsonrag with tools (+0.5 points, interval -4.8 to +6.1) at under a third of the cost.
  It leads by 9.0 points on DeepSeek and trails by 10.1 on gpt-oss-20b.

## What the jq agent is

A reference point. It works in a terminal-style setup: a copy of the whole document sits on the machine, and the model runs jq and
grep over it and reads its lines. Many deployed agents, a chat assistant or an MCP client among them, have neither a shell nor the
file. An agent that has both, on one document, should consider jq first.

## Limits

- **Few documents behind some formats.** All 52 GeoJSON questions are on one file, CycloneDX's 56 are on two and OpenAPI large's 66 on
  three. CRD has 10 documents, OpenAPI small 26 and FHIR 40. A figure for GeoJSON, CycloneDX or OpenAPI large is about those files
  more than about the format.
- **Reused questions.** 198 of the 365 had been used by the pilot run, whose failures led to the fixes measured here, so they are not
  fully held out. On the 167 new ones the lead with tools is 10.5 points, interval +2.3 to +17.7; without tools there is none (-1.5,
  -8.5 to +4.7).
- **Tuning.** Both sides were tuned on retrieval, not on answers. FHIR had no retrieval score and GeoJSON no tuning set, so each side
  used there the setting it had chosen most often elsewhere: 3 of 4 formats for the standard pipeline, 2 of 4 for jsonrag.
- **The harness.** The retriever and tools are the product's, run in the evaluation package's own loop, not through the LangChain or
  MCP integration.
- **The grading.** One judge model (Qwen3.7 Flash) graded every reply. It agrees with the script grade on 88.6% of them.
- One run, two small answering models.

## Checks, changes and spend

Check 1 (retrieval) passed on 2 of 4 formats, the least it allowed, one of them a tie. Check 2 (dry run) passed on 4 of 5, needing 3.
The changes made after the first data arrived are in the report's last table. Two matter here: two questions that shared an id with
others were answered after the main run, at the same commit; and the spend cap was raised from USD 6.00 to USD 8.00 before the first
paid call. Spend: USD 7.54 (`results/cost_log.tsv`), of which 0.09 is the two late questions, so the manifest says 7.45.

## What follows

The agent preset stays the retrieved Context plus tools. One claim is supported over all six
formats: "jsonrag with tools beats a tuned pipeline". "So does its retrieval alone" is supported only on OpenAPI, Kubernetes CRDs and
CycloneDX, not on FHIR.
