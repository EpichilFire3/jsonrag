# Glossary

Terms used across the json-rag code, research documents and tickets. One meaning per term.

**Family.** A fixed-schema document format the system understands, such as OpenAPI (2.0, 3.0, 3.1)
or Postman Collection v2.1. Versions of one format are one family.

**Adapter.** The one class per family that knows that family's structure: it detects the version,
normalises the document and emits units. Nothing outside an adapter contains family-specific rules.

**Unit.** A subtree of a source document that the system treats as one retrievable thing, rooted at
a node of a declared unit type (an operation, a component schema, a Postman request). Identified by
document URI plus RFC 6901 JSON Pointer into the original document, never into a converted copy.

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

**Data class.** A workload's routing label: `restricted` (may go only to local models, Groq, or
OpenRouter with data collection denied) or `open` (may go to any endpoint).

**Index.** The immutable object `Index.build` makes from one document: its unit graph, its segments, and
the retrieval indexes over them. Answers queries with results. Lower-case "dense index" and "sparse index"
name its parts; "Index" alone means the whole.

**Result.** What a query returns, one per ranked segment: the segment's hit plus its assembled, rendered
text, that text's token count, the display name and the rank score. Not a hit: a hit is the scorer's
minimal input, and a result wraps one.

**Explicit filter.** A constraint the caller passes to a query: an exact match on a filterable value (HTTP
method, tag, enum value) or a path prefix. Applied before ranking; when it leaves no candidate, the result
is empty.

**Extracted filter.** A constraint the rule tier pulls out of the query text itself (method words, tag
names, enum values, path fragments). It can be wrong, so when it leaves no candidate the query reruns
without it. Not an explicit filter.

**Reference policy.** How assembly treats a `$ref` when it renders an operation: left as a pointer, inlined,
or inlined up to a token budget.

**Serialisation.** The text format a rendered operation is written in, such as pretty JSON, minified JSON,
YAML or unquoted notation. Independent of the reference policy.

**Unquoted notation.** A lossless serialisation: JSON structure with quotes left out where that is
unambiguous. Phase 0 called it compact. Not TSCG, which is lossy.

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

**Spec card.** A short, fixed summary of one specification put in front of the model: title, version, servers, auth schemes,
operation count and tags with their operation counts. It names no operation in full and holds no schema.

**List budget.** The token budget for a whole result list put in a prompt, divided across its results by a division rule
(rank-greedy: results in rank order, each up to the per-result budget, until the list budget is spent, the rest as one-line
stubs; equal split: each of k results gets an equal share). Not the per-result budget, which caps one operation.

**Agent task.** A task given to an agent in P3: a query needing 1 to 3 operations, answered with a plan, graded on the plan.

**Plan.** An agent's final answer to an agent task: a list of planned requests, each graded against its own gold operation.
A task succeeds when every gold operation is covered by one valid request.
