# Glossary

Terms used across the jsonrag code, research documents and tickets. One meaning per term.

**Family.** A fixed-schema document format the system understands, such as Swagger 2.0, OpenAPI 3.x or Postman
Collection v2.1. Swagger 2.0 and OpenAPI 3.x are separate families. Each version of a family (OpenAPI 3.0, 3.1) has its
own metaschema, mapping and retriever class; no code is shared by family.

**Metaschema.** The JSON Schema of every valid document shape of one family version: a document is an instance of its
metaschema (the OAS 3.1 schema for an OpenAPI 3.1 document). Metaschemas have versions (OpenAPI 3.0, 3.1) and are written
in a JSON Schema draft. Not a component schema.

**Place.** Where the metaschema declares a value: the subschemas that a node of a valid document is checked against. Two
values under the same key can have different places (an SBOM component's `type` and an external reference's `type`). A
value's datatype is the one its place declares. A place is addressed as `<owner>.<key>`, the owner being the named
definition that declares the key (`component.type`); an argument that takes a key also takes a place. That short name
covers every path into the owner, so `Quantity.value` is both a lab value and a dose. A place's long name narrows it to one
path: the metaschema's property names from the unit's own type down to the key
(`MedicationRequest.dosageInstruction.doseAndRate.doseQuantity.value`), a key the document chooses written `*`, no list
positions, and a path that re-enters a definition restarting from it. Not a pointer, which locates a node in a document.

**Sample document.** A valid document given to codegen with a metaschema so that it can derive a mapping. It shows which
declared types fill real documents; it never declares a datatype.

**Datetime place.** A place whose values are dates or date-times: the metaschema declares `format: date` or `date-time`
there, or its pattern accepts ISO 8601 dates and refuses other text. A place of times of day only is not one. The mapping lists them. A value written to less than full
precision (`2020`, `2020-05`) is a period, not an instant: it matches a range it overlaps, sorts by its start, and is left out
of a group finer than itself. Not a datatype the value declares itself.

**Document set.** Several documents of one metaschema that one retriever indexes together: a list of files or the
documents of a YAML stream. A result names its document and its pointer.

**Component schema.** A schema that lives inside a document, such as an entry of OpenAPI's `components/schemas` or
Swagger 2.0's `definitions`. Never called a schema alone, and never a metaschema.

**Adapter.** The knowledge a retriever needs about one metaschema: a mapping (unit types and the primary unit
type, view recipes, inherited context, document card, render header and stub line, name-map keys, filter keys and leaf
classes) plus methods that read it and that a subclass may override. A hand-written adapter's mapping is written by hand;
a derived adapter's mapping is generated from its metaschema and sample documents. A retriever class is a metaschema
bound to an adapter, at codegen. Nothing outside an adapter contains family-specific rules.

**Unit.** A subtree of a source document that the system treats as one retrievable thing, rooted at
a node of a declared unit type (an operation, a component schema, a Postman request). Identified by
document URI plus RFC 6901 JSON Pointer into the original document, never into a converted copy.

**Primary unit type.** A unit type an adapter names as what retrieval ranks by default: the operation for OpenAPI, the
request for Postman. A mapping can name several, ranked together. Size-dependent rules (such as the list's division rule) count units of this type.

**Unit record.** The structured description of one unit: id, type, display name, version, parent and
children, filterable values, text values and other values (each keyed by path relative to the unit
root), outgoing edges, size and source position. It holds no rendered or embedded text.

**Display name.** The human-readable label of a unit, such as `POST /createTestCardRanges` or
`schema:Card`. Not an identifier.

**Edge.** A typed relation leaving a unit: structural (parent, child) or a reference resolved from
`$ref` or a name-based link. References become edges; they are not inlined into units.

**Embedded text.** The string a text builder composes from a segment (reading its unit records) for a dense or sparse
index. Several builders can produce several embedded texts for one segment. Also called a view.

**Breadcrumb.** Location text (method, path, pointer, parent titles) that a text builder may add to
embedded text. Not stored in the unit record.

**Hit.** What the scorer reads: a document, the set of JSON Pointers its content covers, and the retrieved text.
Segments project to hits; baseline chunkers that do not produce units (fixed windows, recursive
JSON splitting) produce hits directly.

**Chunk.** A piece of a document cut by a schema-blind baseline (window-512, recursive-json). A chunk
is not a unit: it may cross unit boundaries and has no unit record.

**Unit graph.** Everything an adapter emits for one document: every unit record, every edge and every diagnostic. It
is complete even where a partition strategy ignores parts of it.

**Partition strategy.** A family-agnostic function that selects or groups units (or single leaves)
from a unit graph into segments. Operation, operation+component and leaf are partition strategies.

**Segment.** What a partition strategy emits and an index stores: one or more units, or one leaf of
a unit. A segment is what gets embedded text and is what retrieval ranks. Not a unit (a graph node)
and not a chunk (a schema-blind baseline piece).

**Leaf class.** The role an adapter assigns each scalar leaf of a unit: F (filterable: enums,
booleans, closed-vocabulary keys, identifiers), T (natural-language text), V (other values) or R (a
reference, which becomes an edge).

**Diagnostic.** A typed record of a defect found while ingesting a document: dotted code (such as
`ref.dangling`), severity (error, warning, info), document, pointer and message. Part of the unit
graph. A defective document still produces a unit graph unless it cannot be parsed.

**Recorded run.** A run of an experiment card that writes results: it starts from a clean tree at a
commit reachable from `development`, and its manifest names that commit.

**Scratch run.** A run that may start from any tree and writes no results or verdict.

**Data fact.** A claim about the corpus or about a recorded run's artifacts (a task count, a split, a median, a frozen
seed), as opposed to a claim about what the code does. A data fact is held by the committed artifact and the commit its
recorded run names, never asserted by a test.

**Real-data tier.** The tests marked `realdata`: the only tests that read the real corpus. They run only when called
explicitly (`-m realdata`), never in the merge gate or in main's full suite.

**Equivalence partition.** A set of inputs the spec says the code treats alike. A test table carries one case per
partition plus the boundary values at its edges, and crosses factors only in combinations the spec names.

**Workload.** One set of documents with its queries, in the evaluation corpus (`eval/corpus/`). Its code is its directory
name: `w-rest` (the Spotify and TMDB specs, with queries from RestBench), `w-soc` (275 small service specs, queries from
SOCBench-D), `w-big` (the Stripe, GitHub and Kubernetes specs), `w-guru` (70 specs from the APIs.guru directory) and `w-pm`
(20 Postman collections). The research pages write the codes in capitals, W-BIG for `w-big`.

**Phase.** One stage of the research plan, each with its experiments: phase 0 (the screens P0-embed-screen, P0-llm-screen and
P0-llm-frontier), phase 1 (P1-retrieval and P1-embed-followup), phase 2 (P2-assembly), phase 3 (P3-agent) and phase 4 (the
final comparison). A short name such as P1 means that phase's experiment.

**Gate.** The author's review of an experiment. Gate 1 approves the card before the run. Gate 2 reads the verdict and rules on
what the product carries, which can differ from what the pre-registered rule chose.

**Data class.** A workload's routing label: `restricted` (may go only to local models, Groq, or
OpenRouter with data collection denied) or `open` (may go to any endpoint).

**Retriever.** The public object a caller queries. A retriever class is generated by codegen, bound to one metaschema
and one adapter; an instance of it is built from one document, which it indexes; a query returns a context. Not the ranking
backend inside it.

**Default matching.** How a retriever answers a query with no tools: hybrid ranking of primary units (dense multi-view
fused with bm25-ident), assembled into a context. The priority path.

**Ranking.** How a retriever orders its primary units for a query: `dense` (each unit's best view by cosine similarity),
`hybrid` (weighted reciprocal rank fusion of the dense order and the bm25-ident order), the default, or `lexical` (the
bm25-ident order alone, so nothing is embedded). A constructor argument. Not the rank score, which is the number the ranking
gives a unit.

**Ranked segment.** A primary unit's place in a ranking and the rank score that put it there (`provisional.Ranked`: position
and score), which matching gives and the Context reads.

**Best view.** A unit's score under one ranker: the highest score over its view texts, so a unit is as close to a query as
its closest view. Dense takes the best cosine, bm25-ident the best bm25 score. A unit that no view writes in full also has a lexical text, its whole text, which only bm25-ident reads.

**Weighted reciprocal rank fusion.** How `hybrid` ranking joins two orders: a unit gets 0.75 / (60 + its dense rank) plus
0.25 / (60 + its bm25-ident rank), ranks from 1, and a list gives a unit a term only when it scores it (bm25-ident scores
only the units that share a token with the query). The dense weight is the retriever setting `fusion_weight`, 0.75 as shipped; at 0.5 it is P1's equal-weight reciprocal rank fusion.

**Direct search.** The structured search a caller or agent uses when default matching is off or the need is unrelated to
the query: keyword, path and typed-value search over the keys and values of the document at any depth, and reference
expansion. Its hits are pruned trees.

**Match.** A node, given by its RFC 6901 pointer, that one argument of a direct search met: a keyword hit in a key or value, a
JSONPath selection, or a node a filter accepts. A unit with a match for every argument is a hit, and the hit lists its
matches. A ranked primary unit in a Context is also a `Match` in code (`context.Match`): there it is one result of
`retrieve`, not a node.

**Search options.** What a retriever advertises for direct search over its document: the filter keys with their closed
value sets and counts, the datatypes, the places of each key that has several, and the sorts.

**Pruned tree.** The form of a direct-search hit: the enclosing unit's root down to each match, siblings elided with a
count marker and references as inline stubs. Well-formed and hierarchical; several matches in one unit share one tree.

**Adapter manifest.** The file listing the retriever classes a project needs: per entry, the class name, its metaschema
and its mapping file, hand-written or derived.

**Codegen.** The one step that reads an adapter manifest and writes a retriever class per entry. Binding happens here,
never at runtime.

**Mapping.** The declarative part of an adapter, as a data file: what an OpenSearch mapping is to an index. It can be dumped as
JSON and diffed against another adapter's. Not "spec", which in this repo means an API specification document.

**Coercible error.** A validation error that a coercion to what the metaschema allows removes: a lossless conversion to
the expected type (the string "false" where a boolean belongs), or the omission of a key the metaschema does not allow
(it is not supposed to exist). A document whose only errors are coercible is built, each coercion recorded as a
diagnostic; any other error refuses the document. Component schemas, where the metaschema is known to hold them, are
validated as JSON Schemas under the same rule.

**Link.** A reference a document makes without `$ref`: by an id, a name-map key or a position in a list. The mapping declares
it, and it becomes an edge.

**Fix.** A change the product proposes for a failure that is not coercible: the omission of an optional key or of a list item whose
value is not allowed. The caller approves it for one build. Not a coercion, which runs without approval.

**Tool spec.** A framework-neutral definition of one direct-search tool (name, description, JSON Schema arguments) that a
retriever emits from its adapter and document, values inlined as enums only for fields with few distinct values, the rest discoverable through list_values. Two sets: measured (P3's
four tools: find, get, expand_ref and search_text, under the mapping's names) and schema (the precise tools: search, aggregate, get, expand, list_values and search_options). Each description says when to use the tool. The preset offers seven: the measured four, aggregate, search and list_values. Surfaces such as LangChain and MCP wrap them.

**Preset.** A named agent configuration a surface offers: implicit (the context, no tools) or hybrid (the context plus
seven tool specs: the four measured tools and the schema set's aggregate, search and list_values). Hybrid is the default, under the repair parser. A
tool resolves an id loosely on pointers only: a pointer without its document names the one document of a set that has a node there, a pointer to a node that is no
unit names the unit that holds it (the rest-of-document unit, whose id is `#` or `<document>#`, when no primary unit does), and a miss of a unit's id lists the ids the text
search returns for the id as sent. The find and search_text tools list the rest-of-document unit too.

**Surface.** Any way a caller reaches a retriever: the Python API or an integration.

**Integration.** A surface for one framework or protocol, shipped under `jsonrag.integrations` (LangChain, MCP). It wraps
`retrieve`, `tool_specs` and `call_tool` and names no tool, argument or unit type itself.

**Repair parser.** The reader of a model's reply (`read_reply`): it finds the JSON object the reply holds in five steps, each
tried only when the one before fails, and says how it read it. It never raises.

**Retrieval gate.** The check an integration runs on a user message before it retrieves: whether the message needs the
document at all. Until an experiment picks one, the gate always says yes.

**Saved build.** One file holding everything a retriever built from its documents, from which the same retriever is loaded
without building. Not a store: there is no database.

**Index.** The immutable structure a retriever builds from one document: its unit graph, its segments, and the retrieval
indexes over them. Lower-case "dense index" and "sparse index" name its parts; "Index" alone means the whole.

**Context.** What one query of a retriever returns: the document card, the ranked results assembled under the budget into
one prompt-ready text, its token count, and each result's pointers and closed references. Results are added in rank order
until the budget is full or the result cap is reached; a document small enough to fit the budget beside its card is the
card and the whole document, and no results. Every header and stub ends with the unit's id as a tool takes it (its pointer,
or `<document>#<pointer>` in a set).

**Rest-of-document unit.** Everything in a document outside every primary unit (a CRD's `spec.names`) as one unit, a
pruned tree, ranked with the primary units. Its id is the document's root, `#` (`<document>#` in a set).

**Query-aware card.** A block after the document card, at most 300 tokens, with the counts and value lists the query's
words earn from the keys and closed-vocabulary values of the document. Off by default.

**Result.** What a query returns, one per ranked segment: the segment's hit plus its assembled, rendered
text, that text's token count, the display name and the rank score. Not a hit: a hit is the scorer's
minimal input, and a result wraps one.

**Explicit filter.** A constraint the caller passes to a query: an exact match on a filterable value (HTTP
method, tag, enum value) or a path prefix. Applied before ranking; when it leaves no candidate, the result
is empty.

**Extracted filter.** A constraint the rule tier pulls out of the query text itself (method words, tag
names, enum values, path fragments). It can be wrong, so when it leaves no candidate the query reruns
without it. Not an explicit filter.

**Stub.** The one-line stand-in of a unit (its display name, pointer and the mapping's stub line) that a Context writes for a
result that does not fit its share or the budget left. A result written as one is marked as a stub, and `get` still returns
the unit's default render. Not a closed reference.

**Closed reference.** A reference a render does not inline: left as its `$ref`, or replaced by a marker, `$circular`,
`$seen` or `$omitted`, that carries the `$ref` as written. `expand` on its target continues the expansion. In code a
render's `closed_references` list them; `Stub` is only the one-line stand-in of a unit.

**Share.** The tokens one result may use when the list budget is divided equally among the results (equal split, for a
document of more than 100 primary units): the budget over the number of results. A result whose unexpanded render is over
its share is a stub; from the cap up, the share is the default render.

**Reference policy.** How assembly treats a `$ref` when it renders an operation: left as a pointer, inlined,
or inlined up to a token budget.

**Serialisation.** The text format a rendered operation is written in, such as pretty JSON, minified JSON,
YAML or unquoted notation. Independent of the reference policy.

**Unquoted notation.** A lossless serialisation: JSON structure with quotes left out where that is
unambiguous. Phase 0 called it compact. Not TSCG, which is lossy. A list of two or more items opens with a `# N items`
comment (N its full length, a pruned tree's elided items counted) and a newline, before its first item; a value that
reads as a `# N items` comment is quoted.

**Revisit.** A later occurrence of a component already inlined in the same rendered operation. A revisit on a
reference cycle renders as `$circular`; any other revisit renders as `$seen`.

**Reference depth.** The number of `$ref` hops between an operation and the schema node that holds a fact.

**Request-construction task.** A task built from a single-operation query phrased as an action, graded by
validating the planned request against the operation.

**Factual task.** A question generated from a specification, with one atomic answer such as a type, an enum
value or whether a field is required, graded by exact match.

**Anchor.** The cell every other cell of an accuracy stage is compared with.

**Clearly worse.** A cell whose accuracy loss against the anchor exceeds the margin and whose Holm-corrected sign-flip test
gives p below 0.05.

**Clearly better.** A cell whose accuracy gain against the anchor exceeds the margin and whose Holm-corrected sign-flip test
gives p below 0.05.

**Equivalent.** A cell whose whole 95 percent paired bootstrap interval against the anchor lies within the margin.

**Unresolved.** A cell that is not clearly worse, clearly better or equivalent: the data cannot separate it from the anchor.

**Field reachability.** Whether a gold field's content is visible in the render of its gold operation under a given reference
policy and budget. It has three outcomes: visible, not visible, and over the line, when the render is not a sendable render.

**Token budget.** The largest number of tokens of specification text that assembly may put in a prompt. It limits size, not money.

**Sendable render.** A rendered operation whose o200k_base token count is at most 131,072, the smallest context window among the
carried LLMs, so every carried model could receive it. A render above that is over the line: its size is recorded and nothing
else is measured on it. Not the same as over the cap, which is a render past 2,000,000 nodes that has no text at all.

**Injection mode.** How an agent receives specification text: pushed into the prompt before the model runs (implicit),
pulled by the model through tool calls (explicit), both (hybrid), through one free-text retriever tool, or as the whole
specification in the system prompt.

**Document card.** A short, fixed summary of one document put in front of the model, whose content its adapter decides.
It names no unit in full and holds no component schema.

**Spec card.** The OpenAPI adapter's document card: title, version, servers, auth schemes, operation count and tags with
their operation counts.

**List budget.** The token budget for a whole result list put in a prompt, divided across its results by a division rule
(rank-greedy: results in rank order, whole while they fit, a result that does not fit as its one-line stub, until the next
stub does not fit or the result cap is reached; equal split: each of k results gets an equal share). Not the per-result budget, which caps one operation.

**Agent task.** A task given to an agent in P3: a query needing 1 to 3 operations, answered with a plan, graded on the plan.

**Plan.** An agent's final answer to an agent task: a list of planned requests, each graded against its own gold operation.
A task succeeds when every gold operation is covered by one valid request.

**Standard pipeline.** A schema-blind way of retrieving over a JSON document that someone without jsonrag would build: a chunker
(fixed windows, LangChain's recursive JSON splitter, flattened `path: value` lines, LlamaIndex's JSON node parser) feeding a keyword,
embedding or hybrid ranker. The bottom rung of the final comparison.

**Recipe pipeline.** jsonrag's units and view texts placed in an ordinary vector store and ranked there, without the rest of the library
(budgeted rendering, reference resolution, tools). The middle rung of the final comparison, between the standard pipeline and full jsonrag.

**Tuning set.** The questions every choice of an experiment is made on: which standard pipeline is best, which prompt shape to use.
Not a validation set in the ML sense of a set held back.

**Held-out set.** The questions, and in the final comparison the two never-touched formats, that nobody looks at or tunes on until the
final run. A product fix made after reading the results is re-measured on it once.
