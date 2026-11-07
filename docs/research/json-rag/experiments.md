# Experiment cards: schema-aware retrieval over OpenAPI and Postman

Companion to [paper.md](paper.md). Drafted 2026-11-07 by the research run. Each card asks one question
that the literature leaves open and that a measurement can settle. Cards follow the `experiment`
skill's format and still need Gate 1 (user approval) before any run. No card has been run.

There is no code in this repository yet, so every "control" arm is the strongest existing baseline
named in the paper, not current repo code. Reference numbers in square brackets point to the
paper's reference list.

Shared workloads used by several cards:

- W-REST: RestBench Spotify (40 endpoints, 57 queries) and TMDB (54 endpoints, 100 queries), the
  benchmark used by Pesl et al. [21].
- W-SOC: SOCBench-D (550 LLM-generated queries) [22], data at DOI 10.21227/vdm4-k186.
- W-GURU: a pinned sample of 50 OpenAPI documents from the APIs.guru directory [138], stratified by
  size (operation count quartiles), with 10 queries per document. Queries are written in two styles:
  LLM-generated, and human-like via the persona method of HumanMCP [61]. Ground truth is the set of
  (method, path) operations, plus a JSON Pointer for field-level questions.
- W-BIG: Stripe spec3.json, GitHub api.github.com.json and the Kubernetes swagger.json, pinned to a
  commit [137]. Stripe has 120 component schemas in reference cycles; GitHub has none [T6 census in
  claims.md].
- W-PM: 20 public Postman Collection v2.1 files with folders, variables and inherited auth, plus 10
  queries each. No public Postman retrieval benchmark exists (paper section 7.1), so this set must be
  built.

Default budget for every card: 5 minutes per run, 60 minutes wall clock, 1 fix attempt per failing
arm, unless the card says otherwise. Out of bounds for every card: production services, secrets,
paid API calls beyond embedding a fixed corpus once (cache embeddings to disk and reuse them across
arms), and any network access other than package installs and the pinned corpora.

---

# Experiment: Which chunk unit gives the best endpoint recall per injected token?

Slug: chunk-unit
Mode: implementation
Caller: research, docs/research/json-rag/paper.md section 11.2
Drafted: 2026-11-07

## Question

Decide the partition unit of the MVP. If operation-level units with separate component-schema units
win, the partitioner emits two unit kinds with parent pointers. If path-flattened leaf records win,
the index is leaf-granular and assembly rebuilds objects.

## What varies

The partition function: spec document -> list of (unit text, unit metadata, unit pointer).

## Arms

- control: LangChain RecursiveJsonSplitter (langchain-text-splitters 1.1.3, max_chunk_size 2000,
  convert_lists True) over the whole document [90].
- naive: fixed 512-token windows over the minified JSON.
- llamaindex-leaf: LlamaIndex JSONNodeParser style "path words value" lines, one node per top-level
  object [96].
- operation: one unit per operation (method + path), $refs left as pointers, path-level parameters
  copied in (Pesl "endpoint split" [21]).
- operation+component: operation units plus one unit per component schema, with typed ref edges
  between them; retrieval hits on a component return its referencing operations as parents.
- leaf-records: one record per JSON leaf with its RFC 9535 Normalized Path [2], grouped back to the
  owning operation at assembly time.

## Held fixed

Embedding model (one open model, for example bge-m3, plus text-embedding-3-large as a second
column), k in {5, 10, 20}, dense retrieval only (no BM25, no filters), the same ref policy
(pointers, no inlining) for every arm that can use it, workloads W-REST, W-SOC and W-GURU.

## Measured

Performance: operation-level recall@k and MRR (higher is better), and tokens injected per query at
k=10 (lower is better), reported as recall@10 per 1k injected tokens. This decides the question
because the MVP's goal is right operation in context at minimum token cost.
Support: none beyond package health already in matrix.md.
Complexity: lines of partition code, new dependencies.
Feel, judged, tiebreak only: maintainability.

## Correctness

Every arm must yield units whose pointers resolve in the source document (RFC 6901 resolve of every
emitted pointer succeeds) and whose union covers every operation at least once.

## Hypothesis

operation+component wins recall per token on W-GURU and W-BIG. operation ties it on W-REST, where
specs are small. Leaf records win precision on field-level questions but lose on operation recall.
The control and naive arms are last on precision, as Pesl et al. found for naive chunking [21].

## Decision rule

- Disqualified: any arm that fails the correctness gate.
- A difference counts only outside the A/A noise floor and above 3 recall@10 points.
- An arm beaten or tied on every measured axis by another arm is eliminated.
- Among the rest, priority: recall@10 per 1k tokens, then recall@10, then complexity.
- Ties within noise go to the lower-complexity arm.

## Budget

Default.

## Out of bounds

Default.

---

# Experiment: What text of an operation should be embedded?

Slug: embed-fields
Mode: implementation
Caller: research, paper.md section 11.2
Drafted: 2026-11-07

## Question

Decide the embedding key of an operation unit. The answer fixes which fields the dense index reads
and whether the ingest step needs an LLM.

## What varies

The function from an operation unit to the text (or texts) embedded for it.

## Arms

- control: whole operation minus examples and requestBody, the best single-key recall in Pesl et al.
  (TMDB recall 75 at k=10) [21].
- naive: summary + description only.
- relevant-fields: service title + verb + path + summary + description (Pesl "relevant fields",
  TMDB recall 58) [21].
- multi-view: up to five vectors per operation from field subsets (path+description; +parameters;
  +response schema), max-score per operation (Maninger et al., 95.2% top-5) [23].
- augmented: control text + 10 LLM-generated user questions appended (ScaleMCP style, Recall@5
  0.83 -> 0.91) [32].
- summary-key: LLM summary as the key, raw operation returned (Pesl "summary") [21].

## Held fixed

Partition = operation units from card chunk-unit; one embedding model; k in {5, 10}; workloads
W-REST, W-GURU (both query styles).

## Measured

Performance: recall@5 and recall@10 (higher is better), index-time LLM tokens (lower is better),
index size in vectors.
Support: none.
Complexity: lines of code; whether an LLM is needed at ingest.
Feel, judged, tiebreak only: maintainability.

## Correctness

Each arm returns operation ids that exist in the document; every operation gets at least one vector.

## Hypothesis

multi-view and augmented beat control by 3-10 recall points on W-GURU human-style queries.
summary-key ties control. naive and relevant-fields lose on long operations.

## Decision rule

- Disqualified: correctness failures.
- A difference counts above 3 recall@5 points, outside noise.
- Among the rest, priority: recall@5 on human-style queries, then index-time cost, then complexity.
- Ties go to arms that need no LLM at ingest.

## Budget

Default; the augmented and summary-key arms may use 30 extra minutes for one-time LLM generation,
cached.

## Out of bounds

Default.

---

# Experiment: How should $ref be represented in what the retriever returns?

Slug: ref-render
Mode: implementation
Caller: research, paper.md sections 6 and 11.4
Drafted: 2026-11-07

## Question

Decide the result-assembly ref policy: eager inline, inline with cycle stubs, lazy budgeted
expansion, or pointers only plus an expand tool. This decides token cost and whether agents need an
expand_ref tool.

## What varies

The render function: (operation unit, ref graph, budget) -> serialised text handed to the LLM.

## Arms

- control: langchain-core dereference_refs (full inline; cycles become {}) [90].
- naive: no expansion; $ref strings left as-is.
- inline-stub: full inline, revisits rendered as a named stub {"$circular": pointer} (prance
  permissive/keep-ref style) [101].
- budgeted-deepening: expand one ref level per pass, keep the deepest pass under a node or token
  budget, emit $circular and $omitted markers (min-mcp policy) [126].
- pointer+tool: render depth 1, children as pointers; the agent may call expand_ref(pointer).

## Held fixed

Workload W-BIG (Stripe, GitHub, Kubernetes, pinned commits) plus the operations named by W-GURU
queries; the same tokenizer (o200k_base via tiktoken) for all counts; budgets 1k, 4k, 16k tokens.

## Measured

Performance: tokens per rendered operation (median, p95, max; lower is better); fraction of
operations whose render fits each budget; downstream call-argument correctness on 100 W-GURU
"construct the request body" tasks with one fixed model (higher is better).
Support: none.
Complexity: lines of code; new dependencies.
Feel, judged, tiebreak only: maintainability.

## Correctness

No arm may emit {} or an unconstrained schema in place of a recursive reference (the control's
known defect is measured and reported, not disqualified). Every rendered pointer resolves.

## Hypothesis

control and inline-stub blow up on Stripe (p95 above 16k tokens). budgeted-deepening fits every
operation under 4k with small accuracy loss. pointer+tool is cheapest but costs extra LLM round trips.

## Decision rule

- Disqualified: any arm other than control that emits a silently weakened schema.
- Priority: argument correctness, then p95 tokens, then complexity.
- A correctness difference counts above 3 points outside noise.

## Budget

Default.

## Out of bounds

Default.

---

# Experiment: Does hybrid retrieval with structured pre-filters beat dense retrieval on specs?

Slug: hybrid-filter
Mode: implementation
Caller: research, paper.md section 11.3
Drafted: 2026-11-07

## Question

Decide whether the MVP needs a BM25 index and a filter planner on top of dense search. No OpenAPI
paper tested hybrid or filtered retrieval (paper section 7.1), and ScaleMCP found hybrid below dense
for MCP tools [32].

## What varies

The retrieval function over a fixed set of operation units.

## Arms

- control: dense only (best embed-fields arm).
- naive: BM25 only with default tokenizer.
- bm25-ident: BM25 with an identifier-aware tokenizer that splits camelCase, snake_case, kebab-case
  and path segments (min-mcp tokenizer idea) [126].
- hybrid-rrf: dense + bm25-ident fused by reciprocal rank fusion.
- hybrid-rrf+filter: hybrid-rrf with a rule-based pre-filter extracted from the query (HTTP method
  words, tag names, enum values present in the index, path fragments).

## Held fixed

Partition and embedding key from earlier cards; k in {5, 10}; workloads W-REST, W-GURU (both query
styles).

## Measured

Performance: recall@5, MRR, p50 and p95 query latency on one machine.
Support: none.
Complexity: lines of code; new dependencies (BM25 library, store features).
Feel, judged, tiebreak only: maintainability.

## Correctness

All arms return only existing operation ids; filters never exclude the gold operation when the query
contains no filterable term (measured as filter false-negative rate, must be under 2 percent).

## Hypothesis

bm25-ident is competitive on queries naming paths or identifiers; hybrid-rrf+filter wins on W-GURU
human-style queries; plain BM25 loses.

## Decision rule

- Disqualified: correctness failures, including filter false-negative rate above 2 percent.
- Priority: recall@5, then p95 latency (must stay under 200 ms), then complexity.
- Ties go to dense-only (fewer moving parts).

## Budget

Default.

## Out of bounds

Default.

---

# Experiment: Which serialisation of retrieved units costs fewest tokens without losing accuracy?

Slug: render-format
Mode: implementation
Caller: research, paper.md section 10
Drafted: 2026-11-07

## Question

Decide the default output format of assembled results. Published work disagrees: format has no
significant aggregate accuracy effect (p=0.484) [54], token-optimised notations cost 9-14 accuracy
points [55], and compact tool-schema compilation saves 52-57 percent tokens [63].

## What varies

The serialiser applied to the same assembled result.

## Arms

- control: pretty-printed JSON (indent 2).
- naive: minified JSON.
- yaml: YAML block style (ruamel, YAML 1.2).
- ts-like: TypeScript-interface-like rendering (Maninger et al. format) [23].
- flat-paths: one "pointer: value" line per leaf.
- compact: TSCG-style compiled text [63].

## Held fixed

The same 200 assembled results from W-GURU (operation + depth-2 refs), one tokenizer per model
family (o200k_base and the Anthropic token counter), two models, temperature 0.

## Measured

Performance: tokens per result (lower is better); downstream accuracy on two tasks: answer a factual
question about the operation, and construct a valid request (validated against the schema).
Support: none.
Complexity: lines of code.
Feel, judged, tiebreak only: readability for humans debugging traces.

## Correctness

Every serialisation must round-trip to the same data (except flat-paths and compact, which must
round-trip to the same set of (pointer, value) pairs).

## Hypothesis

minified JSON and ts-like save 25-45 percent against pretty JSON with no accuracy loss on the larger
model; compact saves most but loses accuracy on the smaller model.

## Decision rule

- Disqualified: round-trip failures.
- Accuracy differences count above 2 points outside noise; any arm losing accuracy is eliminated
  unless it saves above 40 percent tokens and the loss is under 2 points.
- Priority: accuracy, then tokens, then complexity.

## Budget

Default.

## Out of bounds

Default.

---

# Experiment: Implicit context injection, explicit retrieval tools, or both?

Slug: injection-mode
Mode: implementation
Caller: research, paper.md section 9
Drafted: 2026-11-07

## Question

Decide the LangChain surface. No study compares automatic pre-model injection with agent-invoked
retrieval for a single known schema (paper section 9). Pesl's Discovery Agent cut tokens up to 88
percent but lost recall [21].

## What varies

The agent configuration around a fixed retrieval core.

## Arms

- control: LangChain create_agent with one create_retriever_tool (single free-text query) [90].
- naive: whole reduced spec in the system prompt (LangChain reduce_openapi_spec style) [93].
- implicit: before_model middleware injects a compact spec card plus top-k retrieved operations for
  the last user message; no retrieval tools.
- explicit: typed tool set (find_operations with Literal filters, get_operation, expand_ref,
  search_text); no injection.
- hybrid: spec card injected implicitly plus the explicit tool set.

## Held fixed

One model (and a second as a column), temperature 0, tool call limit 8, workload: 100 W-GURU tasks
that need 1-3 operations, each graded by a schema validator on the final planned request(s).

## Measured

Performance: task success rate (higher is better), LLM calls per task, input tokens per task, p50
and p95 wall-clock latency.
Support: none.
Complexity: lines of code.
Feel, judged, tiebreak only: debuggability of traces.

## Correctness

Every arm uses the same retrieval core; graders are deterministic schema validators.

## Hypothesis

hybrid wins success; implicit wins latency on single-operation tasks; naive fails on specs above
about 30k tokens; control is worst on multi-hop tasks.

## Decision rule

- Disqualified: arms that exceed the tool call limit on more than 10 percent of tasks.
- Success differences count above 3 points outside noise.
- Priority: success, then p95 latency, then tokens, then complexity.

## Budget

Total 120 minutes (LLM calls dominate).

## Out of bounds

Default; no HTTP calls to the real APIs (planning only).

---

# Experiment: Should units carry a path breadcrumb in their embedded text?

Slug: path-header
Mode: parameter
Caller: research, paper.md section 5
Drafted: 2026-11-07

## Question

Decide whether to prepend a breadcrumb (method, path, JSON Pointer) to embedded text. The only data
point is a secondary source reporting a small loss for dense retrieval on short JSON chunks [135];
contextual prefixes help on prose [70].

## What varies

Breadcrumb length: none, short (method + path), long (method + path + full pointer + parent titles).
Current value: none (no code). Range from the two sources above.

## Arms

- control: none.
- naive: short.
- long: long.

## Held fixed

Best partition and embedding key; dense and bm25-ident retrieval reported separately. Tuning
workload W-REST, held-out workload W-GURU.

## Measured

Performance: recall@5 and MRR per retriever.
Support: none.
Complexity: trivial.
Feel, judged, tiebreak only: none.

## Correctness

Breadcrumbs must match the unit pointer exactly.

## Hypothesis

Breadcrumbs help BM25 and are neutral to slightly negative for dense on short units.

## Decision rule

- Recommend a value only if it beats or ties none on the held-out workload; otherwise keep none for
  the dense index and use breadcrumbs only in the BM25 field.

## Budget

Default.

## Out of bounds

Default.

---

# Experiment: Strict tool schemas or validate-and-retry against enum hallucination?

Slug: enum-guard
Mode: implementation
Caller: research, paper.md section 9.4
Drafted: 2026-11-07

## Question

Decide how filter tools constrain enum arguments (HTTP method, tag, enum values). Anthropic strict
tool use constrains sampling to the schema [74]; LangChain validates after emission [91].

## What varies

The enum guard on the find_operations tool.

## Arms

- control: plain str argument, no guard.
- naive: Literal enum in args_schema, ToolNode validation error returned to the model.
- strict: provider strict mode (grammar-constrained) with the same Literal schema.
- retry-mw: Literal schema plus ToolRetryMiddleware.

## Held fixed

Explicit-arm agent from card injection-mode; 200 queries that mention enum values, 20 percent with
values absent from the spec.

## Measured

Performance: invalid-argument rate, task success, extra LLM calls.
Support: provider availability of strict mode.
Complexity: lines of code.
Feel, judged, tiebreak only: none.

## Correctness

Graders check argument membership in the spec's enum sets.

## Hypothesis

strict drives invalid arguments to zero at no extra calls; naive and retry-mw reach near zero at
1-2 extra calls on the affected queries.

## Decision rule

- Priority: invalid-argument rate, then extra calls, then complexity; prefer the provider-agnostic
  arm when within 1 point.

## Budget

Default.

## Out of bounds

Default.

---

# Experiment: Normalise Postman collections natively or via conversion to OpenAPI-like records?

Slug: postman-normalise
Mode: implementation
Caller: research, paper.md section 11.1
Drafted: 2026-11-07

## Question

Decide the Postman adapter. No maintained Postman v2.1 -> OpenAPI converter exists (paper section
7.2), so the choice is between a native adapter and a custom converter feeding the OpenAPI pipeline.

## What varies

The Postman adapter: collection file -> units.

## Arms

- control: RecursiveJsonSplitter over the raw collection.
- naive: one unit per request item, raw JSON.
- native: one unit per request with folder breadcrumb, effective auth type (inherited), variable
  names and defining scopes, body mode, url parts; {{var}} left unresolved; responses' duplicated
  originalRequest dropped.
- via-openapi: convert each request to an OpenAPI-like operation record, then run the OpenAPI
  partitioner.

## Held fixed

Workload W-PM; best embedding key and retriever.

## Measured

Performance: request recall@5, MRR, tokens per unit.
Support: maintenance of any converter used.
Complexity: lines of code.
Feel, judged, tiebreak only: maintainability.

## Correctness

Every request in a collection appears in exactly one unit; effective auth matches Postman's
inheritance rule on a fixture set.

## Hypothesis

native and via-openapi tie on recall; native is simpler because it skips schema synthesis.

## Decision rule

- Priority: recall@5, then complexity.

## Budget

Default.

## Out of bounds

Default.

---

# Experiment: Which store for the MVP index?

Slug: mvp-store
Mode: implementation
Caller: research, paper.md section 11.2
Drafted: 2026-11-07

## Question

Decide the MVP store. Qdrant has the best documented nested filters and named vectors; pgvector +
jsonb keeps everything in Postgres; an in-process index needs no service.

## What varies

The index backend behind one interface: upsert(units), query(vector, text, filters, k).

## Arms

- control: in-process (numpy cosine + a Python BM25 + dict filters).
- naive: Chroma (flat metadata; nested fields flattened to dotted keys).
- qdrant: Qdrant with payload indexes and named vectors.
- pgvector: Postgres + pgvector + jsonb GIN.

## Held fixed

The same 50 W-GURU documents and query set; filters from card hybrid-filter.

## Measured

Performance: p50/p95 query latency, index size on disk, ingest time.
Support: maintenance (matrix.md), licence.
Complexity: lines of adapter code, services required.
Feel, judged, tiebreak only: operational burden.

## Correctness

All arms return identical top-k ids for exact (non-ANN) queries.

## Hypothesis

control is fast enough below about 100k units; qdrant wins filtered latency at scale.

## Decision rule

- Priority: correctness, then complexity (services required), then p95 latency.

## Budget

Default.

## Out of bounds

Default.
