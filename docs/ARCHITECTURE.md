# Architecture

## What this repo is

`jsonrag` is a Python library that retrieves from large JSON and YAML documents with a fixed schema, such as OpenAPI
descriptions, software bills of materials, Kubernetes resource definitions and FHIR bundles. It validates a document against
its format's metaschema, cuts it into the units the format names, ranks the units by meaning and by words, and returns the
best ones that fit a token budget. Callers reach it from Python, through a LangChain integration or through an MCP server.

The repository is a uv workspace, whose packages run on Python 3.12 to 3.14, of two packages: the product package
`jsonrag` (versioned contracts, the loader, adapters, embedders and retrievers) and the evaluation package
`jsonrag-eval` (scoring, data routing, spend control and run records). The evaluation package depends on the product and
is never shipped inside it. Beside them:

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

Modules are listed, not files. A module's docstring holds its arguments, file formats and caps; an entry here says what the
module is for, what it owns and the rules that cross modules.

- `src/jsonrag/`: the product package.
  - `contracts`: every data contract (unit record, edge, diagnostic, unit graph, segment, hit, embedding cache entry) as a
    frozen pydantic v2 model with its own `schema_version`.
  - `protocols`: the frozen-tier behaviour contracts (adapter, embedder, embedding cache).
  - `provisional`: the factor contracts (partition strategy, text builder, retriever, filter), public but unversioned.
  - `loader`: parses JSON and YAML 1.2 (positions kept) under byte, depth, unit-count and alias caps.
  - `openapi`: the hand-written adapter. It reads OpenAPI 2.0, 3.0 and 3.1 natively into a unit graph.
  - `pointers`: resolves and escapes RFC 6901 pointers.
  - `local_embedder`: the ONNX embedder, run through onnxruntime at a pinned Hugging Face revision.
  - `embedding_cache`: the file cache of vectors, per model revision. Threads may share one instance.
  - `remote`: the OpenAI-compatible HTTP embedder and the retrying request routine every remote call shares. Only the
    evaluation package's client factory imports it.
  - `stage_limits`, `preflight` and `run_start`: safeguards for paid runs, which P3 uses: pausable wall-clock and stall limits,
    the offline no-spend preflight, and the free run-start checks with the pause record and the resume.
  - `conformance`: one suite per behaviour contract, runnable against any implementation.
  - `mapping`: the adapter mapping and the adapter manifest, the two JSON files a person writes, provisional at 0.x.
  - `adapter`: the adapter (a mapping plus the methods that read it, which a subclass may override) and its dump.
  - `metaschema`: the known metaschemas (Swagger 2.0, OAS 3.0 and 3.1, CycloneDX 1.5, Kubernetes CRD v1, Postman 2.1, SARIF
    2.1.0, FHIR R4), read by `$id` or from a local file and never from the network. The package holds none of them: the
    command `download_metaschemas` fetches each at its pinned sha256 (see
    [ADAPTERS.md](ADAPTERS.md#the-shipped-mappings)). The one schema the product wrote itself is in `metaschemas/`.
  - `places`: gives every value of a document the address and datatypes of the schema that declares it, walked beside the
    metaschema, and names the place of a failure by the same address. It also reads from the metaschema what `derive` needs
    (rules in [ADAPTERS.md](ADAPTERS.md#deriving-a-mapping)).
  - `moments`: reads ISO 8601 dates and times as instants and periods.
  - `codegen`: writes one retriever class per manifest entry or nothing, checks that the committed classes equal what it
    writes, and refuses the manifest word `generate`.
  - `derive`: the other command-line entry point. It writes a mapping for a metaschema and sample documents, by fixed rules,
    and never over a file. `derive_units` holds its unit rule.
  - `retriever`: the base of every generated class. Its constructor takes a path, the document's text or a set of them (a list,
    or a YAML stream of several documents). A build prints nothing; each phase logs its duration at DEBUG.
    - `document_set`: gives a set's nodes the ids `<document>#<pointer>`, routes every call by pointer to its document and
      merges direct search and `aggregate`. A link is looked up in its own document, so an edge never joins two. The mapping's
      `recognition` skips and lists the documents that are not its own.
    - `document`: parses each document under its caps, keeping the text of each number or boolean (which the legacy loader
      drops). A YAML stream over four times `max_bytes` is refused before any of it is parsed.
    - `validation`: validates and coerces the document against the metaschema, each coercion a `CoercionDiagnostic`. The
      failures left are refused together, each with the one fix of a fixed list that removes it (`failures`); the constructor
      applies the fixes the caller approves and no others. A document too deep to walk is refused like an invalid one.
    - `metaschema_validator`: jsonschema's validator, with a oneOf or anyOf told apart by a constant checked against one branch.
    - `unit_graph`: forms the unit graph through the adapter: the units the mapping's types select (an x- member never one),
      the fields of component schemas that nothing else uses (`schema_fields`) and the mapping's links as edges. `link_walk`
      finds the holders of the links of the form `$..[?match(@.k, 'R')]` in one walk of the document, not one walk per link. A
      rule's `ancestor_path` lets inherited context come from an enclosing object that is no unit.
    - `card`: writes the document card (at most 800 tokens).
    - `render`: renders every primary unit by default: the revisit-rule expander, a pruned tree under the 4,000-token cap and
      the one-line stub. `get` and `expand` return these renders. `serialise` has the six writers, `tokens` counts.
    - `views`: writes each primary unit's view texts from the mapping's recipes.
    - `matching`: embeds the view texts through the vector cache, indexes them in bm25-ident, and ranks dense, hybrid or lexical
      (no embedder under lexical). A query's vector is kept in memory in a table guarded by a lock, the one state of a
      retriever's calls stated safe to share.
    - `query_card`: the query-aware card, counts and value lists for the keys and values a query names.
    - `context`: assembles the ranked segments under the budget and result cap, with stubs for what does not fit, into the
      `Context` that `retrieve` returns.
    - Direct search:
      - `leaf_table`: an in-memory SQLite table with a row per node of the coerced document and a full-text index over
        identifier-split keys and values.
      - `search_arguments`: types the arguments of a call and checks a dictionary against their JSON Schema.
      - `search_view`: runs a JSONPath over a lazy reference-transparent view (the revisit rule, 2,000,000 nodes at most).
      - `search_pruner`: writes the pruned tree of one unit, with `render.find_fitting`, which the renderer's pruned tree uses
        too.
      - `search`: groups the matches of every argument by unit and writes each hit as a pruned tree under the 4,000-token cap. A
        match outside every unit goes to the one unit its node holds, or to the units that inherit it.
    - `aggregate`: counts, sums, averages and ranks the values of a key over the units `search` would return, by group.
  - `tools`: the tool specs a surface wraps, and the answers to their calls: the measured set (P3's four tools) and the schema
    set (direct search at a fixed size, inlining an enum only for at most 20 values). The preset a surface offers is the
    measured set beside three schema tools. A search answer stays within 8,000 tokens, and a tool resolves an id loosely.
  - `repair`: the repair parser, P3's five-step reading of a reply with the caller's key.
  - `saved_build`: the saved build, which `Retriever.save(path)` writes and `Class.load(path)` reads without building. It is
    one zip of plain parts, never a pickle, so a load runs no code of the file. The parts:
    - `manifest.json`: the versions, ranking, hashes, embedder and build arguments. A `lexical` build has no model or revision.
    - `card.txt` and `diagnostics.json`: the document card; the skipped documents and the diagnostics.
    - `views.json` and `vectors.npy`: the view texts of every primary unit and their normalised vectors.
    - Under `documents/<n>/`, n the document's position in the set: `document.json` (the coerced document), `graph.json`,
      `renders.json` (the default renders; what queries made is never saved), `meta.json` and `leaves.sqlite` (the leaf table's
      database image, without its four secondary indexes, which `load` builds).
    - A load reads the manifest first and refuses a stale or damaged file, naming the part or the difference
      (`SavedBuildRefused`; the cases are in the [usage guide](USAGE.md#saved-build)). A save writes beside the target and
      renames, and refuses a target that exists.
  - `openapi_retrievers` and `known_retrievers`: the generated classes, beside their manifests: the three OpenAPI classes, and
    the classes of CycloneDX 1.5, FHIR R4, Kubernetes CRD v1, Postman 2.1 and SARIF 2.1.0.
  - `mappings/`: the three hand-written OpenAPI mappings and the five derived and completed ones, whose hand edits
    [ADAPTERS.md](ADAPTERS.md#the-shipped-mappings) lists. `schemas/`: the exported JSON Schema of each data contract.
  - `integrations/langchain`: the LangChain tools of a built retriever, `DocumentRetriever` and `RetrieverMiddleware`, which
    turns a built retriever into an agent. One lock per retriever (`get_retriever_lock`) serialises `retrieve` and
    `call_tool`. Extra `jsonrag[langchain]`.
  - `integrations/mcp`: serves one retriever to an MCP client over stdio and serialises its calls with one lock
    (`python -m jsonrag.integrations.mcp <Class> <document or saved build>`, with `--ranking hybrid|dense|lexical`; the
    [usage guide](USAGE.md#the-mcp-server) has the arguments). Extra `jsonrag[mcp]`.
- `eval/src/jsonrag_eval/`: the evaluation package.
  - `contracts`: the run manifest contract.
  - `runs`: decides whether a run may record (see Invariants) and writes a recorded run's tables and manifest. The verdict is
    written after the R analysis, not by the run end.
  - `queries`: loads queries and gold labels from the built corpus.
  - `locators`: gives every producer the minimal pointers a window, recursive-json chunk or segment covers.
  - `scoring`: attributes hits to operations and measures each query and its breakdowns.
  - `routing`: the data classes and the routing guard.
  - `spend`: the cost log with its hard cap.
  - `clients`: the client factory, the only constructor of remote embedders and LLM clients. It also holds the chat client and
    reads the credit balance.
  - `pinned`: the stage 2b models' pinned endpoints and fixed settings, the response cache and the off-pin pause.
  - `filler`: the GPU cache filler. It passes the routing guard, embeds open content on a Kaggle GPU and puts the vectors into
    the shared cache once a 200-text sample agrees with the CPU.
  - `postman_transfer`: the real-data Postman transfer test, recall@10 of the hand-written against the derived mapping.
  - `agent_run`: the spend-capped agent run, the model injected.
  - `scripted_questions`: what the two transfer tests share.
  - `fhir_transfer`: the scripted FHIR test. It runs the benchmark's templates as calls of `search` and `aggregate` on the
    derived mapping, every value from the results of earlier calls and never from the document, and sorts the answers into
    five groups (right, wrong, refused, not translated, not expressed).
  - `fhir_agent`: the one-command agent run over the same mapping.
  - `unseen_formats`: the final comparison's unseen format (GeoJSON), read through a derived mapping with no mapping edited.
    Its sources are pinned in `eval/corpus/unseen_sources.lock.json`.
  - `question_gold`: the gold scripts, which compute answers from JSONPath recipes.
  - `computed_gold`: the gold of the computed-answer questions, computed from the raw files without the product.
    `scripted_export` writes those questions as candidate rows.
  - `question_sets`: the final comparison's question records, candidates and the 70/30 split by kind.
  - `question_writing`: the writer briefs and the one paid path, DeepSeek V4.1 Flash on its pinned provider for restricted
    documents, behind an injected client.
  - `question_drafts`: the loader of the hand-written open-data question drafts in `eval/questions/drafts/`, which hold a
    question, an operation and JSONPaths and never the answer.
  - The retrieval sweep of the final comparison:
    - `sweep_chunkers`: the four standard chunkers, each piece with the pointers it covers.
    - `sweep_rungs`: the standard, recipe and full-jsonrag rungs.
    - `sweep_scoring`: the every-field and fraction score.
    - `sweep`: the grid over rung, chunker, size, ranking, budget and top-k.
    - `sweep_choice`: the best standard pipeline per format on the tuning rows, and the most-formats winner for unseen formats.
    - `sweep_embedding`: where each data class is embedded (open data on a Kaggle GPU, restricted data on this machine, never
      Kaggle) and the check of text-embedding-3-large against a spend projection.
    - `sweep_run`: the command line over the question records. The build writes nothing under `results/`.
  - The end-to-end slice of the final comparison:
    - `slice_reply`: the reply form, the script grade and the judge's prompt and verdict reader.
    - `slice_agent`: the tool-call loop, jsonrag's measured tools and the jq agent's read-only tools.
    - `slice_arms`: the five arms' setups.
    - `slice_stub`: a scripted model for the dry run and the tests.
    - `query_card_check`: the free check of the query-aware card on the tuning set.
    - `slice_run`: the command line, with the seeded draw and the spend guard that pauses before the call that would pass the
      cap.
  - The written results of the final comparison:
    - `report_tables`: the figures from the stored rows.
    - `report_charts`: the two charts as hand-written SVG.
    - `report_pages`: the README block, the summary page and its row in the experiments index.
    - `report_write`: the report, and the command line that writes it from the held-out rows. It refuses a tuning row and is
      run only at the attended run.
  - Run 1 of the final comparison (fix jsonrag, then measure again):
    - `rerun_product`: the product's run-time settings and the seven-tool preset as run 1 reads them.
    - `rerun_sweep`: the free tuning sweep.
    - `rerun_columns`: the seven columns' setups.
    - `rerun_run`: the command line: the fills, each data class where its routing allows, then one `run` command that tunes,
      checks, draws the held-out sample and runs the keycloak bonus under the USD 6.00 cap. It stops before the next paid call
      when a check fails or the cap would be passed.
    - `rerun_report`: the three-way report with the win rule. It writes the README block and summary page only on a win.
  - `schemas/`: the manifest's exported JSON Schema.
- `experiments/phase_1/P1-retrieval/`: the P1-retrieval card's research code, a uv workspace member that imports the product's
  provisional contracts. The product never imports it.
  - `retrievers`: bm25-default, bm25-ident, dense and hybrid.
  - `constraints`: the one definition of when filterable values meet a constraint, shared by the retrievers and the filter.
  - `contracts`: the per-query table row and the per-cell summary, versioned like the packages' contracts.
  - `decision`: applies the card's pre-registered decision rule to the summaries; the runner calls it between stages.
  - `verdict`: writes VERDICT.md from the summaries, the analysis output and the run manifest, and nothing for a partial or
    stopped run.
  - `analysis` (with `analysis.R`): fits the card's mixed-effects models in R, through Rscript. The harness never imports R.
  - `filters`: the rule-tier filter, which extracts method, tag, enum and path-fragment constraints from the query.
  - `chunkers`: the two schema-blind baselines, window-512 and recursive-json.
  - `partitions`: the three graph partitions (operation, operation+component, leaf) over the unit graph.
  - `texts`: composes at index time the text a segment or chunk is indexed by. One text feeds the dense and the BM25 index.
  - `run`: the card's one entry point (`python -m p1_retrieval.run card.toml [--scratch]`), which runs every stage through
    `jsonrag_eval.runs`, then the analysis and VERDICT.md. It holds one workload and one index build in memory at a time, so a
    card run fits about 3 GB.
  - `indexes`: cuts each document under an index build and fills one model's vectors through the embedding cache.
  - `measures`: runs a cell over a scope and computes its per-query rows and per-cell summary.
- `experiments/phase_2/P2-assembly/`: the P2-assembly card's research code, a uv workspace member that imports the product's
  contracts and P1's partitions. The product never imports it.
  - `operation`: renders one operation whole under a reference policy in each serialisation, with its o200k_base token count
    and its over-budget and over-cap flags.
  - `serialisations`: writes the six serialisations and checks each round-trip.
  - `stage_2a`: measures all 36 cells (six reference policies by six serialisations) with no LLM call, W-GURU's gold
    operations first, then every W-BIG operation (`python -m p2_assembly.stage_2a [--documents NAME ...] [--output DIR] [--plan
    PLAN] [--estimate RECORD | --ceiling RECORD]`), and writes the per-document size report of W-BIG's renders.
  - `operation_rows`: the per-operation rows, and the sixth cell named from the rows of the 2b task operations.
  - `list_cost`: the rendered tokens of the top 5, 10 and 20 of each query's list under each 2b cell.
  - `ceiling`: estimates the stage from a seeded sample and writes the record whose ceiling (120% of the estimate) the stage
    requires; stage 2a refuses a record whose ceiling is above the maximum, which changes only by an addendum to the card.
  - `render_time`: keeps, per W-BIG document, a reduced copy of its largest operation in the gitignored
    `eval/corpus/data/render_time/`, so that the render-time check runs without the full corpus
    (`python -m p2_assembly.render_time <corpus>` builds the copy).
  - `tasks`: selects the request-construction tasks from W-GURU into `request_tasks.json` (`python -m p2_assembly.tasks
    <corpus> <output.json>`).
  - `factual_tasks`: generates the 150 factual tasks from W-GURU's specifications with no LLM and re-derives every answer from a
    fresh read of its document (`python -m p2_assembly.factual_tasks <corpus> <output.json>`).
  - `plan_2b`: freezes stage 2b before any LLM call: the tasks, the rendered cells and the sixth cell, in `plan_2b.json`
    (`python -m p2_assembly.plan_2b <corpus> <request_tasks.json> <factual_tasks.json> <output.json>`).
  - `phase_0`: imports phase 0's own harness by path, unchanged, and re-renders phase 0's 40 tasks with no call.
  - `prompts`: the stage 2b prompts and each task operation's text in each cell.
  - `gates`: what the two gates before the measured run share. Neither runs outside the recorded run.
  - `dry_run`: sends five tasks per model through OpenRouter and projects the run's cost. It stops above USD 4.00.
  - `bridge_check`: sends phase 0's 40 tasks on its own render to gpt-oss-20b and stops when validity is more than 3 points from
    phase 0's first sample.
  - `preflight`: runs every per-operation step on the corpus's worst-case inputs with every request off the machine refused
    (`python -m p2_assembly.preflight <plan_2b.json> <output directory> <ceiling record> [--documents NAME ...]`).
  - `stage_2b`: the measured run loop. It requires both gates' records and sends each task through every cell on every pinned
    model, with an A/A repeat of the anchor. A seeded 10% of the tasks run first and set the stage's ceiling, which
    `stage_limits` enforces. It grades nothing.
  - `stage_2b.run_convergence`: runs the one convergence cell the rule names, as one more stage of the same run.
  - `decision`: the pre-registered decision rule over the graded rows, stage 2a's rows and the run's status. It is pure, so the
    recorded run reproduces it from the tables, and it chooses nothing for a run that is not complete.
  - `decision_run`: the impure side: grades the rows, decides, runs the convergence cell the rule names and decides again.
    `decide_from_records` reruns the rule without sending anything.
  - `verdict`: writes the run's VERDICT.md from the graded rows, the decision and stage 2a's tables, and decides nothing
    (`python -m p2_assembly.verdict <run directory> <plan_2b.json> <stage 2a directory> <ceiling record>`).
  - `recorded_run`: the one command that runs the card as a recorded run (`python -m p2_assembly.recorded_run [--stop-after-2a |
    --verify | --rehearse <loopback URL> --scratch <dir> [--documents NAME ...]]`).
    - It refuses a tree that is dirty or not reachable from `development` (`jsonrag_eval.runs.check_recordable`), reads the
      OpenRouter key into the process only, and runs every stage under one cost log and the USD 4.00 cap.
    - `recorded_run.json` names the stages finished, so a rerun after a pause or a crash continues at the first unfinished one.
    - A stop or pause is written to `manifest.json` as it happens, and the same command refuses to rerun a stop.
    - `contracts` holds that manifest, versioned like the packages' contracts.
- `experiments/phase_3/P3-agent/`: the P3-agent card's research code, a uv workspace member that imports the evaluation
  package's queries, P1's partitions and P2's renders and decision statistics. The product never imports it.
  - `task_sets`: draws the agent task sets by a recorded seed into the frozen `task_sets.json`.
  - `plan_grading`: grades an agent's final plan against a task's gold operations with phase 0's grader.
  - `lists`: builds a ranked list under a list budget by one division rule from P2's renders.
  - `spec_card`: builds the spec card.
  - `stage_3a`: measures gold visibility per workload and chooses the list budget and division rule, with no LLM call.
  - `cells`: defines the seven agent cells.
  - `tools`: answers the explicit tools and the retriever tool.
  - `agent_task`: runs one agent task in the harness's own tool-call loop over the client factory's pinned chat client, with no
    agent framework (the card's Addendum 3). It stops at 15 tool calls with one last turn.
  - `decision`: applies the pre-registered screen and converge rules to the graded rows and chooses nothing for a run that is
    not complete.
  - `verdict`: writes VERDICT.md from the rows and the run status. Its `--verify` mode checks with no call that the rows
    reproduce it.
  - `run`: drives the P3 run end to end over injected pieces, from the preflight to the verdict. Every stop (the cap, USD 8.50
    by default, a stage limit, a stall, the provider, a failed drift check) is a pause through `run_start`, resumable under
    the cap in force. A drift pause is the exception: the user can only end it.
  - `worst_case`: builds the preflight's steps on the corpus's worst-case inputs.
  - `recorded_run`: the one command that starts, resumes or ends the recorded run (`python -m p3_agent.recorded_run [--cap
    USD] [--end]`).
- `scripts/export_schemas.py`: rewrites the committed schemas of both packages and the P1 and P2 members.
- `scripts/benchmark.py`: the realdata benchmark (`uv run scripts/benchmark.py REPORT.md`), which builds and queries github_api
  and stripe with bge-base and writes a markdown report and a JSON file of each scale budget against its measured value.
- `scripts/demo_stripe_plan.py` and `scripts/demo_sbom_question.py`: the two demos of the LangChain integration, each taking a
  LangChain model string (the [usage guide](USAGE.md#demo-scripts) describes both).
- `scripts/check_tool_schemas.py`: sends the tool sets of a Stripe-built retriever to Groq's free tier and to
  `google/gemini-2.5-flash-lite` on OpenRouter, pinned to Google AI Studio, and prints what each accepted.
- `scripts/smoke_integrations.py`: the smoke run of the LangChain integration and the MCP server through a free OpenRouter
  model (`docs/integration-smoke.md` records the run of 2026-12-15).
- `tests/`: the pytest suite for both packages.
- `docs/research/jsonrag/`: the technical report (`paper.md`), the survey and reference design of 2026-11-07
  (`survey-2026-11-07.md`), the library matrix, the claim ledger and the experiment plan (`experiments.md`), `core-benchmark.md`
  (the benchmark script's report of 2026-12-02) and `measurements.md` (the re-measurement of 2026-12-06).
- `eval/corpus/`: pinned sources (`sources.lock.json`, `unseen_sources.lock.json` for GeoJSON and
  `crd_cyclonedx_sources.lock.json` for the CRD and CycloneDX documents), the fetch, build and verify scripts
  (`fetch_unseen.py` downloads the files of either of the last two locks), `SHA256SUMS`, and the annotations written for this
  work (queries, gold labels, fixtures, the CRD unit questions; CC BY 4.0, third-party notices in `annotations/NOTICE`). The built corpus goes to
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
- `docs/USAGE.md`: the usage documentation (installation, the Python surface, the LangChain integration, the saved build, the
  MCP server, the demo scripts).
- `LICENSE` (the MIT text), `NOTICE` (what each licence covers and the third-party notices), `LICENSES/` (the text of each
  licence used) and `REUSE.toml`, which assigns one licence to each directory by path: MIT for code, CC BY 4.0 for annotations,
  results, docs and the README, and all rights reserved for the five paper drafts and the three phase 0 `card.md` files. No
  file carries a header. `tests/docs/test_repository_licences.py` checks them.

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
- CI: two GitHub Actions workflows. `.github/workflows/pages.yml` publishes `site/` to GitHub Pages, as it is and with no
  build step, on a push to `main` that touches `site/` or the workflow, or by hand. `.github/workflows/tests.yml` runs ruff
  and the default suite on Python 3.12, 3.13 and 3.14 on a push to `main` or `development` and on a pull request. Ticket
  branches are never pushed, so for them the commit gate and `ship` are still the only checks before a merge.
