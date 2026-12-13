# Realdata benchmark: scale budgets, pruned results and direct search on W-SOC

Codes: W-GURU, W-BIG and W-SOC are document sets of the evaluation corpus (70 public API descriptions; Stripe, GitHub and Kubernetes; 275 small service descriptions; see Workload in the [glossary](../../CONTEXT.md)). `epf3-slot` is the author's own run lock: leave it out to rerun a command elsewhere. CORE-nn is an item of the product spec, a working file outside the repository.

Provenance: measured at code head a05d578 (branch perf/127-embed-batches-by-length, development at 531eeda) with

    HF_HUB_OFFLINE=1 epf3-slot --slots 4 -- uv run --frozen scripts/benchmark.py <report.md> --corpus eval/corpus/data

alone on the machine (WSL2, 12 cores, 12 GB, x86_64, Python 3.12.16), 2026-12-02 23:04 to 23:29 UTC. The run took 25 minutes and exited 0: no budget was missed. Later commits of the branch changed a counting refactor in LocalEmbedder (embed takes its lengths from count_tokens; what is embedded, in what order and in what batches is unchanged), the benchmark script's docstring, one line of docs/ARCHITECTURE.md and this report. No measurement path or number changed, so the run was not repeated. Each figure is one run.

The embedder for the budgets is BAAI/bge-base-en-v1.5 at a5beb1e3e68b9ab74eb54cfd186867f64f240e1a, on the CPU.

An earlier run the same day (code head 60457b9, before CORE-08) took 1826.6 s for the github_api cold-cache build, over its 900 s, and 896.2 s for stripe, 3.8 s under. The embedder now sorts its texts by token count before batching, so a batch holds texts of similar length. The embedding phase fell from 1809.95 s to 738.45 s for github_api and from 837.04 s to 247.84 s for stripe. The other rows are within 25 ms or 1 s of that run, except stripe's peak memory: 2.32 GB then, 1.94 GB now.

## Scale budgets

| Budget | Limit | github_api.github.com.json | stripe_spec3.json |
|---|---|---|---|
| Build, cold cache | at most 15 minutes | 753.9 s (pass) | 306.7 s (pass) |
| Build, warm cache | at most 3 minutes | 15.1 s (pass) | 58.8 s (pass) |
| Ranking p95 | at most 250 ms | 187 ms (pass) | 160 ms (pass) |
| retrieve p95, cold memo | at most 1 s | 203 ms (pass) | 243 ms (pass) |
| Peak memory | at most 3 GB | 2.16 GB (pass) | 1.94 GB (pass) |

- Each document is measured in a process of its own: a cold build, a warm build, then the timed queries. Peak memory is that process's ru_maxrss over all of it, in GB of 1024^3 bytes.
- Cold cache: the build embeds into a fresh temporary cache directory. Warm cache: the same build over that directory once the cold build filled it. The shared cache under ~/.cache/jsonrag is not used.
- Both builds are timed from the constructor call, and each adds the process's load of bge-base (the first line of each phase table).
- Queries: each document's own rows of W-BIG's queries.jsonl, split by position into two disjoint halves (even to ranking, odd to retrieve). No timed query's vector is in the cache, so each time includes the query's embedding. Each half has 63 queries per document. p95 is the nearest rank.
- Ranking p95 times the ranking step alone: the hybrid ranking of a query over the document's index, with no assembly.
- retrieve p95 times `retrieve(query)` with no budget over a memo that holds only the eager default renders the build wrote. Each query starts with no share render and no stub, so the list's own renders are in the time.

## Where a build's time goes

One line per phase a build logs at DEBUG through the standard library logging module. The first row, loaded the embedder, is the script's own timing: it loads the model itself, outside the constructor, and passes it in.

### github_api.github.com.json, 1272 operations

| Phase | Cold | Warm |
|---|---|---|
| loaded the embedder | 0.99 s | 0.99 s |
| parsed the document | 0.82 s | 0.71 s |
| validated the document | 4.62 s | 4.57 s |
| formed the unit graph | 1.45 s | 1.55 s |
| wrote the document card | 0.04 s | 0.04 s |
| wrote the view texts | 0.46 s | 0.46 s |
| embedded 3816 view texts | 738.45 s | 0.11 s |
| indexed 3816 view texts in bm25-ident | 0.56 s | 0.52 s |
| rendered every primary unit | 3.52 s | 3.41 s |
| filled 273600 leaf table rows | 2.84 s | 2.63 s |
| the build in all | 753.89 s | 15.15 s |

### stripe_spec3.json, 612 operations

| Phase | Cold | Warm |
|---|---|---|
| loaded the embedder | 1.13 s | 1.13 s |
| parsed the document | 0.45 s | 0.41 s |
| validated the document | 2.76 s | 2.56 s |
| formed the unit graph | 0.90 s | 0.83 s |
| wrote the document card | 0.02 s | 0.02 s |
| wrote the view texts | 0.28 s | 0.27 s |
| embedded 1836 view texts | 247.84 s | 0.06 s |
| indexed 1836 view texts in bm25-ident | 0.26 s | 0.19 s |
| rendered every primary unit | 51.47 s | 51.76 s |
| filled 157475 leaf table rows | 1.49 s | 1.47 s |
| the build in all | 306.67 s | 58.78 s |

## Results pruned to their cap

Lists are the top 10 of the recorded queries, no budget, over cached bge-base vectors. Dense is the ranking of requirement 15's parity, hybrid the default (0.75 dense, 0.25 bm25-ident). The queries are the W-GURU decision set, W-BIG's first 100 per document and all of W-SOC.

A W-GURU or W-BIG scope is one document, and the product's list builder makes its lists. A W-SOC scope is a domain's service files, which no one retriever holds, so a result counts as pruned there when its unit's own default render is pruned. That is an upper bound.

| Workload | Ranking | Queries | Results pruned | Lists holding one |
|---|---|---|---|---|
| w-guru | dense | 600 | 5 of 6000 | 5 of 600 |
| w-guru | hybrid | 600 | 6 of 6000 | 6 of 600 |
| w-big | dense | 300 | 0 of 3000 | 0 of 300 |
| w-big | hybrid | 300 | 0 of 3000 | 0 of 300 |
| w-soc | dense | 550 | 0 of 5500 | 0 of 550 |
| w-soc | hybrid | 550 | 0 of 5500 | 0 of 550 |

## W-SOC: direct search beside default matching (reported, not gated)

recall@10 of the gold operations over the same queries. Direct search is a keyword search with each query's text over keys and values:

- each service file is searched on its own, with a limit past all its units;
- the hits of the files are walked by relevance (the leaf table's bm25 score);
- a hit in an operation counts it, a hit outside every operation counts its `reached_by` operations in document order, and a path match counts the operations under it;
- each operation counts once, and recall is taken over the first 10.

| Figure | Embedder and weight | Measured | Recorded |
|---|---|---|---|
| direct search | none | 0.763 over 550 queries | no figure |
| default hybrid | bge-base, 0.75 dense / 0.25 bm25-ident | 0.755 over 550 queries | 0.755 |
| dense | bge-base | 0.708 over 550 queries | 0.708 |
| hybrid | bge-small, equal weight 0.5 / 0.5 | 0.806 over 550 queries | 0.806 |
| dense | bge-small | 0.691 over 550 queries | 0.691 |
| bm25-default alone | no model; terse text, long breadcrumb (P1's cell) | 0.831 over 550 queries | 0.831 |


## Saved build load

Measured 2026-12-04 at the head of branch feat/146-saved-build-load, by the steps of `measure_document` that the script gained for this section: a warm build over the shared cache with cached vectors only, `retriever.save`, then `Class.load` of the file with bge-base loaded from disk. A scratch driver ran them alone for each document, not the full script. The sections above are from 2026-12-02 and were not measured again.

The warm build is measured again beside the load, because the 2026-12-02 figures (15.1 s and 58.8 s) predate the retriever's sets of documents. The warm builds here took longer, so read the ratio to the load. A load of each file and a fresh build gave equal Contexts on 6 queries per document.

| Saved build | Target | github_api | stripe |
|---|---|---|---|
| Load, the embedder's load included | at most 5 s | 3.0 s (within) | 1.7 s (within) |
| Build with cached vectors, measured again | | 28.8 s | 84.1 s |
| Save | | 1.2 s | 0.6 s |
| File | | 203.8 MiB | 131.2 MiB |

Both loads include the embedder's own load (1.1 s and 1.0 s, with the model file in the system's cache). The rest is reading the file (github_api 1.1 s, stripe 0.5 s) and indexing the view texts in bm25-ident (github_api 0.8 s, stripe 0.1 s). Most of each file is the leaf table's database image. An earlier run of the same load took 5.8 s for github_api and 3.7 s for stripe, before bm25-ident used `split_words`, before the leaf table's pointer lookup was lazy, and with the model file not yet in the system's cache.
