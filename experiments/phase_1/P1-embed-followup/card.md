# Experiment: Does the embedded-text lead survive a second embedding model, and should the embedding model change for large specifications?

Slug: P1-embed-followup
Mode: implementation (the arms are embedding models; the retrieval cells are held to a fixed list)
Caller: user; GitHub issues #51 (PRB-18) and #52 (PRB-19), both under epic #23 (P1-retrieval build)
Drafted: 2026-11-27

## Question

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

## What varies

The embedding model (environment factor M) behind P1's dense and hybrid retrievers. The seam is the `Embedder` the P1
package passes to `p1_retrieval.measures.answer(cell, scope, queries, embedder)`; the embedder protocol and the
embedding cache are in `src/jsonrag/` (`embedding_cache.py`: cache keyed on model, revision, input mode and the
sha256 of the text, stored under `~/.cache/jsonrag/embeddings/<model>/<revision>/`). Cells, scopes, corpus loading and
scoring are P1's, in `experiments/phase_1/P1-retrieval/src/p1_retrieval/` (`run.py` shows how the recorded run built
corpus, scopes and cells; `contracts.py` holds `Cell`; `texts.py` the E and H text builders; `retrievers.py` the
retrievers). Import them from the main repo read-only; build the harness in this subrepo.

## Arms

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

## Cells (fixed; not a cross)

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

## Workloads and routing

- W-GURU decision set: 600 queries over 3,693 operation units (open). Kaggle.
- W-SOC: 550 queries, 2,750 units (open). Kaggle.
- W-BIG: 300 queries, 100 each for Stripe, GitHub and Kubernetes, 3,056 units (open). Kaggle.
- W-REST: 157 queries, 94 units. RESTRICTED (Spotify, TMDB): never uploaded to Kaggle. Embedded locally on this
  machine's CPU (small: about 600 texts), run in parallel with the Kaggle job; to OpenRouter only under "deny".

Matrix: control and nomic on all 7 cells x 4 workloads; naive on all 4 workloads; 3-large on all 7 cells on W-BIG
plus cached W-GURU rows for cells 1 and 7.

## Compute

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

## Held fixed

P1's corpus, query sets, gold labels, scopes, text builders, retrievers, hybrid fusion, k = 10 and scoring, as of the
main repo commit the harness imports (record it). Same cells for every model. Temperature and LLMs do not apply: no
LLM call anywhere.

## Measured

Performance: recall@10 per cell, model and workload, and per W-BIG specification; MRR@10 as a secondary column. Higher
is better. recall@10 decides because the #51 rule and the P1 margin are stated in it.
Support: pinned model revisions; for 3-large, OpenRouter routing under "deny" and the usage cost per call.
Complexity: none relevant to the decision (no product code changes); report the harness size.
Feel, judged, tiebreak only: maintainability of a model switch for the product (local versus API dependency).
Also: embedding wall-clock per route, tokens embedded per model, USD spent.

## Correctness

- Reproduction gate: before any new number counts, the harness re-scores from the cache the cells P1 recorded and
  matches P1's recorded recall@10 exactly: under bge-small, `operation.terse.long.hybrid.off` 0.877 on W-GURU, 0.594
  on W-REST, 0.777 on W-SOC, and `operation.terse.none.hybrid.off` 0.661 on W-REST and 0.788 on W-SOC; under 3-large,
  W-GURU 0.917 / 0.965 / 0.962 / 0.970 and W-REST 0.709 / 0.713 / 0.734 / 0.728 for terse.long.hybrid,
  multi-view.none.dense, full.none.dense and full.long.dense (P1 results/VERDICT.md and summaries.jsonl). A mismatch
  stops the run and is reported.
- The Kaggle equivalence check above.
- Truncation: report the share of texts truncated per model and workload (`flag_truncated`).

## Hypothesis

nomic narrows bge-small's W-BIG gap, because its 8192-token input sees whole large operations that bge-small's
512-token input truncates. The E x M interaction holds under nomic for the terse level (longer-input models gain more
from full text), so #51's rule passes the lead to multi-view. 3-large stays best on W-BIG, but by less than 3 points
over nomic.

## Decision rule

#51 (fixed before Gate 1, approved by the user 2026-11-19, quoted from the issue):
- When `operation.terse.long.hybrid.off` still loses to the best E = full cell (cell 5 or 6) by more than the 3-point
  margin of recall@10 under nomic on W-GURU or W-REST, then `operation.multi-view.none.dense.off` takes the lead;
  otherwise the lead stands.
- For each E level (terse, descriptive, full, multi-view) state whether the E x M interaction holds under nomic: it
  holds when that level's recall@10 difference from the best E = full cell under nomic differs from the same
  difference under bge-small by more than 3 points, in the direction 3-large showed.
- Report cell 2 (fallback form) beside cell 1 on W-GURU, W-REST and W-SOC, under bge-small and nomic.

#52 (on the lead cell #51's rule selects; the other cells reported):
- A candidate (nomic or 3-large) replaces bge-small for P3 when all hold: it beats bge-small by more than 3 points of
  recall@10 on W-BIG pooled; it beats bge-small on at least 2 of the 3 W-BIG specifications; and it loses no more than
  3 points against bge-small on the W-GURU decision set.
- Among candidates that pass, the local model (nomic) is preferred; 3-large wins only if it beats nomic by more than
  3 points of recall@10 on W-BIG pooled.
- One model for every specification: no routing by specification size.
- If no candidate passes, bge-small stays for P3.
- Paired bootstrap 95% intervals over queries (10,000 resamples, fixed seed) are reported for every contrast the rules
  use; the rules act on the point estimates and the stated margin, as P1's did.

## Budget

Hard spend cap: USD 3.00 for the whole card (3-large via OpenRouter is the only paid call). Kaggle GPU quota: under 2
hours. Wall clock: the dry run must project at most 12 hours and at most USD 3.00; the expected run is about 30 to 60
minutes of embedding plus build and analysis. If the projection exceeds either limit, stop before the run and report
it. Fix attempts per failing step: 1.

## Approval

The user approved this card, its decisions D1 to D6 and the run going ahead without a separate Gate 1 stop when the
dry-run projection is within the budget above:
- "i'll go w your recs for all except d5" (D1 nomic as the second model; D2 bge-small, nomic and 3-large on W-BIG;
  D3 the #52 rule above; D4 the 7 cells; D6 USD 3.00 cap, run proceeds when the projection is within cap and 12 h).
  Transcript ~/.claude/projects/-home-sahil-projects-jsonrag/70a55b55-f44a-4eb9-ab2f-800a38cf84e0.jsonl, line 379.
- "d5b, do everything on kaggle. get this done" (D5 Kaggle GPU for every open workload). Same transcript, line 405.
  Restricted W-REST still never goes to Kaggle (repo rule), so it stays local.

## Out of bounds

No edits to the main repo or its git history; the subrepo is the only write target besides new entries in the shared
embedding cache. No LLM call. No paid call except 3-large embeddings on texts not already cached, under "deny", within
the cap. No W-REST or W-PM text on Kaggle. No deletion of cache entries. No test-suite runs. Secrets are read from
keys.env into process environments only and never written to the subrepo. The subrepo is kept after Gate 2 (this repo
keeps experiment subrepos).

Edit: `json-rag -> jsonrag for consistency`
