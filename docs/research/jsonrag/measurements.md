# Measurements: the free re-measurement of 2026-12-06

Codes: W-GURU, W-BIG and W-SOC are document sets of the evaluation corpus (70 public API descriptions; Stripe, GitHub and Kubernetes; 275 small service descriptions; see Workload in the [glossary](../../CONTEXT.md)). `epf3-slot` is the author's own run lock: leave it out to rerun a command elsewhere.

Written 2026-12-06 for the technical report ([paper.md](paper.md)). Four runs were made, each at one code head, the head of the
integration branch `development`: `5c69ee226ef18ac5636c79f86cc6869ec5a57787`. They were made one after another on one machine, in a
scratch worktree of that head, with the commands below, by the user's approval of 2026-12-06 ("do the free runs"). No paid call was
made: the one paid candidate, an agent run of the shipped defaults, was not approved, so the report keeps the P3 figures for the
agent results. The earlier dated reports keep their earlier runs unchanged, as history: [core-benchmark.md](core-benchmark.md)
(2026-12-02, code head a05d578, with a saved-build section of 2026-12-04) and
[../generalization/transfer-report.md](../generalization/transfer-report.md) (2026-12-04). Where a figure here differs from the
same quantity there, this document gives the new figure and the report keeps the old one.

## The runs

Times are UTC, from the run log. Every command ran from the worktree at the head above, through `epf3-slot` (a run lock), with
`uv run --frozen`. The runs read the main checkout's corpus (its `eval/corpus/data`, the pinned corpus of `eval/corpus/` rebuilt there), not a copy in the scratch worktree; the commands below show the path as `eval/corpus/data`.

| run | command | start | end | exit | duration |
|---|---|---|---|---|---|
| recall parity | `epf3-slot --slots 4 -- uv run --frozen pytest -n auto -q -p no:cacheprovider -ra --realdata -m realdata tests/retriever/test_recall_parity.py` | 05:15:45 | 05:22:04 | 0 | 379 s |
| SBOM, SARIF and CRD real-data tests | `epf3-slot --slots 4 -- uv run --frozen pytest -n auto -q -p no:cacheprovider -ra --realdata -m realdata tests/retriever/test_computed_answers.py tests/retriever/test_shipped_mappings_real_documents.py tests/retriever/test_real_crd_field_results.py tests/retriever/test_crd_field_visibility.py` | 05:22:04 | 05:24:51 | 0 | 167 s |
| scale benchmark | `env HF_HUB_OFFLINE=1 epf3-slot --slots 4 -- uv run --frozen scripts/benchmark.py <report.md> --corpus eval/corpus/data` | 05:24:51 | 05:52:04 | 0 | 1,633 s |
| Postman transfer screen | `epf3-slot --slots 1 -- uv run --frozen python -m jsonrag_eval.postman_transfer --corpus eval/corpus/data --metaschema ~/.cache/jsonrag/metaschemas/postman-2.1.0-collection.json --cache <empty cache directory> --output <directory>` | 05:52:04 | 07:04:39 | 0 | 4,355 s |

The scale benchmark ran as a process per document, with bge-base-en-v1.5 at revision
a5beb1e3e68b9ab74eb54cfd186867f64f240e1a on the CPU, on x86_64 with Python 3.12.16. Each figure is one run; none was repeated.
The Postman screen started from an empty vector cache, so every text was embedded again.

## Recall parity

`tests/retriever/test_recall_parity.py` holds default matching to recall@10 within 0.5 points of twelve recorded figures: bge-small
dense 0.904 (W-GURU) and 0.652 (W-BIG), text-embedding-3-large dense 0.965 and 0.813, bge-base dense 0.929 and 0.722, bge-small at
equal weight on W-SOC 0.806, W-GURU 0.904 and W-BIG 0.642, and the shipped default hybrid on bge-base 0.755 (W-SOC), 0.927 (W-GURU)
and 0.728 (W-BIG). Result: 12 passed in 373.64 s. The test prints no measured value, only that each is within 0.5 points of its
target [tests/retriever/test_recall_parity.py; the run's output].

## SBOM, SARIF and CRD real-data tests

The four files hold the question-answering tests of the three formats on their real documents and the CRD field-visibility tests.
Result: 41 passed in 164.30 s. Passing means every answer in those tests was right; the output prints counts of tests, not of
questions. The earlier report states 100 questions for each format and 157 of 200 CRD questions visible at 8,000 tokens
(78.5%) [../generalization/transfer-report.md, "Verdict per format"]; this run does not print those counts again.

## Scale benchmark

The report the script wrote for this run is summarised here. Its phase tables also hold rows for the embedding step whose values
read 3,816.00 s and 1,836.00 s and `nan`: the script read the embedder's progress lines as phase times, taking their text count as
seconds, an error fixed in the script after this run, so a run now writes no such rows. Those rows are left out; the time of
the embedding step is the table's `embedded 3816 view texts` row, 778.17 s cold. The new figures against the 2026-12-02 run
[core-benchmark.md, "Scale budgets"]:

| budget | limit | github_api (1,272 operations), 2026-12-06 | github_api, 2026-12-02 | stripe (612 operations), 2026-12-06 | stripe, 2026-12-02 |
|---|---|---|---|---|---|
| build, cold cache | at most 15 minutes | 798.2 s (pass) | 753.9 s | 330.5 s (pass) | 306.7 s |
| build, warm cache | at most 3 minutes | 22.1 s (pass) | 15.1 s | 75.9 s (pass) | 58.8 s |
| ranking p95 | at most 250 ms | 169 ms (pass) | 187 ms | 161 ms (pass) | 160 ms |
| `retrieve` p95, cold memo | at most 1 s | 216 ms (pass) | 203 ms | 298 ms (pass) | 243 ms |
| peak memory | at most 3 GB | 2.82 GB (pass) | 2.16 GB | 2.66 GB (pass) | 1.94 GB |

Peak memory is this run's `ru_maxrss` up to the end of the timed queries, before the save and the load of the saved build. Queries
per document, ranking and retrieve: 63 and 63 for each. The cold build embeds 3,816 view texts for github_api (778.17 s of the
798.22 s) and 1,836 for stripe (254.53 s of 330.46 s).

Saved build, measured in this run after the warm build, against the 2026-12-04 measurement [core-benchmark.md, "Saved build load"]:

| saved build | target | github_api, 2026-12-06 | github_api, 2026-12-04 | stripe, 2026-12-06 | stripe, 2026-12-04 |
|---|---|---|---|---|---|
| load, embedder's load included | at most 5 s | 2.2 s (within) | 3.0 s | 1.7 s (within) | 1.7 s |
| build with cached vectors | | 22.1 s | 28.8 s | 75.9 s | 84.1 s |
| save | | 1.7 s | 1.2 s | 1.1 s | 0.6 s |
| file | | 191.7 MiB | 203.8 MiB | 123.4 MiB | 131.2 MiB |

Results pruned to their cap, lists of the top 10 over cached bge-base vectors with no budget: W-GURU (600 queries) dense 5 of 6,000
results pruned and hybrid 6 of 6,000; W-BIG (300) 0 of 3,000 for both; W-SOC (550) 0 of 5,500 for both. These equal the 2026-12-02
figures.

W-SOC, recall@10 of the gold operations over 550 queries: direct search with no embedder 0.763; default hybrid on bge-base (0.75
dense, 0.25 bm25-ident) 0.755; dense on bge-base 0.708; hybrid on bge-small at equal weight 0.806; dense on bge-small 0.691. Each
equals its recorded figure and the 2026-12-02 run's. The report also prints a bm25-default figure of 0.831 for P1's cell, which has
terse text and a long breadcrumb and differs from the shipped unit text, so it is not used as a comparison with the shipped ranking.

## Postman transfer screen

The 200 queries of W-PM over its 20 collections, recall@10, with the local embedder bge-base-en-v1.5. The two collections the
metaschema refuses as written are built with the fixes their refusal proposes (2 and 1). The comparisons the script wrote, with the
verdict word it gave each:

| comparison | first | second | difference, points | 95% interval | verdict |
|---|---|---|---|---|---|
| derived against reference, hybrid | 0.9125 | 0.9175 | -0.50 | -3.00 to +1.50 | pass |
| hybrid against dense, derived mapping | 0.9125 | 0.9175 | -0.50 | -2.50 to +1.00 | held |
| hybrid against dense, reference mapping | 0.9175 | 0.9275 | -1.00 | -3.00 to +1.00 | held |
| breadcrumb against none, hybrid | 0.9375 | 0.9125 | +2.50 | -0.50 to +5.50 | held |
| breadcrumb against none, dense | 0.9275 | 0.9175 | +1.00 | -2.00 to +4.00 | held |
| short view of 64 tokens against three views, hybrid | 0.9025 | 0.9125 | -1.00 | -4.25 to +2.25 | stays |
| short view of 128 tokens against three views, hybrid | 0.9025 | 0.9125 | -1.00 | -4.25 to +2.25 | stays |
| short view of 32 tokens against three views, hybrid | 0.8950 | 0.9125 | -1.75 | -5.25 to +1.75 | stays |

Every figure equals the figure of the transfer report's screen of 2026-12-04 [../generalization/transfer-report.md, "Postman"
and "The findings of docs/FINDINGS.md, one by one"]. The report words the breadcrumb row as inconclusive: both estimates are under 3
points, but the hybrid interval reaches +5.50, so the test can say neither that a breadcrumb helps nor that it does not; the script's
word "held" is its rule on the estimates. The screen's rule, fixed in the harness before any arm ran, passes the derived mapping when
its recall@10 is not more than 3 points below the reference; the derived mapping's low interval end, -3.00, sits on that margin.

## What the re-measurement changes in the report

The scale benchmark figures differ from 2026-12-02, and the technical report quotes these. The Postman, W-SOC, pruned-result and
parity figures are unchanged, and the real-data tests pass. The agent figures are P3's, from the earlier dated record, because no
agent run was made.
