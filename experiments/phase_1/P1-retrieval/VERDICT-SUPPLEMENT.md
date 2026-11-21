# VERDICT supplement: P1-retrieval

Added at Gate 2 on 2026-11-19, by the user's decision on ticket #32. It records what the run's outputs cannot show on
their own. It changes no recorded output: `VERDICT.md`, `manifest.json`, `costs.tsv` and everything in `results/` are
exactly as the recorded run wrote them at commit `de4f17d`.

## Gate 2 ruling

The user ruled on `VERDICT.md` on 2026-11-19:

- The decision rule's order stands. `operation.terse.long.hybrid.off` leads and `operation.multi-view.none.dense.off` is
  second.
- The embedded-text factor is rerun under a second embedding model (#51). If the lead still loses to the best E = full
  cell by more than the 3-point margin on W-GURU or W-REST, `operation.multi-view.none.dense.off` takes the lead.
- bge-small-en-v1.5 stays for phase 2. An embedding follow-up on large specifications comes before P3's Gate 1 (#52).
- The filter is dropped from the MVP.
- Every ruling flagged for Gate 2 is accepted.

## Cost log

`costs.tsv` has three columns: timestamp, cost and whether the cost was estimated. It does not name the stage, the model
or the routing of a call, so the evidence for each is given here.

| Claim | Evidence |
|---|---|
| The dry run is logged first | Rows 1 to 21 (21:13:42 to 21:16:41) sum to USD 0.02954393. The run's log reads, at 21:17:50: "dry run: logged USD 0.0295 for 227261 tokens; projected total USD 0.6682 with W-BIG, USD 0.4541 without; cap USD 4.00". Row 22 is at 21:18:03, after that line. |
| Every paid call is a text-embedding-3-large re-check call | The `[recheck]` table in the manifest's `config` field names `openai/text-embedding-3-large`. The run builds its paid embedding clients in one place, `CardRun._connect`, from that table. The grid and confirmation embed locally and log no cost. |
| Every paid call is sent with `data_collection` deny | The same table sets `data_collection = "deny"`. `_connect` passes it as the client's routing, and `HttpEmbedder.embed` sends that routing in the body of every request. The routing guard refuses to build a client for restricted content without it. |
| The logged total is within the cap | 181 rows total USD 0.66816815, none estimated. The cap in force was USD 4.00 (card Addendum 2 B); the total is also under the USD 2.50 named in #32. |

## Rulings VERDICT.md does not list

The run read rulings from the ledgers named in `card.toml`. Those stop at tickets #24 to #31 and #34, so two rulings
reported on PRB tickets are missing from `VERDICT.md`. Neither changes a measurement.

- **PRB-09 (#32):** "the pre-fill's stub re-check uses revision "stub-loopback-prefill" (card.toml's is "openrouter-api"),
  so stub vectors never sit under the recorded re-check's cache key - cost if wrong: none (stub vectors would otherwise
  be served as real ones)."
- **PRB-12 (#35):** "reuse _BATCH (32), no new constant - slower tokenizer parallelism possible, cost low." Token counts in
  batches were checked equal to counts in one call.

## Analysis rerun

The analysis was rerun on its own over a copy of the three committed `per_query` tables, with seed 20261112, on
2026-11-19 from 00:05:24 to 01:06:08. All five outputs are byte-identical to the committed files.

| Output | sha256 |
|---|---|
| `analysis_effects.tsv` | `b087905f1874059f0c286b67005c2596de4dc3569a9bdbd6a7ac14d340bb4ae0` |
| `analysis_models.tsv` | `b6bf16b81799e34b12d34e09e1822219fa8fc1c6861194c959781fc85a80929a` |
| `analysis_pairs.tsv` | `8a5528c10b8f0810bc4ed8b53a0c7fa32ffa4ef506e8e9a72c35e5d00e0361e0` |
| `analysis_run.tsv` | `a6684eb2d641ec6c6d35366fc76c8af7fc9c06b03512cfb859bcb9e5536b19a2` |
| `analysis_simple_effects.tsv` | `62048fc71ceeb7155a062b78ef90ac744a5e101522f0059d015f253738b2d1aa` |

## Provisional contracts

The retrievers, the indexes and the constraints import the provisional contracts from `jsonrag.provisional`. The text
builders in `texts.py` do not import `TextBuilder`: they meet that protocol structurally, and the conformance tests check
them against it.

## Credit balance

`VERDICT.md` reports USD 7.6572 before the run and USD 7.0173 after, a drop of USD 0.63998051 against USD 0.66816815 logged.
The difference, USD 0.02818764, equals the last five rows of `costs.tsv` (21:37:08 to 21:37:15). The closing balance was
read as soon as the stages ended, so it appears to predate the billing of those calls. The logged spend is the figure to
use.

## Embedding provenance

The bge-small-en-v1.5 vectors below were made on a Kaggle GPU and merged into the shared cache before the run. All other
vectors the run read were made on this machine's CPU. W-REST was never sent to the GPU.

| Workload and build | GPU vectors | Cache keys | Check against the CPU |
|---|---|---|---|
| W-GURU `leaf.long` | 223,937 | 223,937 | lowest cosine 1.000000 on 200 seeded texts (floor 0.999) |
| W-SOC builds the confirmation can touch | 95,533 | 101,554 | lowest cosine 1.000000 (floor 0.999) |
| W-BIG builds the confirmation can touch | 753,376 | 787,937 | lowest cosine 1.000000 on 200 texts (floor 0.999) |

GPU vectors are not bit-identical to CPU vectors. W-SOC is a deciding confirmation workload; W-BIG is not decisive.

## Machine load

The load average was 0.26 / 0.23 / 0.52 at the start of the run (2026-11-18 19:59:53) and 1.01 / 1.06 / 1.08 at the end
(22:39:51). A watcher sampled the machine every 30 seconds and found no heavy process beside the run. No cell was
disqualified on latency: the worst p95 was hybrid's 211.1 ms, against the 250 ms limit.
