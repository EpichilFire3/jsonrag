# Decision: P0-embed-screen (Gate 2, 2026-11-09)

Chose: carry bge-small-en-v1.5 only into phase 1; text-embedding-3-large re-checks the final phase 1
configuration.
Why: took the recommendation. Ordered by recall@10, the order key the harness used since run 1, all
four models rank operation > window-512 > leaf on both workloads (Kendall tau 1.0, no sign flip
beyond the 3-point margin). Under MRR, window-512 versus leaf flips on W-REST (long-context -7.1,
frontier +5.6), but operation is first under every model, both metrics and both workloads, so the
flip only reorders two losing units and changes no phase 1 decision.
Rejected:
  - bge-small + text-embedding-3-large (the MRR reading). No phase 1 decision changes; about USD 2-4
    of frontier embeddings for phase 1.
  - bge-small + nomic-embed-text-v1.5 (the most divergent open model under MRR). Same reason.
Notes:
  - The card measured recall@10 and MRR without saying which orders the partitions; recall@10 is
    pinned as the order key, as run (card addendum in experiments.md).
  - W-GURU recall@10 sits near its ceiling (0.90-0.99; 300 of 500 queries search documents with 10
    or fewer operations), which can hide a flip but not create one.
  - bge-small truncates 67 percent of W-GURU operation units at 512 tokens yet matches the
    long-context model on them; the truncation hypothesis is not supported.
  - Spend USD 0.629 (text-embedding-3-large, 4.84M tokens, all routed to OpenAI under deny). Kaggle
    0.3 h of GPU quota. The first two runs (rejected, then blocked on Kaggle phone verification) are
    in this repo's history.
