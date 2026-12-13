# Adapters: what they are, and how to write one

Status: the manifest, the mapping file, codegen (a local metaschema may be split over files; draft 3 is refused), the
retriever core with direct search and the tool specs, the derive command and the five shipped mappings are built. The
word `generate` in a manifest stays refused, and the refusal names the derive command. Sets of documents, aggregation
and links are the generalization phase's too, and this guide names them only where a field depends on them. Terms are
the glossary's (docs/CONTEXT.md).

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

Binding happens at codegen, never at runtime. A manifest entry names the class, its metaschema (a known `$id`, one of the table in "The shipped
mappings", or a local file; nothing is fetched) and its mapping source: a hand-written mapping file, or `generate`. Today `generate` is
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

## Deriving a mapping

```
python -m jsonrag.derive <metaschema> <mapping file> <sample>...
```

The metaschema is a known `$id` (a downloaded one, below) or a local file; the samples are documents of it, JSON or YAML; the mapping file must
not exist (the command names a file that does and leaves it unchanged). The command makes no network call and no model
call, and the same input gives the same bytes. Rules write the mapping and a model does not, because a model's calls cost money
and its answers can differ from run to run. With rules, a mapping that looks wrong can be traced to the rule that wrote it. Rules alone decide the mapping: **the samples decide what is shown** (the
unit types, their names, the views, the card and which strings are prose) and **the metaschema alone decides** the
datatypes, the closed filters, the name maps and the datetime places (a place whose metaschema declares `format: date`
or `date-time`, or whose items do (FHIR's `Timing.event`, a list of dateTime), or whose pattern accepts at least one of a
fixed set of ISO 8601 dates and date-times and refuses every one of a fixed set of non-dates: words, plain numbers, version strings such as `2024.01`). A place of times of day only
(`format: time`, or a pattern that accepts nothing but a time) is not listed: its values are no dates, so listed they would only
warn `datetime.not_a_date`; add one by hand if you want that. The command writes no link, no
inheritance and no version check, and a sample is never a source of a datatype or of a date.

It stops, writes nothing and names the cause when the metaschema is not a valid JSON Schema of draft 4 or later or
references something that is neither a known `$id` nor a local file; when a sample does not validate after coercion (give it a sample that
does, or fix it as a retriever's caller would, with an approved fix); when no candidate type occurs twice within any one
sample (write the mapping by hand, from this guide); and when a path it wrote would select other nodes than the type's
(it names the sample and the type; the units are then not selectable by one JSONPath, so write the path by hand).

The unit rule, in short. A candidate is an object form the metaschema declares that is a member of a list or a name map,
or that two or more sibling keys of one object declare alike (as `get` and `post` declare an operation), and that occurs
at least twice within some sample. The forms of one place are one type, unless a form holds the nodes of another form of
its place (a Postman folder holds requests): that form is a non-primary type of its own. A list or a name map whose members
are different definitions told apart by a constant (FHIR's `resourceType`, dbt's `resource_type`) is not one type but one
for each definition, named after it (`medication_request`; dbt's inline node forms, which have no definition name, by their
`title`: `model`, `seed`; forms of several definitions that share one value of the constant, dbt's `SingularTest` and
`GenericTest` that are both `test`, are one type named after the value, since no path tells them apart), each with a path
that selects only it (`$.nodes[?@.resource_type=='model']`). When every member of a list holds, under one property, nodes of such definitions, the types are rooted at that property: a FHIR Bundle's entries hold a
`resource`, so the units are the resources, at `$.entry[?@.resource.resourceType=='Patient'].resource`. The types of one
list are picked together and keep its role (primary or not); a type's own constant is no filter argument, since its name
says it; and when no path selects exactly the parts, the list stays one type. A list whose members share one definition
stays one type, with the constant a closed filter. A type's score is the mean over
the samples of its share of the bytes and its share of the prose. A type that sibling keys declare is picked when its
score is at least 97% of the best, the one with the best score if several do (the object that holds those keys always
scores a little more, by its own keys); otherwise the most numerous list or map member within 90% of the best is picked. Samples in which
the picked types hold under 10% of the bytes are pooled again and the rule repeats, which is how one metaschema gets
several primary types, at different places. The 90%, the 97%, the 10% and the two halves are tuned on seven formats
only (Postman 2.1, CycloneDX, SARIF, OpenAPI 3.0, AsyncAPI 2.6, GitHub Actions, dbt), never on the format you are
adding. On those seven it picks: Postman, the request item (`$..item[?@.request]`, the folder is a non-primary type);
CycloneDX, the component; SARIF, the result and the reporting descriptor; OpenAPI, the operation (the path item is a
non-primary type); AsyncAPI, the message; GitHub Actions, the job (both declared forms are one type); dbt, one type for each node definition (model, seed, test).

## The mapping's fields, judged

Read a derived mapping against this list. Each entry says what the rule picks, when that is wrong, how to tell, what to
write instead with its cost, and one example from a real format. A derived mapping needs no hand edit to build; an edit
is for a mapping that builds and ranks badly.

**`unit_types`, `primary_unit_type`, `further_primary_unit_types` (the paths).**
- Picks: the types of the unit rule, each as one RFC 9535 path that the command checked selects exactly its nodes in every
  sample. A type is named after the metaschema definition its forms share (`reporting_descriptor`), else the key of the
  list or name map that holds it (`jobs`), in snake case; two of one name get the key in front. The types of a list told
  apart by a constant are named after their definitions (`observation`).
- Wrong when: the samples do not show a place the real documents have, so the path misses units; or the type is the
  holder of what the questions are about.
- Tell: count the units the class finds in a real document against what you know is there; ask the class `get` on a
  pointer you know. CycloneDX: a sample without nested components gives `$.components[*]`, which misses
  `components[*].components[*]`. SARIF: samples whose reporting descriptors are all taxa give the path
  `$.runs[*].taxonomies[*].taxa[*]`, not the rules under `tool.driver.rules`; with both in the samples the command writes
  a descendant path over both keys, or stops when that selects other nodes. AsyncAPI: `$.components.messages[*]` misses a message written inline in a channel.
- Instead: add the sample that shows the place and derive again, or edit the path (a longer or a descendant path). The
  trade-off is a path that a later sample can break; the command only checks the samples it was given.
- Also wrong when: component schemas hold the best score of the samples. The rule then picks the component schema, with or
  without the 97% sibling share. Measured: it does so on 13 of 24 single OpenAPI 3.0 specs. The unit rule's list of picks says
  "operation" for OpenAPI 3.0 because the score is a mean over the samples. One of the two tuning samples keeps most of its
  content inline in its operations (9 component schemas against the other's 91), so that sample alone has the path item as
  its best score (0.992); pooled, the path item scores 0.6455 against the operation's 0.6393, and the 97% share then picks
  the operation. Nothing is tuned for this case, and the rule is not changed for it.
  Tell: the derived primary type is the schema definition, not the unit a reader asks about; the command prints the
  candidates of each repetition of the rule (name, score, share of the best score, units in the samples, picked or not),
  and the operation is in the list with its share.
  Instead: name the unit with `--primary-type operation` (a candidate's name, or the JSONPath of its units when two
  candidates have one name; the option may be given several times, and the named candidates are then the primary types, in
  order, and the rule picks none), or give samples that inline their schemas beside the others. The trade-off is that a
  named type is yours to keep right: no later derive run corrects it. An unknown, ambiguous or repeated name stops the
  command and lists the candidates with their paths. The printed candidates change nothing in the mapping file.

**`unit_types[*].display_name`.**
- Picks: the key when the unit sits in a name map, else the declared string present in at least 90% of the units whose
  values are the most distinct (CycloneDX's `purl`, Postman's `name`), else the unit's whole JSON Pointer (a `pointer` part, which the mapping field `display_name` accepts beside `token` and `values`).
- Wrong when: the string is distinct but not what people call the unit, or no string qualifies and the pointer is all
  indices and generic keys. OpenAPI: `operationId` is picked where present, and the HTTP method and path that people ask by are
  not.
- Tell: read the render headers of ten units. Instead: write token parts, as the OpenAPI mappings do (method, then
  path); the cost is a recipe that fits one shape of pointer.

**`views`.**
- Picks: for units with a median of at least 20 words of prose, three views (the name; the name and the prose; the unit as
  minified JSON); otherwise one short view of at most 64 tokens: the name, then keys with their values, without keys that
  hold one value in at least 90% of the units. The cut is written into the mapping: the name and each key carry a
  `tokens` limit, the most tokens they have in any sampled unit, and the limits with the line breaks add up to at most 64,
  so a unit the samples did not hold is cut and never passes it. A mapping has one set of views for every primary type,
  so the median is over all the units of all of them.
- Wrong when: prose is spread over keys the rule does not list (it lists the six richest, by key at any depth), when one
  set of views fits one primary type and not the other (SARIF), or when the short view leaves out the key people search
  by. Postman: prose is a nested `request.description`.
- Tell: rank known questions with `retrieve` and read the views of the units that should have come first. Instead: add
  the key to the view or change the recipe; the cost is embedding time, since every view is embedded when the class is
  built (the full-JSON view of a large unit is the dearest).

**`render_header`, `stub_line`.**
- Picks: the header is the display name. The stub is the name and the first 20 words of the first prose key, or the short
  view when there is no prose view.
- Wrong when: the stub says nothing that tells two units apart, or repeats the header. Tell: read a ranked list's stubs.
  Instead: another key, or only the header, at the cost of a longer list. Example, from deriving CycloneDX with the
  two samples `cdx_keycloak.json` and `cdx_juice.json`: the header is a component's `purl`, and the stub is the `purl`
  (cut at 34 tokens), `name: ` (15) and `group: ` (13), the limits being the most tokens any sampled component's part has.
  The `purl` already holds the name, the version and the group, so two versions of one library are told apart by the
  header alone (`pkg:npm/bytes@3.1.0 name: bytes`, 14 tokens, and `pkg:npm/bytes@3.0.0 name: bytes`), and the two keys
  repeat it: the stub's median is 16 tokens against 12 for the `purl` alone in juice (`group` is on 6 of its 840
  components, as in `pkg:npm/%40types/babylon@6.16.5 name: babylon group: @types`, 23 tokens), and 36 against 23 in
  keycloak (`group` is on all 903), at most 58. Where the header is only a key, the stub earns its tokens:
  GitHub Actions' header is the job's key, and the stub adds the job's `name: ` line with a limit of 36 tokens, the
  most any sampled job's has (`build-ubuntu` in CPython's workflow, whose name is two expressions).

**`name_map_keys`.**
- Picks: the keys whose objects the metaschema declares by their values and not their names (`properties`, `paths`).
  Metaschema only.
- Wrong when: the metaschema declares a map loosely (`additionalProperties` with a schema, for an object that has names
  too). Tell: a key of a real name shows up as a schema keyword in a render. Instead: remove the key; the cost is that
  its children are read as keywords.

**`filter_keys`.**
- Picks: the keys the metaschema declares with an enum, a constant or the boolean type. Metaschema only.
- Wrong when: a key is closed in one place and open in another (`type` of a component and of an external reference); the
  places keep their values apart in search (`component.type`) whatever the list says. Tell: `list_values` of the key
  shows too many values. Instead: nothing to write for the places; remove the key to make it a plain value. dbt:
  `resource_type` is a constant that tells forms apart, which is what a filter is for.

**`text_keys`.**
- Picks: the keys whose strings are prose, a place with a median of at least 4 words in the samples.
- Wrong when: a place that is prose in the real documents is short in the samples, or a key of a free-form map (GitHub
  Actions' environment variable names) is listed because its values were long. Tell: read the list. Instead: edit it; the
  cost is that a string outside it is a value, not text, in search.

**`datetime_places`.**
- Lists the places whose strings are ISO 8601 dates and date-times, each a place `<owner>.<key>` or a long name. A hand-written
  mapping declares its own; a value at one is read as an instant or, at less than full precision, a period, and a value
  that is no date is kept as text with a `datetime.not_a_date` diagnostic.
- Wrong when: a place whose strings only look like dates, or are times of day, is listed (a time of day is no date, so it
  is kept as text and warns). Instead: remove it; its values are text again.

**`document_card`.**
- Picks: the strings at most one object deep outside any unit, the number of units of each primary type, and a tally of
  each closed place of a primary type that the sampled units hold (a boolean, or one nested in the unit, such as Postman's
  `request.method`, included) with at most 20 values, under the 800-token limit; the trim drops tally lines first.
- Wrong when: a string is a long description that crowds the rest out (GitHub Actions' `concurrency.group`, a long
  expression in the samples), or the tally is of a place nobody filters by (dbt's `config.docs.show`). Tell: read the card. Instead: remove the field, or move it down
  the trim list; the cost is that the card no longer says which values a filter can take.

**`tools`.**
- Picks: `find_<type>` and `get_<type>` with one primary type, `find_unit` and `get_unit` with a type argument for
  several; each closed place of a primary type is a filter argument, found by its address in the metaschema, nested
  places included: a closed key the form declares is an argument even when no sample holds it, and a place nested in the
  unit is one when a sampled unit holds it. The place is named by its last key (`method`), by the type too when several
  types have that key, and by the keys down to it when one type has it twice (`item_request_method` and
  `item_response_originalRequest_method`). A place below a name map member is left out: its path would hold a name.
  Names are cut at 64 characters, and two places that still share a name stop the command.
- Wrong when: an argument is a place no one asks by (dbt's `config.docs.show`), or a nested place is on no sampled unit
  and so has no argument (a Postman request method that no sample holds, though the metaschema declares it). Tell: read
  the tool specs. Instead: remove the argument, or write one with the path by hand; the cost of removing is that the
  argument is gone from the measured set (search by key and place still finds the value), and of writing one a path that
  is yours to keep true.

**`version`, `recognition`.**
- Picks: no version check. For recognition, a string at the root that the metaschema constrains to a constant (else an
  enum) and that every sample has: CycloneDX's `bomFormat`, SARIF's `version`, AsyncAPI's `asyncapi`.
- Wrong when: the root has none (Postman, GitHub Actions, dbt, OpenAPI's version is a pattern), so a set cannot tell the
  documents apart; or the constraint is a version, which then recognises one version only. Tell: build a set that holds
  another kind of file. Instead: write the path and a pattern by hand (a Kubernetes file's `kind`); the cost is a pattern
  that is yours to keep true. A `version` is a separate field that refuses other versions; write it only when
  the metaschema of the version is what you bound.

**`inherited_context`, links, `component_schemas`.**
- Picks: nothing. The command writes no inheritance and no link, and no component schema.
- Wrong when: a unit's meaning depends on what it inherits (Postman folder auth, OpenAPI path-level parameters), on a
  reference that is not `$ref` (an SBOM's `dependencies`) or on schemas held in the document (a CRD's
  `openAPIV3Schema`, OpenAPI's `components.schemas`). Tell: a question about a unit's parameters, auth or dependents has
  no answer in its render. Instead: write the field, from the metaschema's own description of it. Example: OpenAPI's
  `inherited_context` copies path parameters into an operation by `name` and `in`.

## The known handling, by stage

What the product does at each stage, and what to write when that is not enough.

- **Load.** JSON, or YAML 1.2 with the author's number and boolean text kept; caps of bytes, depth and aliases (arguments
  with today's defaults). A file or stream that cannot be parsed is refused, naming it; it is never skipped.
- **Recognise.** A mapping with a `recognition` says how its documents are told apart; in a set the others are skipped
  and listed with the value found. Without one every document is the mapping's.
- **Validate.** A document that is not an instance of its metaschema is refused, with every failure grouped by place,
  value and message. A repeated failure is a reason to inspect the validator and the metaschema copy, never to accept the
  document.
- **Fix.** Two coercions run without approval (a lossless conversion, the omission of a key the metaschema forbids). The
  refusal proposes the fixes of a fixed list (omit an optional key whose value is not allowed; omit a list item that is
  not allowed), each only when applying it to a copy removes the failure and adds none; the caller approves them and
  nothing stores an approval. A fix never invents a value. Postman: a collection whose variables have the type
  `default` is refused with the fix "omit the optional key `type`".
- **Type.** Every value has the datatypes its place declares, never a sample's or the document's. Versions and quantities
  (`1.10`, `500m`) are strings and compare as text; ISO 8601 dates in one offset compare correctly as text.
- **Units.** The mapping's paths select the units; the first type that selects a node names it. Units of every primary type
  are ranked together, and `retrieve` takes the types it ranks.
- **Inherit.** `inherited_context` copies a list of an enclosing unit into the units below it (merge). A value that the
  nearest ancestor holds is the generalization phase's second mode.
- **Links.** `$ref` is followed as its target. Any other link is declared in the mapping by hand; the command writes none.
- **Component schemas.** `component_schemas` names where schemas live in the document, their dialect, and whether the
  fields of schemas that nothing else uses are units (`field_units`). Say it once per metaschema; the build never
  decides it for a document.

## What to look for in a metaschema

By hand, or to judge a derived one.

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
  it must resolve to a known `$id` or a readable local file. A metaschema may be split over local files: every
  file it references is checked too, a file that declares no dialect is read under the dialect of the file that
  references it, a relative reference inside a nested `id` (`$id` from draft 6) resolves against that id, and a `urn:`
  `$id` is a base like any other. The same files are read when the class validates a document, so what codegen accepts
  the build can use. JSON Schema draft 3, declared anywhere in the metaschema or a file it references, is refused,
  naming the dialect. A committed class that drifts from its manifest fails the check.

## The shipped mappings

Five mappings for formats other than OpenAPI ship in `src/jsonrag/mappings/`: Postman 2.1 (`postman_2_1.json`), CycloneDX 1.5
(`cyclonedx_1_5.json`), SARIF 2.1.0 (`sarif_2_1_0.json`), Kubernetes CRD v1 (`kubernetes_crd_v1.json`) and FHIR R4
(`fhir_r4.json`). Each is the
output of the derive command, completed by hand where the command never writes (links, inheritance, component schemas, the
unit types no sample holds) or writes what the guide above calls wrong. The lists below are every hand edit and why the
command could not write it, so they show what the command cannot do. A derived file that is not in a list is as the command wrote it. The `datetime_places` of the CycloneDX,
SARIF and CRD files are what the command's rule finds in their metaschemas, written in without deriving again; the Postman
and OpenAPI metaschemas give none. Nothing outside a
mapping or its metaschema names a format.

The package holds no metaschema written by a third party. One command downloads them once, into one directory of your
cache that every checkout and environment shares (`~/.cache/jsonrag/metaschemas`, beside the embedding cache):

```
python -m jsonrag.download_metaschemas
```

Each file comes from a fixed address over HTTPS and is kept only when its sha256 is the pinned one (`src/jsonrag/metaschema_files.py`
holds the addresses and the hashes); a file already there with its hash is left alone, so a second run makes no request. A
file that cannot be fetched or has another hash is not written, the others go on, and the command names it with its
address and the cause and exits with an error. After the command has run, no import, build, search, codegen or derive run
needs the network for a metaschema; the default embedder's model files are no part of this and come on first use. A class
whose metaschema, or a file it refers to, is missing or changed refuses to import and names the metaschema and the
command. A manifest that names only local metaschema files needs no download.

Two files are edited by the command before the hash is checked, and the edited file's hash is pinned: the OpenAPI 3.1
schema-base (its `$defs.dialect` also allows `https://spec.openapis.org/oas/3.1/dialect/base`, and the reference to it from
`$defs.schema.properties.$schema` is the absolute URI, which jsonschema resolves) and the Kubernetes CRD v1 definitions (the
28 definitions that `apiextensions.k8s.io/v1`'s CustomResourceDefinition reaches, each unchanged, under a root and the `$id`
`urn:kubernetes:crd:v1`). Each says so in its `$comment`; where that comment says "See NOTICE", this section is the notice.
`src/jsonrag/metaschemas/oas-3.0-schema-object.json` is written by jsonrag, holds no third-party text and stays in the
package: it names the Schema definition of the OpenAPI 3.0 schema as a root, for the CRD mapping's component schemas.

| Metaschema (the `$id` a manifest or the derive command names) | Source | Licence |
| --- | --- | --- |
| Swagger 2.0, `http://swagger.io/v2/schema.json` | https://spec.openapis.org/oas/2.0/schema/2017-08-27 | Apache-2.0, OpenAPI Initiative |
| OpenAPI 3.0, `https://spec.openapis.org/oas/3.0/schema/2024-10-18` | https://spec.openapis.org/oas/3.0/schema/2024-10-18 | Apache-2.0, OpenAPI Initiative |
| OpenAPI 3.1: `.../3.1/schema/2025-11-23`, `.../3.1/schema-base/2025-11-23` (edited), `.../3.1/dialect/2024-11-10`, `.../3.1/meta/2024-11-10`, all under `https://spec.openapis.org/oas` | the same addresses | Apache-2.0, OpenAPI Initiative |
| CycloneDX 1.5: `bom-1.5.schema.json`, `spdx.schema.json`, `jsf-0.82.schema.json`, under `http://cyclonedx.org/schema/` | github.com/CycloneDX/specification, `schema/`, commit 268705713f70 | Apache-2.0, CycloneDX contributors; `jsf-0.82` is by Anders Rundgren, Apache-2.0 by its own `$comment` |
| Kubernetes CRD v1, `urn:kubernetes:crd:v1` (edited) | github.com/yannh/kubernetes-json-schema, `v1.31.0/_definitions.json`, commit a64000ec7cec | Apache-2.0, the Kubernetes Authors; the JSON Schema form is Copyright 2017 Gareth Rushgrove and Yann Hamon |
| Postman Collection 2.1.0, `https://schema.getpostman.com/json/collection/v2.1.0/` | https://schema.postman.com/json/collection/v2.1.0/collection.json, as the publisher serves it | no notice in the published file; the Apache-2.0 repository holds its split sources |
| SARIF 2.1.0 (errata 01), `https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json` | github.com/oasis-tcs/sarif-spec, `Schemata/sarif-schema-2.1.0.json`, commit ffa72eb4d4d7 | OASIS; the repository states only the OASIS IPR policy |
| FHIR R4 (4.0.1), `http://hl7.org/fhir/json-schema/4.0` | https://hl7.org/fhir/R4/fhir.schema.json, as the publisher serves it (the file inside `fhir.schema.json.zip` beside it) | CC0 1.0 "No Rights Reserved" for the specification, Health Level Seven International, by its licence page, https://hl7.org/fhir/R4/license.html (read 2026-12-06). That page scopes the grant to "the set of materials included in the fhir-spec.zip file", and the downloads page says that zip "does not include the downloads", the JSON schema among them; the schema file carries no notice of its own, so neither page states its licence. jsonrag does not store or redistribute it: each user downloads it from HL7 with `download_metaschemas`, under HL7's terms. The shipped mapping `fhir_r4.json` holds only resource and element names and paths, which the CC0 specification pages also publish. HL7, FHIR and the FHIR flame design are registered trademarks of Health Level Seven International, and their use here implies no endorsement |

The package's own licence field is `MIT`; none of the Apache-2.0 files is in the package, so it carries no Apache-2.0 notice.
The SARIF file is stricter than the copy the first tests used; the shipped mapping and its tests run under it.

The known `$id`s are the ones in the table above, and no others: a manifest or the derive command that names one whose files
are not downloaded is refused with the command to run. The classes the package ships over five of them are in
`src/jsonrag/known_retrievers.json`: `CycloneDX15Retriever`, `FHIRR4Retriever`, `KubernetesCRDV1Retriever`, `Postman21Retriever` and
`SARIF210Retriever`; `known_retrievers.py` is what codegen writes from it (`--check` holds it to the manifest). A caller can bind a metaschema of their own with a manifest of their own, the paths relative to it.

**Postman 2.1.** Derived with `python -m jsonrag.derive <the schema file> postman_2_1.json <the 18 collections that validate>`
(two of the 20 are refused as written and need an approved fix: 27 variables of the type `default` in one, an `oauth2`
variable type in the other; a refused document is no sample). Hand edits:
- `inherited_context`: `auth` in `nearest` mode, from the request's `auth`. The command writes no inheritance: it reads
  the metaschema's declared places and the samples, and neither says that a folder's or the collection's `auth` governs
  the requests below it (the schema declares `auth` on each of them with no word about inheritance; Postman's own
  documentation says it).
- `unit_types.collection` (path `$`, not primary): the collection's own `auth` (16 of the 20 collections have one) is
  otherwise no ancestor of any unit. The command picks no unit for the root, which holds one object of its kind.
- `recognition`: `$.info.schema` and the one published value. The metaschema constrains no root string to a constant or
  an enum (the command found none), and a set cannot tell a collection from another file without one.

**CycloneDX 1.5.** Derived with `python -m jsonrag.derive http://cyclonedx.org/schema/bom-1.5.schema.json cyclonedx_1_5.json
cdx_keycloak.json cdx_juice.json`. Hand edits:
- `unit_types.component.path`: `$..components[*]` for `$.components[*]`. The two samples hold no nested component, so the
  command wrote the top-level path (the guide's CycloneDX case); a component may hold components.
- `links`: `dependencies[*].dependsOn[*]` is an edge from the component its `ref` names to the component each value
  names, both by `bom-ref`. The command writes no link; the metaschema types both as `refType`, a string, and says
  nothing of what they name.

**SARIF 2.1.0.** Derived with `python -m jsonrag.derive <the schema file> sarif_2_1_0.json sarif_tslint.json
sarif_cwe.json`. Hand edits:
- `unit_types.reporting_descriptor.path`: `$.runs[*]['tool','taxonomies']..['rules','taxa'][*]` for
  `$.runs[*].taxonomies[*].taxa[*]`. Neither sample holds `tool.driver.rules` (one has no rules, the other only taxa),
  so the command wrote the taxa path alone; a rule definition is the same declared form. The path stays inside `tool` and
  `taxonomies`, so a long `results` list is not walked.
- `links`: a result's `ruleId` is an edge to the reporting descriptor whose `id` it is, looked for inside the same run
  (`scope_depth` 2). The command writes no link. A log that does not carry its rules gives one `link.unresolved`
  diagnostic for each result, as the spec says; the build goes on.

**Kubernetes CRD v1.** The command stops on the three install files (the unit rule picks the schema definition,
`JSONSchemaProps`, whose path selects the same form at other places: the guide's component-schema case, which no hand
edit before the command can avoid). It was derived with `python -m jsonrag.derive urn:kubernetes:crd:v1
kubernetes_crd_v1.json docs/derive-samples/kubernetes-crd-two-versions.yaml`: a CRD written for the purpose, with the two
versions no real CRD of the three files has. What the command wrote, then, is the CRD version as the only unit, and the
edits turn it into the shipped mapping:
- `unit_types`: the version is renamed `crd_version` (the command names it after the metaschema definition,
  `io_k8s_apiextensions_...`), its display name is the CRD's kind and the version's name, and `field` is new: the type with no
  path whose units the field rule selects. `primary_unit_type` is `field`. The command writes no component schema, so it
  knows no field.
- `component_schemas`: the paths `$.spec.versions[*].schema.openAPIV3Schema`, the dialect (the OAS 3.0 Schema Object,
  `oas-3.0-schema-object.json`, a root over the downloaded OAS 3.0 schema's `Schema` definition) and `field_units`: the
  fields are units, since nothing else in a CRD uses its schema. The command never writes a component schema.
- `views`, `stub_line`: the name of the unit only, since a field unit has its own view and the version is not ranked
  (the command's short view is the version's `name`, `storage` and `deprecated`).
- `document_card`: the name of the CRD first, because a set's card shows each document's first line (the command wrote
  `apiVersion`, which every CRD shares); the version tallies kept; a `Fields` count of the primary type instead of the
  version count.
- `tools`: `find_fields` and `get_field`, and no filter (the command's three filters are of the version, which is not
  primary, and its names are cut at 64 characters from the metaschema definition's).
- `text_keys` (`description`, `title`) and `filter_keys` (`type`, `format`, `enum`, `required` added): the samples hold
  no prose, and the schemas inside a CRD are typed by the dialect, whose keywords are not the CRD metaschema's declared
  places.

The Argo CD, cert-manager and Prometheus files build as one set of 10 CRDs with 10,227 field units; cert-manager's own
file holds its 6 CRDs and lists its 40 other documents as skipped.

**FHIR R4.** Derived with `python -m jsonrag.derive http://hl7.org/fhir/json-schema/4.0 fhir_r4.json <two Bundles>`, the two
Bundles being made from the MIMIC-IV-on-FHIR demo (one patient each: the Patient, up to eight resources of each other type
that refer to it, and the resources those refer to; an entry carries its resource's `urn:uuid:<id>` as `fullUrl`; the Bundles
are not committed). The command writes the unit types its samples hold, and no more: one primary unit type for each of the 13
resource definitions the Bundles hold (`patient`, `observation`, `medication_request` ...), each rooted at the entry's
`resource`, and the 281 date, dateTime and instant places of the metaschema as `datetime_places` (the `time` places are not
listed; `Timing.event` is one, its items being dateTimes). The shipped file completes the rest by hand: it holds all 146
resource definitions of the metaschema (`Patient` to `VisionPrescription`), and a Bundle may hold any of them. Hand edits:
- `unit_types`: the 133 resource definitions no sample holds, each the unit type the command writes for the others: the
  definition's name in snake case, the path `$.entry[?@.resource.resourceType=='<Type>'].resource`, the display name `$.id`
  and primary (named in `further_primary_unit_types`, `patient` being the first). 146 resource unit types in all.
- `unit_types.bundle_entry` (path `$.entry[*]`, display name its `fullUrl`, not primary, never ranked as an answer): the
  mechanism of `inherited_context` copies from an enclosing unit, so the entry that carries `fullUrl` is a unit of its own. It
  counts toward `max_units`: a Bundle of 1,771 resources has 3,542 units.
- `inherited_context`: one for each of the 146 resource types, `fullUrl` in `nearest` mode from `bundle_entry`. The command writes no
  inheritance; the metaschema declares `fullUrl` on the entry, outside the unit, and says nothing of what it governs.
- `links`: one for each of FHIR's five compartment types (`Patient`, `Encounter`, `RelatedPerson`, `Practitioner`,
  `Device`, the resources FHIR itself groups others around), an edge from the resource that holds a Reference whose
  `reference` is `<Type>/<id>` to the `<Type>` unit whose `id` it is, the `<Type>/` cut first (`prefix`). The holder's path
  selects only the references of that type (`$..[?match(@.reference, 'Patient/.*')]`), so a reference to another type gives
  no diagnostic from this link. The command writes no link; the metaschema types `reference` as a string. Each link walks the
  whole document once, and that walk is most of a build: with a link for each of the 146 types, a Bundle of 1,701 resources
  built in 34 seconds of one core with `ranking="lexical"`; with the five, in 8 (2026-12-06, idle machine; commit `0851357`
  records both times in its message). A reference to any
  other type (`Specimen/<id>`, `MedicationRequest/<id>`) is no edge and stays text that search finds, as does a reference by
  absolute URL or by `fullUrl` (`urn:uuid:...`), since the mechanism names units by `id` and the `fullUrl` sits on the entry
  outside the unit. A person can add a link for another type in the same form. A `<Type>/<id>` whose target is not in the
  document gives one `link.unresolved` diagnostic and the build goes on. Raise `max_units` to hold the entries as well as the
  resources.
A string the metaschema's pattern refuses, such as `Mitral<NBSP>stenosis` where FHIR's `string` is `^[ \r\n\t\S]+$`, stops the
build as any invalid document does, and the refusal names the pointer, the pattern and the character (`U+00A0 NO-BREAK SPACE`).

## The reference adapters

The OpenAPI mappings (Swagger 2.0, OAS 3.0, OAS 3.1) are the worked examples, with zero overrides: operation as the
primary unit type, three views (terse, descriptive, full), path-level parameters inherited, the spec card as the
document card, and component schemas validated as JSON Schema (OAS 3.1 through its schema-base metaschema). Copy one
when starting a new family, then answer the questions above for yours.
