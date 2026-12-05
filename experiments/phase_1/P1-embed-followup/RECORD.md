# Experiment: Does the embedded-text lead survive a second embedding model, and should the embedding model change for large specifications?

Decided: 2026-11-27. Chose: #51 -> operation.multi-view.none.dense.off takes the lead; #52 -> openai/text-embedding-3-large for P3.
Mode: implementation. Caller: user; GitHub issues #51 (PRB-18) and #52 (PRB-19), epic #23.
Measured against: main repo b3c0a45bda3ef0908545af8d411faec089b2696c, control from experiments/phase_1/P1-retrieval/src/p1_retrieval/ and the bge-small embedding cache (rev 5c38ec7).
Subrepo kept (this repo keeps experiment subrepos): .epf3/experiment/P1-embed-followup at 87de284, harness tag harness-lock-2.

## Card


Slug: P1-embed-followup
Mode: implementation (the arms are embedding models; the retrieval cells are held to a fixed list)
Caller: user; GitHub issues #51 (PRB-18) and #52 (PRB-19), both under epic #23 (P1-retrieval build)
Drafted: 2026-11-27

### Question

Two follow-ups approved at P1's Gate 2 (2026-11-19), run as one card because one second model serves both.

1. #51 (PRB-18): under text-embedding-3-large the carried lead `operation.terse.long.hybrid.off` lost to
   `operation.full.none.dense.off` by more than the 3-point margin on W-GURU (recall@10 0.917 against 0.962), an E x M
   interaction. Does that interaction hold under a second, independent embedding model, and does the lead stand or
   pass to `operation.multi-view.none.dense.off`? Also measure the lead in its breadcrumb-fallback form, which P1 only
   reported and never ran.
2. #52 (PRB-19): on W-BIG, `operation.multi-view.none.dense.off` reaches recall@10 0.652 with bge-small and 0.813 with
   text-embedding-3-large. Should P3 use a different embedding model?

What changes: P3-agent's retrieval core (its cell and its embedding model) is filled from this verdict, and P3's Gate 1
waits for it.

Read both issues first: `gh issue view 51`, `gh issue view 52`. Their acceptance criteria are this card's deliverables.

### What varies

The embedding model (environment factor M) behind P1's dense and hybrid retrievers. The seam is the `Embedder` the P1
package passes to `p1_retrieval.measures.answer(cell, scope, queries, embedder)`; the embedder protocol and the
embedding cache are in `src/jsonrag/` (`embedding_cache.py`: cache keyed on model, revision, input mode and the
sha256 of the text, stored under `~/.cache/jsonrag/embeddings/<model>/<revision>/`). Cells, scopes, corpus loading and
scoring are P1's, in `experiments/phase_1/P1-retrieval/src/p1_retrieval/` (`run.py` shows how the recorded run built
corpus, scopes and cells; `contracts.py` holds `Cell`; `texts.py` the E and H text builders; `retrievers.py` the
retrievers). Import them from the main repo read-only; build the harness in this subrepo.

### Arms

- control: BAAI/bge-small-en-v1.5 at the revision P1 used, vectors already in the embedding cache (CPU/onnxruntime
  and Kaggle-built entries). No new embedding expected; build any missing text the same way P1 did.
- naive: no embedding model. `bm25-default` alone on the terse.long texts, reported as the floor on every workload.
  Not part of either decision rule.
- nomic: nomic-ai/nomic-embed-text-v1.5, 8192-token input, with its `search_document: ` / `search_query: ` prefixes,
  at the revision and pooling phase 0 pinned (see `experiments/phase_0/P0-embed-screen/` card, harness and
  PROVENANCE.md; the ONNX files are also in `.epf3/experiment/P0-embed-screen/cache/models/`). This is the second
  model for #51 and a candidate for #52. Write its vectors into the shared embedding cache under its own
  model/revision so later work reuses them.
- 3-large: openai/text-embedding-3-large through OpenRouter, revision name "openrouter-api", provider
  data_collection "deny", input limit 8191, exactly as `experiments/phase_1/P1-retrieval/card.toml` [recheck].
  A #52 candidate only: run on W-BIG for the cells below, plus the W-GURU decision-set rows already in the cache for
  the two possible lead cells. Embed only texts not already cached.

### Cells (fixed; not a cross)

All named in P1's notation (unit.E.H.retriever.filter):

1. `operation.terse.long.hybrid.off` (the lead)
2. the lead's breadcrumb-fallback form: dense member on terse text with H none, BM25 member on terse text with H long
   (P1 VERDICT.md defines it; P1 had no Cell for it because Entry carries one text tuple for both members, so the
   harness composes it from the two members)
3. `operation.terse.none.hybrid.off`
4. `operation.descriptive.none.dense.off`
5. `operation.full.none.dense.off`
6. `operation.full.long.dense.off`
7. `operation.multi-view.none.dense.off`

### Workloads and routing

- W-GURU decision set: 600 queries over 3,693 operation units (open). Kaggle.
- W-SOC: 550 queries, 2,750 units (open). Kaggle.
- W-BIG: 300 queries, 100 each for Stripe, GitHub and Kubernetes, 3,056 units (open). Kaggle.
- W-REST: 157 queries, 94 units. RESTRICTED (Spotify, TMDB): never uploaded to Kaggle. Embedded locally on this
  machine's CPU (small: about 600 texts), run in parallel with the Kaggle job; to OpenRouter only under "deny".

Matrix: control and nomic on all 7 cells x 4 workloads; naive on all 4 workloads; 3-large on all 7 cells on W-BIG
plus cached W-GURU rows for cells 1 and 7.

### Compute

Kaggle GPU for every open workload, nomic and any missing control texts, driven from this machine with the Kaggle CLI
the way phase 0 did it (`experiments/phase_0/P0-embed-screen/card.md`, its "Compute" section, and
`harness/kaggle.sh`, `harness/kaggle/embed_body.py`; reuse that harness). Auth: KAGGLE_API_TOKEN from
`~/.config/jsonrag/keys.env`, exported into the CLI's environment only; no kaggle.json is written. Datasets and
kernels are private and hold open unit texts only.

- GPU precondition: push a smoke kernel that prints `torch.cuda.is_available()` and fetches one Hugging Face model
  card before uploading anything. Phase 0's long Kaggle wait was a bug on our side, not Kaggle; if a kernel sits
  queued more than 20 minutes, inspect and fix the push rather than wait.
- Equivalence check: a 200-unit W-GURU sample embedded with nomic both locally and on Kaggle, same revision and
  pooling; per-unit cosine similarity at least 0.999, or the run stops and reports it.
- Fallback: if Kaggle fails after one fix attempt (account, quota, kernel), the open workloads may be embedded locally
  on CPU only if the projection stays within the budget below; otherwise stop and report. Record which route each
  vector set took.
- Do not run the repo's test suite or another heavy job during local embedding: the machine has 12 GB and no GPU.

### Held fixed

P1's corpus, query sets, gold labels, scopes, text builders, retrievers, hybrid fusion, k = 10 and scoring, as of the
main repo commit the harness imports (record it). Same cells for every model. Temperature and LLMs do not apply: no
LLM call anywhere.

### Measured

Performance: recall@10 per cell, model and workload, and per W-BIG specification; MRR@10 as a secondary column. Higher
is better. recall@10 decides because the #51 rule and the P1 margin are stated in it.
Support: pinned model revisions; for 3-large, OpenRouter routing under "deny" and the usage cost per call.
Complexity: none relevant to the decision (no product code changes); report the harness size.
Feel, judged, tiebreak only: maintainability of a model switch for the product (local versus API dependency).
Also: embedding wall-clock per route, tokens embedded per model, USD spent.

### Correctness

- Reproduction gate: before any new number counts, the harness re-scores from the cache the cells P1 recorded and
  matches P1's recorded recall@10 exactly: under bge-small, `operation.terse.long.hybrid.off` 0.877 on W-GURU, 0.594
  on W-REST, 0.777 on W-SOC, and `operation.terse.none.hybrid.off` 0.661 on W-REST and 0.788 on W-SOC; under 3-large,
  W-GURU 0.917 / 0.965 / 0.962 / 0.970 and W-REST 0.709 / 0.713 / 0.734 / 0.728 for terse.long.hybrid,
  multi-view.none.dense, full.none.dense and full.long.dense (P1 results/VERDICT.md and summaries.jsonl). A mismatch
  stops the run and is reported.
- The Kaggle equivalence check above.
- Truncation: report the share of texts truncated per model and workload (`flag_truncated`).

### Hypothesis

nomic narrows bge-small's W-BIG gap, because its 8192-token input sees whole large operations that bge-small's
512-token input truncates. The E x M interaction holds under nomic for the terse level (longer-input models gain more
from full text), so #51's rule passes the lead to multi-view. 3-large stays best on W-BIG, but by less than 3 points
over nomic.

### Decision rule

##51 (fixed before Gate 1, approved by the user 2026-11-19, quoted from the issue):
- When `operation.terse.long.hybrid.off` still loses to the best E = full cell (cell 5 or 6) by more than the 3-point
  margin of recall@10 under nomic on W-GURU or W-REST, then `operation.multi-view.none.dense.off` takes the lead;
  otherwise the lead stands.
- For each E level (terse, descriptive, full, multi-view) state whether the E x M interaction holds under nomic: it
  holds when that level's recall@10 difference from the best E = full cell under nomic differs from the same
  difference under bge-small by more than 3 points, in the direction 3-large showed.
- Report cell 2 (fallback form) beside cell 1 on W-GURU, W-REST and W-SOC, under bge-small and nomic.

##52 (on the lead cell #51's rule selects; the other cells reported):
- A candidate (nomic or 3-large) replaces bge-small for P3 when all hold: it beats bge-small by more than 3 points of
  recall@10 on W-BIG pooled; it beats bge-small on at least 2 of the 3 W-BIG specifications; and it loses no more than
  3 points against bge-small on the W-GURU decision set.
- Among candidates that pass, the local model (nomic) is preferred; 3-large wins only if it beats nomic by more than
  3 points of recall@10 on W-BIG pooled.
- One model for every specification: no routing by specification size.
- If no candidate passes, bge-small stays for P3.
- Paired bootstrap 95% intervals over queries (10,000 resamples, fixed seed) are reported for every contrast the rules
  use; the rules act on the point estimates and the stated margin, as P1's did.

### Budget

Hard spend cap: USD 3.00 for the whole card (3-large via OpenRouter is the only paid call). Kaggle GPU quota: under 2
hours. Wall clock: the dry run must project at most 12 hours and at most USD 3.00; the expected run is about 30 to 60
minutes of embedding plus build and analysis. If the projection exceeds either limit, stop before the run and report
it. Fix attempts per failing step: 1.

### Approval

The user approved this card, its decisions D1 to D6 and the run going ahead without a separate Gate 1 stop when the
dry-run projection is within the budget above:
- "i'll go w your recs for all except d5" (D1 nomic as the second model; D2 bge-small, nomic and 3-large on W-BIG;
  D3 the #52 rule above; D4 the 7 cells; D6 USD 3.00 cap, run proceeds when the projection is within cap and 12 h).
  Transcript ~/.claude/projects/-home-sahil-projects-jsonrag/70a55b55-f44a-4eb9-ab2f-800a38cf84e0.jsonl, line 379.
- "d5b, do everything on kaggle. get this done" (D5 Kaggle GPU for every open workload). Same transcript, line 405.
  Restricted W-REST still never goes to Kaggle (repo rule), so it stays local.

### Out of bounds

No edits to the main repo or its git history; the subrepo is the only write target besides new entries in the shared
embedding cache. No LLM call. No paid call except 3-large embeddings on texts not already cached, under "deny", within
the cap. No W-REST or W-PM text on Kaggle. No deletion of cache entries. No test-suite runs. Secrets are read from
keys.env into process environments only and never written to the subrepo. The subrepo is kept after Gate 2 (this repo
keeps experiment subrepos).

## Verdict


Status: recommended
Recommend: (1) #51: `operation.multi-view.none.dense.off` takes the lead from `operation.terse.long.hybrid.off`, because under nomic on W-GURU the best E = full cell beats the lead by 4.4 points of recall@10 (rule: more than 3 on W-GURU or W-REST). (2) #52: P3 uses openai/text-embedding-3-large (revision name "openrouter-api", data_collection "deny"), the only candidate that passes the rule: +16.2 points over bge-small on W-BIG pooled, ahead on 3 of 3 specifications, +6.1 on the W-GURU decision set; nomic fails (-1.3 pooled, ahead on 1 of 3).
Stopped by: completion
Measured under: harness tag harness-lock-2 (amendment 1 of harness-lock). Main repo b3c0a45bda3ef0908545af8d411faec089b2696c, clean. Control from ~/.cache/jsonrag/embeddings/BAAI-bge-small-en-v1-5/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a/ (vectors) and experiments/phase_1/P1-retrieval/src/p1_retrieval/ (cells, scopes, texts, retrievers, scoring; imported, not copied).

This is a recommendation. The user decides. Two things the user should weigh before adopting the lead change are in Caveats: the move to cell 7 costs about 9 points on W-SOC, and bm25-default alone (the naive arm) beats every dense and hybrid cell on W-SOC.

### Results

Recall@10 on the lead cell the #51 rule selects (cell 7, `operation.multi-view.none.dense.off`), and the carried lead (cell 1), per arm. "vs control" is a paired difference over queries with its 95% bootstrap interval (10,000 resamples, seed 20261127). A/A floor under rescoring is 0, so no difference is reported as `~` for noise; a difference whose interval contains 0 is marked `~` for sampling.

| Arm | Gate | Performance: recall@10 median, spread, vs control (cell 7 unless noted) | Complexity | Support | Feel |
|---|---|---|---|---|---|
| control (bge-small, rev 5c38ec7) | reproduction 30 of 30 exact; gate 16 of 16 | W-GURU 0.904 [0.880, 0.926]; W-REST 0.643 [0.594, 0.692]; W-SOC 0.691 [0.671, 0.711]; W-BIG 0.652 [0.600, 0.705]. Cell 1: 0.877 / 0.594 / 0.777 / 0.580 | baseline | same as control | same (baseline) |
| nomic (v1.5, rev e9b6763, 8192) | equivalence min cosine 0.99999988; gate 12 of 12 | W-GURU 0.904 [0.880, 0.927], +0.000 [-0.020, +0.021] ~; W-REST 0.615, -0.029 [-0.068, +0.012] ~; W-SOC 0.677, -0.014 [-0.028, +0.001] ~; W-BIG 0.638 [0.585, 0.692], -0.013 [-0.055, +0.030] ~. Cell 1: 0.847 / 0.610 / 0.764 / 0.555 | no product code; arm tooling 508 lines shared with 3-large; needs a mean-pooling, prefixing embedder the product lacks; no new dependency | Apache-2.0; pinned revision; open HF issue says the published ONNX lacks RoPE scaling (effective 2,048 tokens) | worse on 4 of 5 (below) |
| 3-large (openrouter-api, deny) | gate 9 of 9; spend USD 0.1634 | W-GURU 0.965 [0.950, 0.978], +0.061 [+0.040, +0.083]; W-REST 0.713, +0.070 [+0.035, +0.106]; W-BIG 0.813 [0.772, 0.855], +0.162 [+0.115, +0.210]; no W-SOC rows (not in the card's matrix). Cell 1: 0.917 / 0.709 / n/a / 0.617 | no product code; HttpEmbedder and ClientFactory already exist in the main repo | API, USD 0.13 per M tokens, no immutable revision | worse on 2 of 5, same on 3 |
| naive (bm25-default on terse.long, no model) | gate 4 of 4 | W-GURU 0.645 [0.608, 0.682]; W-REST 0.564 [0.512, 0.615]; W-SOC 0.831 [0.814, 0.847]; W-BIG 0.423 [0.370, 0.478]. Reported floor, not part of either decision rule | none | none | not judged |

Noise floor: 0 under rescoring (control scored twice in separate processes: 11 result files, 2,906 per-query values, max absolute difference 0). Sampling uncertainty is the bootstrap interval, about +/-2.5 to +/-5 points per cell mean at 157 to 600 queries. Embedding-route floor: the Kaggle GPU and the local CPU agree on nomic vectors to cosine 0.99999988 (200 units). Runs per arm: 1 deterministic scoring pass per cell and workload (81 result files), replayed once (identical). Test: paired bootstrap over queries (10,000 resamples, seed 20261127); the rules act on point estimates and the 3-point margin, as the card says.

All seven cells, recall@10 / MRR@10, per model and workload (W-GURU is the 600-query decision set):

##### w-guru

| cell | bge-small (recall / MRR) | nomic | 3-large |
|---|---|---|---|
| 1 terse.long.hybrid (lead) | 0.877 / 0.628 | 0.847 / 0.592 | 0.917 / 0.696 |
| 2 fallback (dense terse.none + BM25 terse.long) | 0.872 / 0.627 | 0.852 / 0.594 | 0.905 / 0.680 |
| 3 terse.none.hybrid | 0.868 / 0.632 | 0.847 / 0.600 | 0.903 / 0.683 |
| 4 descriptive.none.dense | 0.891 / 0.704 | 0.891 / 0.673 | 0.968 / 0.835 |
| 5 full.none.dense | 0.887 / 0.685 | 0.891 / 0.659 | 0.962 / 0.812 |
| 6 full.long.dense | 0.887 / 0.675 | 0.885 / 0.662 | 0.970 / 0.839 |
| 7 multi-view.none.dense | 0.904 / 0.722 | 0.904 / 0.690 | 0.965 / 0.825 |
| naive bm25-default terse.long | 0.645 / 0.422 | 0.645 / 0.422 | 0.645 / 0.422 |

##### w-rest

| cell | bge-small (recall / MRR) | nomic | 3-large |
|---|---|---|---|
| 1 terse.long.hybrid (lead) | 0.594 / 0.662 | 0.610 / 0.696 | 0.709 / 0.710 |
| 2 fallback (dense terse.none + BM25 terse.long) | 0.663 / 0.690 | 0.618 / 0.702 | 0.692 / 0.688 |
| 3 terse.none.hybrid | 0.661 / 0.668 | 0.620 / 0.699 | 0.686 / 0.669 |
| 4 descriptive.none.dense | 0.663 / 0.653 | 0.590 / 0.652 | 0.684 / 0.709 |
| 5 full.none.dense | 0.619 / 0.624 | 0.628 / 0.667 | 0.734 / 0.743 |
| 6 full.long.dense | 0.599 / 0.629 | 0.603 / 0.611 | 0.728 / 0.730 |
| 7 multi-view.none.dense | 0.643 / 0.610 | 0.615 / 0.652 | 0.713 / 0.712 |
| naive bm25-default terse.long | 0.564 / 0.629 | 0.564 / 0.629 | 0.564 / 0.629 |

##### w-soc

| cell | bge-small (recall / MRR) | nomic | 3-large |
|---|---|---|---|
| 1 terse.long.hybrid (lead) | 0.777 / 0.892 | 0.764 / 0.888 | - |
| 2 fallback (dense terse.none + BM25 terse.long) | 0.792 / 0.887 | 0.782 / 0.858 | - |
| 3 terse.none.hybrid | 0.788 / 0.877 | 0.782 / 0.850 | - |
| 4 descriptive.none.dense | 0.688 / 0.863 | 0.662 / 0.842 | - |
| 5 full.none.dense | 0.685 / 0.847 | 0.678 / 0.844 | - |
| 6 full.long.dense | 0.686 / 0.854 | 0.659 / 0.848 | - |
| 7 multi-view.none.dense | 0.691 / 0.864 | 0.677 / 0.854 | - |
| naive bm25-default terse.long | 0.831 / 0.899 | 0.831 / 0.899 | 0.831 / 0.899 |

##### w-big

| cell | bge-small (recall / MRR) | nomic | 3-large |
|---|---|---|---|
| 1 terse.long.hybrid (lead) | 0.580 / 0.382 | 0.555 / 0.385 | 0.617 / 0.424 |
| 2 fallback (dense terse.none + BM25 terse.long) | 0.592 / 0.394 | 0.557 / 0.378 | 0.623 / 0.420 |
| 3 terse.none.hybrid | 0.592 / 0.397 | 0.565 / 0.383 | 0.625 / 0.432 |
| 4 descriptive.none.dense | 0.670 / 0.481 | 0.622 / 0.445 | 0.820 / 0.625 |
| 5 full.none.dense | 0.640 / 0.445 | 0.618 / 0.404 | 0.807 / 0.602 |
| 6 full.long.dense | 0.665 / 0.428 | 0.607 / 0.391 | 0.838 / 0.616 |
| 7 multi-view.none.dense | 0.652 / 0.492 | 0.638 / 0.448 | 0.813 / 0.593 |
| naive bm25-default terse.long | 0.423 / 0.262 | 0.423 / 0.262 | 0.423 / 0.262 |

##### W-BIG per specification (recall@10, n = 100 each)

| cell | model | github_api.github.com.json | kubernetes_swagger.json | stripe_spec3.json | pooled |
|---|---|---|---|---|---|
| 1 terse.long.hybrid (lead) | bge-small | 0.680 | 0.485 | 0.575 | 0.580 |
| 1 terse.long.hybrid (lead) | nomic | 0.620 | 0.475 | 0.570 | 0.555 |
| 1 terse.long.hybrid (lead) | 3-large | 0.665 | 0.570 | 0.615 | 0.617 |
| 2 fallback (dense terse.none + BM25 terse.long) | bge-small | 0.695 | 0.495 | 0.585 | 0.592 |
| 2 fallback (dense terse.none + BM25 terse.long) | nomic | 0.655 | 0.455 | 0.560 | 0.557 |
| 2 fallback (dense terse.none + BM25 terse.long) | 3-large | 0.685 | 0.570 | 0.615 | 0.623 |
| 3 terse.none.hybrid | bge-small | 0.695 | 0.490 | 0.590 | 0.592 |
| 3 terse.none.hybrid | nomic | 0.665 | 0.460 | 0.570 | 0.565 |
| 3 terse.none.hybrid | 3-large | 0.685 | 0.565 | 0.625 | 0.625 |
| 4 descriptive.none.dense | bge-small | 0.725 | 0.610 | 0.675 | 0.670 |
| 4 descriptive.none.dense | nomic | 0.690 | 0.560 | 0.615 | 0.622 |
| 4 descriptive.none.dense | 3-large | 0.840 | 0.750 | 0.870 | 0.820 |
| 5 full.none.dense | bge-small | 0.745 | 0.545 | 0.630 | 0.640 |
| 5 full.none.dense | nomic | 0.735 | 0.505 | 0.615 | 0.618 |
| 5 full.none.dense | 3-large | 0.835 | 0.750 | 0.835 | 0.807 |
| 6 full.long.dense | bge-small | 0.755 | 0.615 | 0.625 | 0.665 |
| 6 full.long.dense | nomic | 0.695 | 0.530 | 0.595 | 0.607 |
| 6 full.long.dense | 3-large | 0.830 | 0.805 | 0.880 | 0.838 |
| 7 multi-view.none.dense | bge-small | 0.760 | 0.585 | 0.610 | 0.652 |
| 7 multi-view.none.dense | nomic | 0.725 | 0.565 | 0.625 | 0.638 |
| 7 multi-view.none.dense | 3-large | 0.860 | 0.755 | 0.825 | 0.813 |
| naive | (model-free) | 0.495 | 0.280 | 0.495 | 0.423 |

Cell 7 per W-BIG specification, the #52 deliverable (recall@10, 100 queries each):

| Specification | bge-small | nomic | 3-large |
|---|---|---|---|
| github_api.github.com.json | 0.760 | 0.725 | 0.860 |
| kubernetes_swagger.json | 0.585 | 0.565 | 0.755 |
| stripe_spec3.json | 0.610 | 0.625 | 0.825 |
| pooled | 0.652 | 0.638 | 0.813 |

Per-specification differences against bge-small with paired 95% intervals (supplement, outside the locked harness):

| candidate | W-BIG specification | minus bge-small, paired 95% CI |
|---|---|---|
| nomic | github_api.github.com.json | -0.035 [-0.090, +0.020] |
| nomic | kubernetes_swagger.json | -0.020 [-0.100, +0.060] |
| nomic | stripe_spec3.json | +0.015 [-0.060, +0.095] |
| 3-large | github_api.github.com.json | +0.100 [+0.020, +0.185] |
| 3-large | kubernetes_swagger.json | +0.170 [+0.085, +0.260] |
| 3-large | stripe_spec3.json | +0.215 [+0.140, +0.295] |


### #51: the lead under the second model

| model | workload | lead recall@10 | best E = full | full minus lead, paired 95% CI | loses by > 3 points |
|---|---|---|---|---|---|
| bge-small | w-guru | 0.877 | cell 5: 0.887 | +0.010 [-0.016, +0.036] | no |
| bge-small | w-rest | 0.594 | cell 5: 0.619 | +0.024 [-0.024, +0.072] | no |
| nomic | w-guru | 0.847 | cell 5: 0.891 | +0.044 [+0.017, +0.072] | yes |
| nomic | w-rest | 0.610 | cell 5: 0.628 | +0.018 [-0.026, +0.061] | no |
| 3-large | w-guru | 0.917 | cell 6: 0.970 | +0.053 [+0.033, +0.074] | yes |
| 3-large | w-rest | 0.709 | cell 5: 0.734 | +0.025 [-0.016, +0.065] | no |

**Decision under nomic (W-GURU or W-REST): cell 7 operation.multi-view.none.dense.off takes the lead.**

Under nomic the lead (0.847) loses to the best E = full cell (cell 5, 0.891) on W-GURU by 4.4 points, over the 3-point margin; on W-REST the gap is 1.8. The rule fires on W-GURU alone, so `operation.multi-view.none.dense.off` takes the lead. The 95% interval on the W-GURU gap is [+1.7, +7.2]: the rule acts on the point estimate, and the interval includes 3. Under bge-small the gap was 1.0 (W-GURU) and 2.4 (W-REST), under 3-large 5.3 and 2.5, the same direction P1 saw.

#### E x M interaction per level

| workload | level | d bge-small | d nomic | d 3-large | nomic shift | 3-large shift | holds under nomic |
|---|---|---|---|---|---|---|---|
| w-guru | terse (cell 1) | -0.010 | -0.044 | -0.053 | -0.034 | -0.043 | YES |
| w-guru | terse.none.hybrid (cell 3) | -0.019 | -0.044 | -0.067 | -0.025 | -0.047 | no |
| w-guru | descriptive (cell 4) | 0.003 | 0.000 | -0.002 | -0.003 | -0.005 | no |
| w-guru | multi-view (cell 7) | 0.017 | 0.013 | -0.005 | -0.003 | -0.022 | no |
| w-rest | terse (cell 1) | -0.024 | -0.018 | -0.025 | +0.007 | -0.001 | no |
| w-rest | terse.none.hybrid (cell 3) | 0.042 | -0.007 | -0.048 | -0.050 | -0.090 | YES |
| w-rest | descriptive (cell 4) | 0.044 | -0.038 | -0.049 | -0.082 | -0.093 | YES |
| w-rest | multi-view (cell 7) | 0.024 | -0.013 | -0.020 | -0.038 | -0.045 | YES |
| w-soc | terse (cell 1) | 0.091 | 0.086 | n/a | -0.005 | n/a | n/a (no 3-large) |
| w-soc | terse.none.hybrid (cell 3) | 0.102 | 0.104 | n/a | +0.002 | n/a | n/a (no 3-large) |
| w-soc | descriptive (cell 4) | 0.002 | -0.016 | n/a | -0.018 | n/a | n/a (no 3-large) |
| w-soc | multi-view (cell 7) | 0.005 | -0.001 | n/a | -0.005 | n/a | n/a (no 3-large) |

Paired 95% intervals on those nomic shifts (supplement):

| workload | level | nomic shift (d nomic - d bge-small), paired 95% CI |
|---|---|---|
| w-guru | terse (cell 1) | -0.034 [-0.066, -0.003] |
| w-guru | terse.none.hybrid (cell 3) | -0.025 [-0.053, +0.002] |
| w-guru | descriptive (cell 4) | -0.003 [-0.034, +0.027] |
| w-guru | multi-view (cell 7) | -0.003 [-0.026, +0.020] |
| w-rest | terse (cell 1) | +0.007 [-0.036, +0.049] |
| w-rest | terse.none.hybrid (cell 3) | -0.050 [-0.098, -0.003] |
| w-rest | descriptive (cell 4) | -0.082 [-0.134, -0.028] |
| w-rest | multi-view (cell 7) | -0.038 [-0.075, -0.000] |
| w-soc | terse (cell 1) | -0.005 [-0.024, +0.014] |
| w-soc | terse.none.hybrid (cell 3) | +0.002 [-0.017, +0.021] |
| w-soc | descriptive (cell 4) | -0.018 [-0.039, +0.002] |
| w-soc | multi-view (cell 7) | -0.005 [-0.023, +0.012] |

Per level, stated under the rule's wording (holds when the level's difference from the best E = full cell under nomic differs from the same difference under bge-small by more than 3 points, in 3-large's direction; judged per decision workload, "holds" overall only if it holds on both W-GURU and W-REST, a ruling):
- terse (the lead, cell 1): holds on W-GURU (shift -3.4 against 3-large's -4.3), does not hold on W-REST (+0.7). Overall: not on both. Cell 3 (terse.none.hybrid): the reverse, W-GURU no (-2.5), W-REST yes (-5.0).
- descriptive (cell 4): W-GURU no (-0.3), W-REST yes (-8.2 against 3-large's -9.3). Overall: not on both.
- multi-view (cell 7): W-GURU no (-0.3), W-REST yes (-3.8, interval just touches 0). Overall: not on both.
- full: the reference, zero by definition.
No level holds on both workloads. The one place 3-large showed a clear interaction on W-GURU (terse against full) is the one place nomic repeats it there; the other three levels show the shift only on W-REST (157 queries), where 3-large's direction is the same.

#### Cell 2 (breadcrumb fallback) beside cell 1

| model | workload | cell 1 | cell 2 | cell 2 minus cell 1, paired 95% CI |
|---|---|---|---|---|
| bge-small | w-guru | 0.877 | 0.872 | -0.006 [-0.019, +0.007] |
| bge-small | w-rest | 0.594 | 0.663 | +0.069 [+0.031, +0.109] |
| bge-small | w-soc | 0.777 | 0.792 | +0.015 [+0.003, +0.027] |
| nomic | w-guru | 0.847 | 0.852 | +0.005 [-0.012, +0.022] |
| nomic | w-rest | 0.610 | 0.618 | +0.008 [-0.020, +0.035] |
| nomic | w-soc | 0.764 | 0.782 | +0.018 [+0.004, +0.031] |

The fallback form is no worse than the recorded form at the margin on any of the six rows: within 1 point on W-GURU under both models, +6.9 on W-REST under bge-small (interval excludes 0), +1 to +2 on W-SOC. Under 3-large (not part of the rule): -1.2 W-GURU, -1.6 W-REST, +0.7 W-BIG, all with intervals containing 0.

### #52: should P3 use a different embedding model

Lead cell: 7 multi-view.none.dense.

| candidate | W-BIG pooled minus bge-small, paired 95% CI | per spec (point) | W-GURU decision set minus bge-small | all three conditions |
|---|---|---|---|---|
| nomic | -0.013 [-0.055, +0.030] | github -0.035; kubernetes -0.020; stripe +0.015 (1/3) | +0.000 [-0.020, +0.021] | fail |
| 3-large | +0.162 [+0.115, +0.210] | github +0.100; kubernetes +0.170; stripe +0.215 (3/3) | +0.061 [+0.040, +0.083] | PASS |

3-large minus nomic on W-BIG pooled, lead cell: +0.175 [+0.123, +0.227]

**Decision for P3: 3-large.**

On the lead cell `operation.multi-view.none.dense.off`: 3-large passes all three conditions (+16.2 points pooled, 3 of 3 specifications, +6.1 on W-GURU); nomic fails the first two (-1.3 pooled, 1 of 3) and is level with bge-small on W-GURU. Nomic is not among the passing candidates, so the local-preferred clause does not apply, and 3-large beats nomic by 17.5 points. Decision for P3 under the rule: 3-large. One model for every specification; no routing by specification size. On MRR@10 (W-BIG, cell 7): bge-small 0.492, nomic 0.448, 3-large 0.593.

Every cell on W-BIG, candidate minus bge-small, pooled:

| cell | nomic | 3-large |
|---|---|---|
| 1 terse.long.hybrid (lead) | -0.025 [-0.060, +0.010] | +0.037 [+0.005, +0.070] |
| 2 fallback (dense terse.none + BM25 terse.long) | -0.035 [-0.068, -0.002] | +0.032 [-0.003, +0.068] |
| 3 terse.none.hybrid | -0.027 [-0.062, +0.008] | +0.033 [-0.002, +0.068] |
| 4 descriptive.none.dense | -0.048 [-0.093, -0.003] | +0.150 [+0.102, +0.200] |
| 5 full.none.dense | -0.022 [-0.065, +0.022] | +0.167 [+0.120, +0.215] |
| 6 full.long.dense | -0.058 [-0.103, -0.013] | +0.173 [+0.122, +0.225] |
| 7 multi-view.none.dense | -0.013 [-0.055, +0.030] | +0.162 [+0.115, +0.210] |

### Hypothesis check

- "nomic narrows bge-small's W-BIG gap to 3-large": no. Nomic is 1.3 points below bge-small on W-BIG pooled; the gap to 3-large grew from 16.1 to 17.5 points. Truncation does not explain it: bge-small truncates 49% (full.none) to 56% (full.long) of W-BIG's full texts at 512 tokens and nomic truncates 0.2% at 8,192, yet nomic gains nothing.
- "the E x M interaction holds under nomic for the terse level, so the lead passes to multi-view": half right. It holds for terse on W-GURU and not on W-REST; the lead still passes to multi-view by the #51 rule on W-GURU.
- "3-large stays best on W-BIG, by less than 3 points over nomic": best, yes; by 17.5 points, not under 3.

### Eliminated

- nomic. Dominated by control (bge-small) on the lead cell: W-GURU tie (0.904 each), lower on W-REST (-2.9), W-SOC (-1.4) and W-BIG (-1.3), none beyond sampling noise individually but never higher, and the control is the cheaper to maintain (no new embedder, no 8,192-token rope caveat). It does not pass #52. It stays reported in every table.
- naive: not eliminated, not a competitor; the card keeps it out of both decision rules. It is the floor: below every other arm on W-GURU, W-REST and W-BIG, above every dense and hybrid cell on W-SOC (see Caveats).

No arm was disqualified at the gate.

### Trade-off

Two survivors: control (bge-small) and 3-large.
- 3-large is better on every decision condition where it was run: +16.2 pooled on W-BIG, +6.1 on the W-GURU decision set, +7.0 on W-REST, MRR@10 +0.10 on W-BIG. It costs an API dependency: USD 0.13 per million tokens (this card spent USD 0.1634 for the 3,056 W-BIG full.long texts, 1,257,055 tokens), a network and an OpenRouter key at index time, routing under "deny" for restricted data, a clip at 8,191 cl100k tokens, and a cache key that carries a name, not an immutable revision, so a silent model update would not change the key.
- Control is local, free, pinned to a 40-hex revision, and 16 points weaker on W-BIG. It already carries P1's 1.46 million cached vectors.
Nothing between them was measured at intermediate cost; nomic, the local middle option, did not beat the control.

### Feel

Judgement, tiebreak only; the control scores same by definition. Maintainability of a model switch for the product.

| Criterion | nomic | 3-large |
|---|---|---|
| Fits the codebase | worse: LocalEmbedder is CLS-pooled, BGE-specific and prefix-free, so nomic needs a mean-pooling, prefixing embedder (the harness had to write one: arms/nomic/nomic.py plus embedder_core.py) | same: src/jsonrag/remote.py's HttpEmbedder and ClientFactory already serve P1's re-check with this exact configuration |
| Change cost | worse: next likely change is a revision bump; a local model also needs its ONNX files and prefix table updated in two places | same: the next change is a model name in one configuration table; the cost is that a rerun of the cache is not guaranteed to match |
| Concepts held | worse: prefixes per mode, mean pooling, an 8,192 cap with the unscaled-rotary caveat | worse: network, key, spend cap, routing guard, clip to 8,191 cl100k tokens, no revision pin |
| Failure legibility | worse: past 2,048 tokens the published ONNX degrades quality without an error | same: provider errors, spend cap and routing refusals are named exceptions |
| Testability | same: local ONNX at the seam | worse: an end-to-end test needs the network or a loopback fake; the seam (HttpEmbedder base_url) allows a fake |

No better-than-control mark: no candidate makes a likely change cheaper or removes a concept.

### Support sources

- nomic-embed-text-v1.5 model card (Apache-2.0, prefixes, 8,192 via rope factor 2.0): https://huggingface.co/nomic-ai/nomic-embed-text-v1.5
- Open discussion on the same repo, "Published ONNX lacks RoPE scaling, effectively capped at 2048 tokens not 8192" (opened 2026-08-20; no reply shown): https://huggingface.co/nomic-ai/nomic-embed-text-v1.5/discussions/61
- HF API metadata for the repo: head commit e9b6763023c676ca8431644204f50c2b100d9aab (the pinned revision), last modified 2026-04-07, created 2024-02-10, 11.2 million downloads, fp32 and quantised ONNX files published: https://huggingface.co/api/models/nomic-ai/nomic-embed-text-v1.5
- OpenRouter model page (USD 0.13 per million input tokens, providers Azure and OpenAI, no deprecation notice, not in EU in-region routing): https://openrouter.ai/openai/text-embedding-3-large
- OpenRouter provider routing (data_collection "deny" means providers that do not collect user data; the page does not say it covers embeddings; the requests here succeeded under it): https://openrouter.ai/docs/features/provider-routing
- OpenAI model page (USD 0.13 per million tokens, a single snapshot, no successor listed): https://developers.openai.com/api/docs/models/text-embedding-3-large
- Phase 0 pins, read from the main repo: experiments/phase_0/P0-embed-screen/arms/long-context/arm.json and PROVENANCE.md; P1's recheck configuration: experiments/phase_1/P1-retrieval/card.toml.
Support, static check, update frequency: nomic has no releases (model repo commits); last commit 2026-04-07; no replies were visible on the open discussion pages that were fetched. 3-large has no declared engine range, a proprietary API licence, and no published revision. Neither adds a dependency to the product: both run on onnxruntime, tokenizers and the existing HttpEmbedder. No document on either candidate existed in the main repo's .epf3/research/.

### Invalid conclusions checked

- One run, or one workload, proves it: no. #51 rests on W-GURU (600 queries) and W-REST (157); the rule fires on W-GURU only, with an interval that includes 3 points. #52 rests on W-BIG (300 queries, 3 specifications of 100) plus W-GURU; 3-large's advantage holds on every specification and workload with intervals clear of 0. Each cell was scored once, but scoring is deterministic and the replay reproduced it.
- A statistically detectable difference is automatically worth adopting: not claimed. 3-large is +16 points, large, but costs an API dependency; the trade-off section leaves that to the user. Several small gaps (cell 2 against cell 1 on W-SOC, +1.5 and +1.8 with intervals above 0) are real and below the margin.
- A microbenchmark win proves an application win: these are retrieval recall rates on fixed query sets, not end-to-end agent success; P3's agent loop was not run.
- A win on the tuning workload proves a win everywhere: there is no tuning workload here (implementation mode, fixed cells); W-SOC has no 3-large rows, so 3-large's behaviour there is unknown.
- A difference inside the noise floor is a trend: the floor under rescoring is 0 and the sampling interval is wider than the margin for several contrasts. Nomic's differences from bge-small on cell 7 all contain 0 and are reported as `~`; none is read as a trend.
- Fewer lines means less complexity when the arm dropped behaviour: not applicable; no arm replaces product code. The fallback cell 2 is composed from the same retrievers and fusion as P1's hybrid, not a reduced version.

### Rulings

Ruling: the arms' embedding tooling (arms/nomic: embedder core, Kaggle staging and kernel body, local embed script) lives under arms/, not harness/ - the harness is the workload, the correctness check and the measure commands; vectors are the arms' build products, and a Kaggle-side fix is an arm fix, not a harness amendment - if wrong, an arm fix would be misread as a harness amendment; none expected.
Ruling: W-GURU is the decision set only (own-scope queries on documents with more than 10 operations: 600 queries, 3,693 operations, 40 files), exactly P1's `is_decisive` rule; documents with 10 or fewer operations are neither embedded nor scored - the card names the decision set as the W-GURU workload and every embedded text costs Kaggle time - if wrong, nothing the rules read is lost; P1's non-decisive W-GURU rows are not part of any rule.
Ruling: nomic input limit is 8192 tokens at embedding time (card), where phase 0 capped at 2,048 - the card says 8192-token input and the hypothesis rests on it - if wrong, texts between 2,049 and 8,192 tokens (1.5% of W-GURU's, 0.3% of W-BIG's dense texts) get different vectors. The ONNX graph's rotary position embeddings accept lengths past 2,048 without error (probed on CPU to 4,256 tokens) but nomic-embed-text-v1.5's config sets rotary_scaling_factor null, so positions past 2,048 are unscaled extrapolation; no reference implementation was available to compare vectors there.
Ruling: scoring is deterministic given the cache, so the A/A noise floor of the recall metric is exactly 0 for a rescore, and the uncertainty that matters is query sampling; every contrast therefore carries a paired bootstrap interval over queries (10,000 resamples, seed 20261127) and the rules act on point estimates against the card's 3-point margin, as the card says - the card's decision rules do not use the A/A floor, only the margin - if wrong, the A/A row is a formality; it is still run (rescoring the control twice in separate processes, plus the bge-small CPU rebuild of the 94 missing W-REST texts against GPU-free repeat).
Ruling: the interaction rule's "best E = full cell" is taken per model and workload as the better of cells 5 and 6 by recall@10 on that workload, and the E levels are represented by cell 1 (terse, lead; cell 3 also reported), cell 4 (descriptive) and cell 7 (multi-view); full is the reference - the card's seven cells carry one dense cell per level except terse - if wrong, the descriptive and multi-view marks rest on one cell each.
Ruling: 3-large rows for cells 3, 4, 5 and 6 on W-GURU and W-REST (and cell 3/4/5 on none other) are scored from the cache where every text is already cached, at no cost - needed to state the direction 3-large showed for the descriptive level; the card names cached rows for the two lead cells only, and this adds none that cost money - if wrong, ignore the extra rows; the card's own rows are unaffected.
Ruling: the interaction "holds" is stated per workload (W-GURU, W-REST) and the overall statement is "holds" only when both hold - the card's rule gives a per-level criterion but not how to combine the two decision workloads - if wrong, the per-workload cells in the table carry the information.

### Dry-run projection (before any paid call; card: at most 12 h and USD 3.00)

- Open workloads' nomic texts: 48,929 unique documents + 1,607 queries = 11.33M nomic tokens (arms/nomic/tokcount.py); Kaggle T4 fp32 ONNX,
  projected well under 1 h of GPU (quota cap 2 h). W-REST: 470 documents + 157 queries = 121k tokens locally on CPU, measured ~1k tokens/s -> about 2 to 4 minutes.
- 3-large: only the W-BIG full.long texts are uncached (3,056 texts, 1,257,055 cl100k tokens after the 8,191 clip): projected USD 0.1634 at USD 1.3e-7 per token.
  Every other dense text of cells 1 to 7 on W-BIG, and the W-GURU and W-REST rows, is already cached (multi-view's three views hold terse.none, descriptive.none and full.none).
- bge-small: only W-REST full.long (94 texts) is uncached; embedded locally with P1's LocalEmbedder (restricted data stays local).
- Projection: about 1.5 h wall-clock including Kaggle queue, USD 0.16. Within both limits; the run proceeds as the card's approval says.

Ruling: bge-small's 94 missing W-REST texts are embedded locally with jsonrag.local_embedder.LocalEmbedder (P1's own path, BAAI model.onnx at the P1 revision), not through the harness' Kaggle embedder - W-REST is restricted so it never goes to Kaggle; and no open-workload bge text is missing - if wrong, those 94 vectors differ from a Kaggle build by float noise; they are P1's own embedder.

Incident: while appending the A/A row I ran a sed over results.tsv that rewrote the load column of every earlier row (nicenone -> nice10); I noticed within a minute, restored the file with `git checkout results.tsv` (the earlier rows are the committed versions, untouched), and appended the A/A row again with its own load label. No earlier row's value changed in the committed history; the gate and dry-run rows keep `nicenone` because they were not timed under epf3-slot.

Ruling: the main repo's test suite was not run - the card's Out of bounds forbids test-suite runs, so "the tests pass" for every arm is the card's own correctness checks: harness/repro.py (30 P1 rows reproduced exactly), harness/gate.py (vectors present and unit norm, every returned id valid per P1's is_returned_valid, answered query ids equal the control's) and, for nomic, the 200-unit Kaggle/CPU equivalence (min cosine 0.99999988) - if wrong, a defect in a product test the harness never touches would go unseen; no product code was changed.
Ruling: harness/gate.py was added after the first lock as amendment 1 (tag harness-lock-2, a new file; no existing harness file changed; `git diff harness-lock harness-lock-2 -- harness` is that one file) because the first lock held a reproduction gate but no per-arm gate; the two dry-run rows taken before it are voided in the ledger and the reproduction gate was rerun under harness-lock-2 (30 of 30) before any new number counted - if wrong, the gate rows and everything after would need a rerun; none of it was timed.
Ruling: results/supplement_ci.py (interaction-shift and per-specification intervals) was written after the lock and kept outside harness/ - the card asks for a paired bootstrap interval on every contrast a rule uses and harness/analyze.py printed points only for those two; the supplement uses the harness' own bootstrap routine and reads results/perq only - if wrong, the supplement tables are extras; the rules and their point estimates come from the locked analyze.py.
Ruling: complexity is reported as line counts (harness 820 lines, arm tooling 508, replay.sh 11) and no new dependencies; scc, lizard and radon are not installed here and an attempt to fetch lizard with uvx was blocked by the permission layer, so cyclomatic and cognitive complexity are not reported - no product code changed, so the card calls complexity not relevant to the decision - if wrong, the decision does not move.
Ruling: the measure ledger rows carry a load label of 0.90/nice10, the load average sampled just before the measuring step; the step itself kept no load log - the nice value (10) was read from `epf3-slot --slots 3 -- nice` - if wrong, a row measured under heavy load would be rerun; the metric is a deterministic rescoring, so load cannot move a value (the replay reproduced all 6,600 per-query values exactly).
Ruling: the replay cloned the subrepo at commit 7bbf3bd (the 3-large arm commit, which holds the harness at harness-lock) and reran W-BIG cells 1 to 7 and W-GURU cells 1 and 7 for the control and 3-large (18 files, 6,600 per-query values); it did not rerun the Kaggle embedding or the 3-large API calls - those vectors come from the shared cache, as they did in the measurement - if wrong, vector generation is not re-tested by the replay; nomic's GPU/CPU equivalence check stands in for it.
Ruling: MRR@10 is the reciprocal rank of the first hit retrieving a gold operation within the top 10 (0 when none), from P1's scorer on the first 10 hits; P1's own MRR column uses the first 20 hits, so MRR values here are not comparable to P1's MRR column - the card asks for MRR@10 - if wrong, only the secondary column changes.
Ruling: the A/A row was appended to the ledger a few seconds after the measuring step started (the sed incident above delayed it); the A/A runs themselves finished at 16:48:17 before the step began - the order was A/A first, but the ledger timestamp shows otherwise.
Ruling: the Kaggle dataset p1-ef-open-texts and the kernels p1-ef-embed and p1-ef-gpu-smoke, which I created, were deleted from Kaggle after the vectors were imported, and the local Kaggle download, job files (including W-REST texts) and model copy were removed from cache/ - the dataset's description said "Deleted after use" and the restricted W-REST job files had no reason to stay - if wrong, a rerun regenerates them with harness/inventory.py and arms/nomic/kaggle_stage.py; the vectors stay in the shared embedding cache.

### Replay

Clone of the subrepo at commit 7bbf3bd (the 3-large arm commit), rerun with replay.sh under epf3-slot --slots 3 beside the control, W-BIG cells 1 to 7 and W-GURU cells 1 and 7: 18 result files, 6,600 per-query values, maximum absolute difference from the original 0 (3 min 16 s). Within the noise floor (0). It re-tests scoring and the cache; it does not re-embed (see rulings).

### Environment

- OS: Ubuntu 22.04.1 on WSL2, kernel 5.15.167.4-microsoft-standard-WSL2. CPU AMD Ryzen 5 5500U (12 threads), 12 GB RAM, 4 GB swap, no GPU.
- Frequency governor: none exposed (/sys/devices/system/cpu/cpu0/cpufreq absent under WSL2); cannot pin. Recorded as such.
- Interpreter for every harness script: the main repo's `.venv/bin/python` (3.12.16, numpy 2.5.4, onnxruntime 1.31.1,
  tokenizers 0.23.3, tiktoken 0.14.0, pydantic 2.14.3, bm25s 0.3.16), used read-only; the harness adds the main repo's
  `src`, `eval/src` and `experiments/phase_1/P1-retrieval/src` to sys.path and imports P1's code unmodified. No PYTHONDONTWRITEBYTECODE
  surprises: `sys.dont_write_bytecode = True`, so no __pycache__ is written in the main repo by this harness.
- Main repo commit `b3c0a45bda3ef0908545af8d411faec089b2696c` (branch development), working tree clean at start. P1's recorded run
  was at `de4f17d3a7585993b2868639b9f82bfead41fb01`; the reproduction gate shows the code the harness imports reproduces its numbers.
- Control copied from (read-only): embedding vectors in `~/.cache/jsonrag/embeddings/BAAI-bge-small-en-v1-5/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a/`
  (1,462,752 entries), 3-large vectors in `~/.cache/jsonrag/embeddings/openai-text-embedding-3-large/openrouter-api/` (33,158 entries at start).
  Cells, scopes, text builders, retrievers, hybrid fusion and scoring: `experiments/phase_1/P1-retrieval/src/p1_retrieval/`, imported, not copied.
- nomic: model files copied from `.epf3/experiment/P0-embed-screen/cache/models/nomic-ai__nomic-embed-text-v1.5@e9b6763023c676ca8431644204f50c2b100d9aab`
  into `cache/models/` (read-only source), fp32 `onnx/model.onnx`, mean pooling, revision e9b6763023c676ca8431644204f50c2b100d9aab
  (experiments/phase_0/P0-embed-screen/arms/long-context/arm.json).
- Kaggle CLI 2.2.5 through `arms/nomic/kaggle.sh` (phase 0's wrapper, copied unchanged), account epichilfire3.
- Subrepo: /home/sahil/projects/jsonrag/.epf3/experiment/P1-embed-followup.

### Caveats

- The lead change is not free on W-SOC. Cell 7 scores 0.691 against the lead's 0.777 on W-SOC under bge-small (-8.6 points, interval [-10.2, -7.1]) and -8.7 under nomic. The #51 rule reads W-GURU and W-REST only, so it does not see this. And bm25-default alone (the naive arm) scores 0.831 on W-SOC, 5.4 points above the lead and 14.0 above cell 7 (intervals clear of 0), though it is 23 points below cell 7 on W-BIG and 26 below on W-GURU. W-SOC queries and the repeated services in its domains favour lexical matching. This is outside the card's rules and is flagged, not decided.
- 3-large has no W-SOC rows (the card's matrix excludes them), so #52's conditions cover W-BIG and W-GURU only; W-REST rows (cells 1 to 7, from cache) point the same way (+7.0 on cell 7).
- nomic at 8,192 tokens is not a clean test of long input: the published ONNX has no RoPE scaling, so positions past 2,048 are unscaled extrapolation (open discussion 61), and no reference output was available to compare. Only 1.5% of W-GURU and 0.3% of W-BIG dense texts exceed 2,048 tokens, and 0.2% exceed 8,192 (truncated), so the effect on the result is bounded, but nomic's "sees whole large operations" premise is weaker than the card assumed.
- Nomic's vectors come from two routes: open workloads from the Kaggle T4 (equivalence 0.99999988 against local CPU on 200 units), W-REST from local CPU. 2 W-GURU and 1 W-SOC texts were also in the cache from the W-REST CPU run and were not overwritten.
- 3-large's cache key carries a name ("openrouter-api"), not an immutable revision; the vectors are from the P1 run from 2026-11-18 plus this card's 3,056 texts on 2026-11-27. A model update between them would not show; the exact reproduction of P1's rows today suggests none.
- The bge-small W-REST full.long vectors (94 texts) are new, built by P1's LocalEmbedder; no P1 value exists to gate them against.
- W-REST is 157 queries over 94 units: intervals are +/-5 points, and its interaction results rest on that.
- "Holds" for the interaction is judged per workload with a combination rule I chose (both workloads); under a looser reading (either workload) every level would count as holding on at least one workload.
- The test suite was not run (card). Complexity is line counts only; lizard and scc were unavailable.
- Whether the product should accept an API embedding dependency for P3 is the user's decision; recall alone does not make it.

### Cost

Wall-clock: about 1 h 25 min from 15:46 to about 17:10 IST, against a 12 h projection. Local CPU: nomic W-REST 470 documents in 212 s (4 threads), 157 queries in 5 s; bge-small W-REST 94 documents in 16.6 s; equivalence sample 236 s. Kaggle T4: the nomic kernel ran 1,221 s in total (embedding 1,189 s: W-BIG documents 465 s, W-GURU documents 611 s, W-SOC documents 105 s, queries 8 s), plus a 14 s smoke run; well under the 2-hour quota. OpenRouter: one 154 s run, 1,257,055 tokens, USD 0.1634 logged (costs.tsv), credit balance moved from 5.9024 to 5.7627 (USD 0.1397); cap USD 3.00. Tokens embedded: nomic 11,452,175 (49,508 texts: 47,901 documents and 1,607 queries, of which 627 on W-REST), bge-small 53,946 (94 texts), 3-large 1,257,055 (3,056 texts). Scoring runs: 81 result files in 15 minutes, plus A/A (2 x 11 files), gates, repro (2 x 30 rows) and the replay (18 files). Harness size: 820 lines, arm tooling 508 lines.

## Decision

Chose: #51 (a) operation.multi-view.none.dense.off takes the lead, as the pre-registered rule says. #52 (a) openai/text-embedding-3-large
(OpenRouter, data_collection "deny") is P3's embedding model.
Why: took the recommendation. The user: "take the results and write them in the required places" (transcript
~/.claude/projects/-home-sahil-projects-jsonrag/70a55b55-f44a-4eb9-ab2f-800a38cf84e0.jsonl, line 763).
Carried into P3-agent's card:
  - Retrieval core: operation.multi-view.none.dense.off on 3-large vectors; one model for every specification, no size routing.
  - A drift check at the start of each run: re-embed a small sample of cached 3-large texts and compare, because the cache key carries
    the name "openrouter-api", not an immutable revision.
  - Limit to state: cell 7 scores about 8.6 points below the old lead on W-SOC (0.691 against 0.777 under bge-small), and bm25-default
    alone scores 0.831 there. Not decided here; multi-view.none.hybrid is the unmeasured candidate if W-SOC matters later.
  - Whether the product ships an API embedding model by default is a product decision for the promotion brainstorm; bge-small stays
    the offline fallback.
Rejected:
  - #51 (b) keep operation.terse.long.hybrid.off: overrides a rule fixed before the run, on a workload (W-SOC) the rule does not read.
  - #51 (c) a multi-view.none.hybrid follow-up card now: not needed for P3, whose tasks are W-GURU and W-BIG.
  - #52 nomic-embed-text-v1.5: -1.3 points against bge-small on W-BIG pooled, ahead on 1 of 3 specifications; dominated by bge-small
    on the lead cell.
  - #52 bge-small stays: 16.2 points below 3-large on W-BIG pooled (interval [+11.5, +21.0]).

Edit: `json-rag -> jsonrag for consistency`
