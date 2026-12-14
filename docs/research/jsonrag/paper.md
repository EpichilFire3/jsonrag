# What Matters When Agents Read Large API Specifications: An Empirical Study of Schema-Aware Retrieval over JSON and YAML

Technical report, jsonrag repository. Written 2026-12-06 and updated 2026-12-14 for the final comparison (section 6.8). Status: results of eight recorded experiments and one transfer study. The product numbers of section 4 and the generalization figures of section 7 come from the free re-measurement of 2026-12-06 at one code head ([measurements.md](measurements.md)). A figure whose run was not repeated is quoted from its earlier dated report, with that report's date and code head. The survey and reference design of 2026-11-07, which this report replaces, is kept unchanged as [survey-2026-11-07.md](survey-2026-11-07.md). Companion files: [matrix.md](matrix.md) (library and product comparison), [claims.md](claims.md) (claim ledger), both with the re-check of 2026-12-06, [experiments.md](experiments.md) (the pre-registered plan, frozen) and [measurements.md](measurements.md).

## Abstract

An agent that must act on a large API description cannot read it whole. The OpenAPI descriptions of Stripe, GitHub and Kubernetes run to 612 to 1,272 operations and 4 to 14 MB [Lock; Corpus]. We report eight recorded experiments, each with its rules written before its results, on which design choices of a schema-aware retriever change what an agent can do with such a document. Two choices decide it: what counts as one unit of retrieval, and the reference policy.

Retrieving whole operations beats schema-blind chunking by 10 to 13 points of recall@10 (+13.3 on the W-GURU decision set, +10.4 on W-BIG) [P1 verdict], and units finer than the operation retrieve worse than a generic splitter [F2]. Handing the agent a retrieved Context once beats giving it tools alone by 9 to 40 points of task success on W-BIG when replies are read strictly: in the P3 screen DeepSeek V4.1 Flash scored 57.3% against 17.3%, and gpt-oss-20b 44.0% against 34.7% [P3 verdict]. A repair parser, written after the results were seen, narrows the gap, but under the repaired reading as under the strict one tools alone are clearly worse than the best cell on both models (section 6.7). In P1 and P2, hybrid ranking with BM25, breadcrumbs, filtering first and the choice of serialisation added nothing or lowered accuracy, and filtering first contradicts the query planner of our own 2026-11-07 design [F3; F4; F5; F7]. These claims hold for OpenAPI descriptions, open models and LLM-written queries.

A final comparison tested the product on questions about documents in six formats against a standard text-splitting pipeline tuned by the same rule. With its tools jsonrag answered 68.1% of 365 questions right against 57.9% (+10.1 points, interval +3.8 to +15.1). Without tools the two tie (+1.2, interval -3.9 to +4.9), and on one format jsonrag is 15 points behind. The tools cost about four times the tokens, and a jq agent that has a shell and the raw file ties them at under a third of the cost. It is one run, with one judge model and two small answering models (section 6.8).

Generality is a secondary result with its limits stated. A derived mapping matched a hand mapping on a format the derivation was tuned on, question answering passed on three more formats with hand-edited mappings, and one held-out format fell short of its mark. Every number cites the committed file it comes from; Appendix A lists the bracketed names.

Keywords: retrieval for agents; semi-structured documents; OpenAPI; JSON Schema; pre-registered experiments; negative results.

Codes: P0 to P4 are the research phases. W-GURU, W-BIG, W-REST and W-SOC are the evaluation corpus's document sets (70 public API descriptions; Stripe, GitHub and Kubernetes; Spotify and TMDB; 275 small service descriptions). The glossary ([CONTEXT.md](../../CONTEXT.md)) and the [experiments index](../../experiments/README.md) define them. F1 and the rest are entries of [FINDINGS.md](../../FINDINGS.md). Gate 1 and Gate 2 are the author's reviews of an experiment before and after its run.

## 1. Introduction and claim

### 1.1 The primary claim

On large API descriptions (612 to 1,272 operations, 4 to 14 MB), two choices decide what an agent can do with the document: what counts as one unit, and the reference policy. The claim is three results and one scope, each reported in full in the section named.

1. **The unit** (section 6.4). Whole-operation units beat schema-blind chunking by 10 to 13 points of recall@10. On W-GURU the operation partition against LangChain's recursive JSON splitter is +13.3 (model A, the 600-query decision set, bge-small-en-v1.5) [F2]. On W-BIG the multi-view operation cell against the recursive-json cell is +10.4 over 300 queries. The two figures use different cells and query sets and are not pooled.
2. **Handing the Context over once** (section 6.7). Read strictly, an agent given a retrieved Context and no tools beats an agent given tools alone by 9 to 40 points of task success on W-BIG: DeepSeek V4.1 Flash 57.3% against 17.3% (+40.0), gpt-oss-20b 44.0% against 34.7% (+9.3), at an analysis limit of 8 tool calls on 75 tasks per model. Only the strict reading was pre-registered. A repair parser and two grader fixes came after the results were seen. Under the repaired reading the lead is `hybrid`, and tools alone are still clearly worse than it on both models. Over both workloads, a Context with no tools leads tools alone by +2.0 points on DeepSeek and +27.4 on gpt-oss-20b when repaired, against +31.3 and +23.3 when strict.
3. **What adds nothing** (sections 6.4 and 6.6). Hybrid ranking against dense alone is +0.34 points in P1's model A and -0.15 in model B, both inside the 3-point margin [F3]. A long breadcrumb against none is -0.52 and +0.02 [F4]. Filtering on structured fields before ranking costs 5.9 points in model A and 4.4 in model B [F5]. The serialisation of a rendered operation is within about 2 points on all three models, whereas leaving each reference as a bare pointer costs 24 to 53 points of factual accuracy [F7].

**Scope.** The claim is about OpenAPI descriptions. The agent arms ran open models in the experiment's own tool-call loop: DeepSeek V4.1 Flash and gpt-oss-20b in the screen, and those two with Gemma 4 31B in the converge stage. Language models wrote the queries and tasks, and no person checked them [Corpus, "How the queries were authored"]. The claim says nothing about a frontier model or queries people write. For other formats the evidence is in sections 6.8 and 7, and it is narrower. The claim rests on measurement, not on the survey of other systems, whose re-check in section 3 dates one of its statements.

**A second result, on the product.** On questions about documents in six formats, jsonrag with its tools answered 68.1% right against 57.9% for a standard pipeline tuned by the same rule (+10.1 points, interval +3.8 to +15.1) [Final verdict]. Without tools the two tie, and the +5.9 lead on the four formats both sides were tuned on was reported apart after the results were seen (section 6.8).

### 1.2 Results against expectation

The findings log records results that went against an expectation written down before the run [FINDINGS]. Three are the largest: tools alone did not help [F8]; units finer than the operation retrieved worse than a generic splitter [F2]; and filtering first, which the survey's planner [Survey §11.4] expected to be a free gain, cost 5.9 points of recall@10 in model A and 4.4 in model B and lost a gold operation in 7.3 to 8.8% of decision-set queries, against a 2% disqualification line [F5] (section 6.4). Two more concern measurement. The winner among agent designs changed with how a reply was read, and the parser was written after the results were seen [F9] (section 6.7, limitation 2). And most of jsonrag's lead over a text splitter without tools disappeared once the splitter was tuned: +11.4 points untuned, +1.2 tuned [F17] (section 6.8).

### 1.3 The problem

A description of a web API in OpenAPI is a JSON or YAML document with a fixed schema. It lists operations (a method on a path), the parameters, bodies and responses of each, and a graph of reusable component schemas that the operations reach through `$ref` references. Large descriptions do not fit a prompt. An agent that writes a request against one needs the right operation, the parts of its schemas the request depends on, and as little else as the budget allows.

Two cheap routes lose what makes the document useful. A text splitter cuts it at lengths and hands the model half an operation and none of the schema it refers to. A tool list gives the model an operation per tool and leaves it to search. Between them lies a design space: the unit, the embedded text, the ranking, narrowing by structured fields, how references are written into the prompt and in which serialisation, and whether the model is handed the text or pulls it through tools. The 2026-11-07 survey and reference design chose one point in that space by reading the literature [Survey §11]. This report measures each choice.

### 1.4 The shape of this report

Sections 2 to 5 give the background, the related work with its re-check, the system as built and the method. Section 6 reports the eight experiments, the last of them the final comparison of the product. Section 7 reports what derive, the command that writes a mapping for a new format, achieved on other formats. Section 8 gives the findings and the 2026-11-07 design against the outcome of each element, and sections 9 and 10 the limitations and future work. The appendices cover the corpus, the models, the spend and the agent-driven workflow, with a statement of the use of AI.

Vocabulary follows the project glossary [Glossary]. A unit is a subtree of a source document that the system treats as one retrievable thing; "chunk" is reserved for the pieces schema-blind baselines cut. The Context is what one query returns. A reference policy is how assembly treats a `$ref`, and a serialisation is the text format of a rendered operation. Recall@10 is the share of a query's gold operations among the first ten results. Differences are in percentage points unless stated.

## 2. Background

This section summarises. The survey holds the detail, and this report cites it by section number and the claim ledger by claim id [Survey; Claims].

### 2.1 What an API description is

OpenAPI describes an HTTP API as one JSON or YAML document. Versions 2.0 (Swagger), 3.0, 3.1 and 3.2 differ in how they use JSON Schema. In 3.0, which uses a variant of an early draft, an object with a `$ref` is a pure reference and its other members are ignored. In 3.1, which adopts the 2020-12 draft, a `$ref` is an ordinary keyword that sits beside others [Survey §3.1, §3.2]. The shape that matters for retrieval is the same in all of them. Under `paths`, each path holds operations keyed by method. An operation has a summary, a description, parameters, an optional request body and responses. Most of the bytes of a large description are in the component schemas the operations reach, not in the operations, and the same component is reached from many operations.

A Postman collection has a different shape for a similar purpose: a tree of folders and requests with no `$ref`, whose context (authentication, variables) is inherited from the enclosing folder or collection [Survey §3.3]. Both have a fixed schema, so a retriever can know what a unit is before it sees the first document.

### 2.2 References, cycles and size

A `$ref` points to another part of the document. A reader that wants the operation complete must follow it, and following every pointer to its end has two costs. References form cycles: in the three W-BIG descriptions, 120 of Stripe's 1,538 component schemas lie on cycles, against none of GitHub's and 5 of Kubernetes's 829 [Corpus, "w-big"; Survey §6.2]. A reader that inlines naively never stops, so it must mark a revisit. And even without cycles the copies multiply, with the depth of reuse [Survey §6.3]. Section 6.6 reports the size of the result on the largest descriptions.

The design question is a reference policy: leave a reference as a bare pointer, write its target in place up to some bound, or write it in full and mark each revisit with a stub. A reference stub is the marker written in place of a reference that is not inlined (`$circular`, `$seen` or `$omitted`) [Glossary, "Reference stub"; "Revisit"].

### 2.3 Retrieval and agents

Retrieval ranks units for a query. Dense ranking embeds the text of each unit and the query and orders units by cosine similarity. BM25 ranks by shared words and rewards rare ones, and an identifier-aware tokenizer splits `camelCase`, `snake_case` and path segments so that identifiers match. Hybrid ranking joins the two orders, here by reciprocal rank fusion, which scores a unit from its rank in each list [Glossary, "Weighted reciprocal rank fusion"; Survey §4]. A unit can have several embedded texts, called views, and is then as close to a query as its closest view [Glossary, "Best view"].

An agent is a language model that can call tools in a loop. Specification text reaches it in two ways: pushed into the prompt before the model runs (implicit injection) or pulled by the model through tool calls (explicit injection). Both together are hybrid [Glossary, "Injection mode"; Survey §9.3]. Which works better is an empirical question, and P3 asks it (section 6.7).

### 2.4 How retrieval is measured here

Recall@10 is computed against gold operations written for each query. A unit counts for the operations its source span overlaps, and component content credits no operation from P1 on [Plan, section 3]. An agent is graded on a plan, a list of planned requests, each validated against its own gold operation. A task succeeds when every gold operation is covered by one valid request [Glossary, "Plan"; "Agent task"]. The statistics are in section 5.2.

## 3. Related work and the re-checked gap

The survey of 2026-11-07 reviewed 36 papers, 74 libraries and repositories and about 50 products, in a claim ledger of 756 rows [Claims, "Verification summary"; Survey abstract]. This section summarises what bears on the primary claim and says what the re-check of 2026-12-06 did to the survey's statement of the gap.

### 3.1 Chunking and units for API descriptions

The published evaluations of OpenAPI retrieval are two papers by Pesl, Mathew, Mecella and Aiello [Claims, T2-001; T2-020]. The first compares seven strategies and the second extends to nine, among them splitting by endpoint, removing examples, a summary or a generated question as the embedded text, and a multi-view strategy that keeps endpoints found in at least two of three result sets. They report that endpoint-based splitting beats naive token chunking, and that an agent that fetches full endpoints on demand raised precision but lowered recall [Claims, T1-055]. On TMDB, for example, the recall at k=10 of endpoint units with examples removed is 75 and of naive 1,024-token windows is 1 [Survey §7.1, Table 7]. Their corpus is small: Spotify and TMDB hold 94 operations in all and 157 queries, and the extension adds SOCBench-D's 550 generated queries [Corpus, "w-rest"; Survey §7.1]. It does not reach the size at which the choices of this report matter.

A second study splits one endpoint per unit after inlining all references and copying path-level parameters into each, retrieves with several embeddings per unit, and reports 75.7% top-1 and 95.2% top-5 accuracy. It finds JSON and YAML rendering token-inefficient and uses a TypeScript-like type declaration instead [Claims, T2-036; T2-037; T2-038; T2-039]. As of 2026-11-07 the survey found no paper on schema-guided chunking of JSON in general [Claims, T1-062]. LangChain's recursive JSON splitter, the schema-blind baseline of this report, fills a chunk up to a size with whole subtrees and recurses into oversize ones [Claims, T1-038].

This report adds a controlled comparison with several embedding models, fitted analysis models and a stated margin. A decision set of 600 queries on W-GURU descriptions with more than 10 operations is confirmed on two workloads written by other authors and carried to a scale stratum of three descriptions with 612 to 1,272 operations each, against the 40 and 54 of Spotify and TMDB (11 to 32 times as many [Corpus, "w-rest" and "w-big"; Plan, section 4]). The same factors are carried through assembly and an agent loop.

### 3.2 Tool retrieval and agents

A second literature selects among tools rather than inside one document. RAG-MCP selects tools by semantic retrieval before the model call and reports selection accuracy rising from 13.62% to 43.13% [Claims, T1-058]. MCP-Zero reports 95.19 accuracy at 111.0 tokens against 69.23 at 6,308.2 tokens for the standard approach [Claims, C09]. Anthropic's tool search tool searches tool names, descriptions and argument text with regex or BM25 and returns up to five tool references [Claims, T1-059]. These systems treat an operation as a tool, the first of the four product patterns found on 2026-11-07 (one tool per operation, flat tool search, code written over the specification, and documentation search) [Survey §7.3]. They do not address the content inside an operation, such as its schemas and how references are shown. A large study of the format of structured text in prompts finds no significant aggregate effect of YAML, Markdown, JSON or TOON on accuracy, against a model-tier gap of 21 points [Claims, T2-112]. Section 6.6 finds the same for the serialisation of an operation, and a different result for references.

On tools against retrieved text, the survey recommended a hybrid default built on a document card plus explicit tools [Survey §9.5; §11.6]. Whether tools help or hurt was open, and section 6.7 measures it.

### 3.3 The gap, re-checked on 2026-12-06

The survey stated a gap: no library or product combines retrieval by path, by enum value and by natural language with bounded reference expansion [Survey abstract; §7.3]. A claim of that form dates fast, so on 2026-12-06 we re-checked 15 of the closest systems, listed with their sources and access dates in the matrix and the claim ledger [Matrix, section 7; Claims, "Re-check, 2026-12-06", RC-001 to RC-015]. For nine, a README, documentation page or release notes were re-read: min-mcp, apifable, mcp-openapi-server, FastMCP, openapi-spec-rag, API Ingest, LlamaIndex's JSONNodeParser, LangChain's recursive JSON splitter (release notes only, which name no change to it) and the Cloudflare API MCP. For the other six only a release record or package-index entry was read, so the capabilities are those of the 2026-11-07 rows: awslabs.openapi-mcp-server, libopenapi, dataknobs-xization, LlamaIndex's OpenAPIToolSpec, openapi-haystack and Speakeasy Gram, whose documentation page returned 404 and whose README says nothing about OpenAPI.

None of the 15 is stated, in the pages read, to combine the four. The nearest are apifable, which offers a lookup by method and path, keyword search and internal reference resolution but no enum filter and no stated bound, and min-mcp, which offers BM25 search, projection of a response by path and, in the 2026-11-07 code read, budgeted reference expansion, with no enum filter [Matrix, section 7; Claims, RC-002; RC-003]. The reads were README-level, made through a page-summary tool, and "not stated" is not "absent". No system was run, and none of the 15 is a baseline: the primary claim is empirical and does not depend on one, and the comparison of section 6.8 is against a generic text-splitting pipeline. The gap claim is therefore not withdrawn. It is dated 2026-11-07 as a search result and 2026-12-06 as a re-check. A later search that finds a system combining the four would leave the primary claim standing.

## 4. The system as built

The product is the `jsonrag` package, version 0.1.2 at the time of writing, an early public release whose interfaces may change [README, "Status and contributions"]. This section says what the experiments' outcomes carried into it and what they did not. The limitations of section 9 are mostly about how the shipped defaults differ from what was measured. [USAGE](../../USAGE.md) and [ARCHITECTURE](../../ARCHITECTURE.md) hold the interfaces and the module map.

### 4.1 One retriever class per format

A retriever class is bound to one metaschema and one adapter at codegen, and a document that is not an instance of its metaschema is refused. Three OpenAPI classes ship (3.0, 3.1 and Swagger 2.0), and five more: Postman 2.1, CycloneDX 1.5, SARIF 2.1.0, Kubernetes CRD v1 and the health-record format of section 7.4 [README, "Other formats"; USAGE, "The Python surface"]. An adapter is a mapping, a data file that names the unit types and the primary unit type (the operation for OpenAPI), the view recipes, the inherited context, the card, the filter keys and the leaf classes, plus the methods that read it. No other code holds family-specific rules [Glossary, "Adapter"; "Mapping"]. The product holds no chat-model client, and its remote embedder is private to it. The evaluation package depends on the product, is never shipped inside it, and owns the client factory that builds every remote client and the spend control [USAGE, "Install"; ARCHITECTURE, "What this repo is"; "Codemap"].

### 4.2 The build

A retriever is built once, at start-up. The document is parsed (YAML 1.2 with positions kept, under byte, depth, alias and unit caps), validated against the metaschema, and coerced. A coercible error, such as the string "false" where a boolean belongs, is repaired and recorded as a diagnostic. Any other error refuses the document and lists each fault with the fix it proposes [USAGE, "The Python surface"; Glossary, "Coercible error"; "Fix"]. The adapter then forms the unit graph: unit records, each identified by the document and an RFC 6901 pointer into the original, each scalar leaf classed as filterable, natural-language text, other value or reference, and typed edges for references. A reference cycle is flagged on its edges as `required_only`, `array` or `polymorphic` [Glossary, "Unit"; "Leaf class"; ARCHITECTURE, "Codemap"; src/jsonrag/contracts.py, `CycleFlag`].

The build writes a document card (title, version, servers, authentication schemes, the operation count and the tags with their counts, at most 800 tokens), renders every primary unit by default, writes each primary unit's view texts from the mapping's recipes, embeds them and indexes them in a BM25 index with an identifier-aware tokenizer [ARCHITECTURE, "Codemap"; Glossary, "Spec card"]. The view strings are those P1 embedded, so cached vectors keep matching [P1 page]. A saved build keeps all of this in one zip of plain parts, with no pickle, so a load runs no code from the file [USAGE, "Saved build"].

### 4.3 Default matching

A query with no tools is answered by default matching. The embedding model is BAAI/bge-base-en-v1.5, run locally on the CPU at a pinned revision. A unit's dense score is its best view's cosine. The default ranking is hybrid: weighted reciprocal rank fusion of the dense order and the BM25 order, 0.75 over (60 plus the dense rank) plus 0.25 over (60 plus the BM25 rank), where a list gives a unit a term only when it scores it [Glossary, "Weighted reciprocal rank fusion"; ARCHITECTURE, "Codemap"; Bench]. bge-base and the weight of 0.75 were chosen on 2026-12-02 after four experiments that have no record under `experiments/` [Defaults page]. bge-base scored +7.0 points on W-BIG over bge-small (interval +3.2 to +10.8), a gain that mixes model size with a query instruction. The rule was inconclusive, and the owner chose bge-base anyway. The equal-weight hybrid then failed its guards on bge-base (W-GURU -2.2, W-BIG -5.3), and the owner kept hybrid at a dense weight of 0.75, which gains 4.7 points on W-SOC and stays within 0.7 of dense alone on W-GURU and W-BIG [Defaults page]. A `ranking="dense"` argument selects dense ranking alone [USAGE, "The Python surface"]. `retrieve` takes a query, a budget and the unit types to rank, and nothing else. There is no query planner and no filter applied before ranking: the filter was measured as a factor in P1 and dropped from the MVP by the Gate 2 ruling of 2026-11-19 (section 6.4; [P1 page; USAGE]).

The Context assembles the top 10 units under a token budget. Up to 100 primary units the list is divided rank-greedy (results in rank order, each up to the per-result budget, the rest as one-line stubs), and above 100 it is divided equally. A unit over a per-result cap of 4,000 tokens is written as a pruned tree [ARCHITECTURE, "Codemap"; Glossary, "List budget"; "Share"]. A unit is written in unquoted notation with each reference inlined in full and a revisit marked `$seen`, or `$circular` on a cycle, the policy and serialisation P2's Gate 2 ruling chose [P2 page]. Section 6.6 gives the evidence and what that ruling left untested.

### 4.4 Direct search and tools

When default matching is off, or the need is unrelated to the query, a caller or an agent uses direct search: keyword, JSONPath and typed-value search over the keys and values of the document at any depth, with `aggregate` (counts, sums, averages and percentiles by group), `list_values`, `search_options` and the links a mapping declares. A hit is a pruned tree: the enclosing unit's root down to each match, siblings elided with a count and references as inline stubs. JSONPath runs over a lazy view that is transparent to references, under a 2,000,000-node limit [ARCHITECTURE, "Codemap"; Glossary, "Direct search"; "Pruned tree"].

The tools a model sees are framework-neutral tool specs, in two sets. The measured set is the four tools P3 ran. The schema set (search, aggregate, get, expand, list_values and search_options) inlines an enum into its JSON Schema only for a field with at most 20 distinct values, and leaves the rest to `list_values` [Glossary, "Tool spec"; ARCHITECTURE, "Codemap"]. The agent experiment measured the measured set only, and the generalization tests ask their questions through `search`, `aggregate` and `list_values` (section 7) [P3 page].

### 4.5 Surfaces

The Python API returns a `Context` from `retrieve`. The LangChain integration, `RetrieverMiddleware`, replaces the latest human message for each model call with the Context, a blank line and the task, adds a short hint to the system prompt, allows at most 15 tool calls per user turn, and reads a final reply with the repair parser when the caller names a reply key. Its default preset is `hybrid` (the Context plus the measured tools), and `implicit` gives the Context only [USAGE, "The LangChain integration"]. An MCP server serves one retriever over stdio, offering `retrieve` and the measured tools [USAGE, "The MCP server"]. An integration reaches a retriever only through `retrieve`, `tool_specs`, `call_tool` and the card, and names no tool, argument or unit type itself [ARCHITECTURE, "Invariants"].

### 4.6 Scale

The scale benchmark builds and queries the two largest descriptions of W-BIG by file size, github_api (14,206,638 bytes, 1,272 operations) and stripe (8,317,513 bytes, 612 operations) [Lock, `bytes`; Corpus, "w-big"]. Each runs in a process of its own with bge-base on the CPU. The figures were re-measured on 2026-12-06 at code head 5c69ee226ef18ac5636c79f86cc6869ec5a57787. The run took 1,633 s and every budget passed [Measurements, "The runs"; "Scale benchmark"]:

| budget | limit | github_api | stripe |
|---|---|---|---|
| cold build, which embeds every view (3,816 and 1,836 view texts) | at most 15 minutes | 798.2 s | 330.5 s |
| warm build, vectors cached | at most 3 minutes | 22.1 s | 75.9 s |
| ranking p95 | at most 250 ms | 169 ms | 161 ms |
| `retrieve` p95, cold memo | at most 1 s | 216 ms | 298 ms |
| peak memory | at most 3 GB | 2.82 GB | 2.66 GB |
| saved build load | 5 s target | 2.2 s (file 191.7 MiB) | 1.7 s (file 123.4 MiB) |

Each figure is one run, and the usage documentation therefore says to build once and save [USAGE]. The earlier report of 2026-12-02 (code head a05d578) keeps its own run [Bench]. The recall parity file, which holds default matching to recall@10 within 0.5 points of twelve recorded figures, passed all 12 cases in the same re-measurement, and the SBOM, SARIF and CRD real-data tests passed all 41 [Measurements, "Recall parity"; "SBOM, SARIF and CRD real-data tests"].

The benchmark measures cost. Its only quality figures are six W-SOC recalls, which the re-measurement reproduced [Measurements, "Scale benchmark"]. Nothing in it bears on the primary claim.

### 4.7 What the system is, against what was measured

The shipped default differs from every configuration an agent experiment ran (limitation 1). The final comparison (section 6.8) ran the product's own retriever and tools, in the evaluation package's loop and not through LangChain or MCP. No score through either integration is quoted, which is why section 6.7 reports P3's scores as P3's.

## 5. Method: the workloads, pre-registered rules and gates, and screen-then-converge

### 5.1 Pre-registration and the two gates

Each experiment began as a card: a written question, the arms, what is held fixed, what is measured, the hypothesis, the decision rule, the spend cap and the out-of-bounds list [Plan, section 6]. The user approved the card before anything ran (Gate 1). The run that followed was a recorded run: it starts from a clean tree at a commit reachable from the integration branch, and its manifest names that commit [Glossary, "Recorded run"]. A scratch run, which may start from any tree, writes no results and no verdict. The run wrote a verdict that reports what the rule chose, and the user decided what to carry (Gate 2) [P3 verdict, header; Plan, intro]. Its recorded answers are never edited afterwards, and the three phase 0 records and the P1 follow-up carry a sha256 list of the files they name [Experiments page index].

A rule written before the data cannot be tuned to it, so a negative result under the rule can be trusted. The plan that holds the cards is frozen, with a status header and one status line per card and no other change [Plan, status header].

Pre-registration had gaps, and three departures matter. P3's repair parser and two grader fixes were written after its results were seen, so only the strict reading was the pre-registered rule [F9; README, "One measured result"]. P1's analysis could not estimate the pre-registered formula as written, because the grid never runs the default BM25 tokenizer with the filter on, so each contrast is computed where it is estimable [P1 verdict, "Fit procedure"]. And in the final comparison the decision rule was fixed in code before the run, but the split that reports the four formats both sides were tuned on apart was decided after the results were seen [Final verdict]. All three are limitations in section 9.

### 5.2 Statistics

Retrieval is deterministic, so its only noise is the sampling of queries. Effects are paired differences with 95% bootstrap intervals over queries, on recall@10. Where a model fits several factors at once (P1), average marginal effects come from two mixed-effects models, A and B, with a stated seed and margin of 0.03 [Plan, section 3; P1 verdict, "Analysis"]. A margin of 3 points of recall or task success defines an inert effect, one that sits inside it [FINDINGS, preamble; Plan, section 3]. For the LLM-bound experiments, a cell is compared with an anchor, paired by task. A difference is clearly worse or clearly better when it exceeds the margin and its Holm-corrected sign-flip test gives p below 0.05, equivalent when its whole 95% interval lies within the margin, and otherwise unresolved [Glossary, "Anchor"; "Clearly worse"; "Clearly better"; "Equivalent"; "Unresolved"]. An A/A floor, the anchor sent twice, measures the noise of the model calls [P2 page; P3 verdict, "A/A floor"]. Results are reported per query style and per workload, never only pooled [Plan, section 4].

### 5.3 Screen, then converge

The first plan ran each question alone and passed its winner to the next, a one-factor-at-a-time chain. That finds the best design only if the factors do not interact, and four interactions were plausible at first order: unit by embedding model, embedded text by retriever, reference policy by serialisation by model, and injection mode by model [Plan, section 1.1]. Crossing everything gives tens of thousands of cells, most bound to paid model calls [Plan, section 1.2]. The plan became divergent-then-convergent under one rule: run a measurement only when its outcome could change a decision, and stop widening a dimension when its next level could not [Plan, section 1.3].

Environment factors that the design does not choose (the embedding model, the language model) were screened first, in phase 0, by asking whether they change the ranking of contrasting design choices, not whether they change absolute scores. Where cells are cheap and need no model call (phase 1, retrieval), the design factors were crossed and their main effects and two-way interactions estimated. Where cells are expensive (phases 2 and 3), cells were pruned first on free token measurements and the model calls spent on the survivors. At most two configurations were carried out of each phase, and a decision was confirmed on workloads written by other authors [Plan, section 1.3].

### 5.4 The workloads

The corpus is not stored in git. The repository holds its tooling, a lock file with the URL and hash of every source file, and the annotations written for this work (queries, gold labels, fixtures) [Corpus, "Reproduce"; "Layout"]. Five workloads were used for P0 to P3 [Corpus, "Summary"]:

| workload | what it is | documents | operations | queries |
|---|---|---|---|---|
| W-GURU | OpenAPI descriptions sampled from APIs.guru | 70 | 3,823 | 900 (450 llm, 450 human) |
| W-REST | Spotify and TMDB, from RestBench | 2 | 94 | 157 (benchmark) |
| W-SOC | SOCBench-D services, in domain directories | 275 specs | 2,750 | 550 (benchmark) |
| W-BIG | Stripe, GitHub and Kubernetes | 3 | 3,056 | 380 (198 llm, 182 human) |
| W-PM | Postman collections | 20 | 1,762 requests | 200 (100 llm, 100 human) |

W-GURU tunes: its 600 queries on documents of more than 10 operations form the P1 decision set. W-REST and W-SOC, written by other authors, confirm. W-BIG is a scale stratum and was never decisive for retrieval. Its 300 first queries are three sets of 100, and its 80 later queries are the agent tasks [Plan, section 4; Corpus, "w-big"]. Appendix B gives the pins and licences. The final comparison used documents and questions of its own (section 6.8).

Three properties of the queries bear on every number. First, a language model (Claude) wrote the queries of W-GURU, W-BIG and W-PM, with the targets drawn by a seeded random choice before any text was written. In W-GURU half of the 2026-11-11 expansion went to a second author (Qwen3 235B). No person validated a query [Corpus, "How the queries were authored"]. Second, the `human` style is LLM-authored in a persona that avoids the specification's vocabulary, and must not be described as written by people. The mean share of a query's content words found in the gold operation's path, operationId or summary is 0.11 for it, 0.45 for llm-style, and 0.35 and 0.39 for the externally written W-REST and W-SOC [Plan, section 4, "Notes that bear on validity"; Corpus, "Query schema"]. Third, retrieval is reported per style because the two styles bracket the external benchmarks.

### 5.5 Invariants held across cards

Tokens are counted in o200k_base, with each model's own counter reported as well. Vector search is exact (brute force), so no approximate-search noise enters a quality result. Language-model calls use temperature 0, pinned model versions and a response cache keyed by model version and input hash. In P0 to P3 only deterministic graders are used: a schema validator for requests, exact match for identifiers and pointers. The final comparison also used a judge model (section 6.8). Every paid call's cost is logged, and each card states a hard cap at which the run stops [Plan, section 3]. Data that may not leave the machine (Spotify, TMDB and the Twitter API v2 collection) goes only to this machine, to Groq, or to OpenRouter with data collection denied [Plan, section 3; ARCHITECTURE, "Invariants"].

## 6. Experiments

Eight experiments are reported, in the order they ran. For each: the question, the design and the rule, the result, and what it changed. Every figure is quoted from the summary page of the experiment, from its verdict, or from the findings log, as named. The frozen records are never re-run [Experiments page index]. The code head is that of the recorded run named in the verdict or provenance file.

### 6.1 P0-embed-screen: does the embedding model change which unit wins?

Retrieval starts by cutting the document into units. The phase 1 grid would be tuned for one embedding model, so if models disagreed on which unit wins, that tuning would not carry over. The experiment ran on 2026-11-09 against main-repository commit e3c9f60 [P0e verdict; Plan, section 2.2]. Four models each scored three units on two workloads: bge-small-en-v1.5 (control), nomic-embed-text-v1.5 (long context), jina-embeddings-v2-base-code (code aware) and text-embedding-3-large (frontier); a 512-token window, an operation and a leaf; W-GURU (500 queries then) and W-REST (157 queries) [P0e page]. The rule, fixed before the run, called the result stable when no model flips the order of two units by more than 3 points.

Every model ranks operation above window-512 above leaf on both workloads, with Kendall tau 1.0 between every pair of models, so the rule calls it stable. On W-GURU, bge-small scored 0.963, 0.965 and 0.924 for window, operation and leaf, and text-embedding-3-large 0.974, 0.992 and 0.957. On W-REST operation led under every model: 0.619 for bge-small and 0.734 for text-embedding-3-large [P0e page, "Result"]. Two caveats stand in the record. W-GURU recall@10 sits near its ceiling (0.90 to 0.99), which can hide a difference. And ordered by MRR instead of recall@10, window-512 and leaf swap on W-REST, though operation is first under every model on both metrics. bge-small truncates 67% of W-GURU operation units at 512 tokens, yet matches the long-context model on them [P0e page; F1].

It changed one thing. Phase 1 carried one embedding model, bge-small-en-v1.5, with text-embedding-3-large reserved for a re-check of the final configuration, and the operation was confirmed as the unit to rank before the larger budget was spent. The re-check reordered phase 1's winner (section 6.5) [P0e page, "What it changed"].

### 6.2 P0-llm-screen: do models of different capability respond to assembly choices the same way?

How a retrieved operation is shown to a model could matter more or less depending on the model. Two choices were tested on 40 W-GURU tasks, each asking for a schema-valid request to one operation:

- C1: whether each local reference is inlined in full (the record's "inline-stub", where a reference met again on its own path becomes `$circular`) or left as a bare pointer.
- C2: whether the operation is written as pretty JSON or in a compact form.

The arms were DeepSeek V4.1 Flash (control), Kimi K2.6, Gemma 4 31B and gpt-oss-20b on Groq's free tier. The metric was validity, the share of tasks whose reply grades as a valid request. The rule: a spread of more than 3 points between models makes the result unstable, so later phases would need a design per model class [P0s page; P0s PROVENANCE].

Inlining beat pointers for every model, from +5.0 points (DeepSeek) to +12.5 (Kimi), with Gemma at +10.0 and gpt-oss-20b at +6.5 on its 31 completed tasks. C2 was flat for the large and medium models. The C1 spread of 7.5 points exceeds the 3-point margin, so the rule called the result unstable and picked DeepSeek and Kimi, though the difference between models is not significant (p 0.25) [P0s page, "Result"]. Groq's daily limit of 200,000 tokens stopped gpt-oss-20b at 31 of 40 tasks. Addendum 1 completed that arm at no spend, and the rule then carries the control and gpt-oss-20b in place of Gemma, by one task.

Gate 2 ruled on 2026-11-09 for DeepSeek and Gemma, and on 2026-11-17 to keep all three of DeepSeek V4.1 Flash, Gemma 4 31B and gpt-oss-20b, the models phases 2 and 3 ran on. It added no product code. Its C1 result is a first sign for the reference policy of the primary claim, tested again at scale in section 6.6 [P0s page, "What it changed"].

### 6.3 P0-llm-frontier: does a frontier model agree with the carried models?

The question was whether Claude Sonnet 5, a frontier model, responds to the same two choices as the carried models, or whether the later phases would need to run on it. It ran the screen's 200 calls on the same harness (40 W-GURU tasks under five renders, reasoning off, default sampling) against main-repository commit 9c3106a [P0f page; P0f PROVENANCE]. A first attempt with Claude Sonnet 5.5 ended at no cost, because OpenRouter makes its reasoning mandatory, and the card was revised to Sonnet 5.

Sonnet 5 scored 95.0 on pointers and 100.0 on the full inlining, so C1 is +5.0 points with interval [0.0, +12.5], the sign of the carried models. C2 was -2.5 [-7.5, 0.0], which is one task of 40: a compact-render reply that sent an empty `NextToken`, which fails the schema pattern. The card's rule returned "neither" and the verdict is inconclusive. Every difference between the frontier model and a carried model has an interval that spans zero (p of 0.62 or more) [P0f page, "Result"]. The run cost USD 1.12 against a cap of USD 1.50 and an estimate of USD 0.80, because Claude's tokenizer counts about 1.58 times as many tokens as o200k_base on this content [P0f page; F12].

Gate 2 read "neither" as agreement. Phases 2 and 3 ran on the open models only, and no frontier model ran in an agent arm (limitation 3). Later frontier budgets scale by 1.58 [P0f page, "What it changed"].

### 6.4 P1-retrieval: which unit, text, retriever and filter retrieve best?

A retriever over an OpenAPI description makes five choices: the unit (a leaf, an operation, an operation with its component schemas, a 512-token window, or LangChain's recursive JSON splitter as the schema-blind baseline), the embedded text, the breadcrumb, the retriever (dense, BM25 with two tokenizers, or hybrid) and whether queries are narrowed by structured filters first. A recorded run at commit de4f17d crossed a grid of 157 cells on the W-GURU decision set (600 queries) with bge-small-en-v1.5, scored by recall@10 with a 3-point margin [P1 verdict, header; P1 page]. A rule fixed in advance carried the leading cells, which were confirmed on W-REST and W-SOC and re-checked under text-embedding-3-large. Cells whose filter lost a gold operation in more than 2% of decision-set queries were disqualified. Two fitted models, A and B, put an effect and an interval on each factor.

The rule carried `operation.terse.long.hybrid.off` (0.877) and `operation.multi-view.none.dense.off` (0.904) [P1 page]. The effects in model A, as the average marginal effect on recall with the 95% interval [P1 verdict, "Level effects against the reference"]:

| factor | contrast | effect | interval | inert |
|---|---|---|---|---|
| unit | operation against recursive-json | +0.1328 | [0.1109, 0.1548] | no |
| unit | operation+component against recursive-json | +0.1338 | [0.1120, 0.1557] | no |
| unit | window-512 against recursive-json | +0.0050 | [-0.0065, 0.0165] | yes |
| unit | leaf against recursive-json | -0.0980 | [-0.1107, -0.0853] | no |
| retriever | hybrid against dense | +0.0034 | [-0.0020, 0.0088] | yes |
| retriever | bm25-default against dense | -0.1260 | [-0.1515, -0.1005] | no |
| retriever | bm25-ident against dense | -0.0710 | [-0.0874, -0.0546] | no |
| breadcrumb | long against none | -0.0052 | [-0.0092, -0.0012] | yes |
| filter | on against off | -0.0592 | [-0.0725, -0.0458] | no |

In model B the filter's effect is -0.0435, hybrid against dense -0.0015 and the breadcrumb +0.02 points [P1 verdict, same table]. The operation unit matters. BM25 alone loses to dense, by less with the identifier-aware tokenizer, and fusing the two adds nothing over dense. The breadcrumb is inert and the filter costs recall. The unit effect of +13.3 points (the table's +0.1328) is the W-GURU figure of the claim; leaf units are 9.8 points below the baseline.

Both carried cells beat or tied the baseline and the plain operation cell on W-REST and W-SOC [P1 page]. On W-REST the lead with a long breadcrumb scores 0.594 against 0.661 without one, so the breadcrumb is kept only in the BM25 text [P1 verdict, "Breadcrumb fallback"; F4]. The filtered cells lost a gold operation in 7.3 to 8.8% of queries against the 2% line [P1 page; F5]. On W-BIG, reported and never decisive, the multi-view cell scores 0.652 and recursive-json 0.548, a difference of 0.104, the +10.4 points of the claim [P1 verdict, "Not decisive"]. The W-GURU and W-BIG figures come from different cells and query sets and are not pooled.

Under text-embedding-3-large the lead lost to `operation.full.none.dense.off` on W-GURU, 0.917 against 0.962, while the second cell held at 0.965 [P1 verdict, "Embedding re-check"]. The best embedded text depends on the embedding model [F6]. The Gate 2 ruling of 2026-11-19 kept the decision rule's order, dropped the filter from the MVP and sent the embedded-text factor to a second model [P1 verdict supplement, "Gate 2 ruling"]. The operation became the unit of the product for OpenAPI [P1 page].

### 6.5 P1-embed-followup: does the lead survive a second embedding model?

Two questions stayed open at P1's Gate 2: whether the lead stands under an independent second embedding model, and whether the agent phase should use a different embedding model on W-BIG. Seven fixed cells were scored under bge-small (control), nomic-embed-text-v1.5 and text-embedding-3-large, with a naive arm of BM25 alone, against main-repository commit b3c0a45 [P1f page; P1f verdict]. The control reproduced 30 of 30 earlier results exactly. The rules were fixed before the run:

- The lead passes to the multi-view cell when the best full-text cell beats it by more than 3 points under nomic on W-GURU or W-REST.
- A candidate replaces bge-small when it beats it by more than 3 points on W-BIG pooled, on at least 2 of the 3 specifications, and loses no more than 3 on the W-GURU decision set.

Under nomic on W-GURU the best full-text cell beats the old lead by 4.4 points, so `operation.multi-view.none.dense.off` takes the lead. text-embedding-3-large is the only candidate that passes: +16.2 points over bge-small on W-BIG pooled, interval [+11.5, +21.0], ahead on 3 of 3 specifications, and +6.1 on the W-GURU decision set. nomic fails at -1.3 pooled and ahead on 1 of 3. The multi-view cell scores 0.904 under bge-small, 0.904 under nomic and 0.965 under text-embedding-3-large on W-GURU [P1f page, "Result"; F6]. One limit is stated with the result: on W-SOC the multi-view cell scores about 8.6 points below the old lead (0.691 against 0.777), and BM25 alone scores 0.831, above every dense and hybrid cell. That workload was outside the decision [P1f page; F3].

The Gate 2 decision of 2026-11-27 moved P3 to text-embedding-3-large and the multi-view dense cell, kept bge-small as the offline fallback and left the product's default embedder to a later decision [P1f page, "What it changed"]. That default, bge-base run locally (section 4.3), is not one of the models P0 to P3 measured.

### 6.6 P2-assembly: how should retrieved units be rendered into a prompt?

Once units are retrieved they are written into the prompt, and a unit holds `$ref` references. The experiment crossed the reference policy with the serialisation:

- Reference policies: inline in place with a revisit marked `$seen` or `$circular` ("inline-stub" in the record); a bare pointer; a general-purpose library's full dereference as the control; inlining as deep as a size budget allows.
- Serialisations: pretty JSON, minified, unquoted, YAML, a TypeScript-like form, flat paths.

Stage 2a measured all 36 cells with no model call: tokens at the 95th percentile, how much of each unit survives, which renders fail [P2 page]. Stage 2b sent six cells to DeepSeek V4.1 Flash, Gemma 4 31B and gpt-oss-20b, anchored on inline-stub with minified JSON: 92 request-writing tasks and 150 factual tasks, scored for request validity and factual accuracy. Each cell was compared with the anchor, paired by task, with Holm-corrected tests, and the anchor was sent twice for the noise floor. The run is at commit 43e994b and cost USD 1.04 [P2 verdict, header; P2 page].

Bare pointers are clearly worse. Factual accuracy against the anchor fell 24.0 points for DeepSeek [-31.3, -17.3], 53.3 for Gemma [-61.3, -45.3] and 26.0 for gpt-oss-20b [-33.3, -19.3], and request validity fell 10.9, 28.3 and 19.6 [P2 page, "Result"; F7]. A budget of 1,000 tokens loses accuracy as references nest deeper: at reference depth 2 or more the loss is 18.0, 50.0 and 30.0 points (DeepSeek, Gemma, gpt-oss-20b) [P2 page]. The serialisation hardly matters for factual accuracy. Pretty, unquoted and YAML are equivalent or unresolved against minified within 2.0 points for every model, and the widest interval's lower end is -5.3. On request validity the differences are within 2.2 points except gpt-oss-20b's, where pretty scored +7.6 against minified [+1.1, +15.2], unresolved after Holm correction (p 0.26) [P2 page]. Minified saves tokens against pretty (3,241 against 4,871 at p95), and unquoted is about 10% smaller than minified (2,918) [P2 page].

Scale is the cost of the policy that wins on accuracy. On W-BIG the inline-stub render has a 95th-percentile size of 223,640 tokens in minified form, against 1,044 for pointers and 3,853 for a 4,000-token budget [P2 page, "Result"]. The Gate 2 ruling of 2026-11-24 chose inline-stub with unquoted notation, no second configuration for small models, a per-result budget of 4,000 tokens whose accuracy P2 did not test, and inline-stub with minified JSON as the comparison arm for P3 [P2 page, "What it changed"]. The product writes a Context that way (section 4.3). P2 had no tool loop, so a pointer was lost content there, and section 6.7 shows what pointers do when the consumer can follow them. P2's renders kept examples and `x-` keys [ARCHITECTURE, "Codemap"], so the survey's plan to strip examples was not carried out, and its compact format gave way to unquoted notation after P2 found the serialisation inert for accuracy (section 8.2) [Survey §11.5; P2 page].

### 6.7 P3-agent: does an agent with tools beat a Context handed over once?

There are two ways to give a model an API description it cannot read whole: retrieve once and put the result in the prompt, or give the model tools to search, fetch and expand parts of the document. A task asks the model for a plan, the operations to call and the requests to make, graded on the plan. The agents ran in the experiment's own tool-call loop, not in LangChain, with a limit of 15 tool calls per task and an analysis limit of 8. Seven cells were run:

- `implicit`: a retrieved Context in the prompt, no tools.
- `retriever-tool`, `hybrid` (Context and tools), `card+tools` (a short document card and tools).
- `explicit` (tools only) and `explicit-pointers`.
- `whole-spec`: the whole document in the prompt, for specifications under 30,000 tokens.

The retrieval core was the multi-view dense cell on text-embedding-3-large vectors (section 6.5), and lists were rendered as section 6.6 chose [P3 page]. A screen of 150 tasks (75 on W-GURU, 75 on W-BIG) ran on DeepSeek V4.1 Flash and gpt-oss-20b to eliminate cells. A converge stage of 200 tasks (100 and 100) ran the survivors on DeepSeek, Gemma 4 31B and gpt-oss-20b. Tasks were drawn once and frozen before the run [P3 page]. The run completed at commit e998bc1 [P3 verdict, header].

**Screen, strict reading.** Strict is the pre-registered rule. Pooled over both models and both workloads, success was implicit 53.3%, retriever-tool 48.7%, hybrid 48.3%, card+tools 31.7% and explicit 26.0% [P3 verdict, "Decision"]. Card+tools and explicit were eliminated as clearly worse than the lead on both screen models. The decisive contrast is on W-BIG, the large descriptions:

| model | `implicit` on W-BIG | `explicit` on W-BIG | difference |
|---|---|---|---|
| DeepSeek V4.1 Flash | 57.3% (75 tasks) | 17.3% (75 tasks) | +40.0 points |
| gpt-oss-20b | 44.0% (75 tasks) | 34.7% (75 tasks) | +9.3 points |

Success is at limit 8, strict, from the verdict's "Results: screen" table [P3 verdict]; the differences are the cells subtracted. Over both workloads, explicit is 31.3 points below implicit on DeepSeek and 23.3 on gpt-oss-20b, each with an interval wholly below zero [P3 verdict, "Decision"; F8]. Whole-spec tied implicit on DeepSeek (+0.0 points over 62 tasks) and was unresolved on gpt-oss-20b (-9.7, [-22.6, +3.2]). The pre-registered hypothesis 8 expected whole-spec to do at least as well as implicit and is unresolved, so on specifications under 30,000 tokens the data cannot separate retrieval from pasting the whole document [P3 verdict, "Pre-registered hypotheses"; F10]. That is why the case for retrieval rests on the large descriptions. Explicit-pointers beat explicit by 10.0 points on DeepSeek [+1.3, +18.7] at slightly fewer tokens per task (12,163 against 12,455) and was unresolved on gpt-oss-20b (-2.0). Pointers hurt a reader that cannot follow them and help an agent that can [F11]. Under the repaired reading the DeepSeek difference is +5.3 and unresolved [P3 verdict, "Second reading"].

**Converge.** The default stayed implicit. Retriever-tool was out on W-GURU (Gemma, -14.0 points [-23.0, -5.0]), the W-BIG veto was not triggered, and list budgets of 8k were chosen for both size classes, rank-greedy for the small class and equal split for the large [P3 verdict, "Decision"; "List budgets"]. There is no W-REST confirmation, because only 2 W-REST queries were eligible as agent tasks [P3 verdict, header].

**The reading of the reply.** A repair parser (the JSON taken from the text around it, an open bracket closed, a bare placeholder quoted) and two grader fixes were written down after the results were seen. Of 4,672 rows, 2,480 failed the strict reading. 359 pass once their JSON is repaired and 230 more once the grader is fixed [P3 page; F9]. On the converge tasks, at limit 8, success moves as follows (strict, then repaired) [README, "One measured result"; P3 page]:

| model | `implicit` strict / repaired | `hybrid` strict / repaired |
|---|---|---|
| DeepSeek V4.1 Flash | 59.0% / 66.0% | 42.0% / 73.0% |
| Gemma 4 31B | 59.0% / 65.0% | 55.0% / 62.0% |
| gpt-oss-20b | 42.5% / 55.0% | 40.5% / 59.0% |

Hybrid's rows come from a follow-up run on the same tasks [P3 page]. The verdict is dual: implicit for a deployment that reads the reply strictly, hybrid for one that repairs it. The cells that need no tool loop write clean JSON, and the tool-calling cells mostly do not [P3 verdict, "Dual verdict"; F9].

**Screen, both readings, implicit against explicit.** Over both workloads, at limit 8, per model [P3 verdict, "Second reading", the `screen` rows; the differences are the cells subtracted]:

| model | strict: implicit / explicit | difference | repaired: implicit / explicit | difference |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 61.3% / 30.0% | +31.3 | 66.0% / 64.0% | +2.0 |
| gpt-oss-20b | 45.3% / 22.0% | +23.3 | 54.7% / 27.3% | +27.4 |

Under the repaired reading the screen's pooled success is hybrid 69.3%, implicit 60.3%, retriever-tool 58.7%, card+tools 48.3% and explicit 45.7%. The lead is `hybrid`, and the eliminated cells are explicit and retriever-tool, each clearly worse than the lead on both screen models [P3 verdict, "Second reading"]. Explicit is out under both readings, clearly worse than the lead by 14.0 and 33.3 points when repaired. A Context with no tools beats tools alone under the strict reading on both models. Under the repaired reading it does so on gpt-oss-20b (+27.4), and on DeepSeek the +2.0 is a contrast the verdict does not test. Card+tools is not out under both: against the repaired lead it is 6.0 points below on DeepSeek, unresolved ([-13.3, +1.3]), and 36.0 below on gpt-oss-20b, clearly worse [P3 verdict, "Second reading"; F8]. An earlier statement that card+tools is out under both readings is corrected here. Under the repaired reading the W-BIG veto is triggered: `implicit` is clearly worse on W-BIG than `hybrid` on DeepSeek (-13.0 points, [-22.0, -4.0]) and unresolved on Gemma [P3 verdict, "Second reading"]. The product's default preset, `hybrid`, therefore rests on the repaired reading (section 4.5).

Spend is in Appendix C.

### 6.8 Final comparison: does jsonrag beat a standard pipeline tuned the same way?

This experiment asks the question of the whole product, on questions about a document rather than request plans. It ran on 11 to 13 December 2026 at commit e3f8c1b, after a pilot run that led to a redesign: the pilot had tuned only the standard pipeline, left the counting tool out of the model's tools, and used a script grade that often disagreed with the judge [Final page, "Pilot run"].

**Design.** Six formats (small and large OpenAPI, Kubernetes CRDs, CycloneDX, GeoJSON and the health-record format of section 7.4), 365 questions on 82 documents [F14], two answering models (DeepSeek V4.1 Flash and gpt-oss-20b) and seven columns: a standard text-splitting pipeline and jsonrag, each at default and tuned settings, jsonrag tuned with its tools, a jq agent, and the whole document pasted. Both sides were tuned on the share of questions whose retrieved context holds every field the answer needs, at 8,000 tokens. Two formats had no such score, and there each side used the setting it chose most often elsewhere. The decision rule, fixed in code before the run, was to be ahead on at least 3 of 6 formats by the script grade; jsonrag with tools was ahead on 6, two of them thinly. The figures below are the grade of a judge model (Qwen3.7 Flash), with 95% intervals drawn by document [Final verdict].

| comparison | gap, points | interval |
|---|---|---|
| jsonrag tuned with tools (68.1%) over standard tuned (57.9%), all 365 questions | +10.1 | +3.8 to +15.1 |
| jsonrag tuned, no tools (59.2%), over standard tuned | +1.2 | -3.9 to +4.9 |
| the same, the four formats both sides were tuned on (68.5% against 62.6%; split made after the results) | +5.9 | +1.4 to +10.5 |
| jsonrag default over standard default, no tools (58.1% against 46.7%) | +11.4 | +3.0 to +19.2 |
| jsonrag tuned with tools over the jq agent (68.1% against 67.5%) | +0.5 | -4.8 to +6.1 |

Most of the untuned lead was tuning: it raised the standard pipeline from 46.7% to 57.9% and jsonrag from 58.1% to 59.2% [F17]. With tools the gain is largest on counting and listing questions (46.1% against 22.1%) and on large OpenAPI (72.7% against 47.0%), and larger for DeepSeek (+14.2 over standard tuned) than for gpt-oss-20b (+6.0, interval -0.3 to +11.7).

**Losses and costs.** Without tools jsonrag loses on the health-record format (section 7.4). On GeoJSON, pasting the whole file beat jsonrag with tools, 89.4% against 80.8%, at about the same tokens. Its retrieved context held everything needed on 65.3% of questions against 87.8% for the pipeline's, though its answers without tools were slightly better [F18]. The tools take about four times the tokens of standard tuned (31.9k against 8.1k per answer) and 2.6 times the cost. The jq agent costs under a third as much per answer (USD 0.0010 against 0.0033), led on DeepSeek by 9.0 points and trailed on gpt-oss-20b by 10.1 [F16]. It needs a shell and a copy of the file, which a chat assistant or an MCP client often lacks, so it is a reference point and not a rival.

**Limits.** 198 of the 365 questions had been used by the pilot, which showed faults in jsonrag that were fixed before this run, so they are not fully held out. On the 167 new questions the lead with tools is +10.5 (+2.3 to +17.7) and without tools -1.5 (-8.5 to +4.7). All 52 GeoJSON questions are on one file, CycloneDX's 56 on two and large OpenAPI's 66 on three. Tuning was on retrieval and not on answers, and the harness was the evaluation package's own loop. It is one run, with one judge and two small models (limitations 12 to 14) [Final verdict, "Limits"].

**What it supports.** One claim holds over all six formats: jsonrag with its tools beats a tuned pipeline. That its retrieval alone does so holds on OpenAPI, Kubernetes CRDs and CycloneDX, not on the health-record format. The defaults did not change, and the agent preset stays the Context plus tools. This does not contradict section 6.7, which compared tools alone with a Context on request plans, where here the Context is compared with and without tools, on answers [Final verdict, "What follows"; F8, later line].

## 7. Generalization

Generality is a secondary result, and its limits come first. The primary claim is about OpenAPI. This section reports what the product's derive command achieved on other formats: Postman, then SBOM, SARIF and Kubernetes CRDs, then two held-out formats, one that fell short and one read through a derived mapping. Each result carries a label that says what it supports. The section makes no transfer claim beyond them.

### 7.1 What derive does and how it was tuned

A retriever class for a new format needs a mapping. The derive command writes a first version of it from the format's metaschema and some sample documents, by fixed rules, with no network or model call, and never over an existing file [ARCHITECTURE, "Codemap"]. Its unit rule picks the object forms that are members of a list or a name map (or that sibling keys declare alike, as `get` and `post` declare an operation) and that occur at least twice within some sample, and scores each type by the share of the bytes and the prose it holds. Its thresholds (90%, 97%, 10% and two halves) are tuned on seven formats: Postman 2.1, CycloneDX, SARIF, OpenAPI 3.0, AsyncAPI 2.6, GitHub Actions and dbt, never on the format being added. On those seven it picks the request item for Postman, the component for CycloneDX, the result and the reporting descriptor for SARIF, the operation for OpenAPI, the message for AsyncAPI, the job for GitHub Actions and the node for dbt [ADAPTERS, "The unit rule, in short"]. Postman, CycloneDX and SARIF are therefore among the formats the rule was tuned on.

### 7.2 Postman: the derived mapping matches the hand mapping, on a tuned format

The test took the 200 queries of W-PM over its 20 collections, each ranked over its own collection, and scored recall@10 with the local embedder bge-base-en-v1.5 at no cost. The reference was a hand-made mapping. The other arm was the mapping derived from the 18 collections the metaschema accepts, scored as written, with no hand edit. The rule was fixed in the harness before any arm ran: the derived mapping passes when its recall@10 is no more than 3 points below the reference [Transfer, "Postman"].

On hybrid ranking the derived mapping scored 0.9125 against the reference's 0.9175, a difference of -0.50 points with a paired bootstrap interval of -3.00 to +1.50. On dense ranking it scored 0.9175 against 0.9275, -1.00 point [Transfer, "Postman"]. It passes on the point difference. The low end of the hybrid interval sits on the margin, so the interval does not clear it, and the transfer report says a reader who wants it to would not call this a clear pass. The transfer report's screens ran on 2026-12-04 on source byte-identical to its frozen rule head, 8d5320d. The screen was run again on 2026-12-06 at code head 5c69ee226ef18ac5636c79f86cc6869ec5a57787, from an empty vector cache, and every figure above and the breadcrumb and short-view comparisons equal the earlier ones [Measurements, "Postman transfer screen"].

This is a result on a format derive was tuned on [ADAPTERS, "The unit rule, in short"]. The transfer report's own wording calls Postman a format derive "was not tuned on" [Transfer, introduction]; the adapter guide is the more specific source and this report follows it. A derived mapping that matches a hand mapping on a tuned format shows that the derivation does not lose much against careful hand work there. It does not show transfer.

### 7.3 SBOM, SARIF and CRDs: question answering on hand-edited mappings

For CycloneDX (SBOM), SARIF and Kubernetes CRD v1, the test is question answering rather than retrieval recall. Each format has 100 questions over lookup, filter, count, group, percentile and, where the format has them, links, asked through `search`, `aggregate` and `list_values` against a gold computed by a script that imports nothing of the product. A format passes when every answer is right, and every answer was right for each of the three formats [Transfer, "Verdict per format"; README, "Other formats"]. The ticket that shipped the mappings made the measurement first, at its head 9dd32bd, and the transfer report quotes it from that record. The real-data tests were run again on 2026-12-06 at code head 5c69ee2: 41 passed, a count of tests and not of questions [Measurements, "SBOM, SARIF and CRD real-data tests"].

The mappings were edited by hand where the command could not write what the format needs. Each hand edit is listed with its reason in the adapter guide: the unit-type path and a `dependsOn` link for CycloneDX, the reporting-descriptor path and a `ruleId` link for SARIF, and a longer list for CRDs [Transfer, "The mapping fields that needed hand edits"; ADAPTERS, "The shipped mappings"]. SARIF links were asked of a log with its rules written into a temporary copy, because no sample log holds rules.

For CRDs a separate test asks 200 questions through `retrieve` with no budget, so the list is the default 8,000 tokens. A question counts as visible when a result that is not a stub belongs to the gold's CRD and its tree shows the type and the description the CRD has at the gold pointer. The test requires at least 157 of the 200 (78.5%) [Transfer, "Verdict per format"; tests/retriever/test_crd_field_visibility.py], and it passed in the re-measurement.

The label here is "hand-edited mappings, question answering". CycloneDX and SARIF are among the seven tuned formats and CRD is not [ADAPTERS, "The unit rule, in short"]. The test asks whether the product can answer when the mapping is right, not whether derive writes the right mapping.

### 7.4 Two held-out formats, and what the section supports

FHIR, the format of health records, fell short. The transfer test asked the 2,931 questions of FHIR-AgentBench against a mark of 50% right. The run the mark is read on, with the default units limit, answered 43.7% [Transfer, "Verdict per format"; README, "Other formats"]. A rerun with the limit raised to 60,000 reached 58.0%, which is not the run the mark is read on. The test script had been extended after its first result (18.4%) was read, and the failure is the sixth limitation (section 9). In the final comparison (section 6.8) the class answered 75 questions about MIMIC-IV patients: 25.3% right without tools against 40.7% for the tuned pipeline, and 42.7% with tools. Two patients' records are just over the product's limit of 13,524 units and are refused (6 of the 75 questions), but that does not explain the loss: without them it is 27.5% against 41.3%. The loss is largest on finding a resource (20.0% against 56.7%), and its cause has not been traced [Final verdict, "Where jsonrag loses"].

GeoJSON has no shipped class and was read through a mapping derived from its schema with no hand edit, on a format derive was not tuned on [README, "Final comparison"; ADAPTERS, "The unit rule, in short"]. All 52 questions are on one file. Without tools jsonrag answered 65.4% right against 61.5% for the tuned pipeline, and with tools 80.8%, while pasting the whole file got 89.4% and the jq agent 94.2% [Final report, "By format, column"]. The derived mapping let the product lead a tuned pipeline with tools, on one file. It did not beat pasting a small file.

The results carry four labels: a derived mapping matched a hand mapping on a tuned format (Postman, -0.50 points); question answering passed on three formats with hand-edited mappings; one held-out format failed its mark and lost without tools; another, on one file, led with tools. That is the evidence there is [README, "Other formats"]. It does not support saying that the retriever works on any format that has a JSON Schema, and this report does not say it. Whether the findings of section 8, which come from OpenAPI, hold for other families is untested here, apart from the Postman screen and section 6.8.

## 8. Findings, and the design against the outcome

### 8.1 The findings, by theme

The findings log records the results that went against expectation, and this report cites it by id and does not copy its entries [FINDINGS]. Read together, the entries say six things. Each has a stated scope narrower than its headline: F1 sits at a ceiling, F5 is about rule-extracted filters, F7 is about a consumer with no tool loop, and F9's second reading was written after the results. F1, F2, F3, F4 and F8 carry later lines that qualify them. Every entry is from OpenAPI except the Postman lines under F3 and F4, the CRD results (F2's later line and F15) and F14 to F18, which come from the final comparison's six formats.

- **On the unit.** The operation is the right unit, by choice and not because the schema was followed. A finer unit loses, the embedding model does not change that order, and a longer-input model did not gain on the large descriptions either, with a confound in its model file. The right unit is derivable from the schema only in part, and for questions about one field the generic splitter retrieved better than whole operations [F1; F2; F19]. In a CRD a unit per described field beat chunks [F15].
- **On retrieval.** Ranking refinements that are standard elsewhere add nothing (hybrid fusion, breadcrumbs) or cost recall (filtering first), and the best embedded text depends on the embedding model [F3; F4; F5; F6]. F3 carries a scope the primary claim keeps: on W-SOC, BM25 alone scored above every dense and hybrid cell, and the shipped hybrid gains over dense beyond the margin only there. The breadcrumb result on Postman is inconclusive [F3; F4].
- **On assembly.** References, not serialisation, decide what a model can use, for a consumer that cannot follow a pointer. For an agent that can, pointers helped on one of two models under the strict reading [F7; F11]. The library's full dereference, the control, rendered nothing for any Stripe operation [F13].
- **On agents.** Tools alone lost to the lead under both readings of a reply, though a card with tools is not out under the repaired reading. On specifications under 30,000 tokens retrieval cannot be separated from pasting the whole document. How a reply is read decides which agent design wins [F8; F9; F10]. On questions about documents the Context plus tools beat the Context alone [F8, later line].
- **On the whole product.** Both sides tuned, retrieval alone ties a text splitter on answers across six formats, and most of the untuned lead was the splitter's missing tuning [F14; F17]. The retrieval score both sides were tuned on did not say which would answer better [F18]. A jq agent over the raw file ties jsonrag with its tools at under a third of the cost [F16].
- **On practice.** Claude's tokenizer counts about 1.58 times o200k_base on this content, so a cost estimate made with o200k_base ran short: USD 1.116 spent against USD 0.80 [F12].

### 8.2 The 2026-11-07 design against the outcome

The survey's reference design [Survey §11] had a list of elements. Each is listed below with what measurement or the build did to it: kept, changed, dropped, or never measured. "Never measured" means no experiment of the plan tested it, whether or not the product has it. The plan's questions are the check [Plan, section 1.4], and three of its cards never ran [Plan, status lines].

| element of the 2026-11-07 design | outcome | what happened, and the source |
|---|---|---|
| Endpoint-level units, not token windows (§11, Table 13) | kept | The operation is the primary unit; +13.3 over recursive-json, windows inert [F2; P1 page] |
| Several embedding views per unit; unit score is the best view (§11.3) | kept | The multi-view dense cell led under a second embedding model [P1f page; F6] |
| Summaries first, bodies on demand (Table 13) | changed | The card still opens the Context [ARCHITECTURE, "Codemap"]; bodies on demand as the agent's only access lost [F8] |
| Declared field roles: filter, text, vector, nested (Table 13) | kept | Leaf classes F, T, V and R in each unit record [Glossary, "Leaf class"] |
| Per-element units for arrays of objects (Table 13) | kept | Derive's unit rule picks objects that are members of a list or a map [ADAPTERS, "The unit rule, in short"] |
| Split large nodes, merge small siblings (Table 13) | dropped | A unit over its cap is written as a pruned tree; never measured [ARCHITECTURE, "Codemap"] |
| Typed one-pass extraction index with locations (Table 13) | kept | Unit graph with source positions and typed edges; never measured alone [Glossary, "Unit graph"] |
| Cycle classification: required, array, polymorphic (Table 13) | kept | Every cyclic edge carries a cycle flag [src/jsonrag/contracts.py, `CycleFlag`] |
| Budgeted reference expansion with `$circular` and `$omitted` (Table 13, §11.5) | changed | Inline in full with `$seen` and `$circular`; a 1,000-token budget lost accuracy at depth [P2 page] |
| Resolver policy surface: circular modes, depth, callbacks (Table 13) | dropped | One fixed policy; the constructor has no reference-policy argument [USAGE, "The Python surface"] |
| 2020-12 identifier semantics, no network (Table 13) | kept | Metaschemas load by `$id` or from a local file, never from the network [ARCHITECTURE, "Codemap"] |
| File references under a root only (Table 13) | kept | The build never fetches; metaschemas come from one pinned download command [USAGE, "Install"] |
| Identifier-aware BM25 tokenizer (Table 13) | kept | BM25 alone is 7.1 points below dense with it and 12.6 without; it is in the hybrid [P1 page; F3] |
| Spec slicing grammar, `METHOD::path` and globs (Table 13) | dropped | `retrieve` takes a query, a budget and unit types only [USAGE, "The Python surface"] |
| User-declared key roles as path-addressed rules (Table 13) | kept | A mapping names unit types and filter keys by JSONPath [Glossary, "Mapping"] |
| Operation-to-tool route maps (Table 13) | dropped | Tool specs are generated from the adapter and the document [Glossary, "Tool spec"] |
| Meta-tool surface: search, describe, invoke (Table 13) | changed | Four retrieval tools in the measured set, none that calls the described API [ARCHITECTURE, "Codemap"; Plan, section 3] |
| Compact rendering for injected results (Table 13) | changed | Unquoted notation was chosen; serialisation is inert for accuracy [P2 page; F7] |
| Strict tool schemas for enums (Table 13, §11.4) | never measured | P4-enum-guard never ran [Plan, status line]; the schema set inlines enums up to 20 values [ARCHITECTURE, "Codemap"] |
| YAML 1.2 with positions and an alias cap (Table 13, §11.2) | kept | The loader keeps positions under alias, byte, depth and unit caps [ARCHITECTURE, "Codemap"] |
| LLM-facing description extensions and Overlays (Table 13) | never measured | No card of the plan names it [Plan, section 1.4] |
| OpenAPI Reference Object sibling rules by version (§11.2) | never measured | No card of the plan names it [Plan, section 1.4] |
| Name-based connections: discriminator mapping, tags, security scheme names, Link `operationId` (§11.2) | dropped | A mapping's `links` write `name` edges; the shipped OpenAPI mappings declare none [src/jsonrag/contracts.py, `Edge`; src/jsonrag/mappings/openapi_3_1.json] |
| Path-level parameters and servers copied into each operation's effective context (§11.2) | kept | An operation carries the path item's parameters and servers unless it overrides them [src/jsonrag/openapi.py, `list_inherited`; ADAPTERS, "The reference adapters"] |
| 3.0 `nullable` and 3.1 type arrays mapped to one nullability flag (§11.2) | dropped | Nothing is converted between versions; each class keeps the document as given [ADAPTERS, "The idea"] |
| Postman effective auth, per request, never secret values (§11.2) | kept | The mapping's `inherited_context` takes the nearest `auth` from the request, a folder or the collection [ADAPTERS, "The shipped mappings", Postman 2.1] |
| Postman variable names with scopes, script chain as text and folder breadcrumb per request (§11.2) | never measured | The mapping writes none of them, and P4-postman-normalise never ran [ADAPTERS, "The shipped mappings", Postman 2.1; Plan, status line] |
| Drop the duplicated `originalRequest` inside saved Postman responses (§11.2) | dropped | The shipped mapping lists places under `response.originalRequest` as for any other path [src/jsonrag/mappings/postman_2_1.json] |
| Unit store (§11.3) | kept | Unit records and graph in memory, or in a saved build [USAGE, "Saved build"] |
| Path index over pointers and path tokens (§11.3) | changed | A leaf table with pointer and Normalized Path, searched by JSONPath [ARCHITECTURE, "Codemap"] |
| Value and enum index (§11.3) | changed | Filter keys with closed values in `search_options` and `list_values` [Glossary, "Search options"] |
| Dense index (§11.3) | kept | bge-base by default, a unit's best view [ARCHITECTURE, "Codemap"] |
| Sparse index, BM25 (§11.3) | kept | bm25-ident over the view texts [ARCHITECTURE, "Codemap"] |
| Reference graph with cycle flags (§11.3) | kept | Typed edges with Tarjan cycle flags [ARCHITECTURE, "Codemap"] |
| Rule-tier planner: filters from the query text (§11.4) | dropped | Filtering on structured fields first cost 5.9 points; dropped from the MVP [F5; P1 page] |
| Model-tier planner with Literal-typed tools (§11.4) | never measured | Tool arguments carry enums up to 20 values; no experiment compared planners [ARCHITECTURE, "Codemap"; Plan, section 1.4] |
| Filter first, then fuse by reciprocal rank fusion (§11.4) | changed | Fusion kept, with weights 0.75 and 0.25; filtering first dropped [F5; Glossary, "Weighted reciprocal rank fusion"] |
| Guard: rerun without the filter when it leaves no candidate (§11.4) | dropped | The measured filter included this guard and still lost recall [ARCHITECTURE, "Codemap", `filters`; F5] |
| Graph expand from seed units, depth 1 as stubs (§11.4) | changed | `get` and `expand` return a unit's render and continue a reference stub [Glossary, "Reference stub"] |
| Breadcrumb line on every rendered unit (§11.5) | dropped | A breadcrumb is inert in retrieval; renders carry none [F4; Survey §11.5] |
| Parent card before a hit on a sub-unit (§11.5) | never measured | No experiment varied it [Plan, section 1.4] |
| Minimal serialisation: drop `example` and `examples` (§11.5) | dropped | P2 kept examples and `x-` keys, and the serialisation is inert [ARCHITECTURE, "Codemap"; P2 page] |
| Strip vendor extensions that are not LLM-facing (§11.5) | dropped | `x-` keys were kept in P2's renders [ARCHITECTURE, "Codemap"] |
| Continuation token when a budget cuts the list (§11.5) | dropped | Results that do not fit become stubs; `get` returns the rest [Glossary, "Stub"] |
| Provenance: document URI and pointer on every unit (§11.5) | kept | A result names its document and pointer [Glossary, "Unit"; "Document set"] |
| Implicit mode: card plus top-k from the last user message (§11.6) | kept | `implicit` won on the strict reading [P3 verdict, "Dual verdict"; USAGE, "The LangChain integration"] |
| Explicit mode: typed tools alone (§11.6) | dropped | Explicit scored 26.0% against 53.3% for implicit [P3 verdict, "Decision"; F8] |
| Hybrid as the recommended default (§11.6) | changed | `hybrid` won on the repaired reading and is the preset default; `implicit` on the strict. On questions about documents the Context plus tools beat the Context alone, 68.1% against 59.2% [P3 verdict, "Dual verdict"; USAGE; F8, later line] |
| Retrieval only when the rule tier finds filterable terms (§11.6) | never measured | The retrieval gate always says yes until an experiment picks one [Glossary, "Retrieval gate"] |
| Python API `Index.build` and `Index.query` (§11.7) | changed | A retriever class built from a document, with `retrieve`, `get` and `expand` [USAGE, "The Python surface"] |
| LangChain tools, middleware and `ToolCallLimit` (§11.7) | kept | `RetrieverMiddleware`, `retriever_tools` and `tool_call_limit` [USAGE, "The LangChain integration"] |
| A `BaseRetriever` wrapper (§11.7) | kept | `DocumentRetriever` [USAGE, "The LangChain integration"] |
| LangGraph handle in runtime context (§11.7) | never measured | No experiment or integration of it [Plan, section 1.4] |
| MCP server and resource templates, deferred (§11.7, §11.9) | changed | A stdio MCP server ships, offering `retrieve` and the measured tools [USAGE, "The MCP server"] |
| Adapter interface as data plus a few functions (§11.8) | changed | A mapping file plus methods a subclass may override; codegen and derive [Glossary, "Adapter"; "Mapping"] |
| MVP: Postman adapter, one unit per request (§11.9) | kept | `Postman21Retriever` ships; the request is its primary unit [README, "Other formats"; Glossary, "Primary unit type"] |
| MVP: one dense view, local or hosted (§11.9) | changed | The multi-view cell led under two models [P1f page] |
| MVP: evaluation harness on W-REST and W-GURU (§11.9) | kept | Five workloads were used [Corpus, "Summary"] |
| Deferred: synthetic user questions as a view (§11.9) | never measured | LLM-written views were gated out of P1 [Plan, section 1.4] |
| Deferred: OpenAPI 3.2 features, `$self`, the `query` method, hierarchical tags (§11.9) | kept | Still deferred: three OpenAPI classes ship, for 3.0, 3.1 and Swagger 2.0 [README, "Other formats"] |
| Deferred: external and remote references (§11.9) | kept | P1's unit graph followed no reference to another file [P1 verdict, "#24 implementer 3"] |
| Deferred: OpenAPI 2.0 through an upgrade step (§11.9) | changed | Read natively, with no conversion [Glossary, "Family"; Survey §11.9] |
| Deferred: model-tier planner and strict schemas (§11.9) | never measured | P4-enum-guard never ran [Plan, status line] |
| Deferred: multi-document registry (§11.9) | changed | A document set ranks several documents together [USAGE, "The Python surface"] |
| Deferred: persistent store (§11.9) | changed | A saved build in one zip, no database [Glossary, "Saved build"]; P4-mvp-store never ran [Plan, status line] |
| Deferred: allOf effective-property views, per-variant oneOf units, Arazzo edges, description augmentation (§11.9) | never measured | No card of the plan names them [Plan, section 1.4] |
| ruamel.yaml for YAML in round-trip mode (§11.10) | kept | A declared dependency, used by the loader and the serialiser [pyproject.toml; src/jsonrag/loader.py] |
| `referencing` Registry for identifier resolution, no network (§11.10) | kept | Metaschemas resolve through a `Registry` built by the metaschema module [src/jsonrag/metaschema.py] |
| openapi-spec-validator for validation (§11.10) | dropped | A document is validated against the class's metaschema with `jsonschema`; the validator is not a dependency [pyproject.toml; ADAPTERS, "The idea"] |
| openapi-pydantic typed models (§11.10, optional) | dropped | Not a dependency; the adapter reads the document into its own unit graph [pyproject.toml; ARCHITECTURE, "Codemap"] |
| python-jsonpath for path queries (§11.10) | changed | `jsonpath-rfc9535` is the dependency, for the same standard, RFC 9535 [pyproject.toml; src/jsonrag/search.py] |
| tiktoken for budget accounting (§11.10) | kept | A declared dependency, used for every token count [pyproject.toml; src/jsonrag/tokens.py; F12 for the Claude count] |
| An in-process store first, a database later (§11.10) | kept | Memory first and a saved build in one zip; no database, and P4-mvp-store never ran [USAGE, "Saved build"; Plan, status line] |
| Design references to port ideas from: libopenapi, min-mcp, json-schema-ref-parser, openapi-format (§11.10) | never measured | No committed record says which of their ideas (cycle classes, budgeted expansion, policy surface, slicing) the build took |
| Not reused: the langchain-community OpenAPI and JSON toolkits, LlamaIndex OpenAPIToolSpec, jsonref and prance as resolvers, RecursiveJsonSplitter outside the baselines (§11.10) | kept | None is a dependency (`langchain` is an optional extra); the recursive JSON splitter appears only as P1's baseline [pyproject.toml; P1 verdict; F2] |
| Generic adapter that derives unit roots and leaf classes from a JSON Schema (§11.11) | changed | The derive command writes a mapping file from a metaschema and samples by fixed rules; tuned on seven formats, held out on two, one of which failed its mark [ADAPTERS, "The unit rule, in short"; Transfer, "Verdict per format"; Final verdict] |
| Schema-less fallback: recursive splitter, path index and BM25 (§11.11) | dropped | A class is bound to one metaschema and refuses a document that is not its instance; the splitter exists only as the P1 baseline [ADAPTERS, "The idea"; P1 verdict] |

The 77 rows count as kept 30, changed 18, dropped 17 and never measured 12 (computed by counting the outcome column of this table; no other file holds the count). The records contradict two of the survey's statements: the filter-first planner, and stripping examples with a compact format. Its remark that its own run measured no design choice was correct for that run [Survey §1.4]. The experiments of section 6 came after. Each of the unit, the filter, the reference policy, the serialisation and the injection mode was settled by a recorded experiment (sections 6.4 to 6.7), and the table shows which of the design's other elements no experiment reached.

## 9. Limitations

Limits 1 to 6 bound the primary claim and the product. Limits 7 to 14 are narrower, and each bears on a figure quoted above.

1. **The shipped defaults were never run through the assembly or agent experiments.** P3 ran text-embedding-3-large vectors with the multi-view dense cell, in its own tool-call loop, at an analysis limit of 8 calls, with a hint worded for "the API" and "operations". The product runs bge-base locally with hybrid ranking, a limit of 15 calls, LangChain, and a hint that says "the document" and "parts" [README, "One measured result"]. P2 had no tool loop and did not test the 4,000-token per-result budget the product uses [P2 page]. No score through the LangChain integration or the MCP server is quoted. The final comparison ran the product's retriever and tools in the evaluation package's own loop (sections 4.7 and 6.8).
2. **P3's repair parser was written after its results were seen.** The parser and two grader fixes followed the first reading of 2,480 failed rows, and hybrid's rows come from a follow-up on the same tasks [F9; P3 page; README]. Every agent figure that depends on the repaired reading carries this (section 6.7).
3. **No frontier model ran in an agent arm.** The one frontier run, P0-llm-frontier, was an assembly screen of 40 W-GURU tasks and returned "neither" [P0f page]. All agent figures, the final comparison's included, are from small open models: DeepSeek V4.1 Flash, Gemma 4 31B and gpt-oss-20b.
4. **The queries are LLM-written and were not checked by a person.** The `human` style is a persona written by a model, and the gap between the styles is large: on W-BIG, `implicit` on DeepSeek succeeded on 72.0% of the 50 llm-style tasks and 36.0% of the 50 human-persona tasks [P3 verdict, "Results: converge"; Corpus, "Query schema"]. In retrieval, recall@10 of the multi-view cell is 98.7% on 300 llm-style queries and 82.2% on 300 human-persona queries [F20]. A claim about queries people write is not made.
5. **The primary claim covers OpenAPI only.** The unit, the reference policy and the agent comparison were measured on OpenAPI descriptions and are not shown for another family. The final comparison is a separate claim about the product, over six formats (sections 6.8 and 7.4).
6. **Generalization beyond the tuned formats is unshown.** FHIR fell short of its mark (43.7% against 50%) [Transfer, "Verdict per format"] and in the final comparison lost to a tuned pipeline without tools (25.3% against 40.7%), for a cause not traced. GeoJSON, the other held-out format, rests on one file. Postman, CycloneDX and SARIF are among the formats derive was tuned on, and the CRD test used a hand-edited mapping [ADAPTERS, "The unit rule, in short"; section 7].
7. **The range of 9 to 40 points rests on two models and one stage, on the strict reading.** Gemma 4 31B joined at the converge stage, where `explicit` did not run [P3 page].
8. **Many P3 contrasts are unresolved.** Of the eight pre-registered hypotheses, six are unresolved and two are not supported. The A/A floor of DeepSeek, over the 100 repeated converge tasks, moved 6 tasks, +2.0 points with interval [-3.0, +7.0] [P3 verdict, "Pre-registered hypotheses"; "A/A floor"]. P3 has no W-REST confirmation (section 6.7).
9. **P1's analysis was fitted where it was estimable** (section 5.1), and its W-BIG figures were never decisive [P1 verdict, "Fit procedure"; "Not decisive"].
10. **Hosted models and routing.** The paid calls of P0-llm-screen under data collection denied were routed to quantised deployments (DeepSeek on fp4, Kimi on int4, Gemma on fp4), so full-precision providers may differ [P0s verdict]. text-embedding-3-large has no immutable revision, so P3 checks for drift at the start of each run [P1f page].
11. **Single runs.** Each scale benchmark is one run. The run of 2026-12-02 and the re-measurement of 2026-12-06 differ (a cold build of 798.2 s against 753.9 s for github_api, peak memory 2.82 GB against 2.16 GB) at different code heads, and no run was repeated at one head [Measurements; Bench]. The real-data tests and the Postman screen were run once in the re-measurement. The experiments' own noise floors are reported where they were measured.
12. **The final comparison reused questions and rests on few documents.** 198 of its 365 questions were the pilot's. All GeoJSON questions are on one file, CycloneDX's on two and large OpenAPI's on three (section 6.8).
13. **One judge model, and a split chosen after the results.** The judge, Qwen3.7 Flash, agrees with the script grade on 88.6% of replies, and on only 77.1% and 78.0% for large and small OpenAPI [Final report, "Script grade against judge grade"]. The +5.9 on four formats was chosen after the results were seen (section 6.8).
14. **One run, two small models, tuning on retrieval.** The retrieval score used for tuning did not predict which side answered better [F18] (section 6.8).

The plan's resource was about USD 10 of credit for its experiments [Plan, section 5]. The final comparison had its own cap of USD 8.00. Appendix C gives the spend.

## 10. Future work

Each item follows from a limit above. The experiment plan's cards P4-enum-guard, P4-postman-normalise and P4-mvp-store were not run, and no committed record states why [Plan, status lines].

- **Run what ships.** An end-to-end run of the shipped defaults through the LangChain integration and the MCP server, with the questions of section 6.8 or the plan prompt and reply key P3 used, closes limit 1.
- **Run a frontier model in an agent arm,** with its tokenizer ratio in the budget (F12), to bound limit 3.
- **Check the queries with people,** or add a set written by people, to see how far the `human` style departs from them (limit 4). Run the final comparison again on such questions, with a second judge model or a person grading, to bound limits 13 and 14.
- **Test derive on more held-out formats, and on more than one document each,** with the rule written before the run, and keep the label of every result (limits 6 and 12). Trace the loss without tools on the format of limit 6.
- **Test whether the breadcrumb matters** for families whose units lack self-identifying fields, as F4's scope suggests, and whether BM25 alone should be a ranker where it led (W-SOC, F3).
- **Measure the cards that did not run** if the product needs them: strict tool schemas against validate-and-return for enums, and the choice of store at larger scale.
- **Measure the retrieval gate,** which always answers yes, and a model-tier planner against the rule-tier one, which was dropped.
- **Re-measure pointers for agents** with a longer tool loop, since F11 helped one of two models and decided nothing.

## Appendix A. Sources cited, and computed figures

Every number in this report comes from a committed file, named in brackets where it stands. Paths are from the repository root.

| name | file |
|---|---|
| README | `README.md` |
| FINDINGS, F1 to F20 | `docs/FINDINGS.md` |
| Glossary | `docs/CONTEXT.md` |
| ARCHITECTURE | `docs/ARCHITECTURE.md` |
| USAGE | `docs/USAGE.md` |
| ADAPTERS | `docs/ADAPTERS.md` |
| Experiments page index | `docs/experiments/README.md` |
| Defaults page | `docs/experiments/core-defaults.md` |
| Final page | `docs/experiments/final-comparison.md` |
| P0e page, P0s page, P0f page | `docs/experiments/p0-embed-screen.md`, `p0-llm-screen.md`, `p0-llm-frontier.md` |
| P1 page, P1f page | `docs/experiments/p1-retrieval.md`, `p1-embed-followup.md` |
| P2 page, P3 page | `docs/experiments/p2-assembly.md`, `p3-agent.md` |
| P0e verdict, P0s verdict, P0f verdict | `experiments/phase_0/P0-embed-screen/verdict.md`, `P0-llm-screen/verdict.md`, `P0-llm-frontier/verdict.md` |
| P0s PROVENANCE, P0f PROVENANCE | `experiments/phase_0/P0-llm-screen/PROVENANCE.md`, `P0-llm-frontier/PROVENANCE.md` |
| P1 verdict, P1 verdict supplement | `experiments/phase_1/P1-retrieval/VERDICT.md`, `VERDICT-SUPPLEMENT.md` |
| P1f verdict | `experiments/phase_1/P1-embed-followup/verdict.md` |
| P2 verdict | `experiments/phase_2/P2-assembly/results/VERDICT.md` |
| P3 verdict | `experiments/phase_3/P3-agent/results/VERDICT.md` |
| Final verdict, Final report | `experiments/phase_4/final-comparison/VERDICT.md`, `report.md` |
| Plan | `docs/research/jsonrag/experiments.md` (frozen; "paper" in it means the survey) |
| Survey | `docs/research/jsonrag/survey-2026-11-07.md` |
| Matrix, Claims | `docs/research/jsonrag/matrix.md`, `claims.md` (with the re-check of 2026-12-06) |
| Bench | `docs/research/jsonrag/core-benchmark.md` |
| Transfer | `docs/research/generalization/transfer-report.md` |
| Corpus, Lock | `eval/corpus/README.md`, `eval/corpus/sources.lock.json` |
| Measurements | `docs/research/jsonrag/measurements.md` (the re-measurement of 2026-12-06 at code head 5c69ee2) |

The code head of each recorded run is in the section that reports it. Every re-measured figure (the scale benchmark, recall parity, the SBOM, SARIF and CRD real-data tests and the Postman screen) was made on 2026-12-06 at 5c69ee226ef18ac5636c79f86cc6869ec5a57787, with the commands in the measurements document. The scale benchmark report of 2026-12-02 at a05d578 keeps its own run. The transfer report was written on 2026-12-04, and its Postman screens ran on source identical to 8d5320d [the verdicts and provenance files named above; Measurements; Bench; Transfer].

Computed figures, each with its inputs and files:

| figure | computed from |
|---|---|
| 4 to 14 MB | 4,343,786 bytes (Kubernetes `swagger.json`) to 14,206,638 bytes (GitHub `api.github.com.json`) [Lock, `bytes`] |
| 11 to 32 times as many operations | 612 / 54 and 1,272 / 40 [Corpus, "w-big"; "w-rest"] |
| +10.4, +40.0, +9.3, +31.3, +23.3, +2.0 and +27.4 points | the cells subtracted, as sections 6.4 and 6.7 show |
| 8.03 USD spend of P0 to P3 | the sum of the figures of Appendix C [the pages named there] |
| 77 rows: kept 30, changed 18, dropped 17, never measured 12 | a count of the outcome column of section 8.2 |

## Appendix B. The corpus

The corpus is rebuilt by `eval/corpus/fetch.py`, `build.py` and `verify.py` into a directory that is not committed, and verified against pinned hashes. No third-party corpus file is committed or redistributed [Corpus, "Reproduce"; ARCHITECTURE, "Invariants"]. Section 5.4 gives the workloads' sizes. Their pins [Plan, section 4]:

- **W-REST.** RestBench via RestGPT at commit d9901286: Spotify (40 operations, 57 queries) and TMDB (54 operations, 100 queries). Six upstream gold calls did not match the specification and were corrected and logged [Corpus, "w-rest"]. The Spotify and TMDB descriptions and the Postman collection of the Twitter API v2 never go to a hosted service that may train on inputs [Plan, section 3].
- **W-SOC.** SOCBench-D from the authors' repository at commit 88ad5a94: 55 domain directories of 5 service specifications each. A query spans the five services of its domain [Corpus, "w-soc"].
- **W-GURU.** APIs.guru at commit f04b8d0b: 50 descriptions drawn by operation-count quartile and 20 with 21 to 400 operations added on 2026-11-11, open licences only. 176 of the 900 queries were written by a second author [Plan, section 4; Corpus, "Expansion 2026-11-11"].
- **W-BIG.** Stripe `spec3.json` (612 operations, 1,538 component schemas, 120 on reference cycles), GitHub `api.github.com.json` (1,272 operations, 1,010 schemas, none on cycles) and Kubernetes `swagger.json` (1,172 operations, 829 schemas, 5 on cycles). Of the 380 queries, 80 are agent tasks [Corpus, "w-big"].
- **W-PM.** 20 Postman Collection v2.1 files with nested folders, collection variables and inherited authentication, and effective-authentication fixtures for every request [Corpus, "w-pm"].

The final comparison's documents are outside these workloads; `crd_cyclonedx_sources.lock.json` and `unseen_sources.lock.json` pin its CRD, CycloneDX and GeoJSON files [Corpus; Final page]. The licences of the source documents are recorded per document in `sources.lock.json`. The annotations written for this work (queries, gold labels, fixtures) are under CC BY 4.0 [Corpus, "Licence of the annotations"].

## Appendix C. The models, and the spend

**Embedding models.** BAAI/bge-small-en-v1.5, the control of P0 and P1, at revision 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a [P1 verdict, header]; nomic-embed-text-v1.5 (long context); jina-embeddings-v2-base-code (code aware); and text-embedding-3-large through OpenRouter with data collection denied, which has no immutable revision [P0e page; P1f page]. The product's default is BAAI/bge-base-en-v1.5 at revision a5beb1e3e68b9ab74eb54cfd186867f64f240e1a, run on the CPU [Bench].

**Language models.** DeepSeek V4.1 Flash (the control, and a screen and converge model), Kimi K2.6 (phase 0 only), Gemma 4 31B and gpt-oss-20b (the latter on Groq's free tier in P0), all open-weight. Claude Sonnet 5 is the one frontier model, in P0-llm-frontier only [P0s page; P0f page; P3 page]. In the final comparison DeepSeek V4.1 Flash and gpt-oss-20b answered and Qwen3.7 Flash graded [Final verdict]. Qwen3 235B wrote the queries of the second author of W-GURU, and Claude wrote the others [Corpus, "Expansion 2026-11-11"]. The paid calls of P0-llm-screen went to quantised deployments (limitation 10) [P0s verdict].

**Spend.** The figures are those of the summary pages and the verdicts, in US dollars [the pages named]:

| experiment | spend | source |
|---|---|---|
| P0-embed-screen | 0.63 (and 0.3 hours of Kaggle GPU) | P0e page |
| P0-llm-screen | 0.29 | P0s page |
| P0-llm-frontier | 1.12 (cap 1.50) | P0f page |
| P1-retrieval | 0.67 | P1 page |
| P1-embed-followup | 0.16 | P1f page |
| P2-assembly | 1.04 | P2 page |
| P3-agent | 2.40 logged (cap 8.50), 0.67 for the Gemma calls on a separate key, 0.39 logged and 0.66 on that key for the hybrid follow-up: 4.12 | P3 page |
| total of P0 to P3 | 8.03 | the sum of the rows, with the P3 row as the sum of its four figures |
| final comparison | 7.54 (cap 8.00) | Final verdict; the manifest says 7.45, because 0.09 went to two questions answered after the main run |

Each experiment's own cost log (`costs.tsv`) sits in its record. The summary pages round to the cent. P3's Gemma and hybrid figures were billed outside the logged cost [P3 page].

## Appendix D. The agent-driven workflow, and a statement of AI use

**Statement of AI use.** The code, the evaluation corpus's queries, the experiment harnesses and the drafts of this report were written with AI coding agents (Claude models) as a productivity tool, inside a process that does not let their output in unchecked [README, "How this was built"]. The queries of three workloads were written by a language model and checked by other models, never by a person [Corpus, "How the queries were authored"]. What to build, which results to believe, what is public and under which licence stayed with the human author. The agents did not decide a Gate 1 or a Gate 2: the user did [P3 verdict, header; Plan, intro].

**What the process leaves in the repository.** Section 5.1 describes the cards, the two gates, the spend cap, the cost log and the unedited record. The approved card and the harness are tagged in the record's provenance file [P0s PROVENANCE]. A result that went against expectation is logged in the findings log, including those against the author's own prior [README, "How this was built"].

**Counts.** At commit 8665824 (2026-12-13), `git log` shows 1,675 commits, of which 1,423 carry a `Co-Authored-By: Claude` trailer and 1,535 a `Refs: #` trailer [README, "How this was built"]. Work is cut into tickets that state what to build, the acceptance criteria and what is out of scope. Each ticket opens with a line naming the agent that wrote it and is built on its own branch. Separate reviewers review it against the specification and the coding standards, and a merge commit lists the criteria and what the reviewers found.

**This report.** It is the second of two documents about the same work: the survey document of 2026-11-07, written before any code or measurement, and this one. Two read-only reviewer passes checked this report, one after each of its two commits. Each pass opened the file every number cites and posted its findings on the ticket for this work, and findings were fixed before the next step. The survey and the other three frozen documents were changed only by the additions the status headers list.
