# Schema-Aware Retrieval over JSON and YAML Documents: A Survey and a Reference Design for OpenAPI and Postman

Research report, json-rag repository. Written 2026-11-07. Status: survey and design; no code.
Companion files: [matrix.md](matrix.md) (library and product comparison with maintenance data),
[claims.md](claims.md) (claim ledger with verification results), [experiments.md](experiments.md)
(experiment cards).

## Abstract

Large JSON and YAML documents with a known schema, such as OpenAPI descriptions and Postman
collections, are increasingly read by LLM agents, but retrieval tooling treats them either as flat
text or as a list of tools. We survey retrieval and retrieval-augmented generation (RAG) for
semi-structured, tree-shaped documents, moving from schema-agnostic methods to schema-aware methods,
then to OpenAPI and Postman, then to other fixed-schema families. We organise twelve technique
families by mechanism, cost (index time, query latency, tokens injected) and maturity. We formalise
schema-driven partitioning: units of retrieval, object coherence, filterable versus embeddable
leaves, and rules for optional keys, unknown depth, open content and polymorphism. We analyse
reference resolution across JSON Schema drafts, OpenAPI 2.0 to 3.2 and Postman v2.1, with a
behaviour matrix of 17 resolvers built from source reads and capability probes. Evidence: 8
research tracks plus a verification wave: 756 ledgered claims, 36 papers, 74 libraries and
repositories and about 50 products. Findings: schema-driven indexing is mature in search engines, but
schema-guided chunking of JSON is a gap. No library or product combines path, enum and
natural-language retrieval with bounded reference expansion. The only OpenAPI chunking studies
favour endpoint-level units and fetch-on-demand agents, and no study tests reference handling,
structured filters or Postman. We collate the best parts of the reviewed systems into a reference
design with a multi-index layout, a query planner, budgeted assembly and a LangChain surface. We
give an MVP cut, an adapter interface for new families, an evaluation method, and a staged
screen-then-converge experiment plan for ten open design questions.

Keywords: retrieval-augmented generation; semi-structured documents; JSON Schema; OpenAPI; Postman;
chunking; reference resolution; tool retrieval; LLM agents; LangChain; Model Context Protocol.

## 1. Introduction

### 1.1 Problem

An OpenAPI description is a JSON or YAML tree whose shape is fixed by a published schema. Some of its
leaves are natural language (`summary`, `description`), some are closed vocabularies (`in`,
`type`, HTTP methods, `enum` lists), some are identifiers (`operationId`, component names), and some
are references (`$ref`) that point elsewhere in the same or another document. Real descriptions are
large: the Kubernetes aggregate is 4.3 MB with 829 definitions and 10,327 `$ref` keys; Stripe's has
1,538 component schemas; GitHub's has 10,899 `$ref` sites [137] (counts computed for this report,
claims T6-063..065 and T8-003..004 in claims.md). An agent that must find "the endpoint that
refunds a charge", "every operation whose `status` parameter accepts `pending`" or "the schema of
the response of `GET /v1/invoices/{id}`" needs retrieval that understands values, paths, object
boundaries, enums, natural-language fields and references at once.

The user question that motivated this report asks, in short: which retrieval approach suits
JSON/YAML documents; whether a Python library exists; whether it works with LangChain agents; how to
get semantic plus key/depth-based chunking, search and retrieval when some keys are fixed and others
optional, nesting depth is unknown, refs need resolving, and some keys are enums while others are
prose; whether the market offers this; what is token- and latency-efficient; how a fixed schema can
drive partitioning; and, for a from-scratch build narrowed to OpenAPI and Postman, what to target.
Appendix A maps every clause of that question to the section that answers it.

### 1.2 Why naive text chunking fails on JSON and YAML

Fixed-size or separator-based text splitting is the default in RAG frameworks. On a JSON or YAML
tree it fails in six ways, each documented below:

1. It cuts objects. A character window can end in the middle of an operation, so the retrieved
   chunk holds half a parameter list. Pesl et al. measured that splitting one endpoint into
   1024-token windows lowers recall from 66 to 40 against keeping the endpoint whole [21].
2. It drops the address. A chunk of serialised JSON loses the path to its root unless the splitter
   re-nests ancestors. LangChain's RecursiveJsonSplitter re-nests ancestor keys but emits no path
   string or pointer as metadata [90] (T3-004).
3. It mixes leaf kinds. Enum values, identifiers and prose share one text field, so an exact filter
   ("method = DELETE") becomes a fuzzy semantic match, and prose loses weight to boilerplate.
4. It ignores references. A chunk that says `$ref: '#/components/schemas/Charge'` is not
   self-contained, and inlining every reference copies shared components into every chunk; a
   synthetic 12-level diamond grows from 1,277 to 270,295 characters when fully inlined (T6-108).
5. It breaks on cycles. Recursive schemas (Stripe has 120 schemas in reference cycles [137], T6-064)
   make naive inlining infinite, and common resolvers either raise, emit cyclic objects that cannot
   be serialised, or silently replace the cycle with an unconstrained `{}` (section 6).
6. YAML parsing is lossy. Under YAML 1.1, `NO` becomes `false` and `0755` becomes 493; under both
   1.1 and 1.2 parsers an unquoted `3.10` becomes the float 3.1 (T6-110, T6-111, T6-116). Enum values
   and versions are corrupted before any chunking starts.

### 1.3 Contributions

- C1. A taxonomy of twelve technique families for retrieval over semi-structured trees, each with
  mechanism, strengths, weaknesses, cost model and maturity (section 4).
- C2. A formal-ish model of schema-driven partitioning: units, coherence, filterable versus
  embeddable leaves, and handling rules for optional keys, unknown depth, open content and
  polymorphism, with the verdict that schema-guided chunking is a gap (section 5).
- C3. A reference-resolution analysis across JSON Schema drafts, OpenAPI 2.0, 3.0, 3.1 and 3.2 and
  Postman v2.1, including a cycle census of three public descriptions and a 17-resolver behaviour
  matrix backed by capability probes (section 6).
- C4. A survey of papers, libraries and products with maintenance data, and one capability-by-system
  matrix (sections 7 and 8, matrix.md).
- C5. A reference design that collates the best parts of the reviewed systems, with an explicit MVP
  cut, a LangChain/LangGraph surface and an adapter interface (section 11).
- C6. A classification of 28 other fixed-schema document families or family groups and a ranked list of next targets
  (section 12).
- C7. An evaluation methodology, pinned workloads, and a screen-then-converge experiment plan that
  answers ten open design questions with nine phase cards, screening environment factors before
  crossing design factors (section 13, experiments.md).

### 1.4 Method

The research ran as eight parallel tracks on 2026-11-07: techniques (T1), literature (T2), Python
libraries (T3), other-language prior art (T4), market (T5), reference resolution and schema
semantics (T6), agent integration (T7) and extensibility (T8). A second wave ran adversarial
verification of 30 load-bearing claims against their primary sources (V1) and a gap sweep for
missing work, emphasising 2025-2026 (V2). Every claim is recorded in claims.md with its source,
access date, the source's publication or update date, an evidence type (paper result, code read,
code run, docs, vendor claim, inference, secondary lead) and a confidence level. Library behaviour
was established from source code where documentation was vague; ambiguous resolver behaviour was
settled by small capability probes on synthetic fixtures (evidence type code-run). No design choice
was settled by measurement in this run; those questions are written as a staged experiment plan, in
which cheap screens decide which factors and levels to carry before a converged design measures only
those (section 13). In prose,
"measured" means a paper result or code-run probe, "claimed" means vendor or author claim without
reproducible method, and "inferred" means the authors' reasoning. Claim identifiers such as T6-064
refer to rows of claims.md; bracketed numbers refer to section 16.

## 2. Scope and terminology

Terms are defined once here.

- Document: one parsed JSON or YAML value (one YAML stream may hold several documents).
- Schema: a machine-readable description of valid documents (JSON Schema, or a format whose own
  meta-schema is known, such as the OpenAPI or Postman schema).
- Node: any value in the document tree; addressed by a JSON Pointer (RFC 6901) [1].
- Leaf: a node whose value is a scalar.
- NL leaf: a leaf whose value is prose meant for humans (`description`, `summary`, `title`).
- Filterable leaf: a leaf with a closed or exact-match value domain (enum, const, boolean, HTTP
  method, parameter location, identifier).
- Unit: the retrievable item stored in an index; it has a root node, a type and a pointer.
- Object coherence: the property that a unit holds a semantically complete object (an operation,
  a schema, a request) rather than an arbitrary fragment.
- Reference (ref): a node that points to another node, by URI and JSON Pointer (`$ref`), by anchor
  (`$anchor`, `$dynamicAnchor`), or by name (discriminator mapping, tag, security scheme name).
- Implicit injection: context added to the LLM prompt automatically by the application.
- Explicit retrieval: context fetched by the LLM through a tool call it chooses to make.

## 3. Background

### 3.1 JSON Schema

JSON Schema has gone through drafts whose referencing rules differ in ways that matter for
retrieval (Table 1). In draft-04 and draft-07, an object with `$ref` is a pure reference and other
members are ignored [5][6]. From 2019-09, `$ref` is an applicator and sibling keywords are evaluated
alongside it [4]. 2020-12 adds `$dynamicRef` and `$dynamicAnchor`, whose target depends on the
evaluation path, and defines Compound Schema Documents for bundling [3] (T6-005..014). 2020-12 also
says a resolved `$ref` URI is an identifier, not a locator, and that implementations should not
assume a network fetch (T6-010). Open-content keywords matter for partitioning:
`additionalProperties` sees only `properties` and `patternProperties` of the same schema object,
while `unevaluatedProperties` sees through composition (T6-016, T6-017).

Table 1. JSON Schema referencing by draft (claims T6-001..018).

| axis | draft-04 | draft-06/07 | 2019-09 | 2020-12 |
|---|---|---|---|---|
| identifier | id | $id | $id, $anchor | $id, $anchor, $dynamicAnchor |
| reuse container | definitions | definitions | $defs | $defs |
| $ref siblings | ignored | MUST be ignored | evaluated | evaluated |
| dynamic refs | none | none | $recursiveRef "#" only | $dynamicRef |
| bundling rules | none | none | none normative | Compound Schema Document |
| open content | additionalProperties, patternProperties | + if/then/else | + unevaluatedProperties | unevaluatedProperties sees composition |

### 3.2 OpenAPI 2.0, 3.0, 3.1 and 3.2

OpenAPI 2.0 (2014) uses JSON Reference with canonical dereferencing only and a Draft 4 subset
without `oneOf`/`anyOf` [7]. OpenAPI 3.0.x has Reference Objects resolved "as defined by the JSON
Reference specification and not by the JSON Schema specification", with siblings ignored, and a
Schema Object that is an extended subset of an older JSON Schema draft with a separate `nullable`
keyword [8] (T6-023, T6-024). OpenAPI 3.1 aligns the Schema Object with JSON Schema 2020-12, adds
`jsonSchemaDialect`, `webhooks` and `components.pathItems`, removes `nullable` in favour of type
arrays, and lets a Reference Object override only `summary` and `description` [9] (T6-025..029).
OpenAPI 3.2.0 was released on 2025-09-19, the same day as 3.1.2 [10] (T6-019). It adds `$self` as
the document's base URI, `components.mediaTypes`, discriminator `defaultMapping`, the `query` HTTP
method and `additionalOperations`, the `querystring` parameter location and hierarchical tags
(T6-030, T6-036, T6-037, T6-040). It also makes parsing rules normative: documents must be parsed
fully before any reference is declared unresolvable, fragment-only parsing is undefined, and
several connections are by name rather than URI (discriminator mapping names, tags, security
requirement names, Link `operationId`) (T6-031, T6-032, T6-034). Its security section requires
tooling to detect reference cycles (T6-041). Arazzo 1.1.0 (2026-05-17) describes workflows across
OpenAPI operations, addressed by `operationId` or by source URL plus JSON Pointer [11] (T6-042).

Table 2. OpenAPI and Postman on the referencing axes (claims T6-019..051).

| axis | OAS 2.0 | OAS 3.0.x | OAS 3.1.x | OAS 3.2.0 | Postman v2.1 |
|---|---|---|---|---|---|
| ref mechanism | JSON Reference | Reference Object (JSON Reference) | Reference Object + 2020-12 $ref in schemas | as 3.1 + $self | none; {{var}} and inheritance |
| ref siblings | ignored | ignored | Reference Object: summary/description override; Schema Object: evaluated | same | n/a |
| reuse location | definitions, parameters, responses | components | components + pathItems, webhooks | + mediaTypes | collection/folder variables, auth, events |
| nullability | not in spec | nullable | type arrays | type arrays | n/a |
| polymorphism | allOf + discriminator string | oneOf/anyOf/allOf + Discriminator Object | full 2020-12 | + defaultMapping | body.mode, url string or object |
| multi-document rules | unspecified | JSON Reference | full parse implied | MUST parse fully | single file |

### 3.3 Postman Collection v2.1

A Postman collection is itself described by a draft-04 JSON Schema [12] (T6-043). It has no `$ref`.
Items are requests or item groups (folders), nested to arbitrary depth (T6-044). Reuse happens by
inheritance and templating: `auth` may be set at collection, folder or request level, and a request
set to inherit takes its parent's auth [12][14] (T6-045, T6-046); variables live in global,
collection, environment, data and local scopes, the narrowest wins, and references use `{{name}}`
[13] (T6-047); pre-request and test scripts run collection first, then folder, then request [15]
(T6-048). A request's `url` is either a string or a broken-down object, and each saved response
embeds a full copy of the original request, duplicating content (T6-050, T6-051). A retrieval
normaliser for Postman therefore computes the effective context of each request (folder breadcrumb,
effective auth type, variable names and scopes) rather than resolving references.

### 3.4 YAML

YAML 1.2.2 resolves booleans only from `true`/`false` in three capitalisations and requires `0o`
for octal [16] (T6-109). PyYAML implements YAML 1.1 and ruamel.yaml implements 1.2, and they
disagree on the same file (Table 3). Anchors and aliases are loaded as shared objects, so an alias
fan-out loads in milliseconds and explodes only when traversed or serialised: a 6-level, 9-way
fan-out became 531,441 leaf strings in JSON (T6-062). The `<<` merge key is applied by both parsers
although the 1.2.2 text does not define it (T6-113). Multi-document streams need `load_all`
(T6-114). Only ruamel's round-trip mode exposes line and column per key, which a retriever needs to
cite provenance (T6-115).

Table 3. YAML quirks observed by probe (PyYAML 6.0.3 vs ruamel.yaml 0.19.1; claims T6-110..116).

| input | PyYAML (1.1) | ruamel (1.2) | retrieval impact |
|---|---|---|---|
| NO, no, off | false | string | enum values corrupted under 1.1 |
| yes, on | true | string | same |
| 0755 | 493 | 755 | parsers disagree |
| 0o755 | string | 493 | parsers disagree |
| 2001-12-14 | date | date | not a JSON value |
| 3.10 | 3.1 | 3.1 | versions lose digits |
| << merge | applied | applied | merged keys lack one source position |
| two documents | safe_load errors | load_all works | pointer needs a document index |
| positions | none | .lc line/column | provenance possible only with ruamel |

### 3.5 Path languages

Four path languages appear in the systems reviewed. JSON Pointer (RFC 6901) addresses exactly one
value and cannot select sets [1] (T1-003). JSONPath (RFC 9535, 2024) selects node sets with filter
expressions and defines Normalized Paths, a unique canonical path per node, which makes a stable
unit identifier [2] (T1-001, T1-002). JMESPath and jq are query languages with projections and
transforms, available in Python as jmespath and jq bindings [17][18]. Database dialects add their
own: PostgreSQL's jsonpath can use a GIN index only for equality chains of accessors (T1-005) [111],
and DuckDB supports a JSONPath subset plus JSON Pointer [106] (T1-006). Healthy Python
implementations exist for all of these (python-jsonpath is RFC 9535 compliant, jsonpath-ng and
jmespath are widely used; T3-074) [106].

## 4. Taxonomy of structured-document retrieval (RQ1)

### 4.1 Families

Twelve technique families appear in the literature and in engineering practice. Figure 1 groups
them by what they index and where the LLM sits.

Figure 1. Taxonomy of retrieval techniques for semi-structured trees.

```mermaid
flowchart TB
  R[Retrieval over semi-structured trees]
  R --> U[Unit formation]
  R --> X[Index structures]
  R --> L[LLM in the loop]
  R --> T[Tool and API retrieval]
  U --> U1[Recursive JSON splitting]
  U --> U2[Flatten to path text]
  U --> U3[Typed-element and AST chunking]
  U --> U4[Schema-guided partitioning - gap]
  X --> X1[Path and pointer indexes]
  X --> X2[Key/value and enum inverted indexes]
  X --> X3[Field-level dense vectors on NL leaves]
  X --> X4[Hybrid sparse + dense + filter]
  X --> X5[Multi-vector, late interaction, late chunking]
  X --> X6[Object-coherence indexes: nested, block join]
  L --> L1[Summary trees: RAPTOR]
  L --> L2[Reasoning over a tree: PageIndex]
  L --> L3[Graph RAG over extracted or explicit edges]
  L --> L4[Text-to-query: JSONPath, jq, SQL]
  L --> L5[Agent drill-down tools]
  T --> T1[Tool retrieval and tool search]
  T --> T2[Code over the spec]
  T --> T3[Semi-structured KB retrieval: STaRK]
```

### 4.2 Technique table

Table 4 summarises each family. Cost columns are inferred from the mechanism unless a source
measured them; no cost was measured in this run.

Table 4. Techniques, mechanisms and cost model (claims T1-001..075, T2, T4, T5).

| technique | mechanism | good at | bad at | index cost | query latency | tokens injected | maturity |
|---|---|---|---|---|---|---|---|
| Recursive JSON splitting [90][133] | pack whole subtrees under a size cap; recurse into oversize ones | valid-JSON chunks, no model | object boundaries, enum vs NL, refs | low | retriever-bound | chunk size (2000 chars default) | library feature |
| Flatten to path text [96] | every leaf as "path words value", one node per top-level object | cheap key semantics for BM25 and dense | no size cap, no pointers, mixed leaf kinds | low | retriever-bound | whole object | library feature |
| Typed-element / AST chunking [45][115][116] | parse into typed units, split oversize, merge siblings | units of meaning; cAST +4.3 Recall@5 on code | needs a grammar; no JSON Schema implementation | low-medium | retriever-bound | unit plus metadata | library / research |
| Path and pointer indexes [1][2][109][111] | index (path, value) pairs; address nodes by pointer | exact lookups, stable ids | no semantics; GIN uses equality only | low | low | matched nodes | production |
| Key/value and enum indexes [107][110] | keyword, integer, bool indexes on declared paths as pre-filters | enum and fixed-key filters | must be declared; open keys explode mappings | low | low | none | production |
| Field-level dense vectors [107][110][114] | embed only declared NL fields; named vectors | semantic match on prose leaves | short leaves are weak context | medium | low-medium | matched unit | production |
| Hybrid sparse + dense + filter [48][107] | BM25 plus dense, fused (RRF), with metadata pre-filter; filtered ANN | exact identifiers plus meaning | filter selectivity can hurt ANN recall | medium | low-medium | top-k units | production |
| Multi-vector / late interaction / late chunking [44][46][107] | many vectors per unit; pool per chunk after full-document encoding | fine-grained match, context-aware chunk vectors | storage grows; long-context encoder needed | high | medium | matching unit | library feature |
| Object-coherence indexes [110][112][113][107][114] | index each array element as its own hidden unit or test conditions per element | same-object multi-field conditions | cost limits (ES: 100 nested mappings, 10,000 objects per doc) | medium-high | low-medium | matched element | production |
| Summary trees (RAPTOR) [43] | cluster and summarise bottom-up | multi-level synthesis (QASPER F1 55.7) | many LLM calls; ignores known structure | high | medium | summaries plus leaves | research / library |
| Reasoning over a tree (PageIndex) [69] | LLM walks a tree index, no vectors | traceable navigation | multiple LLM calls; vendor-only numbers | medium | high | node summaries plus sections | library (vendor-claim) |
| Graph RAG [47][68][66] | LLM-extracted entity graph or explicit edges; community summaries | multi-hop and global questions | extraction cost; lossy for already-structured data | high | medium | community summaries | research / library |
| Text-to-query [96][57] | LLM writes JSONPath, jq or SQL; engine executes | exact, aggregate, structural questions | wrong paths; whole schema in prompt; SQL safety | none | medium | schema plus results | library feature (JSONalyze deprecated to experimental) |
| Agent drill-down [93] | list_keys / get_value tools by path | unknown shape, small context per step | many round trips; truncation | none | high | small per step, grows with steps | library feature |
| Tool retrieval and tool search [24][33][34][71][75] | retrieve tool or operation definitions before or during the call | cutting definition tokens at scale | retrievers weak on tools (ToolRet nDCG@10 34) | low-medium | low-medium | retrieved definitions | production |
| Code over the spec [77][78] | model writes code against a resolved spec object in a sandbox | very large specs, arbitrary filters | needs a sandbox; no ranking; per-query code writing | low | medium-high | code results only | production (vendor) |
| Semi-structured KB retrieval [39][40][41] | queries mix textual properties with relational constraints | frames the text-plus-relation split | benchmarks, not a method | n/a | n/a | n/a | research |
| Contextual / path-header prefixes [70][135] | prepend LLM context or a breadcrumb before embedding and BM25 | disambiguating small chunks | LLM cost; one lead reports dense dilution | medium | low | unit plus header | vendor-claim / lead |

### 4.3 What the taxonomy says about JSON and YAML

Three observations organise the rest of the paper.

First, the families split along the two kinds of leaf in a known-schema document. Path, key/value
and object-coherence indexes serve filterable leaves and structure; field-level dense vectors and
hybrid retrieval serve NL leaves. No single family serves both, so a design for OpenAPI needs at
least one index of each kind and a planner that routes between them (section 11.3). STaRK frames the
same split for knowledge bases: queries combine relational constraints with textual properties, and
the best published retrievers still reach only about 41 percent Hit@1 on its academic split [39]
(T2-098). TableRAG is the closest published analogue to key-plus-value indexing: retrieving schema
(column names) and cell values separately beat reading the schema alone, 49.2 versus 43.1 accuracy
on ArcadeQA [42] (T2-102).

Second, the chunkers that exist for JSON are schema-blind. RecursiveJsonSplitter fills a chunk with
whole subtrees up to a character budget and recurses, so it keeps valid JSON but cuts or packs
operations by size [90] (T3-002..006). JSONNodeParser flattens leaves into "path words value"
lines, one node per top-level object, with no size cap [96] (T3-026). Mastra ports the same
recursive design to TypeScript [133] (T4-053). The only dedicated JSON chunker found that records a
source path per chunk, dataknobs-xization, documents no schema or reference awareness and has three
GitHub stars [118] (T3-061, T3-062). Two adjacent structures are not chunkers: jXBW, a compressed
index for substructure search over JSONL records [49], and row-tree chunking for tables, which splits
at field boundaries [50] (T1-052, T1-053). The structural analogue that works is cAST, which splits large
syntax-tree nodes and merges small siblings under a size limit and reports +4.3 Recall@5 on RepoEval
and +2.67 Pass@1 on SWE-bench [45] (T1-034, T2-106).

Third, LLM-in-the-loop methods trade index design for query-time cost. Summary trees, graph
extraction and reasoning over a tree all spend LLM calls that a known schema makes unnecessary for
structure: the document already has a hierarchy and explicit edges. RAPTOR clusters by embedding
similarity [43]; for a JSON tree the hierarchy is given, so a schema-derived tree could replace
clustering (inference, untested; T1-069). A 2026 study found that a typed knowledge graph over
OpenAPI services alone gave no gain over chunk retrieval, while adding process-chain edges (from
BPMN and OData metadata) raised task completion from 10.3 to 38.7 percent [66] (V2, abstract-level).
Graph structure helps when it adds relations the spec does not already make explicit.

## 5. Schema-driven partitioning (RQ2)

### 5.1 Prior work: indexing is mature, chunking is a gap

Every search engine and vector database surveyed takes its filter-versus-text-versus-vector
decisions from a declared mapping or schema: Elasticsearch (keyword, text, semantic_text, nested,
flattened) [110], MongoDB Atlas Search (embeddedDocuments) [112], Solr (nested block documents)
[113], Vespa (struct fields with per-field indexing and sameElement) [114], Qdrant (payload index
types, nested filter, named vectors) [107], Weaviate (indexFilterable, skip-vectorisation per
property) [108] and Milvus (JSON path index with a declared cast type) [109] (T1-007..026, T1-065).
These systems answer the object-coherence question concretely: a cross-field condition over an
array of objects needs each element indexed or evaluated as its own unit, otherwise conditions match
fields of different elements (Elasticsearch documents this failure for plain object arrays) (T1-010,
T1-070). They also answer the open-key question: Elasticsearch's flattened type indexes every leaf
of an object as a keyword, which avoids mapping explosion at the cost of typing and numeric ranges
(T1-012).

What is missing is the link from a JSON Schema to those decisions. No engine reads a JSON Schema's
`enum`, `format`, `description` or array-of-object structure to choose keyword, text, vector or
nested handling; the only schema-to-mapping converters found are small community tools that map
types to field types and list `$ref` as unsupported (T1-063..066). Tensorlake extracts document
content into a user's JSON Schema, which is the reverse direction, and its "schema chunks" mechanism
could not be confirmed from its docs [149] (T1-030). No paper on schema-guided
chunking of JSON was found by searches along several lines (T1-062, V2 saturation note). The two
OpenAPI chunking papers evaluate endpoint-level and format-specific chunking but do not state a
schema-driven method [21][22] (T1-054, T1-055). The verdict for RQ2 is therefore: schema-driven
indexing is mature prior art; schema-guided partitioning of JSON documents is a gap. Product leads
that suggested otherwise did not survive checking. Pinecone documented a "Context Engine" alpha
whose quickstart, per search-engine snippets only, declared embedded fields by JSONPath (example
`$.details.description`). On 2026-11-07 its overview and quickstart pages return HTTP 404, it is
absent from the docs navigation and llms.txt, the Wayback Machine has no capture, and the Python SDK
alpha tag v7.3.1.alpha1 (2025-10-03) shows only a free-form `DocumentSchema.fields` map. Current docs
describe document-schema indexes without JSON-path syntax [88]. The best reading is an alpha that was
documented and then removed; no primary source shows a rename (T1-028, T5-065..067; V1 C30,
unverifiable).

### 5.2 Model

Let a document be a rooted labelled tree D = (N, E), where each node n has a JSON Pointer p(n), a
kind (object, array, scalar) and, after schema binding, a schema node sigma(n). Let the schema S be
a JSON Schema (possibly with references) and let bind(D, S) assign to each node the subschema that
validates it, following `properties`, `items`, `additionalProperties`, `patternProperties` and
composition keywords. References in S and in D are resolved to edges, not inlined (section 6).

Leaf classes. Each leaf n gets one class from its schema node and key:

- F (filterable): sigma(n) has `enum` or `const`, or type boolean, or the key is in a declared set of
  closed-vocabulary keys (for OpenAPI: `in`, `type`, `format`, `style`, HTTP method keys, `required`,
  `deprecated`), or the value is an identifier (`operationId`, component name, `tags` entries).
- T (embeddable text): type string without `enum`, and the key is in a declared set of NL keys
  (`summary`, `description`, `title`, and declared extensions such as `x-llm-description`), or the
  string length exceeds a threshold and the key is not an identifier key.
- V (value): any other scalar (numbers, patterns, defaults, examples). Values are stored for exact
  lookup and returned with the unit, but not embedded by default.
- R (reference): the node is a reference; it becomes an edge.

Unit roots. A node is a unit root if its schema node is in a declared set of unit types U. For
OpenAPI, U contains Operation (`/paths/{path}/{method}`), Component Schema
(`/components/schemas/{name}`), Parameter, Response, Request Body and Webhook objects when they are
components, Path Item when it carries shared parameters, and the root Info/Servers/Security block as
one "spec card" unit. For Postman, U contains Request items and Folder items. A unit is the subtree
under a unit root, cut at descendant unit roots and at references: a descendant unit root or a
reference target is replaced by a typed stub that carries its pointer and title.

A unit record is the tuple

u = (id, type, pointer, parent, children, F(u), T(u), V(u), edges(u), size(u))

where id is the RFC 9535 Normalized Path or JSON Pointer of the root plus the document URI, parent
and children are unit ids (the structural tree), F(u) is a map from relative path to filterable
values (the payload for exact filters), T(u) is a map from relative path to NL text (the input to
the dense index, possibly in several views), V(u) is the remaining values, edges(u) are the typed
references leaving u, and size(u) is its token count under a fixed tokenizer.

Coherence. A partition P of D into units is coherent if (a) every unit root is an instance of a type
in U, (b) every leaf belongs to exactly one unit, (c) every unit's leaves are reachable from its
root without crossing another unit root, and (d) every cross-unit relation is an explicit edge
(structural parent/child or reference). Coherence makes a unit self-describing up to its edges,
which is what lets result assembly decide how much of the neighbourhood to render.

Size bound. If size(u) exceeds a budget B, u is split at its largest child subtrees (each becomes a
sub-unit with a parent pointer to u) until every piece fits, and pieces below a floor b are merged
with siblings, as cAST does for syntax trees [45]. The parent keeps a compact outline of its
sub-units so that a hit on any piece can return the outline.

### 5.3 Handling rules

The rules below cover the cases named in RQ2. Each cites the evidence that motivates it; where none
exists, the rule is marked as design inference.

1. Fixed keys. Keys declared in `properties` become schema-level fields with known classes, so the
   filter planner knows every filterable path before any document is seen. An optional key that is
   absent simply contributes no value; its presence or absence can itself be a boolean filter
   (`has_requestBody`). This is the main benefit of a known schema: the field catalogue is complete
   even when instances are sparse (design inference).
2. Optional keys. Required-ness comes from the schema's `required` list; optional keys are not
   expected in every unit and never produce empty-string embeddings. Postman's inherited fields
   (auth, variables, scripts) are optional at each level and must be computed down the folder tree
   (section 3.3).
3. Unknown depth. Unit boundaries are defined by schema types, not by depth. Recursion stops at unit
   roots and references, so arbitrary nesting yields more units rather than deeper ones. For
   schemaless subtrees (free-form `example` values, `additionalProperties: true`), a depth cap and
   the recursive splitter apply as a fallback.
4. Arrays of objects. An array whose `items` schema is an object type in U produces one unit per
   element (object coherence across arrays, as in Elasticsearch nested and MongoDB embeddedDocuments;
   T1-010, T1-015). Arrays of scalars stay inside the parent's F or V maps.
5. Open maps (`additionalProperties`, `patternProperties`). The map becomes a container unit whose
   keys are stored as a filterable attribute (`map_keys`) and whose values follow their own schema.
   `paths` in OpenAPI and `components/schemas` are open maps by this rule. `patternProperties` keys are
   stored as regex metadata, not as property names (T6-016; design inference).
6. Composition with `allOf`. Index the component as authored, plus a derived "effective properties"
   view from an allOf merge (allof-merge or json-schema-merge-allof style), flagged lossy when the
   merge fails or when `additionalProperties: false` interacts with siblings, because
   `additionalProperties` does not see allOf siblings [134] (T6-016, T6-105, T6-106).
7. Alternatives with `oneOf`/`anyOf`. One unit per variant with a parent pointer and variant index;
   the parent lists variant titles. Discriminator values become filterable attributes and mapping
   entries become typed edges (value -> schema), with OAS 3.2 `defaultMapping` and the rule that an
   ambiguous mapping value is read as a name unless prefixed with "./" (T6-037, T6-038).
8. `unevaluatedProperties`, `if/then/else`, `dependentSchemas`. Keep inline in the parent unit;
   record "closed across composition" as a flag; do not flatten (T6-017, T6-018).
9. References. Each reference target that is a unit root becomes its own unit; the reference site
   becomes an edge with type (ref, dynamic-ref, discriminator-mapping, implicit-name, allOf-parent)
   and, for OpenAPI 3.1+ Reference Objects, a sibling overlay holding `summary`/`description`
   overrides (T6-025, T6-026, T6-117). Section 6 gives the semantics.
10. Vendor and LLM extensions. `x-` keys that carry LLM-facing descriptions (for example Speakeasy's
    `x-speakeasy-mcp`, Redocly's `x-mcp`, `x-mcp` in openapi-mcp-generator) are read as T leaves
    with a documented precedence over plain `description`; none of these extensions is registered
    with the OpenAPI Initiative, so the adapter config lists them explicitly [147] (V2). OpenAPI
    Overlays can add such metadata without editing the source document [147].

### 5.4 What the evidence says about embeddable fields

The partition rules fix what a unit is; which text of a unit to embed is an empirical question with
partial answers. On the TMDB API, embedding the whole endpoint minus examples and request body gave
recall 75 at k=10, while embedding only title, descriptions, verb and path gave 58 [21] (T2-009,
T2-010). Parameter and schema text therefore carries retrieval signal once operations are complex.
Several embeddings per endpoint, each from a different field subset (path plus description; plus
parameters; plus response schema), reached 95.2 percent top-5 accuracy, the best OpenAPI retrieval
number found [23] (T2-038). For tools generally, appending synthetic user questions to the indexed
text raised Recall@5 from 0.83 to 0.912 [32] (T2-072), while replacing the text with those questions
lowered nDCG@5 from 0.63 to 0.49 [30] (T2-068). Hand-weighting of name, description and parameter
fields did not beat plain concatenation [32] (T2-073). NL-field quality is itself a risk: in an audit
of 856 MCP tools, 97.1 percent of descriptions had at least one defect, and automatically
augmenting them raised median task success by 5.85 points but made 16.7 percent of cases worse
[62] (V2, abstract-level). The design consequence is the multi-view T(u) in the unit record and an
optional, measured augmentation step (experiment question embed-fields).

### 5.5 Partition-rule configuration

A family adapter declares its partition rules as data. For OpenAPI 3.x the declaration has this
shape (illustrative, not an implementation):

```yaml
family: openapi
versions: ["2.0", "3.0", "3.1", "3.2"]
unit_types:
  operation:   {match: "/paths/*/{get,put,post,delete,options,head,patch,trace,query}", id: "{method} {path}"}
  path_item:   {match: "/paths/*", keep_fields: [parameters, servers, summary, description]}
  schema:      {match: "/components/schemas/*", id: "schema:{name}"}
  parameter:   {match: "/components/parameters/*"}
  response:    {match: "/components/responses/*"}
  spec_card:   {match: "/", keep_fields: [info, servers, security, tags], max_tokens: 600}
filterable_keys: [in, type, format, style, required, deprecated, operationId, tags, enum, const, method, readOnly, writeOnly]
embeddable_keys: [summary, description, title, x-llm-description]
embeddable_precedence: [x-speakeasy-mcp.description, x-mcp.description, description, summary]
ref_resolver: openapi            # version-aware sibling rules, section 6
array_units: [parameters, servers, tags]
size: {tokenizer: o200k_base, max_unit_tokens: 1200, min_unit_tokens: 40}
```

## 6. Reference resolution (RQ3)

### 6.1 Semantics that a retriever must respect

Three rules in the specifications decide what a resolved unit means.

Sibling rules depend on version and object type. JSON Reference and draft-04/07 ignore siblings of
`$ref`; OpenAPI 2.0 and 3.0 Reference Objects inherit that rule; from JSON Schema 2019-09 siblings
are evaluated; OpenAPI 3.1 and 3.2 split the two cases, letting a Reference Object override only
`summary` and `description` while a Schema Object's `$ref` follows 2020-12 [5][6][8][9][10]
(T6-001..005, T6-023..026). No single sibling policy is correct across versions (T6-117).

Identifiers are not only pointers. 2020-12 adds `$anchor` (plain-name fragments) and
`$dynamicRef`/`$dynamicAnchor` (targets chosen by dynamic scope) [3] (T6-006..009). OpenAPI 3.2 adds
`$self` as the base URI and lists implicit connections that resolve by name, not URI: discriminator
mapping names, tags, security requirement names and Link `operationId` (T6-030, T6-034).

Resolution is not retrieval. 2020-12 says a `$ref` URI is an identifier and implementations should
not assume a network operation; OpenAPI 3.2 says implementations should let users supply documents
with their intended URIs so references resolve without fetching (T6-010, T6-033). Remote fetching
during resolution is therefore optional and, as section 6.4 shows, a security risk.

Postman has no references (section 3.3); its normaliser computes inherited context instead.

### 6.2 Cycles are real and API-dependent

A census of component-schema references (Tarjan strongly connected components over
schema-to-schema `$ref` edges) on three public descriptions, pinned on 2026-11-07, found [137]
(T6-063..066; Stripe figures re-computed and confirmed by V1 C21):

- Stripe spec3.json (OpenAPI 3.0.0): 1,538 schemas; 7 cyclic components covering 120 schemas; the
  largest has 97 members (account, application_fee and others); self-loops on invoice, issuing.card
  and payout.
- Kubernetes swagger.json (Swagger 2.0): 829 definitions; 4 cyclic components covering 5 schemas,
  including the JSONSchemaProps self-loop.
- GitHub api.github.com.json (OpenAPI 3.0.3): 1,010 schemas and 10,899 `$ref` sites; no cycles among
  component schemas.

All three use only fragment-local references (zero external `$ref` values). Cycle handling is
mandatory for any general resolver, and OpenAPI 3.2's security considerations require cycle
detection (T6-041).

### 6.3 Inlining blows up even without cycles

Eager dereferencing copies a shared component at every use. With diamond-shaped reuse the copy count
grows exponentially with depth: a synthetic 12-level fixture, each level referencing the level below
twice, grew from 1,277 to 270,295 characters under langchain-core's deep inlining, a factor near
2^12 (T6-108, code-run). A third-party maintainer reports that naive per-use inlining of Stripe's
charge schema visited more than 20 million nodes, against 64,415 after sharing first resolutions
[136] (T6-107, secondary). A Rust MCP server's source comment reports that path-only cycle cutting on
the Microsoft Graph description reached a 165 GB footprint, which motivated a node budget [126]
(T4-045, one author's claim). No systematic published measurement of dereferenced size on real specs
was found; experiment question ref-render proposes one.

### 6.4 Resolver behaviour

Table 5 combines source reads and capability probes. Probes used synthetic fixtures: an OpenAPI 3.1
document with a self-referencing schema, a Schema Object `$ref` with a sibling `description`, a
Reference Object with a `description` override and an external relative file reference (T6
section 8).

Table 5. Resolver behaviour (claims T6-052..106, T3-016..055, T4-004..019).

| resolver (version) | OAS support | 2020-12 anchors / dynamic refs | external files | remote URLs (default; disable) | cycle policy | output | provenance |
|---|---|---|---|---|---|---|---|
| jsonref 1.1.0 [100] | format-agnostic | no; $anchor fails | yes (file://) | fetched by default, SSRF-capable; custom loader | cyclic proxies; plain dicts fail json.dumps | lazy proxies or eager | yes while proxies kept |
| prance 26.7.19.0 [101] | 2.0-3.2 (3.1/3.2 via openapi-spec-validator) | no | yes | yes; RESOLVE_* bitmask | raise (default); keep ref; permissive stub with x-recursive-ref | eager with structural sharing | stubs only |
| referencing 0.37.0 [102] | n/a (JSON Schema) | yes, incl. $recursiveRef, $dynamicAnchor | only via user retrieve | never automatic | n/a (lookup only) | lazy lookup API | every lookup is a URI |
| jsonschema-path 0.5.0 [103] | used for 2.0-3.2 | via referencing | yes | fetched by default; pass handlers | walks cycles lazily | lazy accessor | path parts |
| openapi-spec-validator 0.9.0 [104] | 2.0-3.2 | via jsonschema | yes | as jsonschema-path | accepts cyclic specs | validation only | n/a |
| openapi-pydantic 0.6.0 [105] | 3.0, 3.1 models | fields only | no | no | n/a | typed models, no resolver | n/a |
| langchain-core dereference_refs [90] | used for 3.1 target | no | ValueError | no | recursive occurrence becomes sibling-only object, often {} | eager | no |
| LlamaIndex OpenAPIToolSpec 0.7.0 [96] | any | no | via deprecated RefResolver | via RefResolver | no guard | eager | no |
| Haystack OpenAPIServiceToFunctions [97] | 3.x | no | as jsonref | as jsonref defaults | as jsonref | lazy proxies | no |
| FastMCP 4.1.6 [98] | 3.0, 3.1 | no | ValueError | no | refs kept as $defs names; visited set | partial ($defs in tool schemas) | names only |
| json-schema-ref-parser 16.0.5 [121] | format-agnostic | nested $id only | yes | yes; private hosts blocked by default | object cycles (default), ignore, or throw; maxDepth 500 | bundle and dereference | callbacks, $refs map |
| @scalar/openapi-parser 0.29.20 [123] | 2.0-3.2 | TODO | plugin | plugin; private hosts blocked | SELF_REFERENCE error; cyclic graph otherwise | dereference in place | callback |
| Redocly openapi-core 2.76.0 [122] | 2.0-3.2 | not verified | yes | yes; keep URL refs | dereferenced JSON fails on cycles | bundle or dereference | not verified |
| libopenapi v0.42.3 [119] | 2.0-3.2 | $dynamicRef modelled | off by default | off by default | detected and classified (array, polymorphic, infinite); ignore options | bundle inline or composed | origins and YAML nodes |
| kin-openapi v0.153.0 [120] | 2.0-3.1, part of 3.2 | partial | gated flag | gated; custom reader bypasses flag | visited sets | Ref and Value kept side by side | Ref string kept |
| swagger-parser (Java) 2.1.48 [131] | 2.0-3.1 | not verified | yes | allow/block lists | not verified | resolve, resolveFully, flatten | not verified |
| min-mcp 0.3.0 [126] | 3.x | no | no | no | path-cycle cut to {"$circular"}; 10,000-node budget; deepening passes with {"$omitted"} | budgeted inline | markers carry the ref |

Four observations follow. Only `referencing` implements the 2020-12 identifier machinery among the
Python tools (T6-079). Sibling handling is wrong in one direction or the other everywhere: jsonref
by default, prance and jsonschema-path drop siblings including the 3.1 `description` override,
while LangChain, Scalar and Redocly merge siblings over the target regardless of version (T6-069,
T6-077, T6-081, T6-087, T6-097, T6-099). The agent-framework resolvers are the weakest: LangChain
silently weakens recursive schemas to `{}`, LlamaIndex has no cycle guard, and none keeps
provenance (T6-086, T6-089). Defaults for remote fetching differ: jsonref really attempted a
loopback connection in a probe, jsonschema-path fetches http, https and file by default, while
referencing never fetches and libopenapi has file and remote references off by default (T6-052,
T6-054, T6-055, T6-059). libopenapi's cycle reporting is the most informative policy found. Each
cycle result records its journey and loop point. IsInfiniteLoop is set only when the loop runs
through required `$ref` properties, so the cycle cannot be terminated by omitting a field.
IsArrayResult is an independent flag for loops whose reference sits under an array, which an empty
array terminates. Polymorphic cycles (through oneOf/anyOf/allOf) are found by a separate pass and are
never marked infinite. Loops through optional object properties get neither flag. Array and
polymorphic checks can be switched off, and ignored cycles stay inspectable [119] (T4-004..006;
corrected by V1 C29 against tag v0.42.3, index/resolver_circular.go and
index/resolver_polymorphic.go).

### 6.5 Eager, bundled, lazy or graph

Table 6. Representations of references for retrieval (T6 section 4).

| criterion | eager inline | bundle (internal refs only) | lazy at retrieval time | ref edges as graph |
|---|---|---|---|---|
| tokens per indexed unit | highest; exponential with diamonds | each component once | low at index time; bounded by render budget | lowest; unit plus edge labels |
| cycles | needs a policy; {} weakening is the worst | exact | exact with depth cap | exact |
| sibling semantics | must be version-gated | preserved verbatim | applied at render | edge attributes |
| shared identity | lost on serialisation | kept (names) | kept | node identity |
| provenance | lost unless captured | pointer kept | every hop is URI + pointer | node id = (URI, pointer) |
| implementation cost | low with a library | low with a library | medium (registry + renderer) | medium-high |
| retrieval fit | small acyclic specs | canonical normalised input | index small units, expand on hit | multi-hop and "what uses X" |

The recommendation for the build (section 11) combines the last two columns: store references as
typed graph edges keyed by (document URI, JSON Pointer), and expand them lazily at render time under
a token budget with named stubs for revisits. This keeps units small at index time, keeps shared
components shared, makes cycles a non-issue for storage, and lets the renderer apply version-correct
sibling rules. Resolution itself can reuse `referencing` with a registry pre-loaded from every local
document and no retrieve function, with a small OpenAPI-aware layer for Reference Object sibling
rules and name-based connections (T6 recommendation).

## 7. Related work

### 7.1 Papers (RQ6)

OpenAPI chunking. Two papers by Pesl, Mathew, Mecella and Aiello are the only published evaluations
of OpenAPI chunking for endpoint retrieval [21][22]. The first (CAiSE 2025) uses RestBench's Spotify
(40 endpoints, 57 queries) and TMDB (54 endpoints, 100 queries) and reports recall, precision and F1
at k=10 with text-embedding-3-large; the second adds SOCBench-D, 550 LLM-generated queries, several
embedding models and Friedman tests. Table 7 extracts the strategies (T2 section 3; V1 checks
C01-C05).

Table 7. OpenAPI chunking results (recall/precision/F1 percent at k=10, text-embedding-3-large;
[21] Tables 2-3 unless stated).

| strategy | embedded text | Spotify R/P/F1 | TMDB R/P/F1 | note |
|---|---|---|---|---|
| no split, 1024-token windows | whole spec windows | 67/16/26 | 1/33/2 | naive |
| no split, 8191-token windows | whole spec windows | 88/7/12 | 30/19/23 | recall up, precision collapses |
| JSON split, s=8191 | flattened leaf lines, packed | 97/5/10 | 61/8/14 | packs many endpoints per chunk; Spotify recall 95-100 across three embedders |
| endpoint split, 1024-token windows | endpoint pieces | 70/19/29 | 40/20/27 | splitting endpoints costs recall |
| endpoint split, s=8191 | whole endpoint | 73/19/29 | 66/19/29 | endpoint-level unit |
| endpoint split, remove examples | endpoint minus requestBody and examples | 72/18/29 | 75/17/28 | best TMDB recall |
| endpoint split, relevant fields | title, descriptions, verb, path | 71/18/29 | 58/13/21 | drops parameters and schemas |
| endpoint split, LLM query key | one generated question | 71/18/29 | 56/13/20 | worse than summary |
| endpoint split, LLM summary key | generated summary, raw endpoint returned | 72/18/29 | 69/16/29 | Pareto-optimal with NV-Embed-v2 [22] |
| Discovery Agent | summaries; full endpoint fetched on demand | 66.44/70.29/68.30 | 46.67/50.97/48.72 | tokens 3,411 vs 4,234 (Spotify), 4,776 vs 41,001 (TMDB) |

In the extension, the top-k setting mattered most and the embedding model next (NV-Embed-v2 above
text-embedding-3-large above bge-small); an agent given every endpoint reached 87 percent recall
against 84 for summary RAG at k=20 [22] (T2-023, T2-024, T2-031). The paper's text says
endpoint-split variants did not differ significantly across all domains, but its Friedman table
reports p = 0.00 in all nine cells of the "All" row (three models by k = 5, 10, 20), and none is
bold although the caption says bold marks p >= 0.05. V1 confirmed the inconsistency against the
paper; this report does not resolve it and does not cite the "no significant difference" conclusion
(T2-026, T2-027; V1 C04). Maninger et al. (2026) add WAPIIBench (395 synthetic tasks
over 4 APIs, 28 real-world tasks over 11 APIs): several embeddings per endpoint over self-contained
endpoint chunks reach 75.7 percent top-1 and 95.2 percent top-5, a reranker adds nothing, and RAG
makes models add needless optional parameters, which constrained decoding mitigates [23]
(T2-036..045). None of the three papers tests reference handling as a variable (one inlines to a
limited depth, one assumes inlined schemas), schema-aware partitioning below the endpoint, enum or
metadata filters, hybrid sparse plus dense retrieval, YAML input, OpenAPI 3.1 differences or Postman
collections (T2 section 3).

Tool and API retrieval. Early benchmarks established that retrieval is the bottleneck: Gorilla showed
a weak retriever can make API-call generation worse than none (BM25 -52.27 points against an oracle)
[26]; API-Bank found the retrieve-then-call setting costs about 25 points against calling a known API
[27]; ToolLLM's trained retriever reached NDCG@1 78.0 against 49.6 for an off-the-shelf model [25];
RestGPT slices OpenAPI by module for multi-step REST planning [28] (T2-056..063). ToolRet (43k
tools, 7.6k tasks) found the best first-stage retriever at nDCG@10 33.83 and BM25 at 22.32 (a
reranker reaches 35.51 without instructions), with instructions plus reranking lifting this to 47.52
[24] (T2-049, T2-050; V1 C07). Representation
studies point the same way as the OpenAPI papers: usage-driven embeddings beat description
embeddings by 14.6 Recall@3 points [31]; synthetic questions appended to tool text help [30][32];
completeness-oriented retrieval with collaborative signals raises COMP@5 to 94.08 on ToolLens [29];
generative retrieval holds up better than embeddings as the search space grows, where
text-embedding-3-large NDCG@1 fell from 53 to 18 [38] (T2-065..088). At MCP scale, retrieval before
the call cut prompt tokens by half and raised selection accuracy from 13.62 to 43.13 percent [33];
model-written tool requests matched hierarchically kept 95.19 percent accuracy at 111 tokens, where
injecting all schemas needed 6,308 tokens and fell to 69.23 percent for Claude-3.5 [34]; on 18,000+
REST-derived tools a search-then-call gateway came within 8.4 points of oracle tools on average [37];
and live-server benchmarks still show low end-to-end success with retrieval as the dominant failure
[35][36][60] (T2-072..086). 2026 work adds query rewriting co-trained with the encoder [59], a
semantic tool discovery datapoint (97.1 percent hit@3 on 121 tools) [67], a human-like query set
for MCP tool retrieval, which argues that existing tool benchmarks lack human-like queries [61], and the description-smell audit [62]
(V2).

Structured and semi-structured RAG. STaRK frames retrieval over knowledge bases that mix text and
relations [39]; hybrid graph-plus-text retrievers improve on it [40][41] (T2-098..101). TableRAG
retrieves schema and cell values separately [42]. RAPTOR (summary trees), late chunking (+1.9
nDCG@10 average on BeIR subsets) and cAST (+4.3 Recall@5) give modest, consistent gains from
structure-aware units [43][44][45] (T2-104..106). StructGPT reads structured data through
specialised interfaces, the ancestor of agent drill-down tools [57]. For API documentation used in
code generation (not retrieval), examples are the component that matters most [51], and selective
retrieval helps low-frequency APIs while hurting high-frequency ones [52] (T2-107..110). No JSON-
specific retrieval or QA benchmark was found (T2 dead ends).

Serialisation. Prompt format can swing GPT-3.5 results by up to 40 percent, with larger models more
robust [53]; across 11 models format had no significant aggregate effect on accuracy (p=0.484),
though smaller models were format-sensitive [54]; token-optimised notations saved 18-27 percent of
tokens in agent loops but cost 9-14 accuracy points [55]; columnar notations save 46-51 percent on
uniform records mainly by not repeating keys [56]; compiling tool schemas to compact text saved 52-57
percent and the accuracy gain at an 8K context disappeared at 32K, so it is a budget effect [63][64]
(T2-111..115, V2).

### 7.2 Libraries and repositories (RQ4)

matrix.md holds the full table with maintenance data; this section summarises by capability.

Python. No Python library combines key-path indexing, enum filtering, NL-leaf embedding,
object-coherent chunking and reference handling (T3-102). LangChain's OpenAPI pieces
(OpenAPISpec, reduce_openapi_spec, the OpenAPI planner and toolkit, JsonToolkit, JSONLoader) live in
langchain-community, which is sunset and archived; its last release is 0.4.2 (2026-05-22) and its
last push, a "sunset package" commit, is dated 2026-06-19 (GitHub does not publish archive dates)
[93] (T3-008; V1 C13). The langchain-mcp-adapters repository is also archived, last push 2026-09-16
[95] (V1 finding). reduce_openapi_spec keeps one record per endpoint but drops summary, tags,
operationId, optional parameters and non-200 responses, inlines local references and silently
truncates cycles, and the whole reduced list goes into prompts [93] (T3-012..020; V1 C14, C15).
LlamaIndex's OpenAPIToolSpec returns the entire reduced spec as one document with no retrieval and no
cycle guard; it had about 1,485 downloads in the last month [96] (T3-031..035). Haystack's OpenAPI
components moved out of core into openapi-haystack, which depends on two stale packages [97]
(T3-040..047). FastMCP 4.1.6 is the healthiest OpenAPI-to-tools path (about 53.7 million downloads a
month, 28+ committers in 12 months): it supports 3.0 and 3.1, resolves local refs only, keeps
referenced schemas as `$defs`, maps operations through route maps to MCP tools, resources or
resource templates, and ships BM25 and regex tool-search transforms [98] (T3-048..054; V1 C16).
AWS's OpenAPI MCP server uses prance restricted to internal references to block file read and SSRF
[99] (T3-055). Unstructured turns arbitrary JSON into pretty-printed text, Docling's JSON input is
its own format, and chonkie has no JSON chunker [115][116] (T3-057..059). Path and query engines are
healthy (jq, jmespath, jsonpath-ng, python-jsonpath, jsonpointer, DuckDB) [17][18][106]. Among
vector stores, Qdrant documents the richest nested-JSON support (dotted paths, array projection,
per-element nested conditions, per-element indexes one array level deep, named vectors);
Elasticsearch has nested documents with default limits; Milvus has JSON path indexes with a 64 KB
field cap; PostgreSQL jsonb GIN indexes containment and jsonpath equality; Weaviate's nested filter
is a v1.38 preview; Chroma and Pinecone metadata is flat [107]-[111] (T3-076..095). No Python Postman
loader, chunker or retriever exists (T3-103).

Other languages. libopenapi (Go) is the strongest indexing prior art: one walk builds a typed
extraction index exposing every description, summary, enum, object with properties, parameter and
response with its line, plus a rolodex for local and remote lookups and the cycle classification
described above [119] (T4-001..011). json-schema-ref-parser (TypeScript, 26.8 million weekly
downloads) offers the most complete resolver policy surface: circular true/false/"ignore", maxDepth,
shared versus cloned instances, path exclusion and callbacks [121] (T4-016..019). Spec slicing has
clean grammars in openapi-format (`METHOD::path`, iterative orphan removal) and Kiota (include and
exclude globs with a `#METHOD` suffix) [124][130] (T4-025, T4-026, T4-064). OpenAPI-to-MCP
converters split specs either one tool per operation (openapi-mcp-generator, cycles collapse to a
generic object) or into three meta-tools for list, schema and invoke (ivo-toby's dynamic mode)
[127][128] (T4-036..042). min-mcp (Rust, two stars) has the best budgeted assembly policy found:
BM25 search with an identifier-aware tokenizer, per-operation schema fetch with field projection,
and reference expansion one level per pass under a 10,000-node budget with `$circular` and
`$omitted` markers [126] (T4-043..046). Semantic Kernel downgrades 3.1 to 3.0, skips operations with
duplicate parameter names and documents that flattening request bodies fails for composition and
recursion [129] (T4-057..062). Spring AI's JsonReader builds documents from selected keys and reads
values by JSON Pointer [150] (T4-066). No maintained Postman v2.1 to OpenAPI converter exists; the
maintained direction is OpenAPI to Postman [132] (T4-033..035). No starred non-Python repository
does embedding-based retrieval inside an OpenAPI document; the ones found are lexical (T4-047,
T4-050, T4-074).

### 7.3 Products (RQ5)

Public documentation shows four patterns and no product that combines path, enum and NL retrieval
with reference-aware coherence (T5-079..082, V2).

1. One tool per operation. Kong decK openapi2mcp, Azure API Management, Apigee, AWS AgentCore
   Gateway, Zuplo, Tyk, Theneo and Postman's MCP generator convert each operation (or request) to a
   tool, with manual selection as the only large-spec control [79]-[82][87] (T5-034..043, T5-061;
   V2). Documented ceilings: Apigee 1,000 tools per SaaS organisation and OpenAPI 3.0.x only; Gemini
   128 function declarations; AgentCore rejects oneOf/anyOf/allOf, callbacks and webhooks [76][79][82]
   (T5-015, T5-035, T5-043).
2. Flat-text tool search. Anthropic's tool search searches tool names, descriptions, argument names
   and argument descriptions with regex or BM25, supports up to 10,000 deferred tools and returns 5
   by default, and accepts custom (for example embedding) search through tool_reference blocks [71]
   (T5-001..006; V1 C28). OpenAI's tool search needs gpt-5.4 or later and recommends under 10 functions
   per namespace [75] (T5-011..014). AgentCore and Apigee API hub offer semantic tool search with
   undisclosed internals [79][82] (T5-033, T5-044). Speakeasy Gram and Zapier expose search, describe
   and execute meta-tools; what Gram embeds is not documented in readable sources [156] (T5-027..031,
   V2). Composio's Tool Router uses meta-tools over 1,000+ apps with an undisclosed ranking [157].
3. Code over the spec. Cloudflare's API MCP server gives the model `search()` and `execute()`, where
   search runs model-written JavaScript against the full Cloudflare OpenAPI object with all `$ref`
   pre-resolved inline; Cloudflare reports 2,594 endpoints at about 1.17 million tokens as native
   tools against about 1,000 in code mode (vendor-measured) [77] (T5-018..020; V1 C27). Stainless
   introduced list/describe/invoke dynamic tools on 2025-05-09 and on 2026-01-13 removed every scheme
   except code mode [78] (T5-022, T5-023; V1 C26). Redocly's MCP and Anthropic's programmatic tool
   calling use the same idea [74] (T5-010, T5-051).
4. Docs-site search. Mintlify, Fern, Bump.sh, Kapa.ai and Inkeep host page-level search over
   documentation [84][85] (T5-046..057; V2). ReadMe is the closest product-level OpenAPI navigator:
   list-endpoints, get-endpoint, case-insensitive search-endpoints across paths, operations and
   schemas, and execute-request, with no documented semantic ranking, enum filter or reference policy
   [83] (T5-049, T5-050). Scalar's hosted MCP keeps a small fixed tool set and fetches operation
   details on demand [86] (T5-055).

Hosted RAG platforms accept JSON as documents with declared fields: Pinecone document-schema indexes
embed declared string fields and store the rest as filterable metadata, with no nested JSON-path
syntax [88]; Azure AI Search maps nested elements with JSON Pointer and makes one search document per
array element [89] (T5-065..072). Pinecone's 2026 Nexus announcement describes a context compiler and
retriever without JSON-schema or OpenAPI features [158] (T5-068). None has an OpenAPI-aware or
reference-aware splitter. The market
gap is a retrieval layer that treats the specification as a typed graph: operation and schema units
with resolved dependency closure, hybrid NL search on summary and description, exact filters on path,
method, tag and enum values, and cycle-safe, version-correct reference expansion within a token
budget. No vendor publishes retrieval-quality benchmarks; the only published numbers are
vendor-supplied token counts (T5 findings).

## 8. Comparative analysis

Table 8 compares the systems that matter for the use case on the same axes. Codes: Y yes,
P partial, N no, ? not documented, n/a not applicable. "Value" is exact lookup by leaf value;
"path-sim" is lookup or similarity by key path; "coherence" is whether a retrieved unit is a
complete object; "enum" is exact filtering on closed-vocabulary leaves; "NL" is semantic ranking over
prose leaves; "refs" is reference resolution with cycle safety; "inject" is the supported injection
mode (I implicit, E explicit); "LC" is LangChain-agent fit; "tokens" is token efficiency of what
reaches the LLM. Maintenance and licence summarise matrix.md, where every cell is sourced.

Table 8. Capability by system (sources: claims T3, T4, T5, T6, T7; matrix.md).

| system | value | path-sim | coherence | enum | NL | refs | inject | LC | tokens | latency | maintenance | licence |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| LangChain RecursiveJsonSplitter [90] | N | P (re-nested keys) | N | N | P (as text) | N | n/a | Y | P (char-bounded) | low | active (1.1.3, 2026-10) | MIT |
| LlamaIndex JSONNodeParser [96] | P | P (key words) | P (top-level object) | N | P | N | n/a | P | N (no cap) | low | active | MIT |
| LlamaIndex JSONQueryEngine [96] | Y | Y (JSONPath) | n/a | Y | N | N | E | P | N (schema in prompt) | medium (LLM) | active | MIT |
| LangChain OpenAPI toolkit, reduce_openapi_spec [93] | N | P (endpoint names) | P (endpoint, lossy) | N | N | P (local; cycles become {}) | I (whole spec) | Y, frozen | N | high (planner loop) | archived | MIT |
| LlamaIndex OpenAPIToolSpec [96] | N | N | P | N | N | P (no cycle guard) | E (one tool returns all) | P | N | low | active, low adoption | MIT |
| openapi-haystack + openapi-llm [97] | N | N | P | P (enum kept in tools) | N | Y (jsonref lazy) | E (all ops as tools) | N | N | low | stale dependencies | Apache-2.0 / MIT |
| FastMCP from_openapi [98] | N | P (route-map regex, tags) | P (operation = tool) | P (in tool schemas) | P (BM25 tool search) | P (local only, $defs kept) | E | P (via MCP) | P | low | active (4.1.6) | Apache-2.0 |
| AWS openapi-mcp-server [99] | N | N | P | P | N | P (internal only, SSRF-safe) | E | P (via MCP) | N | low | active | Apache-2.0 |
| dataknobs JSONChunker [118] | P | Y (source_path) | P | N | P (templates) | N | n/a | P | P | low | 3 stars | Apache-2.0 |
| Qdrant (store) [107] | Y | Y (dotted, array projection) | P (nested filter) | Y | Y (named vectors) | N | n/a | Y | n/a | low | active | Apache-2.0 |
| Elasticsearch (store) [110] | Y | Y | Y (nested) | Y | Y (semantic_text) | N | n/a | Y | n/a | low | active | not verified |
| PostgreSQL jsonb + pgvector [111] | Y | Y (jsonpath) | P | Y (GIN equality) | Y | N | n/a | Y | n/a | low | active | PostgreSQL / MIT |
| libopenapi (Go) [119] | P (extraction) | Y | P | Y (GetAllEnums) | P (extracts, no embeddings) | Y (3.2, cycle classes) | n/a | N | n/a | n/a | active (v0.42.3) | MIT |
| json-schema-ref-parser (TS) [121] | N | N | N | N | N | Y (policy surface) | n/a | N | n/a | n/a | active | MIT |
| min-mcp (Rust) [126] | N | P | Y (operation) | N | P (BM25) | Y (budgeted deepening) | E (3 tools) | P (via MCP) | Y (budget, projection) | low | 2 stars, 2026-08 | Apache-2.0 |
| mcp-openapi-server, dynamic mode [127] | N | P | Y | N | N (listing) | P (cycles dropped) | E (3 meta-tools) | P | P | low | active | MIT |
| Anthropic tool search [71] | N | N | P (tool) | N | P (BM25/regex over text) | N | E (provider) | P (middleware) | Y (deferred) | low (server-side) | stable | proprietary |
| Cloudflare code mode [77] | Y (code) | Y (code) | P | Y (code) | N | Y (pre-resolved inline) | E | N | Y (vendor figure) | medium | live | proprietary |
| ReadMe MCP [83] | N | Y (list, search-endpoints) | Y (endpoint) | N | P (text match) | ? | E | P | P | low | live | proprietary |
| AWS AgentCore Gateway [79] | N | N | P (operation = tool) | N | P (semantic, undisclosed) | ? (composition unsupported) | E | P | P | low | GA | proprietary |
| Reference design (section 11) | Y | Y | Y | Y | Y | Y (version-aware, budgeted) | I + E | Y | Y | low-medium | proposed | n/a |

Reading across Table 8: the column groups are covered by different system kinds and never by one.
Stores cover value, path, enum and NL but know nothing of references or OpenAPI semantics. OpenAPI
converters and gateways cover coherence at the operation level and some reference handling but no
ranking beyond flat text. Resolvers cover references and nothing else. The design in section 11 is a
composition of parts from each column group, not a new technique.

## 9. Agent integration (RQ7)

### 9.1 Current LangChain, LangGraph and MCP surfaces

LangChain 1.0 shipped on 2025-10-17 together with LangGraph 1.0; on 2026-11-07 the latest are
langchain 1.4.9 and langgraph 1.2.20 [90][94] (T7-001..003). `create_agent` in `langchain.agents` is
the supported agent factory, and LangGraph's `create_react_agent` is deprecated in its favour, with
`before_model` middleware replacing `pre_model_hook` (T7-004..006). The middleware API has
node-style hooks (before_agent, before_model, after_model, after_agent) and wrap-style hooks
(wrap_model_call, wrap_tool_call), dynamic system prompts and per-call tool narrowing, with custom
state and runtime context [91] (T7-007..011). langchain 1.4.9 ships no retrieval or RAG middleware;
built-ins include LLMToolSelectorMiddleware (an extra LLM call that picks tools from the last user
message) and ProviderToolSearchMiddleware (maps deferred tools to Anthropic or OpenAI tool search
and raises for other providers) [90][91] (T7-012..016; V1 C23). The retrieval docs present
retrieval only as tools, in 2-step, agentic and hybrid patterns [92] (T7-018, T7-019).
`create_retriever_tool` lives in `langchain_core.tools.retriever` and takes a single free-text
`query` argument (T7-020, T7-021). OpenAPIToolkit, RequestsToolkit and JsonToolkit exist only in the
archived langchain-community; the planner fully dereferences references, truncates responses at
5,000 characters and refuses to run without `allow_dangerous_requests=True` [93] (T7-025..031).
langgraph-bigtool, which retrieves tools from a LangGraph store, is at 0.0.3 with one release and no
published benchmark [94] (T7-032..034).

The current MCP revision is 2026-07-28. It removes protocol sessions and the initialize handshake,
requires `ttlMs` and `cacheScope` on list and read results, replaces resource subscriptions with
`subscriptions/listen`, and allows any JSON Schema 2020-12 keywords in tool input and output schemas
[19] (T7-039..043; V1 C25). Tools are model-controlled; resources and RFC 6570 resource templates are
application-driven, which makes templates a natural address space for JSON-Pointer-identified spec
fragments (T7-045, T7-048). MCP has no tool-search primitive; the official client best-practices page
describes progressive discovery (search, inspect, execute) as a host pattern and warns that changing
tool definitions mid-conversation invalidates provider prompt caches [20] (T7-049..052).
langchain-mcp-adapters 0.3.2 loads tools, prompts and whole resources but not resource templates,
pins `mcp<2.0` while mcp 2.3.0 is current, and its repository is archived (last push 2026-09-16)
[95] (T7-053, T7-054; V1 C24 and V1 finding). langchain 1.4.9 ships a beta `langchain.mcp`
MCPAdapter built on fastmcp, a second client path whose source shows no resource or prompt methods
(T7-056).

### 9.2 Integration surfaces

Table 9. Ways to plug a spec retriever into a LangChain or LangGraph agent (T7 section 2).

| surface | how it plugs in | who decides to retrieve | token profile | latency profile | best for | main failure modes |
|---|---|---|---|---|---|---|
| Retriever | BaseRetriever.invoke(query) inside a tool, node or middleware | caller code | what you return | one retrieval, no LLM call | shared core of every surface | loses parent context unless metadata kept |
| Retriever as tool | create_retriever_tool (langchain-core) | model | small schema; results per call | +1 LLM round trip per call | free-text semantic lookup | one string argument, no filters; model may skip it |
| Typed tool set | @tool / StructuredTool with Literal enums; ToolRuntime for store | model, with typed arguments | 4-6 small schemas; bounded results | +1 round trip per call; multi-hop chains | known-schema navigation with exact addresses | wrong first hop, loops; enum invention caught only post hoc unless strict |
| Middleware injection | AgentMiddleware before_model / dynamic_prompt / wrap_model_call | application, every call | adds context every turn | no extra LLM call | always-needed context (spec card, auth, tag index) | noise; query = last user message; no built-in retrieval middleware |
| LangGraph node | node before the model in a StateGraph | graph topology | as middleware | as middleware; may add a rewrite call | validated pipelines with loops | more code |
| Provider tool search | ProviderToolSearchMiddleware + defer_loading | model, provider-side search | deferred definitions; all still sent each request | server-side, no client round trip | many generated per-operation tools on Anthropic or OpenAI | provider lock-in; flat text only |
| MCP tools | MCP server; client via langchain.mcp (beta) or the mcp SDK | model | all definitions unless deferred | +1 round trip plus transport | cross-framework reuse | adapters archived; schemas with inlined refs |
| MCP resources / templates | resources/read, resources/templates/list with URI templates | application (host) | zero until read | one read | addressable fragments by pointer | not reachable through langchain-mcp-adapters; models see them only if the host wires them |

### 9.3 Implicit versus explicit injection

No study compares automatic pre-model injection with agent-invoked retrieval for a single known
schema (T7-070). The decision therefore rests on mechanism plus adjacent evidence. Explicit
retrieval costs at least one extra model round trip per call and gives the model control over
multi-hop chains (T7-073). Implicit injection costs no extra call but retrieves on the last user
message and injects every turn (T7-074). Pesl's Discovery Agent, which sees summaries and fetches
full endpoints on demand, cut tokens per query by about 19 and 88 percent and raised F1, while losing
5 and 23 recall points [21] (T2-014..017; V1 C02). A 2026 deployed-agent study reports that
progressive disclosure (metadata first, body on demand) improves skill-retrieval quality at a small
latency cost [65] (V2, abstract-level). Model-written requests matched against a hierarchy beat
embedding the raw user query (95-97 versus 72) [34] (T2-080). Anthropic's context-engineering guidance
describes the same just-in-time pattern (lightweight identifiers first, data loaded on demand) as a
vendor recommendation rather than a measurement [73] (T1-060).

Table 10. When each mode wins (T7 section 3; inference where marked).

| condition | prefer | reason |
|---|---|---|
| context needed every turn is small and stable (title, servers, auth schemes, tag list, compact operation index) | implicit | no extra round trip; predictable cost |
| question maps to one lookup | implicit retrieval on the last message (inference) | one retrieval, no model decision |
| several hops (operation, then schema, then referenced component) or model must choose filters | explicit typed tools | only the model knows the next hop |
| large spec or many generated tools | hybrid: implicit spec card, explicit fetch tools | definition bloat costs tokens and accuracy |
| tight latency budget | implicit first pass, tool call only on miss | each tool call adds a round trip |
| ambiguous or chit-chat turns | explicit | implicit injection wastes tokens and can mislead |

### 9.4 Failure modes

Table 11. Failure modes and mitigations (T7 section 4; V2).

| failure | cause | mitigation |
|---|---|---|
| context bloat | one tool per operation; schemas with inlined refs (Anthropic: about 55k tokens for 58 tools, vendor figure) [72] | few generic tools over a stored spec; tool search only for generated per-operation tools |
| ref explosion | dereferencing every `$ref` into each tool or chunk (reduce_openapi_spec) | refs as pointers plus an expand tool; budgeted rendering with stubs |
| lost parent context | a parameter or property returned without method, path and operationId | every result carries method, path and JSON Pointer breadcrumb; content_and_artifact for full nodes |
| enum hallucination | model invents a value outside the enum | provider strict tool use (grammar-constrained, includes enums) [74]; Literal args validated by ToolNode with errors returned; retry middleware |
| selection degradation with tool count | many similar tools (Anthropic: degradation past 30-50 tools, vendor) [71] | keep the tool set under about 10; tool search for large generated sets |
| prompt-cache invalidation | changing the tools array mid-run [20][75] | static tool list; inject retrieved text after the cached prefix |
| poor NL fields | 97.1 percent of audited MCP descriptions have defects [62] | index multiple views (paths, parameters) not only descriptions; measured augmentation |
| stale index | spec changed after indexing | store spec hash and version in unit metadata; rebuild on change |
| unsafe execution | agent issues generated HTTP calls | keep execution out of the retrieval build; if added, human-in-the-loop middleware and host allowlists [91] |
| runaway drill-down | partial results invite repeated calls | ToolCallLimitMiddleware; next-step hints in results |
| truncated output | fixed caps (200 characters in JsonSpec, 5,000 in the planner) | paging with continuation tokens |

### 9.5 Recommended surface

Build the retrieval core as a plain Python library with no agent-framework dependency. Expose it to
LangChain through `create_agent` with (1) a small typed tool set (find_operations with Literal
filters, get_operation, expand_ref by JSON Pointer, search_text, get_fragment with continuation),
(2) one AgentMiddleware that injects a compact spec card, and (3) ToolCallLimitMiddleware plus strict
tool schemas where the provider supports them. Keep the tool list static. Add an MCP server (tools
plus resource templates) as a second channel later, using the in-core `langchain.mcp` client or the
mcp SDK directly, because langchain-mcp-adapters is archived and cannot reach templates. Skip the
community toolkits and langgraph-bigtool. Experiment questions injection-mode and enum-guard test the two
choices that evidence does not settle.

## 10. Efficiency analysis (RQ8)

### 10.1 What has been reported

Table 12. Reported token, latency and size figures, with evidence type.

| figure | value | source | evidence |
|---|---|---|---|
| Discovery Agent tokens per query vs RAG | 3,411 vs 4,234 (Spotify); 4,776 vs 41,001 (TMDB) | [21] | paper result (V1 C02) |
| naive agent piping RAG results into history | 65,942 tokens per query (TMDB) | [21] | paper result |
| tokens per chunk on SOCBench-D | JSON split (s=100) 97.46; endpoint-split JSON 131.85; endpoint 155.31; summary 161.29 | [22] | paper result |
| MCP-Zero prompt tokens | 111 (active request) vs 6,308 (all schemas) | [34] | paper result (V1 C09) |
| RAG-MCP prompt tokens | 1,084 vs 2,133.84 | [33] | paper result |
| Anthropic tool definitions | about 55k tokens for 58 tools; 77K to 8.7K with tool search; over 85 percent saved | [71][72] | vendor claim |
| Cloudflare API as tools vs code mode | about 1,170,000 vs about 1,000 tokens (2,594 endpoints) | [77] | vendor claim (V1 C27) |
| MCP progressive-discovery illustration | about 150,000 vs about 2,000 tokens | [20] | illustration, no method |
| tool-schema compilation | 52-57 percent fewer tokens; accuracy gain at 8K context only | [63][64] | paper result (abstract) |
| token-optimised notations in agent loops | 18-27 percent fewer tokens, 9-14 points lower accuracy | [55] | paper result |
| columnar notation on uniform records | 46-51 percent fewer tokens | [56] | paper result (abstract) |
| format effect on accuracy | not significant in aggregate (p=0.484) | [54] | paper result |
| diamond-shaped ref inlining | 1,277 to 270,295 characters (12 levels) | T6-108 | code-run probe |
| naive inlining of Stripe charge schema | over 20,000,000 nodes visited vs 64,415 with sharing | [136] | secondary |
| path-only cycle cutting on Microsoft Graph | 165 GB footprint | [126] | author claim |
| semantic tool retrieval latency | under 100 ms per query (121 tools) | [67] | paper result (abstract) |
| agentic vs fixed RAG wall-clock | about 1.5x slower on average | [58] | paper result, low confidence |

### 10.2 Analysis by trade-off

Minified versus pretty JSON, and YAML versus JSON. No primary source measured these for OpenAPI
documents; the one OpenAPI retrieval paper that rendered retrieved endpoints dropped JSON and YAML as
token-inefficient in favour of a TypeScript-like format without publishing numbers [23] (T2-039).
Pretty-printing adds whitespace and newline tokens; YAML drops braces and most quotes but adds
indentation; both repeat keys, which a columnar study identifies as the dominant overhead [56]. The
magnitudes are inferred, not measured here. Because format effects on accuracy are mixed (no
aggregate effect [54], but losses for aggressive notations [55] and for small models [53][54]), the
choice is left to experiment question render-format.

Flattened paths versus nested subtrees. Flattened leaf text packs more content per chunk, which is
why JSON split reaches recall 95-100 on a compact spec while precision falls to 5 percent [21] (V1
C03). Per chunk, flattened endpoint text is smaller (131.85 versus 155.31 tokens [22]), but the
retrieval unit is what matters for injected tokens: an endpoint-level unit injects one complete
operation per hit, while packed leaf chunks inject several partial operations. Experiment question
chunk-unit measures recall per injected token directly.

Reference inlining. Inlining cost is a property of the reference graph: linear for trees,
exponential for diamonds, unbounded for cycles (section 6.3). Lazy rendering with a node or token
budget bounds injected tokens per result independently of graph shape; the budget becomes the
explicit knob (min-mcp uses 10,000 nodes [126]). Question ref-render measures median and p95 rendered
size per operation on Stripe, GitHub and Kubernetes under each policy.

Summary nodes versus raw subtrees. Summaries used as embedding keys do not shrink the index when the
raw endpoint is still stored and returned (161 versus 155 tokens per chunk [22]), and they matched raw
text rather than beating it on recall [21]. Their efficiency value is at query time: an agent that
first sees summaries and fetches bodies on demand injects far fewer tokens (up to 88 percent fewer on
TMDB [21]). The design uses a compact operation card (method, path, summary, key parameters) as the
first-stage payload for the same reason.

Index size. Multi-view embedding multiplies vectors per unit by the number of views (up to five in
[23]); late-interaction indexes grow with token count [46][107]; per-element nested indexes have
documented ceilings (Elasticsearch: 100 nested mappings, 10,000 nested objects per document) [110].
For a single large spec these sizes are small in absolute terms (thousands of units), so index size
is a constraint only for registry-scale corpora such as APIs.guru (3,992 specs, 108,837 endpoints)
[138].

Latency. The dominant latency term is LLM round trips, not retrieval. Each explicit retrieval adds at
least one model call (T7-073); provider-side tool search runs inside the same response (T7-016);
dense retrieval over hundreds of tools takes under 100 ms [67]. Prompt caching interacts with tool
design: changing the tools array mid-run invalidates the cache [20][75], so a static tool set plus
injected text after the cached prefix is the latency-efficient pattern.

## 11. Reference design (RQ10)

The design collates the best parts of the reviewed systems. Table 13 lists what each contributes;
the subsections specify the pieces. Everything here is design, not measured, unless cited.

Table 13. Best parts collated.

| design element | taken from | evidence |
|---|---|---|
| endpoint-level units, not token windows | Pesl et al. endpoint split [21] | splitting endpoints cost 26 recall points (TMDB) |
| multiple embedding views per unit | Maninger et al. [23]; ScaleMCP synthetic questions [32] | 95.2 percent top-5; Recall@5 0.83 to 0.912 |
| summaries first, bodies on demand | Pesl Discovery Agent [21]; progressive disclosure [65]; MCP client guidance [20] | up to 88 percent fewer tokens per query |
| declared field roles (filter, text, vector, nested) | Elasticsearch, Qdrant, Weaviate, Vespa mappings [107][108][110][114] | production practice |
| per-element units for arrays of objects | Elasticsearch nested, MongoDB embeddedDocuments, Qdrant nested filter [107][110][112] | documented false matches without them |
| split large nodes, merge small siblings | cAST [45] | +4.3 Recall@5 on code |
| typed one-pass extraction index with locations | libopenapi SpecIndex [119] | code read |
| cycle classification (required, array, polymorphic) | libopenapi [119] | code read, V1-corrected |
| budgeted ref expansion with $circular / $omitted markers | min-mcp [126] | code read |
| resolver policy surface (circular modes, depth, callbacks) | json-schema-ref-parser [121] | code read |
| 2020-12 identifier semantics without network | referencing [102] | code-run probe |
| no network, file refs under a root only | libopenapi defaults [119]; AWS server rejecting external refs [99] | code read |
| identifier-aware BM25 tokenizer (camelCase, snake_case, path segments) | min-mcp [126] | code read |
| spec slicing grammar (METHOD::path, include/exclude globs) | openapi-format [124]; Kiota [130] | docs |
| user-declared key roles as path-addressed rules | Spectral and vacuum rulesets (JSONPath `given` plus function) [125] | docs |
| operation-to-tool route maps (method, path regex, tags) | FastMCP [98] | code read |
| meta-tool surface (search, describe, invoke) | mcp-openapi-server dynamic mode [127]; Speakeasy Gram [156] | code read; docs |
| compact rendering for injected results | Maninger TypeScript-like format [23]; TSCG [63] | partial evidence |
| strict tool schemas for enums | Anthropic strict tool use [74] | docs |
| YAML 1.2 with positions; alias expansion cap | ruamel.yaml [117]; probe results | code-run probe |
| LLM-facing description extensions and Overlays | x-speakeasy-mcp, x-mcp, OpenAPI Overlay [147] | docs |

### 11.1 Architecture

Figure 2. Reference architecture.

```mermaid
flowchart LR
  subgraph Ingest
    A[Load: ruamel YAML 1.2 or JSON, positions, alias cap] --> B[Normalise: family adapter, version detect, Postman effective context]
    B --> C[Resolve: referencing registry, no network, OAS sibling layer]
    C --> D[Partition: unit types, leaf classes F/T/V/R, size split-merge]
  end
  subgraph Store
    E[(Unit store: records, parent/child pointers, source positions)]
    F[(Path index: pointer, normalized path, path tokens)]
    G[(Value and enum index: F leaves, payload filters)]
    H[(Dense index: T views, named vectors)]
    I[(Sparse index: BM25 over identifiers and text)]
    J[(Ref graph: typed edges with sibling overlays)]
  end
  D --> E & F & G & H & I & J
  subgraph Query
    K[Planner: NL to filters, path match, semantic, graph expand] --> L[Retrieve and fuse: RRF, filter first]
    L --> M[Assemble: parent/child context, lazy ref expansion, token budget, compact render]
  end
  E & F & G & H & I & J --> L
  M --> N[Surfaces: Python API, LangChain tools + middleware, MCP tools + resource templates]
```

### 11.2 Ingestion

Load. Parse YAML with ruamel.yaml in round-trip mode and YAML 1.2 rules, keeping line and column for
every key; reject or explicitly handle documents carrying a `%YAML 1.1` directive; count alias
expansions during traversal and stop above a cap; keep the original scalar text of version-like and
timestamp values so `3.10` and dates survive (T6-110..116). JSON goes through the standard library.
Multi-document streams yield one document per index position.

Normalise. A family adapter (section 11.7) detects the version (`swagger: 2.0`, `openapi: 3.0.x`,
`3.1.x`, `3.2.x`; Postman `info.schema`), records it on every unit, and applies family-specific
normalisation. For OpenAPI that means: copy path-level parameters and servers into each operation's
effective context (Maninger did this for self-contained endpoint chunks [23]), map 3.0 `nullable` and
3.1 type arrays to one internal nullability flag, and read LLM-facing description extensions with a
declared precedence. For Postman it means computing, per request, the folder breadcrumb, the
effective auth type (never secret values), the variable names with their defining scopes, the script
chain as text, the body mode and url parts, leaving `{{var}}` unresolved and dropping the duplicated
`originalRequest` inside saved responses (T6-044..051).

Resolve. Load every local document into a `referencing` Registry with no retrieve function, so
`$id`, `$anchor` and `$dynamicAnchor` resolve per 2020-12 and nothing is fetched (T6-054, T6-079).
On top, a small OpenAPI layer applies Reference Object sibling rules by version (ignore for 2.0 and
3.0; `summary`/`description` override for 3.1+), treats Schema Object siblings as 2020-12, resolves
name-based connections (discriminator mapping, tags, security scheme names, Link operationId) from
the entry document, honours 3.2 `$self`, and permits file references only under a configured root
and remote references only through an explicit allowlist (T6 recommendation). The output is not an
inlined tree but a set of typed edges: ref, dynamic-ref, discriminator-mapping, implicit-name,
allOf-parent, each with source pointer, target pointer and an optional sibling overlay. Cycles are
detected (Tarjan strongly connected components) and each edge in a cycle is labelled with
libopenapi-style flags: required-only (cannot terminate), array (empty array terminates),
polymorphic (alternative branch terminates) (section 6.4).

Partition. Apply the adapter's unit types and leaf classes (section 5). Each unit record holds: id
(document URI plus JSON Pointer, with the RFC 9535 Normalized Path as a display form), type, version,
parent and children, F (filterable values by relative path), T (NL texts, possibly several views),
V (other values), outgoing edges, size in tokens, source line and column, and a content hash. Units
above the size budget split at their largest children and merge small siblings, keeping an outline
in the parent (section 5.2).

### 11.3 Multi-index layout

The MVP keeps five logical indexes over one unit store. They can live in one engine (Qdrant payload
plus named vectors, or PostgreSQL with jsonb and pgvector) or in-process; question mvp-store decides.

1. Unit store. Unit records keyed by id, with parent and child pointers and source positions. This is
   the object/subtree store: every hit in any other index resolves to a unit id here, and assembly
   reads neighbours from here.
2. Path index. For every unit and every leaf: JSON Pointer, Normalized Path, a templated path for
   OpenAPI (`/v1/charges/{charge}`), and path tokens split on `/`, `{}`, camelCase and snake_case.
   Supports exact pointer lookup, prefix and glob match (openapi-format and Kiota grammars), and
   path similarity by token overlap (for "endpoints like /v1/charges/{id}/refunds").
3. Value and enum index. Inverted index over F leaves: (relative path, value) to unit ids. Holds HTTP
   method, tags, parameter names and locations, enum values per field, required flags, deprecated,
   content types, status codes, discriminator values, and for Postman auth type and body mode. Feeds
   exact pre-filters and the planner's vocabulary (the set of values that exist in this spec).
4. Dense index. One or more vectors per unit from T views: (a) summary plus description plus method
   plus templated path; (b) view (a) plus parameter names and descriptions; (c) view (b) plus response
   schema property names and descriptions; optionally (d) synthetic user questions. Views follow
   Maninger [23] and ScaleMCP [32]; question embed-fields picks the default set. Unit-level score is the
   maximum over views.
5. Sparse index. BM25 over identifiers and text with an identifier-aware tokenizer, because exact
   identifiers (`operationId`, path segments, parameter names) carry signal that dense models blur
   (T4-043).
6. Ref graph. Typed edges from section 11.2, stored as adjacency lists keyed by unit id, with cycle
   flags and sibling overlays. Supports "what references X" (reverse edges) and bounded expansion.

### 11.4 Query planner and router

The planner turns a natural-language request into a small plan over four operators: filter (exact
predicates on the value and enum index), path match (exact, prefix, glob or similar paths on the path
index), semantic (dense plus sparse retrieval fused by reciprocal rank fusion), and graph expand
(follow typed edges from seed units). The planner has two tiers.

- Rule tier (no LLM). Detect HTTP method words, quoted or path-like strings, known tag names, known
  parameter names and known enum values by matching against the spec's own vocabulary from the value
  index; emit filters and path matches; send the residual text to semantic retrieval. This is cheap
  and deterministic, and it cannot invent values that do not exist in the spec.
- Model tier (optional, explicit mode only). The agent calls typed tools whose Literal arguments are
  generated from the spec's vocabulary (methods, tags, enum values), so the model composes the plan
  itself and strict tool use can constrain it [74]. This is how MCP-Zero's model-written requests beat
  raw-query embedding [34].

Fusion: apply filters first when they are present (filter-first narrows the candidate set; ACORN-style
filtered ANN or a store's filterable HNSW keeps recall [48][107]), run semantic and path retrieval on
the filtered set, fuse ranks, then expand: for each top unit, add its parent card and the targets of
its outgoing edges up to depth 1 as stubs. A guard reports filter false negatives: if a filter
leaves zero candidates, rerun without it and say so in the result.

### 11.5 Result assembly and token budgeting

Assembly renders a ranked list of units into text under a token budget B (default chosen by question
ref-render; illustrative 4,000 tokens for implicit injection and 8,000 for a tool result).

1. Parent and child context. Every rendered unit carries a one-line breadcrumb: method, templated
   path, operationId, JSON Pointer. A hit on a sub-unit (a parameter, a response property) renders
   the owning operation's card first, then the hit. A hit on a split unit renders its parent's
   outline.
2. Lazy reference expansion. Expand outgoing edges one level per pass, keeping the deepest pass that
   fits the remaining budget (min-mcp's policy [126]); render revisited nodes as
   `{"$circular": "<pointer>"}` and cut subtrees as `{"$omitted": "<pointer>"}`, never as `{}`.
   Apply sibling overlays per version when rendering a target. Cycle flags decide what to say:
   required-only cycles are flagged as such in the render.
3. Minimal serialisation. Drop `example`/`examples` by default for retrieval-oriented results (they
   did not help retrieval [21]) and keep them for code-generation-oriented results (they help
   generation [51]); render in a compact format chosen by question render-format; strip vendor extensions
   that are not LLM-facing.
4. Continuation. If the budget cuts the list, return a continuation token and the pointers of what was
   omitted, so an explicit-mode agent can fetch more. Two small public repositories illustrate the
   alternatives: one keeps `$ref` lazy and fetches schema chunks in a second retrieval hop, the other
   serves a manifest plus per-operation dereferenced blocks and falls back to the whole spec below
   4,000 tokens; neither is evaluated [148] (V2).
5. Provenance. Every unit carries document URI, pointer, source line and spec version, so answers can
   cite exact locations.

What P2 measured departs from items 1 and 3 and from the list budget. Its renders keep `x-` keys and
examples instead of stripping vendor extensions, so that the content matches phase 0's; on the anchor
render (`inline-stub + minified`) the `x-` keys are 0.0754 of the tokens on W-GURU and 0.0859 on
W-BIG (unweighted per-operation means). They carry no separate breadcrumb line, because method, path
and operationId are already in the render of the whole operation. And P2 measured budgets per result,
one operation at a time: it sets no list limit and no rule for dividing B across a ranked list, which
P3-agent sets. Gate 2 kept 4k as a per-result size limit, with its accuracy untested.

### 11.6 Implicit and explicit injection modes

The same core serves both modes.

- Implicit mode. A LangChain AgentMiddleware (before_model or dynamic_prompt) injects a spec card
  (title, version, servers, auth schemes, tag list with counts, and an operation index of method,
  path and summary when it fits, otherwise the top tags) once per conversation, plus top-k assembled
  units retrieved by the rule-tier planner from the last user message. No extra LLM call.
- Explicit mode. Typed tools, registered statically:
  - `find_operations(query: str, method: Literal[...] | None, tag: Literal[...] | None, path_prefix: str | None, k: int = 5)` returns operation cards;
  - `get_operation(method: Literal[...], path: str, depth: int = 1)` returns an assembled operation;
  - `expand_ref(pointer: str, depth: int = 1)` returns an assembled component;
  - `search_text(query: str, unit_type: Literal["operation","schema","parameter","response"] | None)` returns mixed units;
  - `get_fragment(pointer: str, continuation: str | None)` returns raw paged JSON for anything else.
- Hybrid (recommended default). Implicit spec card plus explicit tools; implicit top-k retrieval only
  when the rule tier finds filterable terms, so chit-chat turns inject nothing.

### 11.7 LangChain, LangGraph and MCP surface

Python API first: `Index.build(source, adapter_config)`, `Index.query(text, filters, k, budget)`,
`Index.get(pointer, depth, budget)`, returning dataclasses with rendered text and structured
artifacts. LangChain: the tools above as StructuredTools with Literal argument types generated from
the spec's vocabulary, results returned as content plus artifact so raw units stay out of the prompt
[90] (T7-022); the middleware above; ToolCallLimitMiddleware and, where the provider supports it,
strict tool schemas [74][91]. A `BaseRetriever` wrapper for code that expects retrievers. LangGraph:
the index handle in runtime context or a store namespace per spec (T7-035, T7-086). MCP (deferred
from the MVP): a server exposing the same tools plus resource templates such as
`spec://{doc}/{pointer}` for direct fragment reads, honouring the 2026-07-28 rules (stateless, ttlMs
and cacheScope on lists, deterministic tool order) [19]; consumed from LangChain through
`langchain.mcp` or the mcp SDK rather than the archived adapters (section 9.1).

### 11.8 Adapter interface for new fixed-schema families

A family plugs in by declaring, as data plus at most a few small functions:

- `family`, `versions`, `detect(doc) -> version`;
- `normalise(doc, version) -> doc` (loaders for zip bundles, multi-document YAML, XML-to-JSON if
  ever needed; inherited-context computation such as Postman's);
- `unit_types`: pointer patterns or schema types that are unit roots, with id templates;
- `filterable_keys`, `embeddable_keys`, `embeddable_precedence`, `array_units`;
- `identity`: how units are named stably (operationId, typeName, group/version/kind, tool name,
  bom-ref);
- `ref_resolver`: `(ref, source_node, document_set) -> node id` with edge type, covering JSON Schema
  `$ref`, name-based references (GraphQL type names, protobuf type_name, Smithy shape ids), id-based
  references (JSON-LD `@id`, STIX ids, dbt unique_id) or a no-op (Terraform nested blocks);
- `size` limits and tokenizer;
- optional `kind`: schema-as-document (OpenAPI, AsyncAPI, CRDs, CloudFormation, tool catalogs) or
  instance-under-schema (SBOM, SARIF, dbt manifests), because the second kind uses the schema only
  to decide chunking and identity of large instances (T8-099).

### 11.9 What to build first, and what to defer

MVP (OpenAPI 3.0/3.1 and Postman v2.1, one document at a time):

1. Loader: ruamel YAML 1.2 with positions and alias cap; JSON.
2. OpenAPI adapter: units for operations, component schemas, component parameters and responses,
   and a spec card; F/T/V classification from the config in section 5.5; path-level context copied
   into operations.
3. Postman adapter: one unit per request with effective auth, folder breadcrumb, variables and body
   mode; folders as container units.
4. Resolver: `referencing` registry, local documents only, OAS sibling layer, cycle detection with
   flags; edges, not inlining.
5. Indexes: in-process unit store, path index, value/enum index, BM25 with identifier tokenizer, and
   one dense view (summary, description, method, path, parameter names) with a local or hosted
   embedding model.
6. Planner: rule tier only; filter-first; RRF fusion.
7. Assembly: breadcrumb, depth-1 expansion, budgeted deepening with $circular/$omitted, example
   stripping, compact JSON.
8. Surface: Python API; LangChain typed tools (find_operations, get_operation, expand_ref) and the
   spec-card middleware.
9. Evaluation harness on W-REST and W-GURU (section 13) with the baselines.

Deferred, with the condition that brings each back:

- extra embedding views and synthetic questions (if question embed-fields shows a gain);
- external and remote references (when a real multi-file spec needs them; allowlist only);
- OpenAPI 2.0 and 3.2-specific features (3.2 `$self`, `query` method, `mediaTypes`) once the 3.x
  core is stable; 2.0 via an upgrade step (superseded on 2026-11-09: the phase 1 design reads 2.0
  natively, with no conversion; see the glossary, Family);
- model-tier planner and strict schemas (question enum-guard);
- MCP server and resource templates;
- multi-document registry level (APIs.guru scale, CloudFormation and CRD catalogs);
- allOf effective-property views and per-variant oneOf units beyond the basic rule;
- persistent store (question mvp-store);
- Arazzo workflow edges (a spec-only graph gave no gain without workflow edges [66]);
- description augmentation (risky per [62]; measure first).

### 11.10 Libraries to reuse

| need | reuse | why | caveat |
|---|---|---|---|
| YAML | ruamel.yaml 0.19.1 [117] | YAML 1.2, round-trip positions | single maintainer, SourceForge-hosted |
| models (optional) | openapi-pydantic 0.6.0 [105] | typed 3.0/3.1 models | no resolver |
| validation | openapi-spec-validator 0.9.0 [104] | 2.0-3.2 | validation only |
| identifier resolution | referencing 0.37.0 [102] | 2020-12 anchors, no network | lookup API; renderer is ours |
| path queries | python-jsonpath 2.2.2 (RFC 9535), jsonpointer 3.10 [106] | standards-compliant | none |
| BM25 | any small BM25 package or the store's own | identifier tokenizer is ours | none |
| store | in-process first; Qdrant or pgvector + jsonb later [107][111] | nested filters, named vectors | question mvp-store |
| tokenizer | tiktoken 0.14.0 or the provider's counter [T3-098] | budget accounting | provider-specific counts differ |
| agent surface | langchain 1.4.9 create_agent and middleware [90] | current API | MCP client path is beta |
| design references (port ideas, not code) | libopenapi, min-mcp, json-schema-ref-parser, openapi-format [119][126][121][124] | cycle classes, budgeted expansion, policy surface, slicing | other languages |

Not reused, with reason: langchain-community OpenAPI toolkit and JsonToolkit (archived, lossy,
whole-spec prompts); LlamaIndex OpenAPIToolSpec (no retrieval, no cycle guard); jsonref and prance as
core resolvers (drop 3.1 siblings, no anchors; jsonref fetches by default); RecursiveJsonSplitter
(schema-blind; kept only as a baseline).

### 11.11 The general case

For a JSON or YAML family without a dedicated adapter but with a JSON Schema (for example any of the
1,583 schemas in the SchemaStore catalog [139]), a generic adapter derives defaults from the schema:
unit roots at object types that appear under arrays or as `$defs` targets, F leaves from `enum`,
`const`, boolean and identifier-like keys, T leaves from string properties whose schema
`description` suggests prose or whose name is in a configurable NL list, `$ref` resolution through
the same registry. For documents with no schema at all, the fallback is the recursive splitter plus
path index and BM25, which is the schema-agnostic baseline of section 4.

## 12. Extensibility (RQ9)

### 12.1 Families

The design transfers to other large documents with known schemas. Table 14 classifies 28 families or
family groups (T8; sizes and counts are code-run on the cited artifacts unless marked).

Table 14. Fixed-schema document families (claims T8-001..100).

| family | schema formality | size / depth (measured where cited) | ref mechanism | NL : enum keys | cadence | carries over | adapter needs |
|---|---|---|---|---|---|---|---|
| AsyncAPI 2.x/3.x [144] | official JSON Schema (3.0.0, 398 KB) | schema depth 13 | $ref (JSON Reference) | 3.9 : 1 | 3.1.0 2026-01 | all indexes | channel, operation, message units; operation-to-channel link |
| GraphQL SDL / introspection [151] | spec plus introspection types | not measured | named types | descriptions on types and fields | September2025 edition | dense, unit store | SDL parser, name resolver |
| protobuf descriptors [151] | descriptor.proto | not measured | type_name | comments via SourceCodeInfo | monthly | dense, unit store | path-to-comment join |
| Arazzo [11] | spec prose (schema file not verified) | small | operationId / operationPath into OpenAPI | moderate | 1.1.0 2026-05 | ref graph | cross-document edges into OpenAPI units |
| JSON:API | prose; no official schema found | responses | type + id, included | data | 1.1 | unit store | (type, id) identity |
| MCP and function-calling tool catalogs [146][75] | JSON Schema per tool (2020-12 default) | tool small; catalogs 10s to 1000s | mostly none or local $defs | NL on tool and arguments | MCP 2026-07-28 | all, at catalog level | tool = unit; name identity; catalog level |
| Smithy, TypeSpec, OData CSDL, RAML, WSDL/XSD [151] | JSON AST (Smithy), source language (TypeSpec), CSDL JSON, XML | n/a | shape ids, namespaces, $Reference | documentation traits | monthly (Smithy) | little for XML | via emitted OpenAPI, or XML normaliser |
| Kubernetes cluster OpenAPI, CRDs, manifests [142][137] | OpenAPI v2/v3; CRD openAPIV3Schema + x-kubernetes-* | swagger 4.3 MB, 829 definitions, depth 7; core-v1 v3 2.1 MB | $ref; ownerReferences in instances | 9,383 descriptions : 0 enum keys (v2) | minor about every 4 months | all, for the OpenAPI documents | x-kubernetes-* handling, group/version/kind identity |
| Helm values + values.schema.json [153] | optional JSON Schema | small-medium | $ref in schema | schema often sparse (inference) | per chart | YAML loader, path and enum indexes | comments as NL, values-schema join |
| Terraform / OpenTofu provider schemas [143] | bespoke JSON (format_version 1.0) | AWS provider size not published | none (nested blocks inline) | description per attribute | AWS provider weekly | path, dense | block/attribute units; no-op resolver; local generation |
| CloudFormation registry [140] | JSON Schema per resource | 1,876 files, 15.4 MB, median 4.8 KB, depth 12 | local $ref; primaryIdentifier | 8.4 : 1 | rolling | all | typeName identity; property-flag filters; zip loader |
| ARM / Bicep | JSON Schema per provider and apiVersion | Microsoft.Compute 306 KB (HEAD only) | $ref; resourceId() | not measured | Bicep about weekly | JSON Schema path | apiVersion-scoped identity |
| docker-compose | JSON Schema | 91 KB, depth 16 | local $ref | 35 : 1 | minor | all | service units |
| GitHub Actions, GitLab CI [139] | JSON Schema | 119 KB / 128 KB | $ref | 4 : 1 (GHA) | frequent | all | job and step units |
| Backstage | not verified | small | entity refs (not verified) | n/a | n/a | n/a | n/a |
| Avro, Parquet, Arrow | Avro JSON (unread), Parquet Thrift | small per schema | Avro full names (unverified) | doc optional | n/a | little | not worth an adapter |
| dbt manifest / catalog [154] | JSON Schema (manifest v12, 946 KB) | project manifests not measured | unique_id, parent_map, child_map | descriptions | dbt-core weekly | ref graph via parent_map | node-type units |
| JSON-LD / schema.org [155] | vocabulary as JSON-LD | 1.5 MB, 3,259 nodes | @id | rdfs:comment on 3,026 nodes | frequent | dense, graph | @graph units, @id resolver |
| FHIR R5 [141] | JSON Schema (4.3 MB) + StructureDefinitions | 857 definitions, depth 7 | $ref; canonical URLs | 14,454 descriptions : 26 enum keys | R5 2023; R6 not stated | all, for the schema | canonical-URL resolver, profiles, resourceType discriminator |
| XBRL | XML Schema + linkbases | not measured | XLink | labels in linkbases | n/a | almost none | XML normaliser |
| OpenTelemetry semantic conventions | YAML model | small files | registry ids | NL heavy (inference) | 1.45.0 2026-11 | YAML path | group/attribute units |
| CycloneDX, SPDX [145] | JSON Schema (263 KB / 266 KB) | instances not measured | bom-ref, spdxId + Relationship | 15 : 1 (CycloneDX schema) | CycloneDX 1.7.2 2026-09 | instance-side indexes | component identity, dependency graph |
| SARIF 2.1.0 / 2.2 [145] | JSON Schema (113 KB) | instances not measured | ruleId, artifact index | 36 : 1 | 2.2 committee draft 2026-10 | instance-side | result units by rule and location |
| STIX / TAXII [145] | informative JSON Schemas | bundles not measured | type--uuid *_ref(s) | n/a | 2.1 since 2021 | graph | id resolver |
| OSV [145] | JSON Schema (17 KB) | records small | aliases | few descriptions | 1.9.2 2026-10 | enum index | record units |
| CSAF / VEX [145] | JSON Schemas | not measured | product_id refs (unverified) | n/a | 2.0 (2022), errata 2024 | partial | product-tree resolver |
| SchemaStore catalog [139] | catalog of 1,583 schemas | catalog 561 KB | n/a | n/a | daily | generic adapter | generic partition heuristics |

Three regularities emerge. First, in every schema-as-document family measured, NL keys dominate enum
keys (CloudFormation 8.4:1, SARIF 36:1, FHIR 14,454 descriptions against 26 enum keys, Kubernetes v2
9,383 descriptions and no enum keys), so the dense index carries most of the load and enum filters
pay off on structural flags such as `readOnlyProperties` or `x-kubernetes-list-type` (T8-097,
T8-098; key counts, not unique fields). Second, families split into documents that describe
something (OpenAPI, AsyncAPI, CRDs, CloudFormation, tool catalogs, FHIR StructureDefinitions) and
instance data governed by a schema (SBOMs, SARIF, dbt manifests, STIX and FHIR bundles); the second
kind needs an adapter class that uses the schema only for chunking and identity (T8-099, inference).
Third, references reduce to four mechanisms (JSON Schema `$ref`, names, ids, cross-document
pointers) plus Terraform's no-op, so one resolver signature covers all of them (T8 findings).

### 12.2 Ranked next targets after OpenAPI and Postman

1. Kubernetes. The cluster API is already published as OpenAPI (v2 aggregate and per-group v3), so
   the OpenAPI adapter runs on it as-is; CRDs follow with x-kubernetes-* extensions and
   group/version/kind identity; manifests last. Large (4.3 MB, 829 definitions), high agent demand,
   public corpora (CRDs-catalog 4,383 JSON files; Artifact Hub 22,154 packages) [137][142][152]
   (T8-003..013).
2. MCP and function-calling tool catalogs. JSON Schema 2020-12 parameters with descriptions; the
   catalog, not the single tool, is the retrieval target; vendors document degradation past 30-50
   tools and support up to 10,000 deferred tools [71][146]. Adapter cost is low (tool = unit). No
   public catalog corpus was found (T8-037..046); HumanMCP's 2,800 tools are the nearest evaluation
   set [61].
3. CloudFormation, then Terraform. CloudFormation ships 1,876 JSON Schema resource files with
   primaryIdentifier and property flags in a free bundle [140] (T8-022..025). Terraform has high
   demand but a bespoke schema format without `$ref`, generated locally [143] (T8-016..021).
4. One instance-data family, SARIF or CycloneDX, to exercise schema-guided chunking of large
   instances (T8-067, T8-070).
5. FHIR R5: large and well specified, but canonical URLs, profiles and the resourceType
   discriminator make the adapter expensive [141] (T8-078..082).

AsyncAPI 3.x and Arazzo are near-free additions once the adapter interface exists, with lower payoff
because documents are small; a SchemaStore-seeded generic adapter gives cheap breadth (section 11.11).

## 13. Evaluation methodology

Datasets.
- RestBench Spotify and TMDB, the only benchmark with published OpenAPI chunking results [21][28].
- SOCBench-D (550 LLM-generated queries; data DOI 10.21227/vdm4-k186) [22].
- WAPIIBench (395 synthetic and 28 real-world tasks over 15 APIs) for invocation correctness [23].
- A pinned stratified sample of openly licensed documents from the APIs.guru directory (3,992 specs,
  108,837 endpoints in the metrics on 2026-11-07) with LLM-style and human-persona-style queries
  [138]. Human-persona queries follow HumanMCP's persona method [61] but are LLM-authored and not
  human-validated, and are reported as such.
- Stripe, GitHub and Kubernetes descriptions for reference-heavy and cyclic cases [137].
- A newly built Postman set, since none exists (experiments.md, W-PM).

Corpus handling. No third-party document is redistributed. The repository ships `eval/corpus/`:
pinned source URLs and hashes, fetch, build and verify scripts, and the annotations written for
this work. Documents whose licence does not permit redistribution (the Spotify and TMDB specs in
RestBench) are obtained only by the fetch script; APIs.guru documents without an open licence were
excluded at sampling time. Sources, licences and holders are listed in Appendix B.
- ToolRet and HumanMCP for tool-catalog retrieval once the MCP adapter exists [24][61].

Tasks.
1. Operation retrieval: given a request, return the operations needed.
2. Field retrieval: given a question about a parameter or schema property, return its pointer.
3. Value queries: "operations whose X accepts Y" (exact enum or value).
4. Path-similarity queries: "operations like /v1/charges/{id}/refunds".
5. Reference-closure questions: "full request body schema of operation O" (needs expansion).
6. Agent tasks: plan the request(s) for a goal; graded by schema validation of the planned calls.

Metrics. recall@k and MRR (operation and pointer level), precision@k, nDCG@10 for graded relevance;
answer accuracy and schema-valid call rate for agent tasks; invalid-enum rate; tokens injected per
query (input tokens to the model, one fixed tokenizer per model family); LLM calls per task; p50 and
p95 latency (retrieval-only and end-to-end); index size (units, vectors, bytes) and ingest time.

Baselines. (a) naive token windows over the minified document; (b) LangChain RecursiveJsonSplitter
plus dense retrieval [90]; (c) LlamaIndex JSONNodeParser plus dense retrieval [96]; (d) Pesl
endpoint split and summary RAG [21]; (e) whole reduced spec in the prompt (reduce_openapi_spec
style) for agent tasks [93]; (f) FastMCP from_openapi with its BM25 tool search, the best maintained
library found [98]; (g) flat-text tool search in the style of Anthropic's BM25 variant [71].

Protocol. Pin corpus commits and embedding model versions; cache embeddings; report A/A noise by
re-running the control; report per-dataset results, not only means; use paired tests across queries
and report effect sizes; separate LLM-style from human-persona-style queries, because writers who see the target
inflate lexical overlap [159], synthetic test collections score systems higher than human-written
ones [160], and they favour systems built on the model that wrote them [161]. Use exact (brute-force) vector search in quality runs, so
approximate-search noise cannot enter results; since retrieval is then deterministic, its noise is
query sampling, estimated by paired bootstrap over queries.

Design: screen, then converge. The ten open design questions are not run one at a time, because the
likely interactions are first-order (chunk unit x embedding model through truncation, embedded text
and breadcrumb x retriever, reference policy x serialisation x model size, injection mode x model
capability), and the full Cartesian product is unaffordable and mostly cannot change a decision.
The plan in experiments.md proceeds in phases under a value-of-information rule:

0. Screen the environment factors (embedding model, LLM) on a few contrasting design choices. A
   factor whose buckets rank those choices the same is collapsed to one level and re-checked on a
   second level at the end; otherwise the two most divergent levels are carried.
1. Cross the retrieval factors fully (partition unit, embedded text, breadcrumb, retriever, filter;
   154 cells per embedding model). This is affordable because retrieval needs no LLM and only
   index-time factors cost an embedding pass. Estimate main effects and two-way interactions with a
   mixed-effects model, tune on W-GURU and confirm on the externally authored W-REST and W-SOC.
2. Prune the assembly factors (reference policy, budget, serialisation; 36 cells) for free on token
   counts and inlined coverage, then spend LLM calls only on the Pareto survivors.
3. Compare injection modes with the carried retrieval and assembly configurations.
4. Decide separable questions (enum guard, Postman adapter, store) one at a time.

Levels are kept by maximal marginal relevance: each has a stated reason to behave differently from
the levels already kept, redundant levels are dropped with the reason, and conditional levels enter
only when the extremes around them differ. At most two configurations leave each phase.

## 14. Threats to validity and limitations

- Thin primary evidence for the core use case. Only three papers evaluate OpenAPI retrieval, over a
  handful of APIs, and one has an internal inconsistency in its significance tests (V1 C04). The
  design leans on adjacent evidence (tool retrieval, structured RAG) where OpenAPI evidence is
  missing.
- Abstract-level reads. Several 2026 papers added by the gap sweep (V2) were read at abstract level
  only; their numbers are marked and none is load-bearing for the design.
- Vendor claims. Token savings from Anthropic, Cloudflare, Speakeasy and Pinecone are vendor-supplied
  and lack reproducible methods; they are labelled and used only to show orders of magnitude.
- Recency and drift. The field changed during 2025-2026 (LangChain 1.0, MCP 2026-07-28, OpenAPI 3.2,
  langchain-community and langchain-mcp-adapters archived, Stainless dropping dynamic tools). Package
  versions and product behaviour are pinned to 2026-11-07 and will drift; matrix.md must be refreshed
  before adoption decisions.
- Summarising fetchers. Some documentation pages were read through a summarising web fetcher; where
  a claim mattered it was cross-checked in source, and docs-only negatives ("page does not mention X")
  are weak evidence (T7 dead ends).
- Search recall. "No library does X" and "no product does X" findings depend on registry and web
  search recall; small repositories (under 20 stars) are under-sampled (T4 saturation note). The
  findings are stated as "not found as of 2026-11-07".
- Probe scope. Resolver probes used small synthetic fixtures and one Python version (3.10.6); Node and
  Java resolvers were read, not run. Cycle census counts cover component-schema references only.
- Inference in the design. The partition model, planner and assembly policy are design inference
  assembled from evidence about parts; their combined effectiveness is untested until the experiment
  plan runs.
- Experiment design. Collapsing an environment factor after a screen assumes that the probe choices
  represent the rest; a re-check of the final configuration on a second level of each collapsed
  factor bounds this risk but does not remove it. Phase 1 estimates two-way interactions only.
- Benchmark provenance. The W-GURU and W-PM queries and gold labels were written by an AI agent
  (Claude) from seeded target operations, and no person has validated them; "human-persona" queries
  imitate human phrasing but are not human-written. They may share the authoring model's phrasing, which is why phase 1 confirms on
  externally authored benchmarks and the authoring model is not the only LLM under test. SOCBench-D
  was taken from the authors' public repository rather than the IEEE DataPort copy.
- Measurement exclusions. By design, no measurement in this run settled a design choice; token costs
  of serialisations and ref policies are therefore open (section 10).

## 15. Open questions and future work

1. Does schema-guided partitioning beat endpoint-level chunking and recursive splitting on recall per
   injected token? (question chunk-unit)
2. Which embedding views of an operation matter, and do synthetic questions pay for their ingest cost
   on human-persona-style queries? (question embed-fields)
3. What is the real size distribution of rendered operations under each reference policy on large,
   cyclic specs, and how does it affect call correctness? (question ref-render)
4. Do identifier-aware BM25 and vocabulary-grounded filters help on OpenAPI, given that hybrid search
   underperformed dense retrieval for MCP tools [32]? (question hybrid-filter)
5. Which serialisation of injected results minimises tokens without accuracy loss for small and large
   models? (question render-format)
6. When does implicit injection beat explicit retrieval for a single known schema? (question
   injection-mode)
7. Is the 2505.19310 significance result "no difference" or "difference"? Needs the authors' data or
   a re-analysis (DOI 10.21227/vdm4-k186).
8. What does Speakeasy Gram embed for its semantic toolsets? The open-source repository should
   answer it [156].
9. Postman: no benchmark, no retrieval study, no maintained Postman-to-OpenAPI converter. Building a
   public Postman retrieval set is useful future work in its own right.
10. Can a graph built from the spec plus Arazzo workflow edges provide the process-chain signal that
    a spec-only graph lacked [66]?
11. Should MCP standardise progressive discovery or tool search? No SEP was found (T7-052).
12. Description quality: does automatic rewriting of OpenAPI descriptions help retrieval, given that
    augmentation of MCP descriptions helped on median but hurt 16.7 percent of cases [62]?

## 16. References

All URLs accessed 2026-11-07 unless stated. P = primary source, S = secondary source (used only as a
lead or explicitly flagged in the text). Versions and commits are those evaluated by the research
run. Entries dated before 2025-05-07 are marked (stale?) where newer work or releases may supersede
them.

Specifications and standards

- [1] P. Bryan, K. Zyp, M. Nottingham (eds.). RFC 6901: JavaScript Object Notation (JSON) Pointer. IETF, 2013. https://www.rfc-editor.org/rfc/rfc6901 (P)
- [2] S. Goessner, G. Normington, C. Bormann (eds.). RFC 9535: JSONPath: Query Expressions for JSON. IETF, 2024. https://www.rfc-editor.org/rfc/rfc9535 (P)
- [3] A. Wright, H. Andrews, B. Hutton, G. Dennis. JSON Schema: A Media Type for Describing JSON Documents, draft 2020-12 (draft-bhutton-json-schema-01), 2022-06-16. https://json-schema.org/draft/2020-12/json-schema-core (P)
- [4] JSON Schema Core, draft 2019-09, 2019-09-17. https://json-schema.org/draft/2019-09/json-schema-core (P)
- [5] JSON Schema, draft-07 (draft-handrews-json-schema-01), 2018-03-19. https://json-schema.org/draft-07/draft-handrews-json-schema-01 (P)
- [6] P. Bryan, K. Zyp. JSON Reference, draft-pbryan-zyp-json-ref-03. IETF Internet-Draft, 2012. https://datatracker.ietf.org/doc/html/draft-pbryan-zyp-json-ref-03 (P)
- [7] OpenAPI Initiative. OpenAPI Specification 2.0, 2014-09-08. https://spec.openapis.org/oas/v2.0.html (P)
- [8] OpenAPI Initiative. OpenAPI Specification 3.0.4, 2024-10-24. https://spec.openapis.org/oas/v3.0.4.html (P)
- [9] OpenAPI Initiative. OpenAPI Specification 3.1.2, 2025-09-19. https://spec.openapis.org/oas/v3.1.2.html (P)
- [10] OpenAPI Initiative. OpenAPI Specification 3.2.0, 2025-09-19. https://spec.openapis.org/oas/v3.2.0.html (P)
- [11] OpenAPI Initiative. Arazzo Specification 1.1.0, 2026-05-17. https://spec.openapis.org/arazzo/latest.html (P)
- [12] Postman. Collection Format v2.1.0 JSON Schema. https://schema.postman.com/json/collection/v2.1.0/collection.json (P)
- [13] Postman Docs. Store and reuse values using variables. https://learning.postman.com/docs/sending-requests/variables/variables/ (P)
- [14] Postman Docs. Specifying authorization details. https://learning.postman.com/docs/sending-requests/authorization/specifying-authorization-details (P; read via search snippet, med confidence)
- [15] Postman Docs. Write scripts. https://learning.postman.com/docs/tests-and-scripts/write-scripts/intro-to-scripts/ (P)
- [16] YAML Ain't Markup Language, version 1.2.2, 2021-10-01. https://yaml.org/spec/1.2.2/ (P)
- [17] jmespath.py 1.1.0 (2026-01-22), reference implementation of JMESPath. https://github.com/jmespath/jmespath.py (P)
- [18] jq.py 1.13.0 (2026-10-18), Python bindings for jq. https://github.com/mwilliamson/jq.py (P)
- [19] Model Context Protocol specification, revision 2026-07-28 (changelog, server/tools, server/resources). https://modelcontextprotocol.io/specification/2026-07-28 (P)
- [20] Model Context Protocol. Client best practices (2026-07-28). https://modelcontextprotocol.io/docs/2026-07-28/develop/clients/client-best-practices (P)

Papers

- [21] R. D. Pesl, J. G. Mathew, M. Mecella, M. Aiello. Advanced System Integration: Analyzing OpenAPI Chunking for Retrieval-Augmented Generation. CAiSE 2025 (LNCS 15702); arXiv:2411.19804 (v2 2025-07-28). https://arxiv.org/abs/2411.19804 ; data DOI 10.18419/darus-4605 (P)
- [22] R. D. Pesl, J. G. Mathew, M. Mecella, M. Aiello. Retrieval-Augmented Generation for Service Discovery: Chunking Strategies and Benchmarking. arXiv:2505.19310, 2025-05-25. https://arxiv.org/abs/2505.19310 ; code https://github.com/IAAS/SOCBench ; data DOI 10.21227/vdm4-k186 (P)
- [23] D. Maninger, L. Chemnitz, A. Brugger, A. Lamba, A. Sharifloo, M. Mezini. Mitigating Errors in LLM-Generated Web API Invocations via Retrieval-Augmented Generation and Constrained Decoding. arXiv:2607.05936, 2026-07-07. https://arxiv.org/abs/2607.05936 ; code https://github.com/stg-tud/WAPIIBench (P)
- [24] Z. Shi et al. Retrieval Models Aren't Tool-Savvy: Benchmarking Tool Retrieval for Large Language Models (ToolRet). ACL 2025; arXiv:2503.01763. https://arxiv.org/abs/2503.01763 (P)
- [25] Y. Qin et al. ToolLLM: Facilitating Large Language Models to Master 16000+ Real-world APIs. ICLR 2024; arXiv:2307.16789. https://arxiv.org/abs/2307.16789 (P, stale?)
- [26] S. G. Patil, T. Zhang, X. Wang, J. E. Gonzalez. Gorilla: Large Language Model Connected with Massive APIs. arXiv:2305.15334. https://arxiv.org/abs/2305.15334 (P, stale?)
- [27] M. Li et al. API-Bank: A Comprehensive Benchmark for Tool-Augmented LLMs. EMNLP 2023; arXiv:2304.08244. https://arxiv.org/abs/2304.08244 (P, stale?)
- [28] Y. Song et al. RestGPT: Connecting Large Language Models with Real-World RESTful APIs. arXiv:2306.06624. https://arxiv.org/abs/2306.06624 (P, stale?)
- [29] C. Qu et al. Towards Completeness-Oriented Tool Retrieval for Large Language Models (COLT). CIKM 2024; arXiv:2405.16089. https://arxiv.org/abs/2405.16089 (P, stale?)
- [30] Y. Chen et al. Re-Invoke: Tool Invocation Rewriting for Zero-Shot Tool Retrieval. Findings of EMNLP 2024; arXiv:2408.01875. https://arxiv.org/abs/2408.01875 (P, stale?)
- [31] S. Moon et al. Tool2Vec: usage-driven tool embeddings. arXiv:2409.02141. https://arxiv.org/abs/2409.02141 (P, stale?)
- [32] E. Lumer et al. ScaleMCP: Dynamic and Auto-Synchronizing Model Context Protocol Tools for LLM Agents. arXiv:2505.06416. https://arxiv.org/abs/2505.06416 (P)
- [33] T. Gan, Q. Sun. RAG-MCP: Mitigating Prompt Bloat in LLM Tool Selection via Retrieval-Augmented Generation. arXiv:2505.03275. https://arxiv.org/abs/2505.03275 (P)
- [34] X. Fei, X. Zheng, H. Feng. MCP-Zero: Active Tool Discovery for Autonomous LLM Agents. arXiv:2506.01056. https://arxiv.org/abs/2506.01056 (P)
- [35] G. Mo et al. LiveMCPBench. arXiv:2508.01780. https://arxiv.org/abs/2508.01780 (P)
- [36] Z. Luo et al. MCP-Universe. arXiv:2508.14704. https://arxiv.org/abs/2508.14704 (P)
- [37] R. Esfandiarpoor et al. TheMCPCompany. arXiv:2510.19286. https://arxiv.org/abs/2510.19286 (P)
- [38] R. Wang et al. ToolGen: Unified Tool Retrieval and Calling via Generation. ICLR 2025; arXiv:2410.03439. https://arxiv.org/abs/2410.03439 (P)
- [39] S. Wu et al. STaRK: Benchmarking LLM Retrieval on Textual and Relational Knowledge Bases. NeurIPS 2024 Datasets and Benchmarks; arXiv:2404.13207. https://arxiv.org/abs/2404.13207 (P, stale?)
- [40] M.-C. Lee et al. HybGRAG: Hybrid Retrieval-Augmented Generation on Textual and Relational Knowledge Bases. ACL 2025; arXiv:2412.16311. https://arxiv.org/abs/2412.16311 (P)
- [41] Tao et al. GRASP. arXiv:2605.30237, 2026. https://arxiv.org/abs/2605.30237 (P, abstract-level)
- [42] S.-A. Chen et al. TableRAG: Million-Token Table Understanding with Language Models. NeurIPS 2024; arXiv:2410.04739. https://arxiv.org/abs/2410.04739 (P)
- [43] P. Sarthi et al. RAPTOR: Recursive Abstractive Processing for Tree-Organized Retrieval. ICLR 2024; arXiv:2401.18059. https://arxiv.org/abs/2401.18059 (P, stale?)
- [44] M. Guenther et al. Late Chunking: Contextual Chunk Embeddings Using Long-Context Embedding Models. arXiv:2409.04701 (v3 2025-07-07). https://arxiv.org/abs/2409.04701 (P)
- [45] Y. Zhang et al. cAST: Enhancing Code Retrieval-Augmented Generation with Structural Chunking via Abstract Syntax Tree. arXiv:2506.15655. https://arxiv.org/abs/2506.15655 (P)
- [46] O. Khattab, M. Zaharia. ColBERT: Efficient and Effective Passage Search via Contextualized Late Interaction over BERT. SIGIR 2020; arXiv:2004.12832. https://arxiv.org/abs/2004.12832 (P, stale?)
- [47] D. Edge et al. From Local to Global: A Graph RAG Approach to Query-Focused Summarization. arXiv:2404.16130. https://arxiv.org/abs/2404.16130 (P, stale?)
- [48] L. Patel et al. ACORN: Performant and Predicate-Agnostic Search Over Vector Embeddings and Structured Data. arXiv:2403.04871. https://arxiv.org/abs/2403.04871 (P, stale?)
- [49] Y. Tabei. jXBW: compressed substructure index for JSONL. arXiv:2508.12536 (v4 2026-08-21). https://arxiv.org/abs/2508.12536 (P)
- [50] Structure-Aware Tabular Chunking. Hugging Face Papers 2605.00318, 2026-05-01. https://huggingface.co/papers/2605.00318 (P, abstract-level)
- [51] J. Chen et al. When LLMs Meet API Documentation: Can Retrieval Augmentation Aid Code Generation Just as It Helps Developers? arXiv:2503.15231. https://arxiv.org/abs/2503.15231 (P)
- [52] N. Jain et al. On Mitigating Code LLM Hallucinations with API Documentation (CloudAPIBench). arXiv:2407.09726. https://arxiv.org/abs/2407.09726 (P, stale?)
- [53] J. He et al. Does Prompt Formatting Have Any Impact on LLM Performance? arXiv:2411.10541. https://arxiv.org/abs/2411.10541 (P, stale?)
- [54] McMillan. Structured Context Engineering for File-Native Agentic Systems. arXiv:2602.05447, 2026. https://arxiv.org/abs/2602.05447 (P)
- [55] Kutschka, Geiger. Notation Matters: token-optimized formats for tool use. arXiv:2605.29676, 2026. https://arxiv.org/abs/2605.29676 (P)
- [56] Deekeswar. ONTO: token-efficient input serialization. arXiv:2604.17512, 2026. https://arxiv.org/abs/2604.17512 (P, abstract-level)
- [57] J. Jiang et al. StructGPT: A General Framework for Large Language Model to Reason over Structured Data. EMNLP 2023; arXiv:2305.09645. https://arxiv.org/abs/2305.09645 (P, stale?)
- [58] Ferrazzi et al. Enhanced RAG vs Agentic RAG. arXiv:2601.07711, 2026-01-12. https://arxiv.org/abs/2601.07711 (P, abstract-level, low confidence)
- [59] Senthil et al. CoHyDE: Iterative Co-Training of LLM Rewriter and Dense Encoder for Tool Retrieval. arXiv:2605.29271. https://arxiv.org/abs/2605.29271 (P, abstract-level)
- [60] Wang et al. MCP-Bench. arXiv:2508.20453. https://arxiv.org/abs/2508.20453 (P, abstract-level)
- [61] HumanMCP: human-like queries for MCP tool retrieval. arXiv:2602.23367. https://arxiv.org/abs/2602.23367 (P, abstract-level)
- [62] Hasan et al. MCP Tool Descriptions Are Smelly. arXiv:2602.14878 (v3 2026-02-16). https://arxiv.org/abs/2602.14878 (P, abstract-level)
- [63] TSCG: deterministic tool-schema compilation. arXiv:2605.04107, 2026-05-04. https://arxiv.org/abs/2605.04107 (P, abstract-level)
- [64] Tool-Schema Compression Enables Agentic RAG under Constrained Context. arXiv:2605.26165, 2026-05-24. https://arxiv.org/abs/2605.26165 (P, abstract-level)
- [65] Progressive Disclosure of Agent Skills. arXiv:2609.35692, 2026-09-28. https://arxiv.org/abs/2609.35692 (P, abstract-level)
- [66] Process-aware knowledge graphs for business-process agents. arXiv:2610.37242, 2026-10-27. https://arxiv.org/abs/2610.37242 (P, abstract-level)
- [67] Mudunuri et al. Semantic Tool Discovery for LLMs. arXiv:2603.20313, 2026-03-19. https://arxiv.org/abs/2603.20313 (P, abstract-level)
- [68] B. J. Gutierrez et al. HippoRAG, arXiv:2405.14831; Z. Guo et al. LightRAG, arXiv:2410.05779. https://arxiv.org/abs/2405.14831 ; https://arxiv.org/abs/2410.05779 (P, titles and dates only, stale?)
- [69] VectifyAI. PageIndex (MIT). https://github.com/VectifyAI/PageIndex (P for mechanism; benchmark figures vendor-claim)

Vendor documentation and products

- [70] Anthropic. Introducing Contextual Retrieval, 2024-09-19. https://www.anthropic.com/news/contextual-retrieval (vendor, stale?)
- [71] Anthropic. Tool search tool (docs). https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool (P for behaviour; benefit figures vendor-claim)
- [72] Anthropic Engineering. Introducing advanced tool use on the Claude Developer Platform, 2025-11-24. https://www.anthropic.com/engineering/advanced-tool-use (vendor-claim)
- [73] Anthropic Engineering. Effective context engineering for AI agents, 2025-09-29. https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents (vendor)
- [74] Anthropic. Strict tool use; Programmatic tool calling (docs). https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use ; https://platform.claude.com/docs/en/agents-and-tools/tool-use/programmatic-tool-calling (P)
- [75] OpenAI. Tool search; Function calling (docs). https://developers.openai.com/api/docs/guides/tools-tool-search ; https://developers.openai.com/api/docs/guides/function-calling (P)
- [76] Google Cloud. Function calling reference. https://docs.cloud.google.com/gemini-enterprise-agent-platform/reference/models/function-calling (P)
- [77] Cloudflare. Code Mode MCP (blog, 2026-02-20); Servers for Cloudflare (docs, 2026-10-27). https://blog.cloudflare.com/code-mode-mcp/ ; https://developers.cloudflare.com/agents/model-context-protocol/cloudflare/servers-for-cloudflare/ (P for behaviour; token figures vendor-claim)
- [78] Stainless changelog. MCP dynamic tools (2025-05-09); MCP servers now support Code Mode only (2026-01-13). https://www.stainless.com/changelog/mcp-dynamic-tools/ ; https://www.stainless.com/changelog/mcp-servers-now-support-code-mode-only (P)
- [79] AWS. Bedrock AgentCore Gateway: MCP semantic search; OpenAPI targets. https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-using-mcp-semantic-search.html ; https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-schema-openapi.html (P)
- [80] Microsoft. Azure API Management: expose a REST API as an MCP server (updated 2026-06-25). https://learn.microsoft.com/azure/api-management/export-rest-mcp-server (P)
- [81] Kong. decK openapi2mcp. https://developer.konghq.com/deck/file/openapi2mcp/ (P)
- [82] Google Cloud. Apigee MCP overview. https://docs.cloud.google.com/apigee/docs/api-platform/apigee-mcp/apigee-mcp-overview (P)
- [83] ReadMe. ReadMe MCP. https://docs.readme.com/main/docs/readme-mcp-turbocharge-your-api-for-ai-assistants (P)
- [84] Mintlify. Model Context Protocol. https://www.mintlify.com/docs/ai/model-context-protocol (P)
- [85] Fern. MCP server. https://buildwithfern.com/learn/docs/ai-features/mcp-server.md (P)
- [86] Scalar. Agent MCP. https://scalar.com/products/agent/mcp (P)
- [87] Postman. postman-mcp-server (Apache-2.0) https://github.com/postmanlabs/postman-mcp-server ; MCP generator docs https://learning.postman.com/docs/postman-ai/mcp-servers/generate/ (P)
- [88] Pinecone. Data modeling (document-schema indexes). https://docs.pinecone.io/guides/index-data/data-modeling (P); the former Context Engine pages (https://docs.pinecone.io/guides/context-engine/overview) returned HTTP 404 on 2026-11-07
- [89] Microsoft. Azure AI Search: index JSON blobs (updated 2026-09-17). https://learn.microsoft.com/azure/search/search-howto-index-json-blobs (P)

Libraries and repositories (versions as evaluated)

- [90] LangChain monorepo: langchain 1.4.9, langchain-core 1.7.6, langchain-text-splitters 1.1.3, langchain-classic 1.0.8; commit d9caf08 (2026-11-06). https://github.com/langchain-ai/langchain (P)
- [91] LangChain docs: middleware (custom and built-in), tools, structured output. https://docs.langchain.com/oss/python/langchain/middleware/custom (P)
- [92] LangChain docs: retrieval. https://docs.langchain.com/oss/python/langchain/retrieval (P)
- [93] langchain-community 0.4.2 (2026-05-22), repository archived 2026-06-19. https://github.com/langchain-ai/langchain-community (P)
- [94] LangGraph 1.2.20 https://github.com/langchain-ai/langgraph ; langgraph-bigtool 0.0.3 (2025-06-03) https://github.com/langchain-ai/langgraph-bigtool (P)
- [95] langchain-mcp-adapters 0.3.2 (2026-08-06). https://github.com/langchain-ai/langchain-mcp-adapters (P)
- [96] LlamaIndex: llama-index-core 0.14.25, llama-index-tools-openapi 0.7.0; commit 444fdf0. https://github.com/run-llama/llama_index (P)
- [97] Haystack 3.4.1 https://github.com/deepset-ai/haystack ; openapi-haystack 2.0.0 in https://github.com/deepset-ai/haystack-core-integrations ; openapi-llm 0.4.3 (2025-04-07, stale?) https://github.com/vblagoje/openapi-llm (P)
- [98] FastMCP 4.1.6 (2026-11-03). https://github.com/PrefectHQ/fastmcp (P)
- [99] AWS Labs openapi-mcp-server 1.1.6. https://github.com/awslabs/mcp (P)
- [100] jsonref 1.1.0 (2023-01-16, stale?). https://github.com/gazpachoking/jsonref (P)
- [101] prance 26.7.19.0. https://github.com/RonnyPfannschmidt/prance (P)
- [102] referencing 0.37.0. https://github.com/python-jsonschema/referencing (P)
- [103] jsonschema-path 0.5.0. https://github.com/p1c2u/jsonschema-path (P)
- [104] openapi-spec-validator 0.9.0 https://github.com/python-openapi/openapi-spec-validator ; openapi-core 0.23.1 https://github.com/python-openapi/openapi-core (P)
- [105] openapi-pydantic 0.6.0. https://github.com/mike-oakley/openapi-pydantic (P)
- [106] Python path and query libraries: jsonpath-ng 1.16.0 https://github.com/h2non/jsonpath-ng ; python-jsonpath 2.2.2 https://github.com/jg-rp/python-jsonpath ; jsonpointer 3.10 https://github.com/stefankoegl/python-json-pointer ; glom 25.12.0 https://github.com/mahmoud/glom ; DuckDB 2.0.0 https://github.com/duckdb/duckdb (P)
- [107] Qdrant documentation: filtering, indexing, vectors. https://qdrant.tech/documentation/concepts/filtering/ ; https://qdrant.tech/documentation/concepts/indexing/ ; https://qdrant.tech/documentation/concepts/vectors/ (P)
- [108] Weaviate documentation: collection configuration, filters. https://docs.weaviate.io/weaviate/config-refs/collections ; https://docs.weaviate.io/weaviate/search/filters (P)
- [109] Milvus documentation: JSON field, JSON indexing. https://milvus.io/docs/json-field-overview.md ; https://milvus.io/docs/json-indexing.md (P)
- [110] Elasticsearch mapping reference: nested, flattened, semantic_text. https://www.elastic.co/docs/reference/elasticsearch/mapping-reference/nested ; https://www.elastic.co/docs/reference/elasticsearch/mapping-reference/flattened ; https://www.elastic.co/docs/reference/elasticsearch/mapping-reference/semantic-text (P)
- [111] PostgreSQL documentation: JSON types and jsonb indexing. https://www.postgresql.org/docs/current/datatype-json.html (P)
- [112] MongoDB Atlas Search: embeddedDocuments field type. https://www.mongodb.com/docs/search/indexes/field-types/embedded-documents-type.md (P)
- [113] Apache Solr: indexing nested documents. https://solr.apache.org/guide/solr/latest/indexing-guide/indexing-nested-documents.html (P)
- [114] Vespa documentation: structs; working with chunks. https://docs.vespa.ai/en/schemas/structs.html ; https://docs.vespa.ai/en/working-with-chunks.html (P; structs page partly via search summary)
- [115] Unstructured: chunking documentation and partition_json source. https://docs.unstructured.io/open-source/core-functionality/chunking ; https://github.com/Unstructured-IO/unstructured (P)
- [116] Docling: chunking concepts. https://docling-project.github.io/docling/concepts/chunking/ (P)
- [117] PyYAML 6.0.3 https://github.com/yaml/pyyaml ; ruamel.yaml 0.19.1 https://yaml.dev/doc/ruamel.yaml/ (P)
- [118] dataknobs-xization 2.2.1 JSONChunker documentation. https://kbs-labs.github.io/dataknobs/packages/xization/json-chunking (P, docs only)
- [119] pb33f libopenapi v0.42.3 (2026-11-01). https://github.com/pb33f/libopenapi (P)
- [120] kin-openapi v0.153.0. https://github.com/getkin/kin-openapi (P)
- [121] @apidevtools/json-schema-ref-parser 16.0.5. https://github.com/APIDevTools/json-schema-ref-parser (P)
- [122] Redocly CLI documentation: bundle, filter-in, remove-unused-components. https://redocly.com/docs/cli/commands/bundle ; https://redocly.com/docs/cli/decorators/filter-in (P)
- [123] Scalar @scalar/openapi-parser 0.29.20. https://github.com/scalar/scalar (P)
- [124] openapi-format 1.34.0. https://github.com/thim81/openapi-format (P)
- [125] Stoplight Spectral 6.17.1 https://github.com/stoplightio/spectral ; vacuum 0.39.3 https://github.com/daveshanley/vacuum (P)
- [126] min-mcp 0.3.0 (2026-11-01). https://github.com/andrewgoodchild/min-mcp (P)
- [127] mcp-openapi-server 1.17.0. https://github.com/ivo-toby/mcp-openapi-server (P)
- [128] openapi-mcp-generator 5.0.1. https://github.com/harsha-iiiv/openapi-mcp-generator (P)
- [129] Microsoft Learn. Semantic Kernel: add plugins from OpenAPI specifications (updated 2026-05-26). https://learn.microsoft.com/semantic-kernel/concepts/plugins/adding-openapi-plugins (P)
- [130] Microsoft Kiota 1.38.0. https://github.com/microsoft/kiota ; https://learn.microsoft.com/openapi/kiota/using (P)
- [131] swagger-parser (Java) 2.1.48. https://github.com/swagger-api/swagger-parser (P)
- [132] Postman conversion tooling: openapi-to-postman 6.4.2 https://github.com/postmanlabs/openapi-to-postman ; postman-collection 5.3.1 https://github.com/postmanlabs/postman-collection ; postman-to-openapi (archived) https://github.com/joolfe/postman-to-openapi ; postman2openapi https://github.com/kevinswiber/postman2openapi (P)
- [133] Mastra (packages/rag RecursiveJsonTransformer). https://github.com/mastra-ai/mastra (P)
- [134] allof-merge 0.6.8 https://github.com/udamir/allof-merge ; json-schema-merge-allof 0.8.1 (stale?) https://github.com/mokkabonna/json-schema-merge-allof (P)
- [135] Kalisio knowledge base. JSON chunking notebook (undated). https://kalisio.github.io/knowledge/research/json-chunking.html (S)
- [136] openapi-contract v0.14.0 release note (2026-09-20). https://github.com/rasuvaeff/openapi-contract/releases/tag/v0.14.0 (S)

Corpora and other document families

- [137] Public OpenAPI descriptions: Stripe spec3.json https://github.com/stripe/openapi ; GitHub REST https://github.com/github/rest-api-description ; Kubernetes swagger.json https://github.com/kubernetes/kubernetes/tree/master/api/openapi-spec (P; counts computed 2026-11-07)
- [138] APIs.guru OpenAPI directory metrics. https://api.apis.guru/v2/metrics.json (P)
- [139] SchemaStore catalog. https://www.schemastore.org/api/json/catalog.json (P)
- [140] AWS CloudFormation resource provider schemas (us-east-1 bundle). https://schema.cloudformation.us-east-1.amazonaws.com/CloudformationSchema.zip (P)
- [141] HL7 FHIR R5 JSON Schema. https://hl7.org/fhir/R5/fhir.schema.json.zip (P)
- [142] Kubernetes documentation: The Kubernetes API; Custom Resource Definitions. https://kubernetes.io/docs/concepts/overview/kubernetes-api/ ; https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/ (P)
- [143] HashiCorp. terraform providers schema command. https://developer.hashicorp.com/terraform/cli/commands/providers/schema (P)
- [144] AsyncAPI 3.0.0 specification https://www.asyncapi.com/docs/reference/specification/v3.0.0 ; JSON Schemas https://github.com/asyncapi/spec-json-schemas (P)
- [145] Security and supply-chain schemas: CycloneDX https://cyclonedx.org/specification/overview/ ; SARIF https://github.com/oasis-tcs/sarif-spec ; SPDX 3.0.1 https://spdx.github.io/spdx-spec/v3.0.1/ ; OSV https://ossf.github.io/osv-schema/ ; STIX 2.1 https://docs.oasis-open.org/cti/stix/v2.1/os/stix-v2.1-os.html ; CSAF 2.0 https://docs.oasis-open.org/csaf/csaf/v2.0/csaf-v2.0.html (P)
- [146] Model Context Protocol specification 2025-11-25, server/tools. https://modelcontextprotocol.io/specification/2025-11-25/server/tools (P)
- [147] OpenAPI Overlay Specification https://github.com/OAI/overlay-Specification/ ; Speakeasy MCP tool customisation https://speakeasy.com/docs/standalone-mcp/customize-tools ; Redocly x-mcp https://redocly.com/docs/realm/content/api-docs/openapi-extensions/x-mcp (P for extensions; registration analysis is a secondary lead)
- [148] Design examples: openapi-spec-rag https://github.com/ahmadrishi/openapi-spec-rag ; api-ingest https://github.com/mohidbt/api-ingest (P, README-level, unevaluated)
- [149] Tensorlake. Structured extraction docs. https://docs.tensorlake.ai/document-ingestion/parsing/structured-extraction (vendor)
- [150] Spring AI JsonReader. https://github.com/spring-projects/spring-ai (P)
- [151] Interface definition languages: GraphQL September2025 https://spec.graphql.org/September2025/ ; protobuf descriptor.proto https://github.com/protocolbuffers/protobuf ; Smithy JSON AST https://smithy.io/2.0/spec/json-ast.html (P)
- [152] datreeio CRDs-catalog https://github.com/datreeio/CRDs-catalog ; Artifact Hub statistics https://artifacthub.io/api/v1/stats (P)
- [153] Helm documentation: charts (values.schema.json). https://helm.sh/docs/topics/charts/ (P)
- [154] dbt documentation: manifest.json. https://docs.getdbt.com/reference/artifacts/manifest-json (P)
- [155] schema.org vocabulary (JSON-LD). https://schema.org/version/latest/schemaorg-all-https.jsonld (P)
- [156] Speakeasy Gram: dynamic toolsets docs and repository (AGPL-3.0). https://www.speakeasy.com/docs/gram/build-mcp/dynamic-toolsets ; https://github.com/speakeasy-api/gram (P; changelog details via search snippets only)
- [157] Composio Tool Router. https://docs.composio.dev/tool-router/overview (P)
- [158] Pinecone. Knowledge infrastructure for agents (Nexus), 2026-05-04. https://pinecone.io/blog/knowledge-infrastructure-for-agents/ (vendor)
- [159] K. Lee, M.-W. Chang, K. Toutanova. Latent Retrieval for Weakly Supervised Open Domain Question Answering (ORQA). ACL 2019; arXiv:1906.00300. https://arxiv.org/abs/1906.00300 (P; accessed 2026-11-11)
- [160] H. A. Rahmani et al. Synthetic Test Collections for Retrieval Evaluation. SIGIR 2024; arXiv:2405.07767. https://arxiv.org/abs/2405.07767 (P; accessed 2026-11-11)
- [161] H. A. Rahmani et al. Towards Understanding Bias in Synthetic Data for Evaluation. CIKM 2025; arXiv:2506.10301. https://arxiv.org/abs/2506.10301 (P; accessed 2026-11-11)

## Appendix A. The original question, clause by clause

| clause of the question | short answer | where |
|---|---|---|
| Is there a type of retrieval/RAG best suited to JSON/YAML? | No single technique; the fit is a composition: schema-driven units, a path index, an enum/value index, dense vectors over NL leaves, hybrid fusion, and lazy ref expansion. Endpoint-level units and fetch-on-demand have the only direct evidence for OpenAPI. | 4, 5, 7.1, 11 |
| Is there a Python library for this? | Not for the combined capability as of 2026-11-07. Parts exist: ruamel.yaml, referencing, openapi-pydantic, python-jsonpath, FastMCP (operation-to-tool with BM25 search), Qdrant or pgvector for nested filters. | 7.2, 11.10, matrix.md |
| Does it work well with LangChain agents? | Yes as a custom typed tool set plus one middleware on create_agent; the legacy OpenAPI and JSON toolkits are archived and lossy; there is no built-in retrieval middleware. | 9 |
| Semantic plus object/key/depth-based chunking, search and retrieval | Units by schema type (not depth), F/T/V/R leaf classes, path index plus dense plus sparse plus filters. | 5.2, 11.3 |
| Some keys fixed, others optional | The schema gives the full field catalogue; absent optional keys contribute nothing; presence can be a filter. | 5.3 rules 1-2 |
| Uncertain nesting depth | Boundaries at schema types and references, not depth; split-merge size bound; recursive fallback for schemaless subtrees. | 5.2, 5.3 rule 3 |
| Refs may need resolving (JSON Schema, OpenAPI) | Typed ref edges, referencing registry without network, version-aware sibling rules, cycle flags, budgeted lazy expansion. | 6, 11.2, 11.5 |
| Enum keys vs NL keys such as description | Filterable leaves go to the value/enum index and Literal tool arguments; NL leaves go to dense views; description quality is a risk. | 5.2, 5.4, 11.3, 11.4 |
| Does anything like this exist in the market? | No product combines path, enum and NL retrieval with reference-aware coherence; four patterns exist (operation-to-tool, flat tool search, code over the spec, docs search). | 7.3 |
| Token and latency efficient? | Fetch-on-demand and budgets matter most; reported savings range from 19 to 88 percent (paper) to over 85 and 99.9 percent (vendor claims); LLM round trips dominate latency. | 10 |
| Reasonable assumptions on partitionability from a fixed schema | Formal unit and coherence model with handling rules for arrays, open maps, composition, polymorphism and refs; schema-guided chunking is a gap in prior work. | 5 |
| Input: JSON Schema plus config; output: chunk | The adapter config (section 5.5) plus the unit record (section 5.2) are exactly this interface. | 5.2, 5.5, 11.8 |
| Build a rudimentary version from scratch: what to target? | MVP cut with nine components and a deferral list. | 11.9 |
| Narrowing to OpenAPI/Postman | OpenAPI 3.0/3.1 and Postman v2.1 adapters first; Postman normalisation computes inherited context. | 3.3, 11.2, 11.9 |
| Queryability by values, similar paths, object coherence, enum keys, demarcated NL keys | Value/enum index, path index with templated paths and token similarity, unit store with parents, Literal filters, dense views over declared NL keys. | 11.3, 11.4, Table 8 |
| Optional reference resolvability | Expansion is a render-time option with a budget; pointers-only mode plus expand_ref tool. | 11.5, 11.6 |
| Manual or auto-detected retrieval (implicit/explicit injection) | Hybrid default: implicit spec card and rule-tier retrieval, explicit typed tools. | 9.3, 11.6 |
| Deep dive on papers, repos and libraries | 36 papers, 74 libraries and repositories, 50 products, with a verified claim ledger. | 7, matrix.md, claims.md |
| Collate the best parts of all systems | Table 13 maps each design element to its source system and evidence. | 11 |
| Generic solutions must not be discouraged | Schema-agnostic techniques are surveyed first and kept as the fallback; a generic JSON Schema adapter covers SchemaStore families. | 4, 11.11 |
| Extensibility to other fixed-schema documents | 28 families classified; next targets Kubernetes, MCP tool catalogs, CloudFormation then Terraform, SARIF or CycloneDX, FHIR. | 12 |

## Appendix B. Evaluation corpus: sources, licences and attribution

The corpus is rebuilt from the pinned sources below by the scripts in `eval/corpus/`; no
third-party file is committed or redistributed. Per-file URLs, commits, licences, holders and hashes
are in `eval/corpus/sources.lock.json` and `eval/corpus/README.md`. Licences were read at the pinned
commits on 2026-11-09. This table records licences; it is not legal advice.

| workload | source | commit | licence | copyright holder | conditions |
|---|---|---|---|---|---|
| W-REST queries and gold solutions | RestGPT, github.com/Yifan-Song793/RestGPT [28] | d9901286 | MIT | Yifan Song | keep the MIT notice; six gold calls corrected (logged in the annotations) |
| W-REST Spotify spec | Spotify's published OpenAPI description, as packaged in RestGPT | d9901286 | Spotify Developer Terms (not covered by RestGPT's MIT licence) | Spotify AB | fetch-only, never redistributed; never sent to a service that may train on inputs |
| W-REST TMDB spec | TMDB API description, as packaged in RestGPT | d9901286 | TMDB API Terms of Use (non-commercial) | TMDB | fetch-only; never sent to a service that may train on inputs. This work uses the TMDB API description but is not endorsed or certified by TMDB. |
| W-SOC | SOCBench-D, github.com/IAAS/SOCBench [22]; also DOI 10.21227/vdm4-k186 | 88ad5a94 | MIT | Robin D. Pesl | keep the MIT notice |
| W-GURU | APIs.guru openapi-directory [138] | f04b8d0b | directory CC0-1.0; each document under its provider's open licence, recorded per document (MIT, Apache-2.0, CC BY 3.0 and others) | each API provider | documents without an open licence excluded; Google API descriptions are CC BY 3.0, credit Google |
| W-BIG | github.com/stripe/openapi [137] | 6360907c | MIT | Stripe | keep the MIT notice |
| W-BIG | github.com/github/rest-api-description [137] | 2f8f80e4 | MIT | GitHub | keep the MIT notice |
| W-BIG | github.com/kubernetes/kubernetes, api/openapi-spec [137] | 324e2833 | Apache-2.0 | The Kubernetes Authors | include the Apache-2.0 text |
| W-PM | 20 Postman collections from the vendors' or authors' own repositories | per collection | MIT, Apache-2.0, BSD-3-Clause or UPL-1.0, per collection (one is MIT text under an "Apache 2.0" heading) | each vendor or author | keep each notice; the Twitter API v2 collection embeds real public tweets and is never sent to a service that may train on inputs |
| W-GURU and W-PM queries, gold labels, effective-auth fixtures | written for this work by an AI agent (Claude) | n/a | CC BY 4.0, credit "Sahil Shah" with a link to https://github.com/EpichilFire3/json-rag | the project | disclose AI authorship; not human-validated |

Models and libraries used by the experiments are all openly licensed: bge-small-en-v1.5 and bge-m3
(MIT); nomic-embed-text-v1.5 and jina-embeddings-v2-base-code (Apache-2.0); the Qwen2.5-7B-Instruct
tokenizer (Apache-2.0); fastembed, qdrant-client and chromadb (Apache-2.0); langchain-text-splitters,
llama-index-core, tiktoken, pgvector-python and the TSCG package (MIT); pgvector (PostgreSQL
License). Hosted LLMs are used under their providers' terms; none found restricts publishing
benchmark results.
