# jsonrag

[![Tests](https://github.com/EpichilFire3/jsonrag/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/EpichilFire3/jsonrag/actions/workflows/tests.yml)

Retrieval for large JSON and YAML documents with a fixed schema, such as OpenAPI descriptions and software bills of materials. The figures are also on the [site](https://epichilfire3.github.io/jsonrag/).

[![Watch the film: jsonrag in 85 seconds](site/media/poster.jpg)](https://epichilfire3.github.io/jsonrag/#film)

[Watch the film](https://epichilfire3.github.io/jsonrag/#film): the findings in 85 seconds, with captions.

## What it does

Cut at fixed lengths, an OpenAPI description gives a model half an operation and none of the schema it refers to. `jsonrag`
reads a document through its schema instead: it validates it against the format's metaschema, cuts it into the units the format names (an operation, a component), addresses each by a JSON Pointer, ranks them by meaning and by words, and returns the best that fit a token budget after a short description of the whole document. Agents reach it through a LangChain integration or an MCP server, and a saved build loads in seconds.

With its retrieval and tools, a model answered 68.1% of 365 questions right (judge model's grade), against 57.9% for a standard text-splitting pipeline
tuned the same way ([results](#final-comparison)).

## A short example

Download Stripe's OpenAPI description (a pinned commit), install `jsonrag` (Python 3.12 to 3.14) and fetch the format schemas once:

```
curl -L -o stripe.json https://raw.githubusercontent.com/stripe/openapi/6360907ca278d6aecff118df90167e94aaba1437/openapi/spec3.json
pip install "jsonrag @ git+https://github.com/EpichilFire3/jsonrag.git"
python -m jsonrag.download_metaschemas
```

```python
from pathlib import Path

from jsonrag import OpenAPI30Retriever

retriever = OpenAPI30Retriever(Path("stripe.json"))  # build once, at start-up
print(retriever.retrieve("refund a charge").text)  # the prompt text
```

The first build downloads the embedding model (`BAAI/bge-base-en-v1.5`, MIT licence, about 416 MiB) and embeds the units on your
CPU: 306.7 s for Stripe's description (measured 2026-12-02), 84.1 s with cached vectors (2026-12-04).

[Usage](docs/USAGE.md) covers the LangChain integration, the MCP server and the tests (`uv run pytest -n auto`; the real-data tier is opt-in). Not affiliated with or endorsed by LangChain, Inc.

<!-- final-comparison:start -->
## Final comparison

[![Right-answer rate where structure matters, by format](experiments/phase_4/final-comparison/headline.svg)](experiments/phase_4/final-comparison/report.md#headline)

| format | jsonrag + tools | tokens | standard tuned | tokens | standard default | tokens |
|---|---|---|---|---|---|---|
| openapi-small | [60.3%](experiments/phase_4/final-comparison/report.md#headline) | 15.9k | [58.7%](experiments/phase_4/final-comparison/report.md#headline) | 7.8k | [52.4%](experiments/phase_4/final-comparison/report.md#headline) | 7.8k |
| openapi-large | [53.8%](experiments/phase_4/final-comparison/report.md#headline) | 24.5k | [31.8%](experiments/phase_4/final-comparison/report.md#headline) | 8.3k | [29.5%](experiments/phase_4/final-comparison/report.md#headline) | 8.3k |
| crd | [69.8%](experiments/phase_4/final-comparison/report.md#headline) | 15.9k | [61.3%](experiments/phase_4/final-comparison/report.md#headline) | 7.3k | [54.7%](experiments/phase_4/final-comparison/report.md#headline) | 7.4k |
| cyclonedx | [72.3%](experiments/phase_4/final-comparison/report.md#headline) | 22.8k | [67.0%](experiments/phase_4/final-comparison/report.md#headline) | 8.4k | [28.6%](experiments/phase_4/final-comparison/report.md#headline) | 8.4k |
| fhir | [32.7%](experiments/phase_4/final-comparison/report.md#headline) | 82.2k | [29.3%](experiments/phase_4/final-comparison/report.md#headline) | 8.2k | [31.3%](experiments/phase_4/final-comparison/report.md#headline) | 8.1k |
| geojson | [76.9%](experiments/phase_4/final-comparison/report.md#headline) | 16.5k | [58.7%](experiments/phase_4/final-comparison/report.md#headline) | 8.2k | [52.9%](experiments/phase_4/final-comparison/report.md#headline) | 8.1k |

The full report is [here](experiments/phase_4/final-comparison/report.md).
<!-- final-comparison:end -->

The table is the script grade, the mean of DeepSeek V4.1 Flash and gpt-oss-20b ([final
comparison](docs/experiments/final-comparison.md), run 1, December 2026). The 68.1% and 57.9% are the judge model's grade of the
same replies. "Standard tuned" is a text-splitting pipeline tuned by the same rule as jsonrag, "standard default" the same
pipeline set up as most people would first do it.

- **With its tools, jsonrag beat the tuned pipeline on all six formats**: 10.1 points, 95% interval 3.8 to 15.1. The lead is 1.6
  points on small OpenAPI and 2 to 3 on FHIR, where a run this size cannot tell it from a tie.
- **198 of the 365 questions were reused from the pilot run.** On the 167 new ones the lead with tools holds (+10.5) and the lead
  without tools does not (-1.5).
- **The gain differs by model**: +14.2 points for DeepSeek, +6.0 for gpt-oss-20b.
- **Without tools**, jsonrag beats an untuned pipeline, 58.1% against 46.7% (11.4 points, 3.0 to 19.2), on every format but FHIR.
  Against the tuned pipeline it leads by 5.9 points (1.4 to 10.5) on small and large OpenAPI, Kubernetes CRDs and CycloneDX, the
  four both sides were tuned on (a split reported after the results were seen), loses by 15.3 on FHIR, and ties over all six.
- **The tools cost tokens**: two to three times as many per answer on five formats, about ten times on FHIR. **GeoJSON has no
  shipped class**, so it was read through a mapping derived from its schema.
- **A jq agent\* ties with it** over all six, 67.5% against 68.1%, at under a third of the cost.

\* An agent in a terminal, not one embedded in an application: it runs jq and grep over the whole file on disk. It is a reference
point, not part of jsonrag.

The [verdict](experiments/phase_4/final-comparison/VERDICT.md) says where jsonrag loses and what the run does not show.

The [findings log](docs/FINDINGS.md) lists the 20 results that went against expectation, this run's and the research phases'.

## One measured result from the research phase

The agent experiment, [P3](docs/experiments/p3-agent.md) ([experiments index](docs/experiments/README.md)), asked
whether a model with tools beats one given the best retrieved parts once. It ran in
November and December 2026 on 200 tasks frozen beforehand, 100 on 70 public API descriptions and 100 on Stripe's, GitHub's and
Kubernetes's, with 8 tool calls at most. A strict reading of the final reply, a plan of requests, and a reading after a parser
repairs broken JSON gave different answers, so both are shown. The parser and two grader fixes came after the results; only the strict reading was pre-registered.

| model | `implicit` (context, no tools), strict / repaired | `hybrid` (context and tools), strict / repaired |
|---|---|---|
| DeepSeek V4.1 Flash | 59.0% / 66.0% | 42.0% / 73.0% |
| Gemma 4 31B | 59.0% / 65.0% | 55.0% / 62.0% |
| gpt-oss-20b | 42.5% / 55.0% | 40.5% / 59.0% |

Read strictly, injecting the context won. With the repair parser the tool-using agent led on DeepSeek and gpt-oss-20b and trailed
on Gemma: the reading of the reply, not the retrieval, decided the winner. Hybrid's rows come from a follow-up run ([record](experiments/phase_3/P3-agent/)).

These are not scores of what ships. P3 used its own tool-call loop, another hint wording, text-embedding-3-large vectors instead of
the local bge-base, OpenAPI only, and the reply key `requests`; the middleware's default limit is 15 tool calls, not 8. A smoke run on 2026-12-15 with the free model `nvidia/nemotron-3-ultra-550b-a55b:free` on the Apache Airflow API description worked through both the LangChain integration and the MCP server: the model called the tools and used their answers ([note](docs/integration-smoke.md)). Five questions on one document check that the plumbing works and are no measure of accuracy.

## Other formats

Classes ship for OpenAPI 3.0, 3.1, Swagger 2.0, Postman, CycloneDX, SARIF, Kubernetes CRDs and FHIR ([usage](docs/USAGE.md)). Another format needs a mapping, which the derive command drafts ([adapter guide](docs/ADAPTERS.md)). The [transfer report](docs/research/generalization/transfer-report.md) tested how far that carries, with each rule fixed beforehand:

| format | test and result |
|---|---|
| Postman Collection 2.1 | 200 queries, recall@10, derived mapping against a hand-made one; passes within 3 points. **Passed:** 0.9125 against 0.9175 on hybrid, -0.50 points |
| CycloneDX 1.5, SARIF 2.1.0, Kubernetes CRD v1 | 100 questions each, through `search`, `aggregate` and `list_values`; passes when all are right. **Passed** |
| FHIR R4 | the 2,931 questions of FHIR-AgentBench, answered by a script and checked against the benchmark; passes at 50% right. **Failed:** 18.4% (539) when first checked against the benchmark; 43.7% (1,280) after the script was extended, with the default units limit; 58.0% (1,701) with that limit raised to 60,000 |

The 50% mark is read on the run with the default limit, so FHIR failed. The script was extended after the first result, so three figures stand for the same 2,931 questions. Four formats passing and one
failing, with the final comparison, is the evidence there is. It does not support saying the retriever works on any JSON Schema
format, and this page does not say it.

## How this was built

AI coding agents wrote the code as a productivity tool, inside a process that does not let their output in unchecked. Commits carry
a `Co-Authored-By` trailer naming the model and a `Refs: #N` or `Closes: #N` naming the issue: at commit `8665824`
(2026-12-13), `git log` shows 1,675 commits, 1,423 with a `Co-Authored-By: Claude` trailer and 1,535 with `Refs: #`. An issue states what to build, its acceptance criteria and its agent author. Each ticket gets its own branch and review, and is merged into `development` with its criteria, the command that showed each and the findings. Recorded answers are never edited, and git shows each correction to a verdict; [FINDINGS.md](docs/FINDINGS.md) lists results that went against
expectation. What to build, which results to believe and what is public stay human. [One job followed from audit to merge](docs/process-example.md). [Architecture](docs/ARCHITECTURE.md) maps the code. To check all this, [give an AI assistant this prompt](https://epichilfire3.github.io/jsonrag/#review).

## Licences

| what | licence | where |
|---|---|---|
| The code (packages, scripts, tests, experiments) and the site's `app.js`, `style.css` and `favicon.svg` | MIT | [`LICENSE`](LICENSE) |
| The corpus annotations, the committed results, this README, `docs/`, and the site's page, text, film and JSON data | CC BY 4.0 | [`LICENSES/CC-BY-4.0.txt`](LICENSES/CC-BY-4.0.txt) |
| The paper drafts and the cards of the three phase 0 experiments | all rights reserved, for now | [`LICENSES/LicenseRef-Paper-Drafts.txt`](LICENSES/LicenseRef-Paper-Drafts.txt) |

[`REUSE.toml`](REUSE.toml) assigns the licences and [`NOTICE`](NOTICE) covers third-party material. The credit CC BY 4.0 asks for is
"Sahil Shah" and <https://github.com/EpichilFire3/jsonrag>.

**The paper drafts.** The reservation only keeps the paper free for a venue and guards against misuse.
Anyone who wants to quote, reuse or build on the drafts should ask, and will very likely be told yes. Short quotations are allowed
without asking, with the credit above.

## Status and contributions

`jsonrag` is at version 0.1.3, an early public release; interfaces may change. It is not on PyPI and installs from the Git address. There is no official LangChain listing. The project takes no outside contributions for
now. [Experiment summaries](docs/experiments/README.md) are one page each.
