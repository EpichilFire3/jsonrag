# P1-retrieval: which unit, text, retriever and filter retrieve best from an API description?

Phase 1, November 2026. Record: [`experiments/phase_1/P1-retrieval/`](../../experiments/phase_1/P1-retrieval/) (the
verdict is `VERDICT.md`, the Gate 2 ruling is in `VERDICT-SUPPLEMENT.md`, the run's settings in `card.toml`). The
follow-up it triggered is [P1-embed-followup](p1-embed-followup.md).

W-GURU, W-BIG, W-REST and W-SOC are document sets of the evaluation corpus (70 public API descriptions; Stripe, GitHub and Kubernetes; Spotify and TMDB; 275 small service descriptions), defined under Workload in the [glossary](../CONTEXT.md).

## Question

A retriever over an OpenAPI description makes five choices: what a retrievable unit is (a leaf value, an operation,
an operation with its component schemas, a 512-token window, or LangChain's recursive JSON splitter as the schema-blind
baseline), what text is embedded for it, whether a breadcrumb of its location is added, which retriever ranks it (dense,
BM25 with two tokenizers, or hybrid), and whether queries are narrowed by structured filters first. Which combination
retrieves the right operations best, and which choices do not matter?

## Design

A recorded run of a grid of 157 cells on the W-GURU decision set (600 queries), scored by recall@10 with a margin of 3
points, with the embedding model bge-small-en-v1.5. A decision rule fixed in advance carried the leading cells, which
were then confirmed on W-REST and W-SOC (workloads written by other authors) and re-checked under text-embedding-3-large.
Two fitted analysis models, A and B, put an effect and an interval on each factor. Cells whose filter lost a gold
operation in more than 2 percent of decision-set queries were disqualified. Logged spend: USD 0.67.

## Result

The rule carried `operation.terse.long.hybrid.off` (recall@10 0.877) and `operation.multi-view.none.dense.off` (0.904).
Effects against the reference, in recall points, from model A:

- Unit: operation +13.3 and operation with components +13.4 against recursive-json; leaf -9.8; 512-token windows +0.5,
  inside the margin.
- Retriever: BM25 alone is 12.6 points below dense (7.1 with the identifier-aware tokenizer); hybrid against dense is
  +0.3, inside the margin.
- Breadcrumb: -0.5, inside the margin; on W-REST the carried lead with a long breadcrumb scores 0.594 against 0.661 without.
- Filter: -5.9 points when on (model B: -4.4); the filtered cells lost a gold operation in 7.3 to 8.8 percent of queries
  against the 2 percent line.

Both carried cells beat or tied the baseline and the plain operation cell on W-REST and W-SOC. Under
text-embedding-3-large the lead lost to `operation.full.none.dense.off` on W-GURU (0.917 against 0.962) while the second
cell held (0.965): the best text depends on the embedding model.

## What it changed

The product's retrievable unit for OpenAPI is the operation, not a chunk, and the embedded text of an operation follows
the experiment's multi-view builder (the product's `views.py` copies its strings so that cached vectors keep matching).
The filter was dropped from the MVP by the Gate 2 ruling of 2026-11-19. The same ruling sent the embedded-text
factor to a second embedding model, which is the follow-up.
