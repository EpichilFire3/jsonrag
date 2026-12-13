# Final comparison, run 1: verdict

Run at commit `e3f8c1b3478d26d11c48cb3ec5271cdbe3de9d27`, 11 to 13 December 2026. Full tables: [report.md](report.md). Every
figure below that is not in the report is printed by [recompute.py](recompute.py) from `results/held-out/rows.jsonl`.

## Decision

**jsonrag with its tools beats a standard retrieval pipeline tuned by the same rule. Without its tools it ties with it.**

- By the rule fixed before the run (script grade, mean of the two models, at least 3 of 6 formats), jsonrag tuned with tools wins on
  6 of 6 formats. Two of the six are thin: OpenAPI small by 1.6 points and FHIR by 3.3.
- Over all 365 questions a judge model graded 68.1% of its answers right, against 57.9% for standard tuned: +10.1 points, 95%
  interval +6.0 to +14.4. The script grade gives +9.6, +5.8 to +13.6.
- Retrieval alone is a tie: jsonrag tuned is 1.2 points above standard tuned, interval -3.0 to +5.5.
- Out of the box, with no tuning on either side and no tools, jsonrag is 11.4 points above the standard pipeline (58.1% against
  46.7%), interval +7.0 to +15.9, and level with the standard pipeline after tuning.

## Figures

Judge grade, share of answers right. "New" questions are the 167 the pilot never used; all 75 FHIR questions are among them. Tokens and
cost are per answer, over answers for which a call was made.

| column | all 365 | pilot's 198 | new 167 | DeepSeek V4.1 Flash | gpt-oss-20b | tokens | USD |
|---|---|---|---|---|---|---|---|
| jsonrag tuned with tools | 68.1% | 73.7% | 61.4% | 76.4% | 59.7% | 31.9k | 0.0033 |
| jq agent (reference) | 67.5% | 74.0% | 59.9% | 85.5% | 49.6% | 11.4k | 0.0010 |
| jsonrag tuned | 59.2% | 67.4% | 49.4% | 60.3% | 58.1% | 8.1k | 0.0012 |
| jsonrag default | 58.1% | 65.9% | 48.8% | 60.3% | 55.9% | 8.1k | 0.0012 |
| standard tuned | 57.9% | 63.9% | 50.9% | 62.2% | 53.7% | 8.1k | 0.0013 |
| standard default | 46.7% | 51.8% | 40.7% | 52.3% | 41.1% | 8.0k | 0.0013 |
| whole document | 34.8% | 46.2% | 21.3% | 37.5% | 32.1% | 22.5k | 0.0022 |

The whole document fitted the window on no question of OpenAPI large, CycloneDX or FHIR, and those answers count as wrong.

## Where the gain comes from

- **Counting and listing.** With tools, 46.1% right against 22.1% for standard tuned: the largest gap of the five kinds. Joins follow,
  71.0% against 60.5%. On "is it there at all" questions every retrieval column but standard default is within 4 points.
- **Large OpenAPI descriptions.** 72.7% against 47.0%, the largest gap of the six formats.
- **The stronger model.** DeepSeek gains 14.2 points over standard tuned, gpt-oss-20b 6.0. On gpt-oss-20b the tools add 1.6
  points to jsonrag tuned.

## Where jsonrag loses

- **FHIR without tools.** 25.3% against 40.7%. Six of the 75 questions sit on two patients just over the product's limit of 13,524
  units (13,640 and 14,140), which it refuses, so they count as wrong for every jsonrag column.
- **Tokens and cost.** The tools take about four times the tokens and 2.6 times the cost per answer of standard tuned; on FHIR
  about ten times the tokens.
- **GeoJSON retrieval.** The setting in use held everything the answer needs on 65.3% of questions, against 87.8% for standard
  tuned's, though the answers came out 3.8 points ahead. This is the retrieval score at 8,000 tokens, in the report.
- **The jq agent.** It ties with jsonrag with tools overall (+0.5 points, interval -3.3 to +4.4) at under a third of the cost,
  leading by 9.0 points on DeepSeek and trailing by 10.1 on gpt-oss-20b.

## What the jq agent is

A reference point. It works in a terminal-style setup: a copy of the whole document sits on the machine, and the model runs jq and
grep over it and reads its lines. Many deployed agents, a chat assistant or an MCP client among them, have neither a shell nor the
file. An agent that has both, on one document, should consider jq first.

## Limits

- 198 of the questions had been used by the pilot run, whose failures led to the fixes measured here, so they are not fully held
  out. On the 167 new ones the lead with tools is the same size, 10.5 points.
- The tuned columns were tuned on retrieval, not on answers, and FHIR and GeoJSON took the setting most other formats chose, on
  both sides.
- The tools ran in the evaluation package's own loop, not through the LangChain or MCP integration.
- One judge model (Qwen3.7 Flash) graded every reply. It agrees with the script grade on 88.6% of them.
- One run, two small answering models, six formats. The intervals resample questions, not documents, so they are somewhat narrow:
  several questions share a document.

## Checks, changes and spend

Check 1 (retrieval) passed on 2 of 4 formats, the least it allowed, one of them a tie. Check 2 (dry run) passed on 4 of 5, needing 3.
The changes made after the first data arrived are in the report's last table; two matter here. Two questions that shared an id with
others were answered after the main run, at the same commit. The spend cap was raised from USD 6.00 to USD 8.00 before the first
paid call. Spend: USD 7.54.

## What follows

The agent preset stays the retrieved Context plus tools. The claim this supports is "jsonrag with tools", not "jsonrag's retrieval",
against a pipeline that has been tuned.
