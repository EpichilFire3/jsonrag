# Adapters: what they are, and how to write one

Status: the manifest, the mapping file, codegen (a local metaschema may be split over files; draft 3 is refused) and the
retriever core, with direct search and the tool specs, are built. Deriving a mapping, sets of documents, aggregation
and links are the generalization phase's and are not all built yet: `generate` is still refused. Correct this note when
they land. Terms are the glossary's (docs/CONTEXT.md).

## The idea

The retriever core knows nothing about any family. It ranks segments, assembles a context under a budget, runs direct
search and emits tool specs, and every one of those steps asks an adapter what the document means. An adapter is the
knowledge of one metaschema: a **mapping** (data) plus methods that read it. Change the mapping and the same core
retrieves from a different kind of document.

Three rules follow.

- **Validate, never guess.** A retriever class is bound to exactly one metaschema. A document that is not an instance of
  it is refused; one whose only faults are coercible (a string "false" where a boolean belongs, a key the metaschema does
  not allow) is built and each coercion recorded. Telling a document's metaschema from its contents is not our problem;
  checking a document against a named metaschema is.
- **Data first, code last.** Everything an adapter knows goes in its mapping file if the mapping can say it. A subclass
  that overrides a method is the escape hatch, and every override is named when the adapter is dumped, so nothing hides
  in code.
- **Pointers into the original.** Every unit and every hit is an RFC 6901 pointer into the document as given. Nothing is
  converted between versions, and coercion never renumbers anything.

## The lifecycle

```
adapter manifest  ->  codegen  ->  generated retriever class  ->  Class(document)  ->  retrieve / search
(class, metaschema,    (once; validates     (bound to one           (validate, coerce,
 mapping source)        mappings, writes)    metaschema + adapter)   index, render)
```

Binding happens at codegen, never at runtime. A manifest entry names the class, its metaschema (a bundled `$id` or a
local file; nothing is fetched) and its mapping source: a hand-written mapping file, or `generate`. Today `generate` is
refused; deriving a mapping from a metaschema is the generalization phase. When it lands, a hand-written mapping and a
generated one for the same metaschema compare as a diff of two files, which is the point: we hand-write a few to
validate the approach, and let codegen cover the rest.

```
python -m jsonrag.codegen <manifest>.json           # writes <manifest>.py beside the manifest
python -m jsonrag.codegen --check <manifest>.json   # fails when that file differs from what codegen writes
```

The product's own manifest is `src/jsonrag/openapi_retrievers.json`; copy its shape. Paths in a manifest are relative
to it, and an adapter subclass is written `module:attribute`. The fields of both files are described in their JSON
Schemas, `src/jsonrag/schemas/AdapterManifest.json` and `src/jsonrag/schemas/Mapping.json`.
`jsonrag.adapter.dump_adapter(Class.adapter)` gives an adapter's mapping and the methods its subclass overrides.

## What to look for in a metaschema

Read the metaschema with these questions. Each answer is a field of the mapping.

| Question | What it usually looks like | Mapping field |
|---|---|---|
| What are the units? | Object definitions that recur under named maps or arrays, carry an identity, or are `$defs` targets | `unit_types` |
| What is a question usually about? | The unit a user would name: an operation, a request, a resource kind. When a document holds two such kinds at different places (a SARIF log's results and rules), the others go in `further_primary_unit_types`: all are ranked together, `retrieve` takes a list of types to rank only those, and the measured tools become `find_unit` and `get_unit` with a type argument | `primary_unit_type`, `further_primary_unit_types` |
| How is a unit named? | Method and path, an id, a type name, group/version/kind | each unit type's `display_name`, `render_header` |
| What does a unit inherit? | Fields set on an ancestor that apply below it: path-level parameters, folder-level auth | `inherited_context` |
| Which values are closed? | `enum`, `const`, booleans, identifier-like keys | `filter_keys` (values of leaf class F) |
| Where is the prose? | `description`, `summary`, `title`, documentation fields | `text_keys` (required: the keys whose strings are leaf class T; any other value is V), `views` |
| How do parts refer to each other? | `$ref`, names, ids | no field for references: a `$ref` navigates as its target. `name_map_keys` for maps whose keys are names, such as `properties` |
| Does the document embed JSON Schema? | Payload or type definitions written as schemas | `component_schemas` (paths and dialect). When nothing else in the document uses them, as in a Kubernetes CRD, `field_units` names a unit type with no path whose units are the schemas' fields: the described ones, and every field of a schema with no descriptions (`schema_fields.py`). A field's list render is its path, own keywords and children's names; `get` gives its subtree |
| What summarises the document? | Top-level info, servers, auth, tag lists | `document_card` (fields and trim) |
| Can a unit be huge? | Deep or widely shared definitions, cycles | nothing to write: the 4k cap, pruning and the revisit rule handle it |

Two warnings from experience. Shared, cyclic definitions (Stripe's spec has 120 schemas on reference cycles) turn any
walk that is not once-per-target into an exponential one; the core's revisit rule keeps one visit per target per unit,
so do not work around it in an override. And a field that looks closed may not be: count its distinct values on real
documents before declaring it a filter key.

## How the structure helps

- **View recipes are JSONPath** (RFC 9535) over a reference-transparent view: a `$ref` navigates as its target, so a
  recipe like "the names of this operation's parameters, referenced ones included" needs no code. A values part follows
  one reference by default; `hops: 2` follows two, for a value that sits behind a reference of a reference.
- **The revisit rule** (P2's: `$circular` on a cycle, `$seen` on a repeat, `$omitted` past a depth limit) makes every
  expansion terminate, whatever the metaschema allows.
- **Validation and coercion** give every adapter the same guarantee: the document it reads is an instance of its
  metaschema, up to recorded coercions.
- **Direct search and tool specs come free.** The leaf table types every value from the metaschema by its place, the
  schema that declares it (`component.type`, not every `type`), so a key that several definitions declare differently
  keeps its values apart; an argument that takes a key also takes a place, and search options list the places of a key
  that has several. The filter keys you declare become search options and inlined enums (for fields with at most 20
  distinct values); the rest are discoverable through `list_values`. A declared key belongs to the unit, so a value
  filter on it (equals, in, range, prefix, exists) meets the unit's root; a datatype filter on the same key reads the
  value's own node and meets that node, and a declared key that has no node of its own (a token of the unit's pointer,
  such as a method) meets nothing under a datatype filter.
- **Codegen checks your mapping** against the mapping's schema and parses every JSONPath before any class exists. It also
  checks a local metaschema file: it must parse, be a valid JSON Schema under the dialect it declares, and every `$ref` in
  it must resolve to a bundled metaschema or a readable local file. A metaschema may be split over local files: every
  file it references is checked too, a file that declares no dialect is read under the dialect of the file that
  references it, a relative reference inside a nested `id` (`$id` from draft 6) resolves against that id, and a `urn:`
  `$id` is a base like any other. The same files are read when the class validates a document, so what codegen accepts
  the build can use. JSON Schema draft 3, declared anywhere in the metaschema or a file it references, is refused,
  naming the dialect. A committed class that drifts from its manifest fails the check.

## The reference adapters

The OpenAPI mappings (Swagger 2.0, OAS 3.0, OAS 3.1) are the worked examples, with zero overrides: operation as the
primary unit type, three views (terse, descriptive, full), path-level parameters inherited, the spec card as the
document card, and component schemas validated as JSON Schema (OAS 3.1 through its schema-base metaschema). Copy one
when starting a new family, then answer the questions above for yours.
