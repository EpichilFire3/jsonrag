# jsonrag

## The gap

Some JSON and YAML documents are too large for a prompt and too structured for a text splitter: the OpenAPI description of a
payments API, a software bill of materials, a Kubernetes resource definition. Cut at fixed lengths, they lose the thing that
made them useful, the shape, and a model is handed half an operation and none of the schema it refers to.

`jsonrag` reads such a document through its schema. It validates the document against the format's metaschema, cuts it into
the units the format itself names (an operation, a request, a component), keeps every unit addressable by a JSON Pointer into
the original, and ranks them by meaning and by words. It then fits the best units into a token budget and hands back the
parts most likely to matter for a question, with a short description of the whole document first. An agent framework can use
it through a LangChain integration, a saved build that starts in seconds, or an MCP server.

If you are deciding whether this work is careful, the rest of this page is arranged for that: two results, a short example, what
it covers and where it does not, how it was built, and what it is licensed under.

<!-- final-comparison:start -->
## Final comparison

[![Right-answer rate where structure matters, by format](experiments/phase_4/final-comparison/headline.svg)](experiments/phase_4/final-comparison/report.md#headline)

| format | jsonrag tuned with tools right | jsonrag tuned with tools tokens per answer | standard tuned right | standard tuned tokens per answer | standard default right | standard default tokens per answer |
|---|---|---|---|---|---|---|
| openapi-small | [60.3%](experiments/phase_4/final-comparison/report.md#headline) | 15.9k | [58.7%](experiments/phase_4/final-comparison/report.md#headline) | 7.8k | [52.4%](experiments/phase_4/final-comparison/report.md#headline) | 7.8k |
| openapi-large | [53.8%](experiments/phase_4/final-comparison/report.md#headline) | 24.5k | [31.8%](experiments/phase_4/final-comparison/report.md#headline) | 8.3k | [29.5%](experiments/phase_4/final-comparison/report.md#headline) | 8.3k |
| crd | [69.8%](experiments/phase_4/final-comparison/report.md#headline) | 15.9k | [61.3%](experiments/phase_4/final-comparison/report.md#headline) | 7.3k | [54.7%](experiments/phase_4/final-comparison/report.md#headline) | 7.4k |
| cyclonedx | [72.3%](experiments/phase_4/final-comparison/report.md#headline) | 22.8k | [67.0%](experiments/phase_4/final-comparison/report.md#headline) | 8.4k | [28.6%](experiments/phase_4/final-comparison/report.md#headline) | 8.4k |
| fhir | [32.7%](experiments/phase_4/final-comparison/report.md#headline) | 82.2k | [29.3%](experiments/phase_4/final-comparison/report.md#headline) | 8.2k | [31.3%](experiments/phase_4/final-comparison/report.md#headline) | 8.1k |
| geojson | [76.9%](experiments/phase_4/final-comparison/report.md#headline) | 16.5k | [58.7%](experiments/phase_4/final-comparison/report.md#headline) | 8.2k | [52.9%](experiments/phase_4/final-comparison/report.md#headline) | 8.1k |

The full report is [here](experiments/phase_4/final-comparison/report.md).
<!-- final-comparison:end -->

The chart is run 1 of the [final comparison](docs/experiments/final-comparison.md), December 2026: 365 questions over six formats,
each answered by DeepSeek V4.1 Flash and gpt-oss-20b and graded by a script. "Standard tuned" is a text-splitting retrieval pipeline
tuned by the same rule as jsonrag; "standard default" is the same kind of pipeline as most people would first set it up.

- **With its tools, jsonrag was right more often than the tuned pipeline on all six formats**, narrowly on small OpenAPI and FHIR.
  A judge model, grading the same replies, marked 68.1% of its answers right against 57.9%: 10.1 points, 95% interval 3.8 to 15.1.
- **With default settings and no tools, it beats an untuned pipeline**: 58.1% right against 46.7%, 11.4 points (3.0 to 19.2), ahead on
  every format but FHIR.
- **Against the tuned pipeline, without tools, it depends on the format.** On small and large OpenAPI, Kubernetes CRDs and CycloneDX, the
  four both sides were tuned on, jsonrag leads by 5.9 points (1.4 to 10.5), a split reported after the results were seen. On FHIR it
  loses by 15.3, and over all six formats the two tie.
- **The tools cost tokens**: about four times as many per answer, because the model looks things up.

The [verdict](experiments/phase_4/final-comparison/VERDICT.md) says where the gain comes from, where jsonrag loses and what the run
does not show.

## One measured result from the research phase

The retriever was designed through recorded experiments, each kept untouched under [`experiments/`](experiments/) and
summarised on a page of its own ([index](docs/experiments/README.md)). The agent experiment,
[P3](docs/experiments/p3-agent.md), asked whether a model with tools to look up parts of an API description beats a model given
the best retrieved parts once. It ran on 200 converge tasks drawn once and frozen before the run (100 on W-GURU and 100 on W-BIG,
the two sets of API descriptions the experiment used), from November to December 2026. Success is the share of tasks whose final reply, a plan of
requests, a grader accepts, at an analysis limit of 8 tool calls. Reading a reply strictly and reading it after a parser repairs
broken JSON gave different answers, so both are shown. The repair parser and two grader fixes were written after P3's results
were seen; only the strict reading was the pre-registered rule:

| model | `implicit` (Context in the prompt, no tools), strict / repaired | `hybrid` (Context and tools), strict / repaired |
|---|---|---|
| DeepSeek V4.1 Flash | 59.0% / 66.0% | 42.0% / 73.0% |
| Gemma 4 31B | 59.0% / 65.0% | 55.0% / 62.0% |
| gpt-oss-20b | 42.5% / 55.0% | 40.5% / 59.0% |

Read strictly, injecting the context beat giving tools; read with the repair parser, the tool-using agent was ahead on two of the three
models (DeepSeek and gpt-oss-20b) and behind on Gemma. The reading of the reply, not the retrieval, decided the winner. Hybrid's rows come from a follow-up run on the same
tasks. The record is in [`experiments/phase_3/P3-agent/`](experiments/phase_3/P3-agent/).

These are P3's scores, and they are not scores of what ships here:

- P3 ran the agents in the experiment's own tool-call loop, not through the LangChain integration.
- The LangChain integration's hint names "the document" and "parts" where P3's named "the API" and "operations".
- P3's retrieval core was the multi-view dense cell on text-embedding-3-large vectors; what ships runs bge-base locally,
  with hybrid ranking by default.
- P3's scores are read at an analysis limit of 8 tool calls; the middleware's default limit is 15.
- P3 measured OpenAPI descriptions only.
- P3's scores are for request plans read with the reply key `requests`.

The final comparison above measured the product's retriever and tools, in the evaluation package's own loop. An end-to-end run
through the LangChain integration has not been made, so this page quotes no score of the integration. It quotes none for the MCP
server either.

## A short example

```python
from pathlib import Path

from langchain.agents import create_agent
from jsonrag import OpenAPI30Retriever
from jsonrag.integrations.langchain import RetrieverMiddleware

retriever = OpenAPI30Retriever(Path("stripe.json"))      # build once, at start-up
agent = create_agent("groq:openai/gpt-oss-20b", middleware=[RetrieverMiddleware(retriever)])
agent.invoke({"messages": [{"role": "user", "content": "How do I refund a charge?"}]})
```

Without LangChain, `retriever.retrieve("refund a charge").text` is the prompt text. Installation from the Git address, the
one-time download of the format schemas, the saved build and the MCP server are in the [usage documentation](docs/USAGE.md).

The LangChain integration is part of this package and is written against LangChain's public interfaces; the distribution has
no `langchain-` prefix on purpose. Not affiliated with or endorsed by LangChain,
Inc.

## What it reads

A retriever class is bound to one metaschema, and a document that is not an instance of it is refused. These classes ship:

| format | class | what was measured |
|---|---|---|
| OpenAPI 3.0, 3.1 and Swagger 2.0 | `OpenAPI30Retriever`, `OpenAPI31Retriever`, `Swagger20Retriever` | the research experiments, and the final comparison (above) |
| Postman Collection 2.1 | `Postman21Retriever` | passed (below) |
| CycloneDX 1.5 | `CycloneDX15Retriever` | passed (below), and the final comparison |
| SARIF 2.1.0 | `SARIF210Retriever` | passed (below) |
| Kubernetes CRD v1 | `KubernetesCRDV1Retriever` | passed (below), and the final comparison |
| FHIR R4 | `FHIRR4Retriever` | failed (below); in the final comparison it wins only with its tools |

A class for another format needs a mapping, which the derive command writes a first version of from the metaschema and some
sample documents ([adapter guide](docs/ADAPTERS.md)). How far that carries was tested in the
[transfer report](docs/research/generalization/transfer-report.md), with the rule fixed before each run:

| format | the test | result |
|---|---|---|
| Postman | the 200 queries of `w-pm`, recall@10, derived mapping against a hand-made one, run by `jsonrag_eval.postman_transfer`; passes within 3 points | passed: 0.9125 against 0.9175 on hybrid, -0.50 points |
| CycloneDX, SARIF, Kubernetes CRDs | 100 questions each, asked through `search`, `aggregate` and `list_values`, in `tests/retriever/test_computed_answers.py`; passes when every answer is right | passed: every answer right |
| FHIR | the 2,931 questions of FHIR-AgentBench, asked by a script (`jsonrag_eval.fhir_transfer`) and compared with the benchmark's own answers; passes at 50% right | **failed:** 18.4% (539) on the first scripted result; 43.7% (1,280) after the script was extended, with the default units limit; 58.0% (1,701) with that limit raised to 60,000 |

The 50% mark is read on the run with the default limit, so FHIR failed. The script was extended after the first result was
known, which is why three figures stand for the same 2,931 questions. FHIR was held out of the tuning entirely; the report
says, bucket by bucket, why each question was not answered right.

Four formats passing this test and one failing, with the final comparison above, is the evidence there is. It does not support saying the retriever works on any JSON
Schema format, and this page does not say it.

## How this was built

The code was written with AI coding agents as a productivity tool, inside a process that does not let their output in unchecked.
Every step of the process leaves a trace in the repository that you can read:

- **The commit trailers.** Commits carry a `Co-Authored-By` trailer naming the model that wrote them, and a `Refs: #N` or
  `Closes: #N` trailer naming the issue they belong to. On 2026-12-05, at commit `0e7d24c`, `git log` shows 1,309 commits, of
  which 1,108 carry a `Co-Authored-By: Claude` trailer and 1,203 a `Refs: #` trailer.
- **The issues.** Work is cut into tickets before it is built. A ticket states what to build, its acceptance criteria, what is
  out of scope and which spec items it covers, and opens with a line naming the agent that wrote it
  (`> *AI agent: to-tickets | spec mvp*`). Agents may also record a blocker or a divergence from the spec on a ticket, and may not
  reword it.
- **The branches and merge commits.** Each ticket is built on its own branch, reviewed against the spec and against the coding
  standards by separate reviewers, and merged into `development` by a commit whose message lists the criteria, the command that
  showed each, the reviews and what the reviewers found. `main` is promoted from `development`; nothing is committed on `main`.
- **The experiments.** Each experiment's rules are written before it runs (P3's repair parser and grader fixes were the exception, written after its results, as said above), its record is never edited afterwards, and a result
  that went against expectation is logged in [FINDINGS.md](docs/FINDINGS.md), including the ones that went against the author's
  own prior.

The part that takes judgement stays human: what to build, which results to believe, what is public and under which licence.
The agents are fast at the typing; the process (specs, tickets, reviews, recorded numbers, tests that hold the licence notices, the experiment
checksums and the figures of the reports) is what keeps that speed from becoming volume nobody checked. [Architecture](docs/ARCHITECTURE.md) is the map to the code.

## Licences

| what | licence | where |
|---|---|---|
| The code: the `jsonrag` package, the evaluation package, scripts, tests and experiment code, and the site's `app.js`, `style.css` and `favicon.svg` | MIT | [`LICENSE`](LICENSE) |
| The annotations of the evaluation corpus, the committed results, this README, the documentation under `docs/`, and the site's page, text and JSON data | CC BY 4.0 | [`LICENSES/CC-BY-4.0.txt`](LICENSES/CC-BY-4.0.txt) |
| The paper drafts and the cards of the three phase 0 experiments | all rights reserved, for now | [`LICENSES/LicenseRef-Paper-Drafts.txt`](LICENSES/LicenseRef-Paper-Drafts.txt) |

Which licence covers which directory is assigned in [`REUSE.toml`](REUSE.toml), and [`NOTICE`](NOTICE) says the rest, including
the third-party material. The credit asked for under CC BY 4.0 is "Sahil Shah" with a link to
<https://github.com/EpichilFire3/jsonrag>.

**The paper drafts.** The drafts are readable by anyone. The reservation only keeps the paper free for a venue and guards
against misuse. Anyone who wants to quote, reuse or build on the drafts should ask, and will very likely be told yes. Short
quotations are allowed without asking, with the credit above.

## Status and contributions

`jsonrag` is at version 0.1.1, a first public release: the interfaces are not stable and a later version may change them. It is
not on PyPI and installs from the Git address ([usage](docs/USAGE.md)). There is no official LangChain listing.

The project takes no outside contributions for now. The experiments are summarised one page each: [P0-embed-screen](docs/experiments/p0-embed-screen.md),
[P0-llm-screen](docs/experiments/p0-llm-screen.md), [P0-llm-frontier](docs/experiments/p0-llm-frontier.md),
[P1-retrieval](docs/experiments/p1-retrieval.md), [P1-embed-followup](docs/experiments/p1-embed-followup.md),
[P2-assembly](docs/experiments/p2-assembly.md), [P3-agent](docs/experiments/p3-agent.md) and the
[final comparison](docs/experiments/final-comparison.md).
