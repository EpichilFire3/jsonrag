# P0-embed-screen: does the embedding model change which chunk unit wins?

Phase 0, November 2026. Record: [`experiments/phase_0/P0-embed-screen/`](../../experiments/phase_0/P0-embed-screen/)
(verdict in `verdict.md`, the Gate 2 decision in `DECISION.md`; `PROVENANCE.md` lists a sha256 for each of the other 34
files, not for `DECISION.md`).

## Question

Retrieval over an API description starts by cutting it into units: one fixed 512-token window, one operation, or one leaf
value. Phase 1 would have to tune that choice for one embedding model. If different models disagreed on which unit wins,
the tuning would not carry over. So: does the winning unit depend on the embedding model?

## Design

Four embedding models, each scoring the three units on two workloads: bge-small-en-v1.5 (control), nomic-embed-text-v1.5
(long context), jina-embeddings-v2-base-code (code aware) and OpenAI's text-embedding-3-large (frontier). W-GURU is 500
queries over openly licensed API descriptions; W-REST is 157 queries over the Spotify and TMDB descriptions, whose
text was cut into pieces and embedded locally by the three open models and, for text-embedding-3-large, through a
hosted service (OpenRouter, routed to OpenAI) with data collection turned off. Measure: recall@10, with a paired
bootstrap interval. The rule, fixed before the run: the result is stable when no model flips the order of two units by
more than 3 points.

## Result

Every model ranks operation above window-512 above leaf on both workloads (Kendall tau 1.0 between every pair of
models), so the rule calls it stable.

| model | W-GURU: window / operation / leaf | W-REST: window / operation / leaf |
|---|---|---|
| bge-small (control) | 0.963 / 0.965 / 0.924 | 0.594 / 0.619 / 0.438 |
| nomic | 0.953 / 0.963 / 0.902 | 0.535 / 0.631 / 0.505 |
| jina-code | 0.956 / 0.965 / 0.899 | 0.540 / 0.546 / 0.468 |
| text-embedding-3-large | 0.974 / 0.992 / 0.957 | 0.613 / 0.734 / 0.484 |

One caveat is in the record: the order of window-512 and leaf depends on the metric. The card names no key, and the harness fixed recall@10
before any data existed. Ordered by MRR, the order changes on both workloads. On W-GURU the long-context and frontier models rank leaf above window-512, and the
control and the code-aware model do not. On W-REST the code-aware and frontier models rank window-512 above leaf, and the control
and the long-context model do not (the control's gap is 0.001). Beyond the 3-point margin, window-512 and leaf flip on W-REST
(long-context by -7.1 MRR points, frontier by +5.6), and under that reading the rule would call the result unstable and carry
text-embedding-3-large as well. Operation is first under every model, both metrics and both workloads. bge-small truncates 67 percent of W-GURU
operation units at 512 tokens yet matches the long-context model on them. W-GURU recall@10 sits near its ceiling
(0.90 to 0.99), which can hide a difference. Cost: USD 0.63 and 0.3 hours of Kaggle GPU.

## What it changed

Phase 1 carried one embedding model, bge-small-en-v1.5, with text-embedding-3-large as the re-check on the final
configuration. That re-check is what later reordered phase 1's winner (see [P1-retrieval](p1-retrieval.md)). The
operation as the unit retrieval ranks, which the product keeps as an OpenAPI document's primary unit type, was confirmed
here before phase 1 spent its larger budget.
