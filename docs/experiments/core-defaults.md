# Core defaults: the embedding model and the hybrid weight

Four experiments on 2026-12-02, run on the author's laptop (6 cores, 12 GB, no GPU for the timings). They have no record under
`experiments/`; their working notes are not published, so this page is their record. Each figure comes from the experiment's
verdict.

## Question

Which embedding model should a retriever run by default on the local CPU, and how should the `hybrid` ranking weigh its two
halves: the dense ranking, which orders units by embedding similarity (by meaning), and the bm25-ident ranking, which orders
them by shared keywords and identifiers? The [glossary](../CONTEXT.md) defines the terms.

The measure is recall@10: the share of a query's gold units found in the top 10. The document sets are W-GURU (70 public API
descriptions, 600 queries), W-BIG (Stripe, GitHub and Kubernetes, 300 queries), W-SOC (275 small service descriptions, 550
queries) and W-REST (Spotify and TMDB, 157 queries). W-REST is restricted data: it is scored only locally and never decides.
Intervals are 95 percent, paired bootstrap over queries. The scores are deterministic, so the only uncertainty is the sample
of queries.

## The embedding model

The options were bge-small (the model in use, the control), bge-base, gte-modernbert-base and snowflake-arctic-embed-m-v2.0, each
at a pinned revision. The rule was fixed before the run. A candidate replaces bge-small only if all four hold: W-BIG recall at
least 3 points higher with the interval above 0; ahead on at least 2 of the 3 W-BIG specifications; W-GURU no more than 3
points lower; and a projected cold build of the GitHub description of at most 10 minutes, at 4 threads.

| model | W-BIG | W-GURU | W-SOC | projected build | model file |
|---|---|---|---|---|---|
| bge-small (control) | 0.652 | 0.904 | 0.691 | 765 s | 133 MB |
| bge-base | 0.722 (+7.0, interval +3.2 to +10.8) | 0.929 | 0.708 | 924 s | 436 MB |
| gte-modernbert-base | 0.723 (+7.2) | 0.941 | 0.762 | 1,626 s | 596 MB |
| snowflake-arctic-embed-m-v2.0 | 0.758 (+10.7, +6.5 to +15.0) | 0.955 | 0.692 | 1,884 s | 1,226 MB |

All three candidates met the three quality tests and all three missed the 10 minute limit. So did bge-small, at 765 s, so the
limit separated nothing. The verdict was inconclusive, and the rule as written left bge-small in place. Two cautions come
with the numbers. Bge-base ran with its model card's query instruction and bge-small without a prefix, so the gain mixes the
model's size with the instruction. The timings are three runs per arm on one specification at 4 threads on a shared machine, so
the ratios (1.21, 2.12 and 2.46 times the control's build) are the part to trust, not the seconds.

The owner chose bge-base on 2026-12-02, at the ruling after the verdict ([Gate 2](../CONTEXT.md)). The arctic model was too
large and slow for its extra 3.6 points of W-BIG over bge-base, and gte-modernbert matched bge-base on W-BIG at 2.12 times the build.
This was the first departure from the rule. The owner also raised the build limit from 10 to 15 minutes. Bge-base's projection,
924 s, is 15.4 minutes, 24 s over the new limit as measured; it was not rerun against it.

## The hybrid ranking

The first experiment used bge-small. The rule: a hybrid replaces dense-only ranking only if W-SOC recall is at least 3 points
higher with the interval above 0, W-GURU and W-BIG are each no more than 1 point lower, and ranking takes at most 250 ms.

| ranking | W-SOC | W-GURU | W-BIG |
|---|---|---|---|
| dense only | 0.691 | 0.904 | 0.652 |
| bm25-ident only | 0.831 | 0.645 | 0.423 |
| hybrid, equal weight | 0.806 (+11.5, +10.2 to +12.8) | 0.904 (0.0) | 0.642 (-1.0, -4.5 to +2.5) |

The equal-weight hybrid passed, with W-BIG exactly on the guard: 3 queries of 300, passing because "no more than 1 point" was read
as inclusive. It ranked in 6.9 ms against 2.2 ms. A variant that built the two rankings from different texts failed both
guards (W-GURU -2.1, W-BIG -8.5). The ruling after the verdict made the hybrid the default.

Switching the model to bge-base called for the same test again. The owner had already ruled that the hybrid stays, so the rerun
was for the record only, and it failed: against dense-only on bge-base (W-SOC 0.708, W-GURU 0.929, W-BIG 0.722), the equal-weight
hybrid scored W-SOC 0.812 (+10.4), W-GURU 0.908 (-2.2, interval -4.3 to -0.2) and W-BIG 0.668 (-5.3, -9.3 to -1.3). Both
guards failed, with intervals wholly below 0, and the rule's outcome was dense-only. This was the second departure from the rule: the
owner kept the hybrid. A fourth experiment then looked for a weight that kept its gain without the losses.

## The weight

The fourth experiment swept the weight on the dense ranking from 0 to 1 in 30 points, for weighted reciprocal rank fusion and
for a convex mix of normalised scores, and tried 60 rules that pick the weight per query from features such as query length.
The rule: acceptable when W-SOC is at least 3 points above dense-only with the interval above 0 and W-GURU and W-BIG are each no more than 1 point below dense-only; among the acceptable, the best W-SOC wins; convex mixing and a per-query rule need a lead of more
than 1 point to be preferred. W-REST was held back to confirm.

| dense weight | W-SOC | W-GURU | W-BIG | acceptable |
|---|---|---|---|---|
| 1.0 (dense only) | 0.708 | 0.929 | 0.722 | |
| 0.50 (equal) | 0.812 (+10.4) | 0.908 (-2.2) | 0.668 (-5.3) | no |
| 0.65 | 0.780 (+7.2) | 0.925 (-0.4) | 0.692 (-3.0) | no, W-BIG |
| 0.70 | 0.765 (+5.7) | 0.925 (-0.4) | 0.720 (-0.2) | yes |
| 0.75 | 0.755 (+4.7, +3.8 to +5.6) | 0.927 (-0.3) | 0.728 (+0.7) | yes |
| 0.80 | 0.746 (+3.9) | 0.928 (-0.1) | 0.737 (+1.5) | yes |
| 0.85 | 0.736 (+2.8) | 0.932 (+0.3) | 0.740 (+1.8) | no, W-SOC |

Weights 0.70 to 0.80 were acceptable, as were convex mixes at 0.80 to 0.90. The best convex mix was 0.0003 below the best
weighted fusion, short of the 1 point needed. No per-query rule beat the fixed weight by 1 point when tested on workloads it
was not fitted on: the best was 0.07 points above it. Weight 0.70 had the best W-SOC, but the next step down fails on W-BIG, so
it sits on an edge. The experiment recommended 0.75, the middle of the acceptable run, and the owner chose it. On W-REST it
gains 4.1 points over dense-only (+1.6 to +6.8). It costs about 7 ms more per query to rank (9.8 ms against 2.8 ms) and
needs the bm25s package.

## What it changed

`default_embedder()` in [`local_embedder.py`](../../src/jsonrag/local_embedder.py) is bge-base at its pinned revision, with its
query instruction on queries. `hybrid` ranking is the default, and its dense weight is 0.75
([`matching.py`](../../src/jsonrag/matching.py)). The retriever accepts 0.5 as well, which gives the equal-weight fusion that
the earlier experiments measured. Experiments recorded before 2026-12-02 used bge-small, and its constants are kept so that
they can be rerun.
