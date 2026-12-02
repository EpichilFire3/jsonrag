# Realdata benchmark: scale budgets, pruned results and direct search on W-SOC

Provenance: measured at code head 60457b9 (branch feat/120-realdata-benchmark-report with development at cffaf56 merged in), by
`HF_HUB_OFFLINE=1 epf3-slot --slots 4 -- uv run --frozen scripts/benchmark.py <report.md> --corpus eval/corpus/data`, alone on
the machine (WSL2, 12 cores, 12 GB), 2026-12-02 21:36 to 22:29 UTC. The run took 53 minutes: the cold build of github_api alone took
30 minutes, of which 99% is the embedder (bge-base on this CPU, about 0.47 s per view text). The exit status was 1: one budget was
missed, github_api's cold-cache build. The tables and figures below are as the run wrote them; the run's code and this note differ from it only as stated at the end of this paragraph.
stripe's cold build passed by 3.8 s of 900. Each figure is one run; none was repeated. After the run, a review fix wave changed the script (the sentence under "Where a build's time goes", argument handling, the model identity constants, the corpus default, an inlined formatter) and the build's log (it now logs the default embedder's load); no measurement path and no number changed, and the run was not repeated.

Run 2026-12-02 21:36 UTC (x86_64, Python 3.12.16), corpus /home/sahil/projects/json-rag/eval/corpus/data. Embedder for the budgets: BAAI/bge-base-en-v1.5 at a5beb1e3e68b9ab74eb54cfd186867f64f240e1a, on the CPU.

## Scale budgets

| Budget | Limit | github_api.github.com.json | stripe_spec3.json |
|---|---|---|---|
| Build, cold cache | at most 15 minutes | 1826.6 s (FAIL) | 896.2 s (pass) |
| Build, warm cache | at most 3 minutes | 15.3 s (pass) | 59.7 s (pass) |
| Ranking p95 | at most 250 ms | 180 ms (pass) | 170 ms (pass) |
| retrieve p95, cold memo | at most 1 s | 214 ms (pass) | 266 ms (pass) |
| Peak memory | at most 3 GB | 2.13 GB (pass) | 2.32 GB (pass) |

- Each document is measured in a process of its own: a cold build, a warm build, then the timed queries. Peak memory is that process's ru_maxrss over all of it, in GB of 1024^3 bytes.
- Cold cache: the build embeds into a fresh temporary cache directory. Warm cache: the same build over that directory once the cold build filled it. The shared cache under ~/.cache/json-rag is not used.
- Both builds are timed from the constructor call and each adds the time the process took to load bge-base (the first line of each phase table), which a process of its own pays once.
- Queries: each document's own rows of W-BIG's queries.jsonl, split into two disjoint halves by position (even to ranking, odd to retrieve), so no timed query's vector is in the cache and the query's embedding is in each time. Queries per document, ranking and retrieve: 63 and 63; 63 and 63. p95 is the nearest rank.
- Ranking p95 times the ranking step alone: the hybrid ranking of a query over the document's index, the query's embedding included, with no assembly.
- retrieve p95 times `retrieve(query)` with no budget over a memo that holds only the eager default renders the build wrote: each query starts with no share render and no stub, so the list's own renders are in the time.

## Where a build's time goes

One line per phase a build logs at DEBUG through the standard library logging module, read by a handler. The first row, loaded the embedder, is the script's own timing beside the logged phases: it loads the model itself, outside the constructor, to time it, and passes it in.

### github_api.github.com.json, 1272 operations

| Phase | Cold | Warm |
|---|---|---|
| loaded the embedder | 0.97 s | 0.97 s |
| parsed the document | 0.80 s | 0.71 s |
| validated the document | 4.65 s | 4.63 s |
| formed the unit graph | 1.51 s | 1.54 s |
| wrote the document card | 0.04 s | 0.04 s |
| wrote the view texts | 0.45 s | 0.46 s |
| embedded 3816 view texts | 1809.95 s | 0.11 s |
| indexed 3816 view texts in bm25-ident | 0.56 s | 0.53 s |
| rendered every primary unit | 3.92 s | 3.41 s |
| filled 273600 leaf table rows | 3.65 s | 2.78 s |
| the build in all | 1826.62 s | 15.30 s |

### stripe_spec3.json, 612 operations

| Phase | Cold | Warm |
|---|---|---|
| loaded the embedder | 1.42 s | 1.42 s |
| parsed the document | 0.64 s | 0.42 s |
| validated the document | 2.74 s | 2.65 s |
| formed the unit graph | 0.90 s | 0.84 s |
| wrote the document card | 0.02 s | 0.02 s |
| wrote the view texts | 0.28 s | 0.28 s |
| embedded 1836 view texts | 837.04 s | 0.05 s |
| indexed 1836 view texts in bm25-ident | 0.24 s | 0.20 s |
| rendered every primary unit | 51.28 s | 52.20 s |
| filled 157475 leaf table rows | 1.55 s | 1.49 s |
| the build in all | 896.18 s | 59.67 s |

## Results pruned to their cap

Lists are the top 10 of the recorded queries, no budget, over cached bge-base vectors. dense is the ranking of requirement 15's parity; hybrid is the default (0.75 dense, 0.25 bm25-ident). The W-GURU decision set, W-BIG's first 100 queries per document and all of W-SOC are counted.

W-GURU and W-BIG scopes are one document, whose lists come from the product's list builder. A W-SOC scope is a domain's service files, which no one retriever holds: there a result counts as pruned when its unit's own default render is pruned, an upper bound.

| Workload | Ranking | Queries | Results pruned | Lists holding one |
|---|---|---|---|---|
| w-guru | dense | 600 | 5 of 6000 | 5 of 600 |
| w-guru | hybrid | 600 | 6 of 6000 | 6 of 600 |
| w-big | dense | 300 | 0 of 3000 | 0 of 300 |
| w-big | hybrid | 300 | 0 of 3000 | 0 of 300 |
| w-soc | dense | 550 | 0 of 5500 | 0 of 550 |
| w-soc | hybrid | 550 | 0 of 5500 | 0 of 550 |

## W-SOC: direct search beside default matching (reported, not gated)

recall@10 of the gold operations over the same queries. Direct search: a keyword search with each query's text over keys and values, each service file searched on its own with a limit past all its units, the hits of the files walked by relevance (the leaf table's bm25 score), a hit in an operation counting it, a hit outside every operation counting its `reached_by` operations in document order, a path match counting the operations under it, each operation once, recall over the first 10.

| Figure | Embedder and weight | Measured | Recorded |
|---|---|---|---|
| direct search | none | 0.763 over 550 queries | no figure |
| default hybrid | bge-base, 0.75 dense / 0.25 bm25-ident | 0.755 over 550 queries | 0.755 |
| dense | bge-base | 0.708 over 550 queries | 0.708 |
| hybrid | bge-small, equal weight 0.5 / 0.5 | 0.806 over 550 queries | 0.806 |
| dense | bge-small | 0.691 over 550 queries | 0.691 |
| bm25-default alone | no model; terse text, long breadcrumb (P1's cell) | 0.831 over 550 queries | 0.831 |
