# Architecture

## What this repo is

`jsonrag` is a Python library that retrieves from large JSON and YAML documents with a fixed schema, such as OpenAPI
descriptions, software bills of materials, Kubernetes resource definitions and FHIR bundles. It validates a document against
its format's metaschema, cuts it into the units the format names, ranks the units by meaning and by words, and returns the
best ones that fit a token budget. Callers reach it from Python, through a LangChain integration or through an MCP server.

The repository is a uv workspace of two Python 3.12 packages: the product package `jsonrag` (versioned contracts, the
loader, adapters, embedders and retrievers) and the evaluation package `jsonrag-eval` (scoring, data routing, spend control
and run records). The evaluation package depends on the product and is never shipped inside it. Beside them:

- the agent tooling (the commit gate, the ignore rules and the agent workflow pointers);
- the research papers (the technical report and the 2026-11-07 survey) and the experiment plan, under
  `docs/research/jsonrag/`;
- the tooling that rebuilds the evaluation corpus, under `eval/corpus/`;
- the experiments that have run, under `experiments/`;
- the static explainer site, under `site/`.

Codes used below: P0 to P4 are the research phases (see the [experiments index](experiments/README.md)); W-GURU, W-BIG,
W-REST and W-SOC are document sets of the evaluation corpus (see Workload in the [glossary](CONTEXT.md)); Gate 2 is the
author's review of a verdict. Terms are defined once, in the glossary.

## Codemap

Modules are listed, not files.

- `src/jsonrag/`: the product package.
  - `contracts`: every data contract (unit record, edge, diagnostic, unit graph, segment, hit, embedding cache entry) as a
    frozen pydantic v2 model with its own `schema_version`.
  - `protocols`: the frozen-tier behaviour contracts (adapter, embedder, embedding cache).
  - `provisional`: the factor contracts (partition strategy, text builder, retriever, filter), public but unversioned and
    free to change.
  - `loader`: parses JSON and YAML 1.2 (ruamel round-trip, positions kept) under byte, depth, unit-count and alias caps. It
    re-attaches a graph to its source under a root, checked by sha256.
  - `openapi`: the hand-written adapter. It reads OpenAPI 2.0, 3.0 and 3.1 natively into a unit graph (operations, path
    items, components, reusable parameters and responses, a spec card; leaf classes F, T, V, R; inherited path-level values;
    typed reference edges with Tarjan cycle flags; diagnostics).
  - `pointers`: resolves and escapes RFC 6901 pointers.
  - `local_embedder`: the ONNX embedder, run through onnxruntime at a pinned Hugging Face revision.
  - `embedding_cache`: the file cache (numpy shards plus a JSONL manifest per model revision; threads may share one
    instance) and the cached-embed and truncation helpers.
  - `remote`: the OpenAI-compatible HTTP embedder and the retrying request routine every remote call shares. Only the
    evaluation package's client factory imports it.
  - `stage_limits`, `preflight` and `run_start`: generic safeguards that P3 uses and P2 does not. `stage_limits` holds the
    pausable wall-clock and stall limits (`RunPaused`, its reasons including the spend cap and a projection over it).
    `preflight` is the offline no-spend preflight, with a bound per step. `run_start` holds the free run-start checks
    (corpus, balance, drift), the pause record and the resume that re-runs them.
  - `conformance`: one suite per behaviour contract, runnable against any implementation.
  - `mapping`: the adapter mapping and the adapter manifest, the two JSON files a person writes, each a provisional data
    contract at 0.x.
  - `adapter`: the adapter (a mapping plus the methods that read it, which a subclass may override) and its dump.
  - `metaschema`: the known metaschemas (Swagger 2.0, OAS 3.0 and 3.1, CycloneDX 1.5, Kubernetes CRD v1, Postman 2.1,
    SARIF 2.1.0, FHIR R4), read by `$id` or from a local file and never from the network. The package does not hold them.
    `download_metaschemas`, a command run once, fetches each from its address in `metaschema_files` into
    `~/.cache/jsonrag/metaschemas` and keeps it only at its pinned sha256. A class whose files are missing or changed
    refuses to import, naming the command. The one schema the product wrote itself, the OAS 3.0 Schema Object as a root, is
    in `metaschemas/`. A local metaschema is checked first: it parses, is a valid JSON Schema under its dialect (not draft 3
    anywhere in it), and every reference in it resolves to a known or local file, each file read under the dialect of the one
    that references it. A loaded local one keeps its files, so the build validates with the registry codegen checked.
  - `places`: gives every value of a document the address and datatypes of the schema that declares it, walked beside the
    metaschema. It gives each place a long name (the metaschema's property names from the unit's type down to the key, `*`
    for a key the document chooses, a restart from a definition the path re-enters) and names the place of a failure by the
    same address from its schema path. It also reads from the metaschema what `derive` needs: the places, closed keys, name
    maps, datetime places and root constants (the rules are in [ADAPTERS.md](ADAPTERS.md#deriving-a-mapping)).
  - `moments`: reads ISO 8601 dates and times as instants and periods.
  - `codegen`: writes one retriever class per manifest entry or nothing, checks that the committed classes equal what it
    writes, and refuses the manifest word `generate`.
  - `derive`: the other command-line entry point. It writes a complete mapping for a metaschema and sample documents, by
    fixed rules with no network or model call, and never over a file. Its unit rule is in `derive_units`: which objects are
    units of which type, named and given a path that selects exactly them. A list whose members are different definitions
    told apart by a constant gives a type per definition (named by the definition, or failing that by its `title`).
  - `retriever`: the base of every generated class. Its constructor takes a path, the document's text or a set of them (a
    list, or a YAML stream of several documents).
    - `document_set` gives a set's nodes the ids `<document>#<pointer>`, routes every call by pointer to its document, and
      merges direct search and `aggregate` over them. A link is looked up in its own document, so an edge never joins two.
      The mapping's `recognition` skips and lists the documents that are not its own.
    - `document` parses each document. The caps are arguments (`max_bytes`, `max_depth`, `max_aliases`, `max_units`, each
      for a document of a set), and a YAML stream over four times `max_bytes` is refused before any of it is parsed. The
      text of each number or boolean is kept, which the legacy loader drops. The constructor checks the version where the
      mapping says.
    - `validation` validates and coerces the document against the metaschema and the component schemas' dialect, one
      coercible error at a time, each recorded as a `CoercionDiagnostic`. The failures left are refused together, grouped
      by place, value and message (a failed pattern also names the character that keeps the string from matching), each
      with the one fix of a fixed list that removes it (`failures`: `Failure`, `Fix`, `FixRefused`). The constructor
      applies the fixes the caller approves and no others, each a diagnostic. `metaschema_validator` checks a oneOf or
      anyOf whose forms are told apart by a constant against the form the constant names, and marks the references in a
      failure's schema path. A document too deep to walk is refused like an invalid one.
    - `unit_graph` forms the unit graph through the adapter: the units the mapping's unit types select (an x- member never
      one), the fields of a component schema that nothing else uses (which `schema_fields` selects), the mapping's links
      as `name` edges, and the nearest ancestor's value for an inherited key in nearest mode.
    - `card` writes the document card (at most 800 tokens). `render` renders every primary unit by default: the
      revisit-rule expander, P2's budgeted passes and a pruned tree under the 4,000-token cap, the deepest pass within an
      equal share of the list budget, and the one-line stub of a unit. `serialise`'s six writers write the stub (the
      unquoted one opens each list of two or more items with a `# N items` comment), and `tokens` counts it. `get` and
      `expand` return these renders.
    - Each build phase logs its duration at DEBUG through `logging`, one line. A build that embeds more than 256 texts also
      logs one WARNING and an INFO line per part. A build prints nothing.
    - `views` writes each primary unit's view texts from the mapping's recipes (the strings P1 embedded). `matching`
      embeds them through the vector cache (bge-base by default; only the texts the cache lacks reach the embedder, 256
      to a shard). A query's vector is read from the cache but kept only in memory, in a table of the last 256 queries that
      a lock guards: the one state of a retriever's calls stated safe to share.
    - `matching` indexes the texts in bm25-ident and ranks by the dense best view, or by weighted reciprocal rank fusion
      (the dense share is 0.75 or, as a retriever setting, 0.5; bm25-ident takes the rest). The bm25-ident index reads,
      beside a unit's view texts, the whole text of a unit that no view writes in full (`views.write_lexical`, never
      embedded). Under `lexical` it ranks by bm25-ident alone: no embedder is loaded, nothing is embedded, and a unit that
      shares no token with the query is not ranked.
    - `context` holds the list rules (separators; rank-greedy until the budget is full under the result cap "until_full",
      else rank-greedy up to 100 primary units and equal-split above, or the division setting). It assembles the ranked
      segments (`provisional.Ranked`: position and score) under the budget and the result cap (10, 20, 40 or until full),
      with stubs for what does not fit, into a `Context` that `retrieve` returns. A document whose text fits beside its
      card is returned whole. `render` also writes the rest-of-document unit, and `query_card` the query-aware card.
      `retrieve` ranks the primary units of every primary type, or of the types it is asked for.
    - Direct search: `leaf_table` fills an in-memory SQLite table with a row per node of the coerced document (pointer,
      Normalized Path, key, value, JSON type, metaschema datatypes and addresses by place, long names by place, the instant
      or period of a value at one of the mapping's `datetime_places`, payload datatypes, enclosing unit) and a full-text
      index over identifier-split keys and values. `search_arguments` types the arguments of a call and checks a dictionary
      against their JSON Schema. `search_view` runs a JSONPath over a lazy reference-transparent view (the revisit rule,
      2,000,000 nodes at most; `$..name` alone is answered by one walk of the document instead). `search_pruner` writes the
      pruned tree of one unit (`Pruned`; its count search is `render.find_fitting`, which the renderer's pruned tree uses
      too). `search`, the searcher, groups the matches of every argument by unit (`Selected`) and writes each hit as a
      pruned tree under the 4,000-token cap. It also keeps the units that link to a unit or that it links to (`links_to`,
      `linked_from`: the edges the mapping's links write).
    - `aggregate` counts, sums, averages and ranks (nearest-rank percentiles) the values of a key over the units `search`
      would return, by group. A match in no unit, on the document's root, adds no unit and no value.
  - `tools`: the tool specs a surface wraps, and the answers to their calls. The measured set is P3's four tools under the
    mapping's names, or `find_unit` and `get_unit` with a type argument when the mapping has several primary unit types.
    The schema set is search, aggregate, get, expand, list_values and search_options, whose JSON Schemas inline an enum
    only for at most 20 values. The preset a surface offers is the four measured tools beside the schema set's search,
    aggregate and list_values. A search answer stays within 8,000 tokens. A tool resolves an id loosely: a bare pointer in a
    document set when exactly one document has a node there (for the schema get and expand too); a node that is not a unit
    to the unit that holds it, for the measured tools and expand_ref; `#` or `<document>#` to the rest unit. A miss lists
    the ids the text search returns for the string sent.
  - `repair`: the repair parser, P3's five-step reading of a reply with the caller's key.
  - `saved_build`: the saved build, which `Retriever.save(path)` writes and `Class.load(path)` reads without building. It is
    one zip, stored without compression, of plain parts (JSON, text, `.npy`, SQLite bytes; never a pickle, so a load runs
    no code of the file). The parts, by name:
    - `manifest.json`: format version 4, the `jsonrag` version, the ranking the build was made with (a load that names none
      takes it), the sha256 of the class's mapping and of its metaschema (both computed at save), the embedder's model and
      revision, each document's name and the sha256 of its source, every other part's name and sha256, and the build's
      arguments: strict, the approved fixes and the byte, depth, alias and unit limits. A `lexical` build holds no vectors,
      so it has no model or revision and loads only with `ranking="lexical"`; any other ranking is refused before an
      embedder is loaded.
    - `card.txt`: the retriever's document card.
    - `diagnostics.json`: the skipped documents and each document's diagnostics in build order.
    - `views.json`: the view texts of every primary unit, one list per unit, in the set's order. `vectors.npy`: their
      normalised vectors, one row per text in that order.
    - For each document, under `documents/<n>/` with n its position in the set: `document.json` (the coerced document),
      `graph.json` (its unit graph and links), `renders.json` (the default renders the build filled, with their walks; the
      shares, expansions and stubs that queries made are never saved), `meta.json` (its own card and its declared filter
      values) and `leaves.sqlite` (its leaf table, the database image, saved after a VACUUM without its four secondary
      indexes, which `load` builds; an image that has them loads too).
    - The lexical index over the view texts and the list of primary units are recomputed from saved parts at load.
    - A load reads the manifest first. It refuses, naming what differs, a file whose format version, `jsonrag` version (any
      change below 1.0), mapping hash, metaschema hash, or embedder model or revision is not the loading side's. It refuses,
      naming the part, a file with a missing or unreadable part or a part whose sha256 is not the manifest's
      (`SavedBuildRefused`).
    - A save writes beside the target under a temporary name and renames. It refuses a target that exists and an embedder
      that declares no model or no revision.
  - `openapi_retrievers` and `known_retrievers`: the generated classes, beside their manifests. `openapi_retrievers` holds
    the three OpenAPI classes (manifest `openapi_retrievers.json`); `known_retrievers` holds the classes of CycloneDX 1.5,
    FHIR R4, Kubernetes CRD v1, Postman 2.1 and SARIF 2.1.0.
  - `mappings/`: the three hand-written OpenAPI mappings and the five derived and completed ones (Postman, CycloneDX, SARIF,
    Kubernetes CRD, FHIR R4), whose hand edits `docs/ADAPTERS.md` lists. `schemas/`: the exported JSON Schema of each data
    contract.
  - `integrations/langchain`: the LangChain tools of a built retriever (`retriever_tools`, one per tool spec, with the
    arguments passed to `call_tool` as the model sent them), `DocumentRetriever` and `RetrieverMiddleware`.
    `RetrieverMiddleware` turns a built retriever into an agent for LangChain's `create_agent`. It puts the Context in the
    latest human message for each model call only, answers at most `tool_call_limit` calls of the retriever's tools per user
    turn, and reads a final reply with the repair parser when given a reply key. One lock per retriever
    (`get_retriever_lock`) serialises `retrieve` and `call_tool`. Installed with the extra `jsonrag[langchain]`.
  - `integrations/mcp`: serves one retriever to an MCP client over stdio, through the SDK's low-level server
    (`python -m jsonrag.integrations.mcp <Class> <document or saved build>`, with `--ranking hybrid|dense|lexical`; the
    [usage guide](USAGE.md) has the arguments). The class is a bare name among the exported and the five bundled classes, or
    `module:Class`. It offers `retrieve` (a query and nothing else) and the measured tools, with the schema set under
    `--schema-tools`, each with its spec's schema, and serialises its calls with one lock. Installed with the extra
    `jsonrag[mcp]`.
- `eval/src/jsonrag_eval/`: the evaluation package.
  - `contracts`: the run manifest contract.
  - `runs`: decides whether a run may record (clean tree, HEAD reachable from `development`, no frozen-tier contract, and no
    contract of the experiment's own it is given, at 0.x) and writes a recorded run's tables and manifest. The verdict is
    written after the R analysis, not by the run end.
  - `queries`: loads queries and gold labels from the built corpus.
  - `locators`: gives every producer the minimal pointers a window, recursive-json chunk or segment covers.
  - `scoring`: attributes hits to operations, measures each query and reports the measures per workload, style, size
    quartile, overlap bin, identifier flag, author and specification.
  - `routing`: the data classes and the routing guard.
  - `spend`: the cost log with its hard cap.
  - `clients`: the client factory, the only constructor of remote embedders and LLM clients. It also holds the chat client
    and reads the credit balance (`ClientFactory.credit`).
  - `pinned`: the stage 2b models' pinned endpoints and fixed settings, the response cache and the pause
    (`ClientFactory.pinned_llm`), with the P3 agent settings (max_tokens 4,096), tool calls and the off-pin pause.
  - `filler`: the GPU cache filler. It passes the routing guard, embeds open content on a Kaggle GPU with the local embedder
    on the CUDA provider, and puts the vectors into the shared cache once a 200-text sample agrees with the CPU.
  - `postman_transfer`: the real-data Postman transfer test. It measures recall@10 of the hand-written and the derived
    mapping over the 200 queries, then hybrid against dense, a breadcrumb against none and the derive command's view
    numbers, all with the local embedder.
  - `agent_run`: the spend-capped agent run (a seeded sample in proportion to the templates, every reply's cost counted, no
    question started past the limit, the model injected).
  - `scripted_questions`: what the two transfer tests share (the error for a question the retriever cannot ask, and the
    retriever class built from a metaschema and a mapping).
  - `fhir_transfer`: the scripted FHIR test. It runs the benchmark's templates as calls of `search` and `aggregate` on the
    derived mapping, every argument and a JSONPath included, one call's result in the next. Every value comes from the
    results of those calls and never from the document, which the script may only order, count, compare and subtract. It
    sorts answers into five groups (right, wrong, refused, not translated, not expressed with a reason of one of three
    kinds). It has a `--max-units` for a second run, a gold from the raw resources beside the benchmark's own answer, and a
    stub embedder, no model.
  - `fhir_agent`: the one-command agent run over the same mapping (a fixed sample file, a spend limit, the key from the
    environment only).
  - `unseen_formats`: the final comparison's unseen format (GeoJSON). The pinned sources are in
    `eval/corpus/unseen_sources.lock.json`, which `eval/corpus/fetch_unseen.py` downloads and sha256-checks into the
    gitignored `eval/corpus/data/unseen/`. For each format it records the out-of-the-box result, the derive command's
    mapping and a build per document, or the failure and its message, with no mapping edited.
  - `question_gold`: the gold scripts (field pointers and answers, or the one unit's pointer, from JSONPath recipes, and the
    check over every key and value that a key is absent or null).
  - `computed_gold`: the gold of the computed-answer questions for SBOM, SARIF and CRD documents (a copy of
    `tests/retriever/computed_answer_gold.py`, computed from the raw files without the product). `scripted_export` writes
    those questions as candidate rows, with the documents they are asked of written under the corpus data directory.
  - `question_sets`: the final comparison's question records (the five kinds; the stored, scripted and FHIR-AgentBench
    sources as candidates; the drop of what no script confirms; the 70/30 split by kind with the held-out share rounded up;
    the per-kind minimums).
  - `question_writing`: the writer briefs and the one paid path, DeepSeek V4.1 Flash on its pinned provider for restricted
    documents, behind an injected client.
  - `question_drafts`: the loader of the hand-written open-data question drafts in `eval/questions/drafts/` (one JSON-line
    file per format, kind and document: a question, an operation and JSONPaths, never the answer, which the gold scripts
    compute), as candidates the build confirms or drops.
  - The retrieval sweep of the final comparison:
    - `sweep_chunkers`: the four standard chunkers (fixed windows, LangChain's recursive JSON splitter, `path: value` lines,
      LlamaIndex's JSON node parser, each piece with the pointers it covers).
    - `sweep_rungs`: the standard, recipe and full-jsonrag rungs (pools ranked by keyword, embedding and hybrid, context
      assembled to k pieces or a token budget).
    - `sweep_scoring`: the every-field and fraction score (a unit gold arrives when a piece covers a pointer at or under its
      unit).
    - `sweep`: the grid over rung, chunker, size, ranking, budget and top-k.
    - `sweep_choice`: the best standard pipeline per format on the tuning rows at 8,000 tokens, and the most-formats winner
      for the unseen formats.
    - `sweep_embedding`: where each data class is embedded (open data to a Kaggle GPU fill, restricted data on this machine,
      never Kaggle) and the text-embedding-3-large check behind a spend projection against the cap.
    - `sweep_run`: the command line over the question records (tune, held-out run under a label, embedder check). The build
      writes nothing under `results/`.
  - The end-to-end slice of the final comparison:
    - `slice_reply`: the reply form (a structured answer field and one sentence), the script grade that reads the field as
      the repair parser does, and the judge's prompt and verdict reader.
    - `slice_agent`: the tool-call loop (15 calls, a last turn without tools, the window outcomes), jsonrag's measured tools
      and the jq agent's read-only tools over a pretty-printed copy, each output cut at 4,000 tokens.
    - `slice_arms`: the five arms' setups (best standard pipeline, jsonrag context, whole document, jsonrag context plus
      tools, jq agent).
    - `slice_stub`: a scripted model for the dry run and the tests.
    - `query_card_check`: the free check of the query-aware card on the tuning set (the shares of counting and listing
      questions whose gold the block holds and of questions whose gold part it pushes out, against 30% and 2%).
    - `slice_run`: the command line (dry run, held-out run, Stripe bonus) with the stored rows, the seeded draw, the spend
      guard that pauses before the call that would pass the cap or on a reply from an unpinned provider, and the projection
      written beside the cap.
  - The written results of the final comparison:
    - `report_tables`: the figures from the stored rows: right-answer rates over all of a cell's questions (with "ran out of
      window", "does not fit the window" and "not built" as segments of their own), the headline over the questions where
      structure matters and the formats left off the README chart, every cell where a rival matched or beat full jsonrag in
      the slice and in the sweep, the script-and-judge agreement, and the cost of pasting a document that does not fit.
    - `report_charts`: the grouped bar chart and the accuracy-against-tokens scatter as hand-written SVG.
    - `report_pages`: the README block (chart and table, each linking to the report), the summary page and its row in the
      experiments index.
    - `report_write`: the report, and the command line that writes it from the held-out rows. It refuses a tuning row and
      is run only at the attended run.
  - Run 1 of the final comparison (fix jsonrag, then measure again):
    - `rerun_product`: the product's run-time settings and the seven-tool preset as run 1 reads them (the 64-cell grid of
      ranking, fusion weight, result cap, whole document and rest-of-document unit, and the retriever options a cell
      passes).
    - `rerun_sweep`: the free tuning sweep (the standard default and k until full, both choices, check 1, each side's recall
      at 5 and 10, the first gold piece's rank taken over the ranking of the units before the cap or the budget cuts it, on
      both sides).
    - `rerun_columns`: the seven columns' setups (standard default and tuned, jsonrag default and tuned, jsonrag tuned with
      tools under the incomplete-parts frame, the jq agent, the whole document).
    - `rerun_run`: the command line. The fills come first and embed every text the tuning grid can ask for: open data and
      FHIR (under its ODbL notice) on a Kaggle GPU, the other restricted workloads on this machine. Then one `run` command
      tunes on this machine from the filled cache, checks 1, and with no stop goes through the dry run (FHIR patients within
      the 7.5 MB limit) and check 2, the seeded held-out sample, run 0's reusable rows graded again, and the keycloak bonus
      under the USD 6.00 cap. It stops before the next paid call only when a check fails, the cap would be passed or a
      pause rule fires.
    - `rerun_report`: the three-way report (all questions, run 0's drawn, never drawn) with the win rule. It writes the
      README block and summary page only on a win.
  - `schemas/`: the manifest's exported JSON Schema.
- `experiments/phase_1/P1-retrieval/`: the P1-retrieval card's research code, a uv workspace member (distribution
  `p1-retrieval`, package `p1_retrieval`) that imports the product's provisional contracts. The product never imports it.
  - `retrievers`: bm25-default, bm25-ident, dense (exact cosine) and hybrid (reciprocal rank fusion).
  - `constraints`: the one definition of when filterable values meet a constraint, shared by the retrievers and the filter.
  - `contracts`: the per-query table row (`PerQueryRow`) and the per-cell summary (`CellSummary`, one line of
    `summaries.jsonl` per cell, workload, condition and stage), versioned and schema-exported to `schemas/` like the
    packages' contracts.
  - `decision`: applies the card's pre-registered decision rule to the summaries (disqualification, the carried
    configurations, the breadcrumb conditional, confirmation, breadcrumb fallback, embedding re-check). The runner calls it
    between stages.
  - `verdict`: writes VERDICT.md from the summaries, the analysis output and the run manifest, and nothing for a partial or
    stopped run.
  - `analysis` (with `analysis.R`): fits the card's mixed-effects models in R over written per-query tables, run through
    Rscript. The harness never imports R.
  - `filters`: the rule-tier filter (F on). It extracts method, tag, enum and path-fragment constraints from the query, keeps
    a candidate when an operation its covered pointers attribute to passes, and reruns without the filter when no candidate
    of an operation does.
  - `chunkers`: the two schema-blind baselines. window-512 uses windows of W o200k_base tokens over minified JSON, with W
    calibrated so that at most 5 percent of W-GURU windows exceed 512 bge tokens. recursive-json is LangChain's
    RecursiveJsonSplitter at W tokens, with chunks over W counted, not cut. Each emits hits with minimal covered pointers.
  - `partitions`: the three graph partitions (operation, operation+component, leaf) over the unit graph. It projects their
    segments to hits through the shared segment locator, links each component schema to the operations that reach it
    through reference edges, and expands a ranked component into those operations.
  - `texts`: composes at index time the text a segment or chunk is indexed by: the terse, descriptive, full and multi-view
    builders for unit segments, the leaf text (Normalized Path and value) and the chunk's own text, each under the
    breadcrumb level none, short or long. One text feeds the dense and the BM25 index, and none is stored in a unit record.
  - `run`: the card's one entry point (`python -m p1_retrieval.run card.toml [--scratch]`, configured by `card.toml`). It
    runs the grid, the conditional short-breadcrumb cells, the confirmation and the embedding re-check in one run, applying
    `decision` between stages. It writes the outputs through `jsonrag_eval.runs`, then the analysis and VERDICT.md. It holds
    one workload and one index build in memory at a time, so a card run fits about 3 GB.
  - `indexes`: cuts each document under an index build, holds a query scope's index and fills one model's vectors through the
    embedding cache, in model calls bounded by padded tokens.
  - `measures`: runs a cell over a scope and computes its per-query rows and per-cell summary.
- `experiments/phase_2/P2-assembly/`: the P2-assembly card's research code, a uv workspace member (distribution
  `p2-assembly`, package `p2_assembly`) that imports the product's contracts and P1's partitions. The product never imports
  it.
  - `operation`: renders one operation whole (method and path on a first line, then its object with path-level parameters
    copied in, `x-` keys and examples kept) under a reference policy (deref-control, pointers, inline-stub, budgeted-1k, 4k,
    16k) in each serialisation, with its o200k_base token count and its over-budget and over-cap flags. A budgeted policy
    writes only the passes whose minified count could fit its budget (the card's requirement 80 sets the ratio bound) and
    round-trip checks only the pass it keeps. A written text whose ratio to minified is under its serialisation's bound is a
    ratio defect (`operation.ratio_defects`).
  - `serialisations`: writes the six serialisations (pretty, minified, yaml, ts-like, flat-paths, unquoted) and checks each
    round-trip.
  - `stage_2a`: measures all 36 cells with no LLM call, W-GURU's gold operations first, then every W-BIG operation
    (`python -m p2_assembly.stage_2a [--documents NAME ...] [--output DIR] [--plan PLAN] [--estimate RECORD | --ceiling
    RECORD]`). It tables token counts (o200k_base and the three models' tokenizers), budget fit, coverage, round-trip, the `x-` token share
    on inline-stub + minified and the once-per-operation versus cycles-only comparison. Over-cap and library-failure renders
    are tabled apart.
    - A render over 131,072 o200k_base tokens (`operation.LINE`) is over the line. It keeps its o200k_base count and nothing
      else: it is not round-trip checked and not in the other tokenizers, fit, round-trip or coverage, which the cells table
      reports over sendable renders with their denominators. Minified and pretty are always written; the other
      serialisations only when the minified count is at most 131,072 over their ratio bound (unwritten ones are counted
      apart).
    - Whether each gold field pointer is visible in its operation's render under every policy
      (`operation.is_field_visible`) is tabled per pointer and as a share per workload and policy. A pointer whose render is
      over the line reads over the line, a third outcome, and is counted apart beside the renders with no text.
    - `stage_2a_document_p95.tsv` is the per-document size report of W-BIG's deref-control and inline-stub pretty renders:
      operation counts, the sendable and over-the-line shares, failure counts, and the median, p95 and maximum o200k_base
      tokens (`DocumentP95`, read back and validated by `read_document_p95`). `verdict` judges hypothesis 1 (Stripe,
      `stripe_spec3.json`) from it.
  - `operation_rows`: holds the per-operation rows (W-GURU gold operation x inline-stub, pointers, budgeted-1k x the six
    serialisations, written to `stage_2a_operation_rows.tsv`) and names the sixth cell from the rows of the 2b task
    operations. It stops the run on a pretty, minified or unquoted round-trip failure under any policy, on a ratio defect, or
    when `--plan plan_2b.json` names another sixth cell (a whole-corpus run requires the plan; the rows' name, the plan's and
    any stop go to `stage_2a_sixth_cell.tsv`). `p95_tokens` reads any cell's p95 tokens over those operations. The naming
    rule lives in `plan_2b.check_rows`. `operation_rows.read_operation_rows` reads the rows file with `csv.DictReader` into
    the typed row and raises `OperationRowsError` naming the path and line.
  - `list_cost`: ranks each W-GURU decision query and W-BIG query within its own document under both configurations P1
    carried (operation.terse.long.hybrid.off, operation.multi-view.none.dense.off, on bge-small vectors from the embedding
    cache). It sums the rendered o200k_base tokens of the top 5, 10 and 20 under each 2b cell (the five fixed cells and the
    sixth) into `stage_2a_list_cost.tsv`: mean, p95, the share above 4,000 and 8,000 tokens, with the short, over-cap and
    unwritten lists counted apart and the statistics repeated over full-length lists. It runs after each workload's other
    steps.
  - `ceiling`: estimates the stage from a seeded sample of each step's units and writes the record whose ceiling (120% of the
    estimate) the stage requires, with the maximum (`STAGE_2A_MAXIMUM_MINUTES`, 300, in `stage_limits`) beside it. It stops
    early (`EstimatorStopped`) once 120% of the units timed so far is above the maximum. Stage 2a refuses a record whose
    ceiling is above the maximum, which changes only by an addendum to the card. `stage_limits` enforces that ceiling and the
    10-minute stall stop.
  - `render_time`: pins, per W-BIG document, the operation of the estimator's sample with the most inline-stub minified
    tokens, and reads its reduced copy (`load_copy`): the operation and only the components it reaches, gzipped in the
    gitignored `eval/corpus/data/render_time/` (third-party data, never committed). `python -m p2_assembly.render_time
    <corpus>` builds the copy. `ensure_copies` runs that when a copy is missing and the corpus is present, and reports False
    when neither is, for the check to skip naming `BUILD_COMMAND`. The render-time check renders it under the 36 cells
    without the full corpus.
  - `tasks`: selects the request-construction tasks from W-GURU (the spec's requirement 13 filters, in the seed's order) and
    records their query ids in `request_tasks.json`: `python -m p2_assembly.tasks <corpus> <output.json>`.
  - `factual_tasks`: generates the 150 factual tasks from W-GURU's specifications with no LLM (50 each at reference depth 0,
    1 and 2 or more, at most 2 per operation, under the size limit). It re-derives every answer from a fresh read of its
    document by pointer and records them in `factual_tasks.json`: `python -m p2_assembly.factual_tasks <corpus>
    <output.json>`.
  - `plan_2b`: freezes stage 2b before any LLM call. It reads both task records, renders every task operation under each 2b
    policy (round-trip checked per cell), names the sixth cell and records the tasks and the cell list in `plan_2b.json`:
    `python -m p2_assembly.plan_2b <corpus> <request_tasks.json> <factual_tasks.json> <output.json>`. The sixth cell is the
    cheapest of ts-like, yaml and flat-paths by p95 o200k_base tokens among those that round-trip. A failing pretty, minified
    or unquoted, or a ratio defect, is a harness-bug stop.
  - `phase_0`: imports phase 0's own harness by path, unchanged (its cycles-only stub-minified render, request prompt and
    grader), records the sha256 of those three files and re-renders phase 0's 40 tasks to their recorded input token counts
    with no call.
  - `prompts`: the stage 2b prompts (phase 0's for request tasks, one fixed prompt for factual tasks) and each task
    operation's text in each cell.
  - `gates`: what the two gates before the measured run share: the pinned endpoint, the stop that ends a gate (a refusal
    under the routing, a reply from another provider than the pin), the record each writes, and `require_gates`, which a
    measured run calls first. Neither gate runs outside the recorded run.
  - `dry_run`: sends five tasks per model through OpenRouter, in a reply cache of its own, and projects the run's cost from
    the distinct texts it may send, each model's own tokenizer and the listed prices. It stops above USD 4.00 with the cost
    already logged.
  - `bridge_check`: sends phase 0's 40 tasks on its own render to gpt-oss-20b through OpenRouter and stops when validity is
    more than 3 points from phase 0's first sample.
  - `preflight`: runs every per-operation step of both stages on the corpus's worst-case inputs with every request off the
    machine refused, runs the estimator under the stall rule, and writes the stage 2a ceiling record. It fails before any
    paid call when the estimator stops early or the ceiling is above the maximum (`python -m p2_assembly.preflight
    <plan_2b.json> <output directory> <ceiling record> [--documents NAME ...]`).
  - `stage_2b`: the measured run loop. `run_stage_2b` requires both gates' records, then sends each task of the plan through
    every cell on every pinned model, and the anchor again as its own call (the A/A repeat, tagged in the response cache and
    never sent): 7 rows per task and model, with cells of identical text sharing one call. A seeded 10% of the tasks run first
    and set the stage's ceiling (120% of the mean call duration times every call the stage may send, to the whole minute);
    `stage_limits` enforces it and the stall rule. A ceiling above `MAXIMUM_MINUTES` (300) pauses the run, once the sample
    sets it and again on every resume, and changes only by an addendum to the card. Rows (`MeasuredRow`, naming the model and
    provider that served each) go to `measured_rows.jsonl` as they are made. The state (`RunStatus`: running, paused, stopped
    or complete, with reason, stage, call, cost, commit, plan hash and ceiling) goes to `run_status.json`, which a rerun
    reads to resume. It grades nothing.
  - `stage_2b.run_convergence`: runs the convergence cell the rule names, one cell with no A/A repeat, as one more stage in
    the run's own directory (status stage "convergence cell"), with the recorded ceiling and elapsed time and the same
    response cache. It is refused until the six-cell stage is complete, and it resumes its own paused stage.
  - `decision`: the pre-registered decision rule over the graded rows, stage 2a's per-operation rows and the run's status. It
    compares each non-anchor cell against the anchor per model and metric (exact sign-flip, seeded percentile bootstrap, Holm
    over the cells that ran) and gives the eliminations, the policy and serialisation winners, the default, the second
    configuration for gpt-oss-20b and the default budget. When the winners are not one tested cell, `decide` returns the
    convergence cell to run (one cell, no repeat) and no default until its rows come back in. A run that is not complete
    chooses nothing. It is pure (no endpoint, cost log, file reading or grading), so the recorded run reproduces it from the
    tables. `decision.compare_subset` gives the uncorrected contrast over a task subset.
  - `decision_run`: the impure side. `decide_run` grades the run's rows, decides, runs the named convergence cell through
    `stage_2b.run_convergence` (resuming a paused convergence stage, its cell found from the six-cell rows alone) and decides
    again. `decide_from_records` reruns the rule from the run directory, the frozen plan and stage 2a's rows file without
    sending anything.
  - `verdict`: writes the run's VERDICT.md (`python -m p2_assembly.verdict <run directory> <plan_2b.json> <stage 2a
    directory> <ceiling record>`) from the graded rows, the decision, stage 2a's tables and the ceiling record, and decides
    nothing. It reports the rule's contrasts, the A/A repeat per model, results by request and factual depth, human style
    (apart, not deciding), phase 0's C1 contrast, a cheaper unresolved cell's undetected loss, the five pre-registered
    hypotheses, stage 2a's figures and the limits, with Groq's precision undisclosed.
  - `recorded_run`: the one command that runs the card as a recorded run (`python -m p2_assembly.recorded_run
    [--stop-after-2a | --verify | --rehearse <loopback URL> --scratch <dir> [--documents NAME ...]]`).
    - It refuses a tree that is dirty or not reachable from `development` (`jsonrag_eval.runs.check_recordable`), reads the
      OpenRouter key into the process only and the balance (under USD 4.00 refuses), then runs the preflight, stage 2a, the
      dry run, the bridge check, stage 2b, `decision_run.decide_run` and the verdict into
      `experiments/phase_2/P2-assembly/results/`, under one cost log (`costs.tsv`) and the USD 4.00 cap.
    - `recorded_run.json` names the stages finished, so a rerun after a pause, a crash or `--stop-after-2a` continues at the
      first unfinished stage. `--reuse-stage-2a` starts a new run at the dry run on the stage 2a records already committed in
      `results/` (the card's Addendum 13).
    - A stop or pause is written to `manifest.json` as it happens, with the stage and reason and a non-zero exit, and the
      same command refuses to rerun a stop. A run that made paid calls then waits for billing to settle (10 minutes, then a
      read every 2 until two agree, at most 60) and rewrites the manifest with the closing balance and its gap to the logged
      cost. A pause, or a close that cannot be read, keeps the opening balance less the logged cost, flagged estimated.
    - `contracts` holds that manifest (`Manifest`: the run manifest contract plus the run's state, reachability, stage,
      closing balance, served-by counts and both stages' maximums), versioned and schema-exported to `schemas/` like the
      packages' contracts.
    - `--verify` reruns `decide_from_records` against `decision.json`, per contrast. A rehearsal is the same path against a
      loopback stub with every off-machine connection refused and no key read.
- `experiments/phase_3/P3-agent/`: the P3-agent card's research code, a uv workspace member (distribution `p3-agent`,
  package `p3_agent`) that imports the evaluation package's queries, P1's partitions and P2's operation renders,
  request-input rule, phase 0 grader wrapper and decision statistics. The product never imports it.
  - `task_sets`: draws the agent task sets by a recorded seed from the queries eligible as agent tasks (screen and converge,
    W-GURU and W-BIG) into the frozen `task_sets.json`, and loads a set's rows as queries with their gold operations and
    equivalents.
  - `plan_grading`: grades an agent's final plan against a task's gold operations with phase 0's grader at tool-call limits
    8 and 15, and builds the success curve over limits 1 to 15 per cell and model.
  - `lists`: builds a ranked list under a list budget by one division rule (rank-greedy or equal split, k = 10) from P2's own
    renders.
  - `spec_card`: builds the spec card.
  - `stage_3a`: measures gold-operation and gold-field visibility per workload, chooses the list budget and division rule,
    and reports recall@10 for W-SOC and the P3 tasks, making no LLM call (its rankings are injected; embedding missing
    vectors is the one paid step).
  - `cells`: defines the seven agent cells (what each injects, which tools it has, its fixed system prompt).
  - `tools`: answers the explicit tools (find_operations over P1's retrieval core, search_text over bm25-ident,
    get_operation and expand_ref over P2's renders) and the retriever tool.
  - `agent_task`: runs one agent task in the harness's own tool-call loop over the client factory's pinned chat client (no
    agent framework, the card's Addendum 3). It stops at 15 tool calls with one last turn and appends its row.
  - `decision`: applies the pre-registered screen and converge rules to the graded rows (a row is `plan_grading`'s grade plus
    what the run recorded beside it) and chooses nothing for a run that is not complete.
  - `verdict`: writes VERDICT.md from the rows and the run status. Its `--verify` mode checks with no call that the rows
    reproduce it.
  - `run`: drives the P3 run end to end over injected pieces: the preflight and the free run-start checks, stage 3a, the
    screen with its first slice as the dry run, the screen decision, converge and its decision, then the 16k posterity stage
    (the default configuration on 50 W-BIG converge tasks on DeepSeek with 16k rank-greedy lists; recorded not applicable
    when the default builds no list, and skipped, never paused, when over the remaining cap), then the verdict. Each stage
    writes its results when it ends, and every arm's replies are cached under its own tag. Every stop (the cap, USD 8.50 by
    default, a projection over the remaining cap, a stage limit, a stall, the provider, a failed drift check) is a pause
    through `run_start`, resumable under the cap in force. A drift pause is the exception: the user can only end it (rows
    kept, nothing chosen). A resume keeps the cap the manifest records when none is given and is refused on another commit.
  - `worst_case`: builds the preflight's steps on the corpus's worst-case inputs.
  - `recorded_run`: the one command that starts, resumes or ends the recorded run (`python -m p3_agent.recorded_run [--cap
    USD] [--end]`), over the corpus, the pinned clients and those preflight steps.
- `scripts/export_schemas.py`: rewrites the committed schemas of both packages and the P1 and P2 members.
- `scripts/benchmark.py`: the realdata benchmark (`uv run scripts/benchmark.py REPORT.md`). It builds and queries github_api
  and stripe with bge-base, each in a process of its own. It writes a markdown report and a JSON file with each scale budget
  against its measured value, where a build's time goes (read from the DEBUG duration lines), the results pruned to their
  cap per workload, and direct search on W-SOC beside the default matching figures. It reads cached vectors for the parity
  counts and never writes the shared cache. Each process also saves the warm retriever, times a load of the file (the
  embedder's load included) against 5 seconds, and reports it beside the warm build.
- `scripts/demo_stripe_plan.py` and `scripts/demo_sbom_question.py`: the two demos of the LangChain integration, each taking
  a LangChain model string (the [usage guide](USAGE.md) describes both). The first runs one task with the plan prompt of the
  agent experiment and the reply key `requests` (`--schema` adds the schema set). The second asks one plain question of a
  `CycloneDX15Retriever` built on a pinned public SBOM.
- `scripts/check_tool_schemas.py`: sends the tool sets of a Stripe-built retriever to Groq's free tier and to
  `google/gemini-2.5-flash-lite` on OpenRouter, pinned to Google AI Studio, through the evaluation package's client factory,
  and prints what each accepted. With `langchain-google-genai` installed it also runs that package's conversion of each
  tool, with no key and no call, and prints what the conversion removed or changed.
- `tests/`: the pytest suite for both packages.
- `docs/research/jsonrag/`: the technical report (`paper.md`), the survey and reference design of 2026-11-07
  (`survey-2026-11-07.md`), the library matrix, the claim ledger and the experiment plan (`experiments.md`), `core-benchmark.md`
  (the benchmark script's report of 2026-12-02) and `measurements.md` (the re-measurement of 2026-12-06). The matrix and
  claim ledger carry a dated re-check, and the plan a status header and status lines.
- `eval/corpus/`: pinned sources (`sources.lock.json`, and `unseen_sources.lock.json` for the unseen format), the fetch,
  build and verify scripts (`fetch_unseen.py` for the unseen formats), `SHA256SUMS`, and the annotations written for this
  work (queries, gold labels, fixtures; CC BY 4.0, third-party notices in `annotations/NOTICE`). The built corpus goes to
  `eval/corpus/data/`, which is gitignored.
- `experiments/phase_<n>/<card>/`: one directory per experiment card, exactly as it ran: the approved card, the harness, the
  arm specifications, run ledgers without response text, the cost log, the analysis output, the verdict and the user's
  decision. Phase 4's record has no card or harness of its own; its harness is `eval/src/jsonrag_eval/rerun_run.py` at the
  commit it names. `PROVENANCE.md` gives the source commit and, for the three phase 0 records and P1-embed-followup, a sha256
  list of the files it names. `experiments/phase_0/README.md` indexes phase 0.
- `docs/experiments/`: one summary page per experiment, outside the experiment directories, and the zip archive of the
  finished experiments' tests (`experiment-tests.zip`, with a note on running them).
- `docs/CONTEXT.md`: the glossary.
- `README.md`: the front page (CC BY 4.0, by the `REUSE.toml` line for docs).
- `docs/USAGE.md`: the usage documentation (installation, the Python surface, the LangChain integration, the saved build,
  the MCP server, the demo scripts).
- `LICENSE` (the MIT text), `NOTICE` (what each licence covers and the third-party notices), `LICENSES/` (the text of each
  licence used) and `REUSE.toml`, which assigns one licence to each directory by path: MIT for code, CC BY 4.0 for
  annotations, results, docs and the README, and all rights reserved for the five paper drafts and the three phase 0
  `card.md` files. No file carries a header. `tests/docs/test_repository_licences.py` checks them.

## Boundaries and entry points

The product package's command-line entry points are codegen (`python -m jsonrag.codegen <manifest>.json`, and `--check` to
compare the committed classes with what it writes) and derive (`python -m jsonrag.derive <metaschema> <mapping file>
<sample>...`, which writes a mapping and never overwrites a file). Otherwise it is imported. Constructing a retriever loads
the embedder (bge-base at its pinned revision, a Hugging Face download on first use) and reads and writes the shared
embedding cache (`~/.cache/jsonrag/embeddings` by default). The evaluation package imports the product's contracts.

Other entry points are the schema export script, the benchmark script, the corpus scripts `eval/corpus/fetch.py`,
`build.py`, `verify.py` and `fetch_unseen.py`, run with `uv run` (each declares its dependencies inline), and each
experiment's harness, whose commands are in its `harness/README.md`. The GPU cache filler drives the Kaggle CLI through
`uvx`, with `KAGGLE_API_TOKEN` taken from the environment. No package declares the Kaggle tooling.

## Invariants

- Nothing is committed on `main` directly. Work lands on a ticket branch, merges into `development`, and is promoted to
  `main`.
- Agent working directories (`.ship/`, `.recon/`, `.implement/` and the rest in `.gitignore`) and scratch folders are never
  committed.
- No third-party corpus file is committed or redistributed. Only `eval/corpus/data/` holds them, rebuilt from pinned URLs
  and verified against `SHA256SUMS`. The Spotify and TMDB specs and the Twitter API v2 Postman collection are never sent to
  a hosted service that may train on inputs.
- Experiment code (factor variants, baselines and the dependencies only they use) lives in the card's workspace member until
  Gate 2 promotes a winner. The product package never depends on it.
- Every unit id is the document's path relative to its workload directory (the name gold labels use, the same on every
  machine) plus a pointer into the original document. No document is converted between OpenAPI versions, and the adapter
  is the only family-aware code.
- The product package never imports the evaluation package, and no gold loader, corpus path or GPU tooling lives in it.
- An integration reaches a retriever only through `retrieve`, `tool_specs`, `call_tool` and its document card, and holds no
  tool, argument or unit type name (but `retrieve`, which the MCP server owns). Importing `jsonrag` alone loads no LangChain
  or MCP module.
- A recorded run starts only from a clean tree at a commit reachable from `development` with every frozen-tier contract at
  1.0 or later. A scratch run writes no results and no verdict.
- Every data contract carries its own `schema_version`. A reader refuses an artifact whose version differs (in the major
  version, or in any part while at 0.x) and names both. Its JSON Schema is committed, and a test fails when code and schema
  disagree. A change to one contract never invalidates another contract's artifacts. The frozen tier is at 1.0.0: a
  breaking change to one of its contracts needs a major version bump with a note in the commit (the docstring of
  `contracts.py` states the rule too).
- Immutability lives only in the legacy tier, never in names or in live code. The legacy tier is every module an experiment
  record imports (the frozen-tier protocols and contracts among them). It is never edited in place and its frozen tier is
  never major-bumped, so every recorded experiment still reruns at HEAD. Live code is additive beside it: it subclasses,
  overrides or copies from the legacy tier, follows utility and meaning in its names, and names a kept old behaviour
  `Legacy*` or `Experiment*`. New live seams start provisional, at 0.x, until a Gate 2 freezes them.
- An experiment directory is a record, not code to maintain. It is never cleaned, ported or deleted after its run, and its
  files keep matching the checksums in its `PROVENANCE.md`, so others can rerun it.

## Setup and CI

- Commit gate: `.pre-commit-config.yaml`, run by prek. Install the hooks once per clone with `prek install`; check the whole
  tree with `prek run --all-files`.
- Evaluation corpus: `uv run eval/corpus/fetch.py`, then `build.py`, then `verify.py`.
- Extras: `jsonrag[langchain]` requires `langchain>=1.5`; the dev group carries it too.
- Workspace: `uv sync` installs both packages and the dev group; `uv run pytest` runs the suite from the repo root
  (`tests/`).
- Running the suite: it runs in parallel under pytest-xdist, through the machine's slots: `epf3-slot --slots 4 -- uv run
  --frozen pytest -n auto -q -p no:cacheprovider -ra`. The tests of the three finished experiments are archived in
  `docs/experiments/experiment-tests.zip`, not in the tree.
  - Tests that read the real corpus or load the real embedding model carry `realdata` and are deselected in every run
    unless it passes `--realdata`; `--realdata -m realdata` runs that tier alone. The marker comes from the plugin
    `tests/tiers.py`.
  - Three checks in the plugin `tests/suite_checks.py` keep the suite from regrowing. A test that requests the real corpus
    without `realdata` fails at setup (`real-data-in-gate`). A test function over 16 cases fails collection unless a
    `spec_combinations` marker names each added combination's spec item (`cartesian-params`). A setup or call phase outside
    the `realdata` tier over 30 CPU seconds, a shared fixture's build included, fails (`heavy-setup`). The entries are in
    `docs/MISTAKES.md`. Tracing inflates CPU time, so the limit is off while pytest-cov measures coverage; the suite command
    above never measures it.
  - A fixture whose value pickles and is only read builds once across workers with `build_once` (`tests/build_once.py`);
    other session fixtures are rebuilt once per worker.
  - A worker peaks at about 4.5 GB and keeps freed memory resident, so the root conftest hands it back to the OS between test
    modules once a worker passes 1 GiB. The root pytest config sets `--dist=loadgroup` (so `xdist_group` pins a module to one
    worker), `--maxprocesses=2` (which caps `-n auto` at two workers on this 12 GB machine; six ran it out of memory) and
    `--max-worker-restart=0` (so a crashed worker fails the run instead of stalling the scheduler). The cap, not the slot
    count, bounds the workers.
- After changing a data contract: `uv run scripts/export_schemas.py` and commit the schemas with the change.
- CI: one GitHub Actions workflow, `.github/workflows/pages.yml`, which publishes `site/` to GitHub Pages, as it is and with
  no build step, on a push to `main` that touches `site/` or the workflow, or by hand. It runs no tests; the commit gate and
  `ship` are the only checks before a merge.
