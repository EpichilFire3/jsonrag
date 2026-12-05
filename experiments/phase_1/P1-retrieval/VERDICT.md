# VERDICT: P1-retrieval

Recorded run at commit `de4f17d3a7585993b2868639b9f82bfead41fb01`, manifest status complete. Models: BAAI/bge-small-en-v1.5 at 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a, openai/text-embedding-3-large at openrouter-api. Written from the run's per-cell summaries, analysis output and manifest; the user rules on it at Gate 2. The margin is 3 points of recall@10. A cell is named P.E.H.R.F, E left out where it does not apply.

## Decision rule on the grid (W-GURU decision set, 157 cells)

Carried: `operation.terse.long.hybrid.off` (rank 1), `operation.multi-view.none.dense.off` (rank 2).
Best cell with E = full (dense retrieval, F = off): `operation.full.none.dense.off`.
Best cell with H = long (dense retrieval, F = off): `operation.full.long.dense.off`.
Short-breadcrumb conditional: fires for `leaf.short.bm25-default.off`, `leaf.short.bm25-ident.off`, `leaf.short.bm25-ident.on`.

### Eligible cells within the margin of the best recall@10, in the rule's order

| rank | cell | recall@10 | recall@10 per 1k tokens | human recall@5 | indexes |
|---|---|---|---|---|---|
| 1 | `operation.terse.long.hybrid.off` | 0.877 | 0.218 | 0.572 | 2 |
| 2 | `operation.multi-view.none.dense.off` | 0.904 | 0.210 | 0.703 | 1 |
| 3 | `operation.full.none.dense.off` | 0.887 | 0.210 | 0.685 | 1 |
| 4 | `operation+component.full.none.dense.off` | 0.886 | 0.204 | 0.677 | 1 |
| 5 | `operation.full.long.dense.off` | 0.887 | 0.203 | 0.710 | 1 |
| 6 | `operation+component.descriptive.none.dense.off` | 0.898 | 0.203 | 0.662 | 1 |
| 7 | `operation+component.descriptive.long.dense.off` | 0.903 | 0.202 | 0.690 | 1 |
| 8 | `operation.descriptive.none.dense.off` | 0.891 | 0.201 | 0.720 | 1 |
| 9 | `operation+component.descriptive.none.hybrid.off` | 0.899 | 0.201 | 0.648 | 2 |
| 10 | `operation.descriptive.long.dense.off` | 0.900 | 0.201 | 0.695 | 1 |
| 11 | `operation.multi-view.long.dense.off` | 0.891 | 0.201 | 0.710 | 1 |
| 12 | `operation+component.multi-view.long.dense.off` | 0.904 | 0.201 | 0.680 | 1 |
| 13 | `operation+component.multi-view.none.dense.off` | 0.891 | 0.200 | 0.672 | 1 |
| 14 | `operation+component.descriptive.long.hybrid.off` | 0.896 | 0.199 | 0.645 | 2 |
| 15 | `operation+component.full.long.dense.off` | 0.892 | 0.199 | 0.642 | 1 |
| 16 | `operation.descriptive.none.hybrid.off` | 0.887 | 0.198 | 0.648 | 2 |
| 17 | `operation.descriptive.long.hybrid.off` | 0.889 | 0.197 | 0.640 | 2 |
| 18 | `operation.multi-view.none.hybrid.off` | 0.904 | 0.194 | 0.663 | 2 |
| 19 | `operation+component.multi-view.long.hybrid.off` | 0.889 | 0.191 | 0.645 | 2 |
| 20 | `operation+component.multi-view.none.hybrid.off` | 0.883 | 0.191 | 0.647 | 2 |
| 21 | `operation.multi-view.long.hybrid.off` | 0.898 | 0.189 | 0.675 | 2 |
| 22 | `operation+component.full.none.hybrid.off` | 0.874 | 0.189 | 0.623 | 2 |
| 23 | `operation.full.none.hybrid.off` | 0.890 | 0.189 | 0.647 | 2 |
| 24 | `operation.full.long.hybrid.off` | 0.888 | 0.187 | 0.648 | 2 |

### Disqualified cells

They stay in the summaries and in every table below.

| cell | reasons |
|---|---|
| `window-512.none.bm25-ident.on` | filter false-negative rate 7.3% above 2% |
| `window-512.none.dense.on` | filter false-negative rate 7.3% above 2% |
| `window-512.none.hybrid.on` | filter false-negative rate 7.3% above 2% |
| `window-512.long.bm25-ident.on` | filter false-negative rate 7.3% above 2% |
| `window-512.long.dense.on` | filter false-negative rate 7.3% above 2% |
| `window-512.long.hybrid.on` | filter false-negative rate 7.3% above 2% |
| `recursive-json.none.bm25-ident.on` | filter false-negative rate 8.5% above 2% |
| `recursive-json.none.dense.on` | filter false-negative rate 8.5% above 2% |
| `recursive-json.none.hybrid.on` | filter false-negative rate 8.5% above 2% |
| `recursive-json.long.bm25-ident.on` | filter false-negative rate 8.5% above 2% |
| `recursive-json.long.dense.on` | filter false-negative rate 8.5% above 2% |
| `recursive-json.long.hybrid.on` | filter false-negative rate 8.5% above 2% |
| `leaf.none.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `leaf.none.dense.on` | filter false-negative rate 8.8% above 2% |
| `leaf.none.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `leaf.long.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `leaf.long.dense.on` | filter false-negative rate 8.8% above 2% |
| `leaf.long.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation.terse.none.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation.terse.none.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation.terse.none.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation.terse.long.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation.terse.long.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation.terse.long.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation.descriptive.none.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation.descriptive.none.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation.descriptive.none.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation.descriptive.long.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation.descriptive.long.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation.descriptive.long.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation.full.none.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation.full.none.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation.full.none.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation.full.long.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation.full.long.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation.full.long.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation.multi-view.none.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation.multi-view.none.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation.multi-view.none.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation.multi-view.long.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation.multi-view.long.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation.multi-view.long.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.terse.none.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.terse.none.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.terse.none.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.terse.long.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.terse.long.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.terse.long.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.descriptive.none.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.descriptive.none.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.descriptive.none.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.descriptive.long.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.descriptive.long.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.descriptive.long.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.full.none.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.full.none.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.full.none.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.full.long.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.full.long.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.full.long.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.multi-view.none.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.multi-view.none.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.multi-view.none.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.multi-view.long.bm25-ident.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.multi-view.long.dense.on` | filter false-negative rate 8.8% above 2% |
| `operation+component.multi-view.long.hybrid.on` | filter false-negative rate 8.8% above 2% |
| `leaf.short.bm25-ident.on` | filter false-negative rate 8.8% above 2% |

### Every grid cell on the decision set

| cell | queries | recall@5 | recall@10 | recall@20 | MRR | injected tokens | per 1k | human recall@5 | p50 ms | p95 ms | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `leaf.long.bm25-default.off` | 600 | 0.424 | 0.530 | 0.631 | 0.346 | 509 | 1.040 | 0.225 | 2.3 | 14.7 | outside the margin |
| `leaf.long.bm25-ident.off` | 600 | 0.421 | 0.531 | 0.652 | 0.350 | 466 | 1.138 | 0.213 | 2.4 | 15.2 | outside the margin |
| `leaf.long.bm25-ident.on` | 600 | 0.393 | 0.497 | 0.604 | 0.324 | 460 | 1.082 | 0.188 | 2.2 | 11.8 | disqualified |
| `leaf.long.dense.off` | 600 | 0.600 | 0.677 | 0.748 | 0.502 | 399 | 1.697 | 0.397 | 59.9 | 120.1 | outside the margin |
| `leaf.long.dense.on` | 600 | 0.556 | 0.631 | 0.694 | 0.463 | 394 | 1.600 | 0.350 | 70.9 | 120.0 | disqualified |
| `leaf.long.hybrid.off` | 600 | 0.584 | 0.670 | 0.747 | 0.478 | 447 | 1.499 | 0.390 | 89.2 | 211.1 | outside the margin |
| `leaf.long.hybrid.on` | 600 | 0.547 | 0.625 | 0.689 | 0.442 | 442 | 1.414 | 0.357 | 84.0 | 186.4 | disqualified |
| `leaf.none.bm25-default.off` | 600 | 0.463 | 0.565 | 0.667 | 0.356 | 426 | 1.326 | 0.260 | 2.3 | 13.3 | outside the margin |
| `leaf.none.bm25-ident.off` | 600 | 0.456 | 0.581 | 0.687 | 0.366 | 405 | 1.433 | 0.243 | 2.3 | 14.6 | outside the margin |
| `leaf.none.bm25-ident.on` | 600 | 0.419 | 0.532 | 0.632 | 0.335 | 398 | 1.335 | 0.207 | 2.1 | 11.2 | disqualified |
| `leaf.none.dense.off` | 600 | 0.597 | 0.703 | 0.760 | 0.504 | 431 | 1.631 | 0.387 | 69.9 | 120.1 | outside the margin |
| `leaf.none.dense.on` | 600 | 0.563 | 0.660 | 0.713 | 0.472 | 428 | 1.543 | 0.357 | 77.6 | 126.3 | disqualified |
| `leaf.none.hybrid.off` | 600 | 0.611 | 0.698 | 0.763 | 0.504 | 431 | 1.620 | 0.412 | 89.6 | 205.7 | outside the margin |
| `leaf.none.hybrid.on` | 600 | 0.571 | 0.644 | 0.705 | 0.467 | 430 | 1.497 | 0.373 | 90.2 | 185.1 | disqualified |
| `leaf.short.bm25-default.off` | 600 | 0.416 | 0.534 | 0.633 | 0.335 | 446 | 1.198 | 0.198 | 2.1 | 12.5 | outside the margin |
| `leaf.short.bm25-ident.off` | 600 | 0.446 | 0.569 | 0.675 | 0.357 | 426 | 1.336 | 0.208 | 2.3 | 14.5 | outside the margin |
| `leaf.short.bm25-ident.on` | 600 | 0.413 | 0.524 | 0.620 | 0.329 | 419 | 1.250 | 0.178 | 2.1 | 11.3 | disqualified |
| `operation+component.descriptive.long.bm25-default.off` | 600 | 0.672 | 0.786 | 0.863 | 0.550 | 4541 | 0.173 | 0.462 | 0.5 | 1.5 | outside the margin |
| `operation+component.descriptive.long.bm25-ident.off` | 600 | 0.733 | 0.826 | 0.903 | 0.603 | 4510 | 0.183 | 0.540 | 0.5 | 1.1 | outside the margin |
| `operation+component.descriptive.long.bm25-ident.on` | 600 | 0.688 | 0.769 | 0.834 | 0.566 | 4078 | 0.189 | 0.492 | 0.4 | 1.1 | disqualified |
| `operation+component.descriptive.long.dense.off` | 600 | 0.824 | 0.903 | 0.950 | 0.710 | 4466 | 0.202 | 0.690 | 11.7 | 15.9 | eligible |
| `operation+component.descriptive.long.dense.on` | 600 | 0.764 | 0.833 | 0.869 | 0.665 | 4036 | 0.206 | 0.615 | 11.9 | 15.1 | disqualified |
| `operation+component.descriptive.long.hybrid.off` | 600 | 0.804 | 0.896 | 0.946 | 0.702 | 4491 | 0.199 | 0.645 | 13.4 | 19.9 | eligible |
| `operation+component.descriptive.long.hybrid.on` | 600 | 0.746 | 0.823 | 0.868 | 0.653 | 4071 | 0.202 | 0.575 | 13.3 | 20.3 | disqualified |
| `operation+component.descriptive.none.bm25-default.off` | 600 | 0.672 | 0.788 | 0.865 | 0.553 | 4489 | 0.176 | 0.460 | 0.5 | 1.5 | outside the margin |
| `operation+component.descriptive.none.bm25-ident.off` | 600 | 0.723 | 0.829 | 0.900 | 0.597 | 4523 | 0.183 | 0.522 | 0.5 | 1.1 | outside the margin |
| `operation+component.descriptive.none.bm25-ident.on` | 600 | 0.679 | 0.772 | 0.831 | 0.563 | 4087 | 0.189 | 0.472 | 0.5 | 1.1 | disqualified |
| `operation+component.descriptive.none.dense.off` | 600 | 0.810 | 0.898 | 0.952 | 0.695 | 4434 | 0.203 | 0.662 | 11.9 | 16.7 | eligible |
| `operation+component.descriptive.none.dense.on` | 600 | 0.754 | 0.833 | 0.873 | 0.649 | 4009 | 0.208 | 0.590 | 12.0 | 16.2 | disqualified |
| `operation+component.descriptive.none.hybrid.off` | 600 | 0.807 | 0.899 | 0.944 | 0.697 | 4474 | 0.201 | 0.648 | 13.4 | 19.1 | eligible |
| `operation+component.descriptive.none.hybrid.on` | 600 | 0.745 | 0.828 | 0.867 | 0.647 | 4061 | 0.204 | 0.575 | 13.5 | 20.0 | disqualified |
| `operation+component.full.long.bm25-default.off` | 600 | 0.666 | 0.775 | 0.870 | 0.543 | 4911 | 0.158 | 0.462 | 0.5 | 1.4 | outside the margin |
| `operation+component.full.long.bm25-ident.off` | 600 | 0.713 | 0.818 | 0.903 | 0.591 | 4997 | 0.164 | 0.523 | 0.5 | 1.2 | outside the margin |
| `operation+component.full.long.bm25-ident.on` | 600 | 0.677 | 0.766 | 0.833 | 0.561 | 4526 | 0.169 | 0.482 | 0.4 | 1.2 | disqualified |
| `operation+component.full.long.dense.off` | 600 | 0.791 | 0.892 | 0.943 | 0.672 | 4485 | 0.199 | 0.642 | 12.1 | 17.8 | eligible |
| `operation+component.full.long.dense.on` | 600 | 0.748 | 0.827 | 0.870 | 0.635 | 4069 | 0.203 | 0.592 | 12.0 | 16.8 | disqualified |
| `operation+component.full.long.hybrid.off` | 600 | 0.782 | 0.870 | 0.933 | 0.676 | 4612 | 0.189 | 0.627 | 13.5 | 19.2 | outside the margin |
| `operation+component.full.long.hybrid.on` | 600 | 0.735 | 0.804 | 0.857 | 0.633 | 4171 | 0.193 | 0.570 | 13.3 | 19.0 | disqualified |
| `operation+component.full.none.bm25-default.off` | 600 | 0.657 | 0.778 | 0.866 | 0.535 | 4848 | 0.161 | 0.457 | 0.5 | 1.4 | outside the margin |
| `operation+component.full.none.bm25-ident.off` | 600 | 0.708 | 0.812 | 0.901 | 0.583 | 4908 | 0.165 | 0.518 | 0.5 | 1.2 | outside the margin |
| `operation+component.full.none.bm25-ident.on` | 600 | 0.672 | 0.758 | 0.830 | 0.555 | 4461 | 0.170 | 0.477 | 0.4 | 1.2 | disqualified |
| `operation+component.full.none.dense.off` | 600 | 0.808 | 0.886 | 0.939 | 0.683 | 4351 | 0.204 | 0.677 | 11.7 | 17.9 | eligible |
| `operation+component.full.none.dense.on` | 600 | 0.757 | 0.822 | 0.868 | 0.645 | 3967 | 0.207 | 0.610 | 12.0 | 17.0 | disqualified |
| `operation+component.full.none.hybrid.off` | 600 | 0.789 | 0.874 | 0.934 | 0.672 | 4622 | 0.189 | 0.623 | 13.4 | 20.8 | eligible |
| `operation+component.full.none.hybrid.on` | 600 | 0.735 | 0.808 | 0.855 | 0.630 | 4198 | 0.193 | 0.557 | 13.6 | 20.6 | disqualified |
| `operation+component.multi-view.long.bm25-default.off` | 600 | 0.682 | 0.787 | 0.873 | 0.562 | 4749 | 0.166 | 0.470 | 0.5 | 1.2 | outside the margin |
| `operation+component.multi-view.long.bm25-ident.off` | 600 | 0.730 | 0.820 | 0.904 | 0.596 | 4861 | 0.169 | 0.535 | 0.4 | 1.1 | outside the margin |
| `operation+component.multi-view.long.bm25-ident.on` | 600 | 0.689 | 0.767 | 0.835 | 0.565 | 4389 | 0.175 | 0.490 | 0.4 | 1.1 | disqualified |
| `operation+component.multi-view.long.dense.off` | 600 | 0.816 | 0.904 | 0.951 | 0.713 | 4506 | 0.201 | 0.680 | 12.3 | 79.4 | eligible |
| `operation+component.multi-view.long.dense.on` | 600 | 0.769 | 0.836 | 0.877 | 0.669 | 4073 | 0.205 | 0.623 | 12.6 | 79.3 | disqualified |
| `operation+component.multi-view.long.hybrid.off` | 600 | 0.796 | 0.889 | 0.943 | 0.696 | 4650 | 0.191 | 0.645 | 13.3 | 79.6 | eligible |
| `operation+component.multi-view.long.hybrid.on` | 600 | 0.741 | 0.817 | 0.864 | 0.651 | 4190 | 0.195 | 0.577 | 13.4 | 79.8 | disqualified |
| `operation+component.multi-view.none.bm25-default.off` | 600 | 0.690 | 0.792 | 0.874 | 0.565 | 4706 | 0.168 | 0.493 | 0.5 | 1.2 | outside the margin |
| `operation+component.multi-view.none.bm25-ident.off` | 600 | 0.723 | 0.825 | 0.908 | 0.596 | 4791 | 0.172 | 0.530 | 0.4 | 1.1 | outside the margin |
| `operation+component.multi-view.none.bm25-ident.on` | 600 | 0.682 | 0.770 | 0.838 | 0.562 | 4333 | 0.178 | 0.485 | 0.4 | 1.2 | disqualified |
| `operation+component.multi-view.none.dense.off` | 600 | 0.815 | 0.891 | 0.946 | 0.710 | 4452 | 0.200 | 0.672 | 12.9 | 79.5 | eligible |
| `operation+component.multi-view.none.dense.on` | 600 | 0.757 | 0.826 | 0.873 | 0.669 | 4029 | 0.205 | 0.600 | 12.7 | 79.2 | disqualified |
| `operation+component.multi-view.none.hybrid.off` | 600 | 0.800 | 0.883 | 0.943 | 0.700 | 4623 | 0.191 | 0.647 | 13.8 | 79.7 | eligible |
| `operation+component.multi-view.none.hybrid.on` | 600 | 0.745 | 0.812 | 0.863 | 0.653 | 4168 | 0.195 | 0.580 | 13.9 | 79.6 | disqualified |
| `operation+component.terse.long.bm25-default.off` | 600 | 0.564 | 0.682 | 0.800 | 0.436 | 4196 | 0.162 | 0.385 | 0.4 | 1.6 | outside the margin |
| `operation+component.terse.long.bm25-ident.off` | 600 | 0.673 | 0.770 | 0.846 | 0.531 | 4200 | 0.183 | 0.458 | 0.5 | 1.2 | outside the margin |
| `operation+component.terse.long.bm25-ident.on` | 600 | 0.621 | 0.708 | 0.778 | 0.497 | 3839 | 0.184 | 0.400 | 0.4 | 1.1 | disqualified |
| `operation+component.terse.long.dense.off` | 600 | 0.763 | 0.867 | 0.930 | 0.647 | 4316 | 0.201 | 0.605 | 12.0 | 19.5 | outside the margin |
| `operation+component.terse.long.dense.on` | 600 | 0.708 | 0.801 | 0.853 | 0.602 | 3928 | 0.204 | 0.537 | 12.1 | 18.1 | disqualified |
| `operation+component.terse.long.hybrid.off` | 600 | 0.736 | 0.864 | 0.922 | 0.614 | 4243 | 0.204 | 0.540 | 13.3 | 19.5 | outside the margin |
| `operation+component.terse.long.hybrid.on` | 600 | 0.679 | 0.794 | 0.847 | 0.574 | 3880 | 0.205 | 0.475 | 13.1 | 19.6 | disqualified |
| `operation+component.terse.none.bm25-default.off` | 600 | 0.569 | 0.686 | 0.802 | 0.446 | 4280 | 0.160 | 0.378 | 0.4 | 1.5 | outside the margin |
| `operation+component.terse.none.bm25-ident.off` | 600 | 0.674 | 0.769 | 0.851 | 0.551 | 4217 | 0.182 | 0.458 | 0.5 | 1.1 | outside the margin |
| `operation+component.terse.none.bm25-ident.on` | 600 | 0.620 | 0.708 | 0.782 | 0.513 | 3861 | 0.183 | 0.395 | 0.4 | 1.1 | disqualified |
| `operation+component.terse.none.dense.off` | 600 | 0.755 | 0.858 | 0.929 | 0.633 | 4226 | 0.203 | 0.593 | 11.8 | 16.7 | outside the margin |
| `operation+component.terse.none.dense.on` | 600 | 0.698 | 0.794 | 0.852 | 0.595 | 3846 | 0.207 | 0.522 | 12.0 | 16.6 | disqualified |
| `operation+component.terse.none.hybrid.off` | 600 | 0.757 | 0.853 | 0.917 | 0.627 | 4209 | 0.203 | 0.572 | 13.2 | 18.8 | outside the margin |
| `operation+component.terse.none.hybrid.on` | 600 | 0.700 | 0.781 | 0.841 | 0.583 | 3859 | 0.202 | 0.508 | 13.1 | 19.6 | disqualified |
| `operation.descriptive.long.bm25-default.off` | 600 | 0.703 | 0.785 | 0.855 | 0.550 | 4362 | 0.180 | 0.490 | 0.3 | 0.8 | outside the margin |
| `operation.descriptive.long.bm25-ident.off` | 600 | 0.738 | 0.815 | 0.891 | 0.591 | 4409 | 0.185 | 0.545 | 0.3 | 0.6 | outside the margin |
| `operation.descriptive.long.bm25-ident.on` | 600 | 0.687 | 0.753 | 0.820 | 0.555 | 4031 | 0.187 | 0.485 | 0.3 | 0.6 | disqualified |
| `operation.descriptive.long.dense.off` | 600 | 0.824 | 0.900 | 0.958 | 0.703 | 4481 | 0.201 | 0.695 | 11.5 | 19.6 | eligible |
| `operation.descriptive.long.dense.on` | 600 | 0.764 | 0.828 | 0.875 | 0.660 | 4054 | 0.204 | 0.620 | 11.7 | 16.5 | disqualified |
| `operation.descriptive.long.hybrid.off` | 600 | 0.803 | 0.889 | 0.941 | 0.686 | 4509 | 0.197 | 0.640 | 12.4 | 18.2 | eligible |
| `operation.descriptive.long.hybrid.on` | 600 | 0.743 | 0.820 | 0.865 | 0.641 | 4099 | 0.200 | 0.567 | 12.4 | 19.3 | disqualified |
| `operation.descriptive.none.bm25-default.off` | 600 | 0.703 | 0.787 | 0.853 | 0.550 | 4303 | 0.183 | 0.488 | 0.3 | 0.8 | outside the margin |
| `operation.descriptive.none.bm25-ident.off` | 600 | 0.732 | 0.818 | 0.886 | 0.587 | 4387 | 0.186 | 0.535 | 0.3 | 0.6 | outside the margin |
| `operation.descriptive.none.bm25-ident.on` | 600 | 0.681 | 0.756 | 0.815 | 0.553 | 4026 | 0.188 | 0.475 | 0.3 | 0.5 | disqualified |
| `operation.descriptive.none.dense.off` | 600 | 0.839 | 0.891 | 0.960 | 0.709 | 4427 | 0.201 | 0.720 | 11.8 | 19.3 | eligible |
| `operation.descriptive.none.dense.on` | 600 | 0.781 | 0.822 | 0.877 | 0.663 | 4027 | 0.204 | 0.645 | 11.8 | 18.3 | disqualified |
| `operation.descriptive.none.hybrid.off` | 600 | 0.801 | 0.887 | 0.937 | 0.683 | 4475 | 0.198 | 0.648 | 12.6 | 18.4 | eligible |
| `operation.descriptive.none.hybrid.on` | 600 | 0.739 | 0.817 | 0.861 | 0.640 | 4092 | 0.200 | 0.568 | 12.6 | 19.9 | disqualified |
| `operation.full.long.bm25-default.off` | 600 | 0.676 | 0.774 | 0.853 | 0.550 | 5102 | 0.152 | 0.468 | 0.3 | 0.7 | outside the margin |
| `operation.full.long.bm25-ident.off` | 600 | 0.718 | 0.819 | 0.892 | 0.582 | 5319 | 0.154 | 0.522 | 0.3 | 0.5 | outside the margin |
| `operation.full.long.bm25-ident.on` | 600 | 0.668 | 0.758 | 0.823 | 0.550 | 4802 | 0.158 | 0.463 | 0.3 | 0.5 | disqualified |
| `operation.full.long.dense.off` | 600 | 0.827 | 0.887 | 0.946 | 0.679 | 4368 | 0.203 | 0.710 | 11.3 | 15.6 | eligible |
| `operation.full.long.dense.on` | 600 | 0.777 | 0.823 | 0.872 | 0.642 | 3988 | 0.206 | 0.643 | 11.6 | 17.7 | disqualified |
| `operation.full.long.hybrid.off` | 600 | 0.800 | 0.888 | 0.944 | 0.672 | 4747 | 0.187 | 0.648 | 12.3 | 19.2 | eligible |
| `operation.full.long.hybrid.on` | 600 | 0.748 | 0.819 | 0.867 | 0.630 | 4314 | 0.190 | 0.582 | 12.1 | 18.6 | disqualified |
| `operation.full.none.bm25-default.off` | 600 | 0.686 | 0.781 | 0.853 | 0.539 | 5027 | 0.155 | 0.477 | 0.3 | 0.8 | outside the margin |
| `operation.full.none.bm25-ident.off` | 600 | 0.719 | 0.817 | 0.892 | 0.578 | 5296 | 0.154 | 0.525 | 0.3 | 0.5 | outside the margin |
| `operation.full.none.bm25-ident.on` | 600 | 0.667 | 0.756 | 0.823 | 0.548 | 4780 | 0.158 | 0.460 | 0.3 | 0.5 | disqualified |
| `operation.full.none.dense.off` | 600 | 0.810 | 0.887 | 0.952 | 0.689 | 4235 | 0.210 | 0.685 | 11.6 | 19.6 | eligible |
| `operation.full.none.dense.on` | 600 | 0.761 | 0.825 | 0.878 | 0.650 | 3877 | 0.213 | 0.618 | 11.7 | 17.2 | disqualified |
| `operation.full.none.hybrid.off` | 600 | 0.804 | 0.890 | 0.943 | 0.672 | 4711 | 0.189 | 0.647 | 12.3 | 18.1 | eligible |
| `operation.full.none.hybrid.on` | 600 | 0.750 | 0.820 | 0.866 | 0.632 | 4285 | 0.191 | 0.580 | 12.5 | 17.7 | disqualified |
| `operation.multi-view.long.bm25-default.off` | 600 | 0.702 | 0.787 | 0.861 | 0.553 | 4839 | 0.163 | 0.488 | 0.3 | 0.6 | outside the margin |
| `operation.multi-view.long.bm25-ident.off` | 600 | 0.737 | 0.830 | 0.896 | 0.591 | 4983 | 0.167 | 0.535 | 0.3 | 0.5 | outside the margin |
| `operation.multi-view.long.bm25-ident.on` | 600 | 0.686 | 0.768 | 0.825 | 0.557 | 4505 | 0.171 | 0.477 | 0.3 | 0.5 | disqualified |
| `operation.multi-view.long.dense.off` | 600 | 0.833 | 0.891 | 0.953 | 0.714 | 4436 | 0.201 | 0.710 | 11.4 | 16.0 | eligible |
| `operation.multi-view.long.dense.on` | 600 | 0.780 | 0.823 | 0.878 | 0.670 | 4031 | 0.204 | 0.637 | 11.6 | 18.6 | disqualified |
| `operation.multi-view.long.hybrid.off` | 600 | 0.818 | 0.898 | 0.946 | 0.685 | 4744 | 0.189 | 0.675 | 12.4 | 18.3 | eligible |
| `operation.multi-view.long.hybrid.on` | 600 | 0.762 | 0.826 | 0.868 | 0.641 | 4313 | 0.191 | 0.603 | 12.1 | 16.8 | disqualified |
| `operation.multi-view.none.bm25-default.off` | 600 | 0.711 | 0.789 | 0.859 | 0.558 | 4760 | 0.166 | 0.498 | 0.3 | 0.6 | outside the margin |
| `operation.multi-view.none.bm25-ident.off` | 600 | 0.740 | 0.833 | 0.899 | 0.585 | 4932 | 0.169 | 0.533 | 0.3 | 0.5 | outside the margin |
| `operation.multi-view.none.bm25-ident.on` | 600 | 0.687 | 0.769 | 0.827 | 0.551 | 4463 | 0.172 | 0.472 | 0.3 | 0.5 | disqualified |
| `operation.multi-view.none.dense.off` | 600 | 0.833 | 0.904 | 0.958 | 0.726 | 4308 | 0.210 | 0.703 | 11.4 | 15.4 | carried (2) |
| `operation.multi-view.none.dense.on` | 600 | 0.777 | 0.839 | 0.882 | 0.684 | 3918 | 0.214 | 0.635 | 11.6 | 16.4 | disqualified |
| `operation.multi-view.none.hybrid.off` | 600 | 0.817 | 0.904 | 0.951 | 0.701 | 4671 | 0.194 | 0.663 | 12.6 | 18.4 | eligible |
| `operation.multi-view.none.hybrid.on` | 600 | 0.757 | 0.832 | 0.872 | 0.657 | 4236 | 0.196 | 0.593 | 12.4 | 19.0 | disqualified |
| `operation.terse.long.bm25-default.off` | 600 | 0.543 | 0.645 | 0.781 | 0.431 | 4184 | 0.154 | 0.365 | 0.3 | 0.8 | outside the margin |
| `operation.terse.long.bm25-ident.off` | 600 | 0.677 | 0.776 | 0.846 | 0.524 | 3986 | 0.195 | 0.458 | 0.3 | 0.6 | outside the margin |
| `operation.terse.long.bm25-ident.on` | 600 | 0.623 | 0.714 | 0.778 | 0.486 | 3674 | 0.194 | 0.397 | 0.3 | 0.5 | disqualified |
| `operation.terse.long.dense.off` | 600 | 0.770 | 0.865 | 0.938 | 0.646 | 4101 | 0.211 | 0.628 | 11.8 | 17.9 | outside the margin |
| `operation.terse.long.dense.on` | 600 | 0.713 | 0.797 | 0.858 | 0.602 | 3744 | 0.213 | 0.557 | 11.8 | 18.1 | disqualified |
| `operation.terse.long.hybrid.off` | 600 | 0.759 | 0.877 | 0.934 | 0.632 | 4025 | 0.218 | 0.572 | 12.5 | 17.5 | carried (1) |
| `operation.terse.long.hybrid.on` | 600 | 0.703 | 0.807 | 0.858 | 0.592 | 3683 | 0.219 | 0.507 | 12.4 | 18.3 | disqualified |
| `operation.terse.none.bm25-default.off` | 600 | 0.543 | 0.647 | 0.777 | 0.439 | 4208 | 0.154 | 0.360 | 0.3 | 0.7 | outside the margin |
| `operation.terse.none.bm25-ident.off` | 600 | 0.679 | 0.773 | 0.844 | 0.541 | 3996 | 0.194 | 0.460 | 0.3 | 0.7 | outside the margin |
| `operation.terse.none.bm25-ident.on` | 600 | 0.621 | 0.712 | 0.775 | 0.499 | 3666 | 0.194 | 0.393 | 0.3 | 0.6 | disqualified |
| `operation.terse.none.dense.off` | 600 | 0.772 | 0.867 | 0.930 | 0.642 | 4101 | 0.211 | 0.608 | 11.9 | 18.6 | outside the margin |
| `operation.terse.none.dense.on` | 600 | 0.715 | 0.802 | 0.853 | 0.602 | 3735 | 0.215 | 0.537 | 11.6 | 17.4 | disqualified |
| `operation.terse.none.hybrid.off` | 600 | 0.765 | 0.868 | 0.922 | 0.635 | 4019 | 0.216 | 0.580 | 12.3 | 18.0 | outside the margin |
| `operation.terse.none.hybrid.on` | 600 | 0.704 | 0.797 | 0.847 | 0.590 | 3678 | 0.217 | 0.507 | 12.2 | 17.3 | disqualified |
| `recursive-json.long.bm25-default.off` | 600 | 0.502 | 0.628 | 0.724 | 0.388 | 1909 | 0.329 | 0.290 | 0.6 | 1.9 | outside the margin |
| `recursive-json.long.bm25-ident.off` | 600 | 0.565 | 0.675 | 0.773 | 0.432 | 1907 | 0.354 | 0.325 | 0.5 | 1.8 | outside the margin |
| `recursive-json.long.bm25-ident.on` | 600 | 0.532 | 0.628 | 0.716 | 0.406 | 1913 | 0.329 | 0.295 | 0.4 | 1.7 | disqualified |
| `recursive-json.long.dense.off` | 600 | 0.623 | 0.735 | 0.825 | 0.501 | 1774 | 0.414 | 0.450 | 12.7 | 40.1 | outside the margin |
| `recursive-json.long.dense.on` | 600 | 0.583 | 0.691 | 0.767 | 0.469 | 1775 | 0.389 | 0.412 | 12.7 | 78.6 | disqualified |
| `recursive-json.long.hybrid.off` | 600 | 0.641 | 0.743 | 0.828 | 0.511 | 1825 | 0.407 | 0.440 | 14.4 | 80.1 | outside the margin |
| `recursive-json.long.hybrid.on` | 600 | 0.599 | 0.694 | 0.765 | 0.475 | 1833 | 0.379 | 0.397 | 14.0 | 81.6 | disqualified |
| `recursive-json.none.bm25-default.off` | 600 | 0.511 | 0.634 | 0.724 | 0.387 | 1895 | 0.335 | 0.293 | 0.6 | 1.7 | outside the margin |
| `recursive-json.none.bm25-ident.off` | 600 | 0.568 | 0.687 | 0.777 | 0.440 | 1889 | 0.363 | 0.328 | 0.4 | 1.6 | outside the margin |
| `recursive-json.none.bm25-ident.on` | 600 | 0.537 | 0.640 | 0.718 | 0.414 | 1890 | 0.339 | 0.302 | 0.4 | 1.6 | disqualified |
| `recursive-json.none.dense.off` | 600 | 0.664 | 0.757 | 0.834 | 0.529 | 1767 | 0.429 | 0.488 | 11.5 | 59.1 | outside the margin |
| `recursive-json.none.dense.on` | 600 | 0.625 | 0.712 | 0.777 | 0.497 | 1773 | 0.401 | 0.448 | 11.5 | 76.0 | disqualified |
| `recursive-json.none.hybrid.off` | 600 | 0.667 | 0.763 | 0.828 | 0.529 | 1814 | 0.421 | 0.463 | 13.5 | 79.9 | outside the margin |
| `recursive-json.none.hybrid.on` | 600 | 0.627 | 0.711 | 0.768 | 0.495 | 1831 | 0.388 | 0.427 | 13.1 | 80.3 | disqualified |
| `window-512.long.bm25-default.off` | 600 | 0.535 | 0.657 | 0.762 | 0.405 | 2226 | 0.295 | 0.323 | 0.4 | 0.9 | outside the margin |
| `window-512.long.bm25-ident.off` | 600 | 0.588 | 0.701 | 0.806 | 0.445 | 2226 | 0.315 | 0.353 | 0.4 | 1.1 | outside the margin |
| `window-512.long.bm25-ident.on` | 600 | 0.558 | 0.657 | 0.748 | 0.421 | 2218 | 0.296 | 0.333 | 0.3 | 1.0 | disqualified |
| `window-512.long.dense.off` | 600 | 0.622 | 0.721 | 0.848 | 0.466 | 2226 | 0.324 | 0.463 | 11.0 | 16.3 | outside the margin |
| `window-512.long.dense.on` | 600 | 0.595 | 0.687 | 0.803 | 0.442 | 2218 | 0.310 | 0.437 | 11.1 | 16.5 | disqualified |
| `window-512.long.hybrid.off` | 600 | 0.647 | 0.766 | 0.852 | 0.501 | 2227 | 0.344 | 0.442 | 12.1 | 19.7 | outside the margin |
| `window-512.long.hybrid.on` | 600 | 0.610 | 0.723 | 0.802 | 0.471 | 2219 | 0.326 | 0.402 | 12.1 | 19.8 | disqualified |
| `window-512.none.bm25-default.off` | 600 | 0.528 | 0.657 | 0.762 | 0.397 | 2224 | 0.295 | 0.315 | 0.4 | 0.9 | outside the margin |
| `window-512.none.bm25-ident.off` | 600 | 0.588 | 0.705 | 0.808 | 0.445 | 2226 | 0.317 | 0.350 | 0.4 | 0.9 | outside the margin |
| `window-512.none.bm25-ident.on` | 600 | 0.557 | 0.662 | 0.752 | 0.425 | 2218 | 0.298 | 0.327 | 0.3 | 0.9 | disqualified |
| `window-512.none.dense.off` | 600 | 0.585 | 0.704 | 0.827 | 0.426 | 2225 | 0.316 | 0.457 | 10.7 | 16.9 | outside the margin |
| `window-512.none.dense.on` | 600 | 0.562 | 0.667 | 0.779 | 0.404 | 2217 | 0.301 | 0.432 | 10.9 | 15.6 | disqualified |
| `window-512.none.hybrid.off` | 600 | 0.623 | 0.767 | 0.837 | 0.479 | 2226 | 0.344 | 0.428 | 12.2 | 19.3 | outside the margin |
| `window-512.none.hybrid.on` | 600 | 0.597 | 0.718 | 0.782 | 0.456 | 2218 | 0.324 | 0.392 | 12.0 | 19.5 | disqualified |

## Confirmation on W-REST and W-SOC

The carried configurations against the control cell `recursive-json.none.dense.off` and operation + full + dense `operation.full.none.dense.off`; beat or tie is within 3 points of recall@10.

| workload | carried | versus | recall@10 | versus recall@10 | outcome |
|---|---|---|---|---|---|
| w-rest | `operation.terse.long.hybrid.off` | `recursive-json.none.dense.off` | 0.594 | 0.496 | beats |
| w-rest | `operation.terse.long.hybrid.off` | `operation.full.none.dense.off` | 0.594 | 0.619 | ties |
| w-rest | `operation.multi-view.none.dense.off` | `recursive-json.none.dense.off` | 0.643 | 0.496 | beats |
| w-rest | `operation.multi-view.none.dense.off` | `operation.full.none.dense.off` | 0.643 | 0.619 | ties |
| w-soc | `operation.terse.long.hybrid.off` | `recursive-json.none.dense.off` | 0.777 | 0.649 | beats |
| w-soc | `operation.terse.long.hybrid.off` | `operation.full.none.dense.off` | 0.777 | 0.685 | beats |
| w-soc | `operation.multi-view.none.dense.off` | `recursive-json.none.dense.off` | 0.691 | 0.649 | beats |
| w-soc | `operation.multi-view.none.dense.off` | `operation.full.none.dense.off` | 0.691 | 0.685 | ties |

- Every carried configuration beats or ties both comparators.
- The order of the carried configurations flips on w-rest; both are carried.

### Breadcrumb fallback

| workload | H level | versus | recall@10 | versus recall@10 | outcome |
|---|---|---|---|---|---|
| w-rest | `operation.terse.long.hybrid.off` | `operation.terse.none.hybrid.off` | 0.594 | 0.661 | loses |
| w-soc | `operation.terse.long.hybrid.off` | `operation.terse.none.hybrid.off` | 0.777 | 0.788 | ties |

- `operation.terse.long.hybrid.off`: no H level beats or ties none, so the dense text takes H none and the breadcrumb is kept only in the BM25 text.

## Embedding re-check under openai/text-embedding-3-large

Re-embedded: the carried configurations, `operation.full.none.dense.off` (best E = full) and `operation.full.long.dense.off` (best H = long).

| workload | factor | carried | alternative | recall@10 | alternative recall@10 | outcome |
|---|---|---|---|---|---|---|
| w-guru | E | `operation.terse.long.hybrid.off` | `operation.full.none.dense.off` | 0.917 | 0.962 | loses |
| w-rest | E | `operation.terse.long.hybrid.off` | `operation.full.none.dense.off` | 0.709 | 0.734 | ties |
| w-guru | E | `operation.multi-view.none.dense.off` | `operation.full.none.dense.off` | 0.965 | 0.962 | ties |
| w-rest | E | `operation.multi-view.none.dense.off` | `operation.full.none.dense.off` | 0.713 | 0.734 | ties |
| w-guru | H | `operation.multi-view.none.dense.off` | `operation.full.long.dense.off` | 0.965 | 0.970 | ties |
| w-rest | H | `operation.multi-view.none.dense.off` | `operation.full.long.dense.off` | 0.713 | 0.728 | ties |

- E x M interaction: `operation.terse.long.hybrid.off` loses to `operation.full.none.dense.off` beyond the margin on w-guru. Gate 2 decides whether E is rerun with a second model.
- W-BIG was re-checked for the carried configurations; not decisive, it is reported below.

## Analysis (models A and B, card Addendum 1 C)

R version 4.1.2 (2021-11-01); lme4 1.1.28; emmeans 1.7.2; seed 20261112; margin 0.03. Effects: average marginal effects on the recall scale; steps 1 to 3: contrasts of the emmeans reference grid regridded to probabilities, weighted by the observed rows of each combination of the other terms (emmeans proportional weights, which for these all-categorical models equal the counterfactual averaging emmeans offers from 1.8.2); step 4: paired bootstrap of per-query hit differences.

### Fit procedure

| model | step reached | step 1 | step 2 | step 3 | step 4 | rows | queries | interactions |
|---|---|---|---|---|---|---|---|---|
| A | 1 | clean | not run | not run | not reached | 94200 | 600 | fitted |
| B | 1 | clean | not run | not run | not reached | 67200 | 600 | fitted |

Limit of the card's analysis (ruling R14a): the grid never runs bm25-default with F = on, so the pre-registered formula is not estimable as Addendum 1 C says. lme4 dropped the inestimable columns (model A: partitionleaf:breadcrumbshort partitionoperation:breadcrumbshort partitionoperation+component:breadcrumbshort partitionwindow-512:breadcrumbshort breadcrumbshort:retrieverbm25-ident breadcrumbshort:retrieverhybrid retrieverbm25-default:filteron; model B: retrieverbm25-default:filteron). Each contrast is computed where it is estimable: the retrievers compared at F off, the filter over the three retrievers that run both F levels, short breadcrumb only over the cells that have it.

### Factor claims

| model | factor | claim | fit step |
|---|---|---|---|
| A | partition | not inert | 1 |
| A | breadcrumb | not inert | 1 |
| A | retriever | not inert | 1 |
| A | filter | not inert | 1 |
| B | partition | inert | 1 |
| B | embedded_text | not inert | 1 |
| B | breadcrumb | inert | 1 |
| B | retriever | not inert | 1 |
| B | filter | not inert | 1 |

### Level effects against the reference (recall scale, 95 percent interval)

| model | factor | level | versus | effect | interval | rows | inert | fit step |
|---|---|---|---|---|---|---|---|---|
| A | partition | leaf | recursive-json | -0.0980 | [-0.1107, -0.0853] | 92400 | no | 1 |
| A | partition | operation | recursive-json | 0.1328 | [0.1109, 0.1548] | 92400 | no | 1 |
| A | partition | operation+component | recursive-json | 0.1338 | [0.1120, 0.1557] | 92400 | no | 1 |
| A | partition | window-512 | recursive-json | 0.0050 | [-0.0065, 0.0165] | 92400 | yes | 1 |
| A | breadcrumb | long | none | -0.0052 | [-0.0092, -0.0012] | 94200 | yes | 1 |
| A | breadcrumb | short | none | -0.0142 | [-0.0363, 0.0080] | 5400 | no | 1 |
| A | retriever | bm25-default | dense | -0.1260 | [-0.1515, -0.1005] | 52800 | no | 1 |
| A | retriever | bm25-ident | dense | -0.0710 | [-0.0874, -0.0546] | 52800 | no | 1 |
| A | retriever | hybrid | dense | 0.0034 | [-0.0020, 0.0088] | 52800 | yes | 1 |
| A | filter | on | off | -0.0592 | [-0.0725, -0.0458] | 80400 | no | 1 |
| B | partition | operation+component | operation | 0.0013 | [-0.0019, 0.0045] | 67200 | yes | 1 |
| B | embedded_text | descriptive | full | 0.0035 | [-0.0010, 0.0079] | 67200 | yes | 1 |
| B | embedded_text | multi-view | full | 0.0055 | [0.0008, 0.0102] | 67200 | yes | 1 |
| B | embedded_text | terse | full | -0.0438 | [-0.0567, -0.0309] | 67200 | no | 1 |
| B | breadcrumb | long | none | 0.0002 | [-0.0030, 0.0034] | 67200 | yes | 1 |
| B | retriever | bm25-default | dense | -0.1000 | [-0.1368, -0.0633] | 38400 | no | 1 |
| B | retriever | bm25-ident | dense | -0.0438 | [-0.0656, -0.0221] | 38400 | no | 1 |
| B | retriever | hybrid | dense | -0.0015 | [-0.0040, 0.0011] | 38400 | yes | 1 |
| B | filter | on | off | -0.0435 | [-0.0626, -0.0243] | 57600 | no | 1 |

### Every pairwise contrast

| model | factor | level | versus | support | effect | interval | rows | inert | fit step |
|---|---|---|---|---|---|---|---|---|---|
| A | partition | leaf | recursive-json | common | -0.0980 | [-0.1107, -0.0853] | 92400 | no | 1 |
| A | partition | operation | recursive-json | common | 0.1328 | [0.1109, 0.1548] | 92400 | no | 1 |
| A | partition | operation+component | recursive-json | common | 0.1338 | [0.1120, 0.1557] | 92400 | no | 1 |
| A | partition | window-512 | recursive-json | common | 0.0050 | [-0.0065, 0.0165] | 92400 | yes | 1 |
| A | partition | operation | leaf | common | 0.2308 | [0.2080, 0.2536] | 92400 | no | 1 |
| A | partition | operation+component | leaf | common | 0.2318 | [0.2091, 0.2546] | 92400 | no | 1 |
| A | partition | window-512 | leaf | common | 0.1030 | [0.0901, 0.1160] | 92400 | no | 1 |
| A | partition | operation+component | operation | common | 0.0010 | [-0.0031, 0.0051] | 92400 | yes | 1 |
| A | partition | window-512 | operation | common | -0.1278 | [-0.1502, -0.1054] | 92400 | no | 1 |
| A | partition | window-512 | operation+component | common | -0.1288 | [-0.1511, -0.1065] | 92400 | no | 1 |
| A | breadcrumb | long | none | common | -0.0052 | [-0.0092, -0.0012] | 94200 | yes | 1 |
| A | breadcrumb | short | none | common | -0.0142 | [-0.0363, 0.0080] | 5400 | no | 1 |
| A | breadcrumb | short | long | common | 0.0251 | [0.0030, 0.0471] | 5400 | no | 1 |
| A | retriever | bm25-default | dense | common | -0.1260 | [-0.1515, -0.1005] | 52800 | no | 1 |
| A | retriever | bm25-ident | dense | common | -0.0710 | [-0.0874, -0.0546] | 52800 | no | 1 |
| A | retriever | hybrid | dense | common | 0.0034 | [-0.0020, 0.0088] | 52800 | yes | 1 |
| A | retriever | bm25-ident | bm25-default | common | 0.0550 | [0.0426, 0.0674] | 52800 | no | 1 |
| A | retriever | hybrid | bm25-default | common | 0.1294 | [0.1039, 0.1550] | 52800 | no | 1 |
| A | retriever | hybrid | bm25-ident | common | 0.0745 | [0.0580, 0.0909] | 52800 | no | 1 |
| A | filter | on | off | common | -0.0592 | [-0.0725, -0.0458] | 80400 | no | 1 |
| A | partition | leaf | recursive-json | pair | -0.0980 | [-0.1107, -0.0853] | 92400 | no | 1 |
| A | partition | operation | recursive-json | pair | 0.1328 | [0.1109, 0.1548] | 92400 | no | 1 |
| A | partition | operation+component | recursive-json | pair | 0.1338 | [0.1120, 0.1557] | 92400 | no | 1 |
| A | partition | window-512 | recursive-json | pair | 0.0050 | [-0.0065, 0.0165] | 92400 | yes | 1 |
| A | partition | operation | leaf | pair | 0.2308 | [0.2080, 0.2536] | 92400 | no | 1 |
| A | partition | operation+component | leaf | pair | 0.2318 | [0.2091, 0.2546] | 92400 | no | 1 |
| A | partition | window-512 | leaf | pair | 0.1030 | [0.0901, 0.1160] | 92400 | no | 1 |
| A | partition | operation+component | operation | pair | 0.0010 | [-0.0031, 0.0051] | 92400 | yes | 1 |
| A | partition | window-512 | operation | pair | -0.1278 | [-0.1502, -0.1054] | 92400 | no | 1 |
| A | partition | window-512 | operation+component | pair | -0.1288 | [-0.1511, -0.1065] | 92400 | no | 1 |
| A | breadcrumb | long | none | pair | -0.0052 | [-0.0092, -0.0012] | 94200 | yes | 1 |
| A | breadcrumb | short | none | pair | -0.0142 | [-0.0363, 0.0080] | 5400 | no | 1 |
| A | breadcrumb | short | long | pair | 0.0251 | [0.0030, 0.0471] | 5400 | no | 1 |
| A | retriever | bm25-default | dense | pair | -0.1260 | [-0.1515, -0.1005] | 52800 | no | 1 |
| A | retriever | bm25-ident | dense | pair | -0.0747 | [-0.0893, -0.0601] | 92400 | no | 1 |
| A | retriever | hybrid | dense | pair | 0.0010 | [-0.0035, 0.0055] | 92400 | yes | 1 |
| A | retriever | bm25-ident | bm25-default | pair | 0.0547 | [0.0426, 0.0669] | 54000 | no | 1 |
| A | retriever | hybrid | bm25-default | pair | 0.1294 | [0.1039, 0.1550] | 52800 | no | 1 |
| A | retriever | hybrid | bm25-ident | pair | 0.0757 | [0.0616, 0.0897] | 92400 | no | 1 |
| A | filter | on | off | pair | -0.0592 | [-0.0725, -0.0458] | 80400 | no | 1 |
| B | partition | operation+component | operation | common | 0.0013 | [-0.0019, 0.0045] | 67200 | yes | 1 |
| B | embedded_text | descriptive | full | common | 0.0035 | [-0.0010, 0.0079] | 67200 | yes | 1 |
| B | embedded_text | multi-view | full | common | 0.0055 | [0.0008, 0.0102] | 67200 | yes | 1 |
| B | embedded_text | terse | full | common | -0.0438 | [-0.0567, -0.0309] | 67200 | no | 1 |
| B | embedded_text | multi-view | descriptive | common | 0.0020 | [-0.0020, 0.0061] | 67200 | yes | 1 |
| B | embedded_text | terse | descriptive | common | -0.0473 | [-0.0618, -0.0328] | 67200 | no | 1 |
| B | embedded_text | terse | multi-view | common | -0.0494 | [-0.0645, -0.0342] | 67200 | no | 1 |
| B | breadcrumb | long | none | common | 0.0002 | [-0.0030, 0.0034] | 67200 | yes | 1 |
| B | retriever | bm25-default | dense | common | -0.1000 | [-0.1368, -0.0633] | 38400 | no | 1 |
| B | retriever | bm25-ident | dense | common | -0.0438 | [-0.0656, -0.0221] | 38400 | no | 1 |
| B | retriever | hybrid | dense | common | -0.0015 | [-0.0040, 0.0011] | 38400 | yes | 1 |
| B | retriever | bm25-ident | bm25-default | common | 0.0562 | [0.0396, 0.0729] | 38400 | no | 1 |
| B | retriever | hybrid | bm25-default | common | 0.0986 | [0.0627, 0.1345] | 38400 | no | 1 |
| B | retriever | hybrid | bm25-ident | common | 0.0424 | [0.0214, 0.0633] | 38400 | no | 1 |
| B | filter | on | off | common | -0.0435 | [-0.0626, -0.0243] | 57600 | no | 1 |
| B | partition | operation+component | operation | pair | 0.0013 | [-0.0019, 0.0045] | 67200 | yes | 1 |
| B | embedded_text | descriptive | full | pair | 0.0035 | [-0.0010, 0.0079] | 67200 | yes | 1 |
| B | embedded_text | multi-view | full | pair | 0.0055 | [0.0008, 0.0102] | 67200 | yes | 1 |
| B | embedded_text | terse | full | pair | -0.0438 | [-0.0567, -0.0309] | 67200 | no | 1 |
| B | embedded_text | multi-view | descriptive | pair | 0.0020 | [-0.0020, 0.0061] | 67200 | yes | 1 |
| B | embedded_text | terse | descriptive | pair | -0.0473 | [-0.0618, -0.0328] | 67200 | no | 1 |
| B | embedded_text | terse | multi-view | pair | -0.0494 | [-0.0645, -0.0342] | 67200 | no | 1 |
| B | breadcrumb | long | none | pair | 0.0002 | [-0.0030, 0.0034] | 67200 | yes | 1 |
| B | retriever | bm25-default | dense | pair | -0.1000 | [-0.1368, -0.0633] | 38400 | no | 1 |
| B | retriever | bm25-ident | dense | pair | -0.0535 | [-0.0760, -0.0309] | 67200 | no | 1 |
| B | retriever | hybrid | dense | pair | -0.0034 | [-0.0065, -0.0002] | 67200 | yes | 1 |
| B | retriever | bm25-ident | bm25-default | pair | 0.0562 | [0.0396, 0.0729] | 38400 | no | 1 |
| B | retriever | hybrid | bm25-default | pair | 0.0986 | [0.0627, 0.1345] | 38400 | no | 1 |
| B | retriever | hybrid | bm25-ident | pair | 0.0501 | [0.0292, 0.0710] | 67200 | no | 1 |
| B | filter | on | off | pair | -0.0435 | [-0.0626, -0.0243] | 57600 | no | 1 |

### Two-way interactions as simple effects

| model | factor | level | versus | within | at | effect | interval | rows | fit step |
|---|---|---|---|---|---|---|---|---|---|
| A | partition | leaf | recursive-json | breadcrumb | none | -0.0891 | [-0.1059, -0.0723] | 46200 | 1 |
| A | partition | operation | recursive-json | breadcrumb | none | 0.1236 | [0.1004, 0.1468] | 46200 | 1 |
| A | partition | operation+component | recursive-json | breadcrumb | none | 0.1233 | [0.1005, 0.1461] | 46200 | 1 |
| A | partition | window-512 | recursive-json | breadcrumb | none | -0.0076 | [-0.0238, 0.0086] | 46200 | 1 |
| A | partition | leaf | recursive-json | breadcrumb | long | -0.1070 | [-0.1243, -0.0896] | 46200 | 1 |
| A | partition | operation | recursive-json | breadcrumb | long | 0.1420 | [0.1181, 0.1660] | 46200 | 1 |
| A | partition | operation+component | recursive-json | breadcrumb | long | 0.1444 | [0.1202, 0.1685] | 46200 | 1 |
| A | partition | window-512 | recursive-json | breadcrumb | long | 0.0176 | [0.0014, 0.0338] | 46200 | 1 |
| A | partition | leaf | recursive-json | breadcrumb | short | n/a | [n/a, n/a] | 0 | 1 |
| A | partition | operation | recursive-json | breadcrumb | short | n/a | [n/a, n/a] | 0 | 1 |
| A | partition | operation+component | recursive-json | breadcrumb | short | n/a | [n/a, n/a] | 0 | 1 |
| A | partition | window-512 | recursive-json | breadcrumb | short | n/a | [n/a, n/a] | 0 | 1 |
| A | partition | leaf | recursive-json | retriever | dense | -0.0669 | [-0.0888, -0.0450] | 26400 | 1 |
| A | partition | operation | recursive-json | retriever | dense | 0.1300 | [0.0985, 0.1614] | 26400 | 1 |
| A | partition | operation+component | recursive-json | retriever | dense | 0.1312 | [0.0994, 0.1629] | 26400 | 1 |
| A | partition | window-512 | recursive-json | retriever | dense | -0.0390 | [-0.0605, -0.0175] | 26400 | 1 |
| A | partition | leaf | recursive-json | retriever | bm25-default | -0.1019 | [-0.1332, -0.0706] | 13200 | 1 |
| A | partition | operation | recursive-json | retriever | bm25-default | 0.1409 | [0.1151, 0.1667] | 13200 | 1 |
| A | partition | operation+component | recursive-json | retriever | bm25-default | 0.1538 | [0.1275, 0.1801] | 13200 | 1 |
| A | partition | window-512 | recursive-json | retriever | bm25-default | 0.0272 | [-0.0040, 0.0584] | 13200 | 1 |
| A | partition | leaf | recursive-json | retriever | bm25-ident | -0.1444 | [-0.1688, -0.1200] | 26400 | 1 |
| A | partition | operation | recursive-json | retriever | bm25-ident | 0.1401 | [0.1182, 0.1620] | 26400 | 1 |
| A | partition | operation+component | recursive-json | retriever | bm25-ident | 0.1428 | [0.1207, 0.1650] | 26400 | 1 |
| A | partition | window-512 | recursive-json | retriever | bm25-ident | 0.0280 | [0.0059, 0.0501] | 26400 | 1 |
| A | partition | leaf | recursive-json | retriever | hybrid | -0.0808 | [-0.1029, -0.0588] | 26400 | 1 |
| A | partition | operation | recursive-json | retriever | hybrid | 0.1243 | [0.0937, 0.1549] | 26400 | 1 |
| A | partition | operation+component | recursive-json | retriever | hybrid | 0.1175 | [0.0887, 0.1463] | 26400 | 1 |
| A | partition | window-512 | recursive-json | retriever | hybrid | 0.0149 | [-0.0056, 0.0354] | 26400 | 1 |
| A | partition | leaf | recursive-json | filter | off | -0.0999 | [-0.1157, -0.0841] | 52800 | 1 |
| A | partition | operation | recursive-json | filter | off | 0.1337 | [0.1083, 0.1592] | 52800 | 1 |
| A | partition | operation+component | recursive-json | filter | off | 0.1358 | [0.1103, 0.1613] | 52800 | 1 |
| A | partition | window-512 | recursive-json | filter | off | 0.0051 | [-0.0097, 0.0200] | 52800 | 1 |
| A | partition | leaf | recursive-json | filter | on | -0.0956 | [-0.1143, -0.0768] | 39600 | 1 |
| A | partition | operation | recursive-json | filter | on | 0.1316 | [0.1101, 0.1530] | 39600 | 1 |
| A | partition | operation+component | recursive-json | filter | on | 0.1312 | [0.1100, 0.1524] | 39600 | 1 |
| A | partition | window-512 | recursive-json | filter | on | 0.0048 | [-0.0131, 0.0227] | 39600 | 1 |
| A | breadcrumb | long | none | partition | recursive-json | -0.0195 | [-0.0357, -0.0034] | 8400 | 1 |
| A | breadcrumb | short | none | partition | recursive-json | n/a | [n/a, n/a] | 0 | 1 |
| A | breadcrumb | long | none | partition | leaf | -0.0377 | [-0.0540, -0.0215] | 10200 | 1 |
| A | breadcrumb | short | none | partition | leaf | -0.0142 | [-0.0363, 0.0080] | 5400 | 1 |
| A | breadcrumb | long | none | partition | operation | -0.0011 | [-0.0068, 0.0046] | 33600 | 1 |
| A | breadcrumb | short | none | partition | operation | n/a | [n/a, n/a] | 0 | 1 |
| A | breadcrumb | long | none | partition | operation+component | 0.0015 | [-0.0042, 0.0072] | 33600 | 1 |
| A | breadcrumb | short | none | partition | operation+component | n/a | [n/a, n/a] | 0 | 1 |
| A | breadcrumb | long | none | partition | window-512 | 0.0056 | [-0.0106, 0.0219] | 8400 | 1 |
| A | breadcrumb | short | none | partition | window-512 | n/a | [n/a, n/a] | 0 | 1 |
| A | breadcrumb | long | none | retriever | dense | -0.0027 | [-0.0090, 0.0036] | 26400 | 1 |
| A | breadcrumb | short | none | retriever | dense | n/a | [n/a, n/a] | 0 | 1 |
| A | breadcrumb | long | none | retriever | bm25-default | -0.0090 | [-0.0213, 0.0033] | 13800 | 1 |
| A | breadcrumb | short | none | retriever | bm25-default | -0.0337 | [-0.0704, 0.0030] | 1800 | 1 |
| A | breadcrumb | long | none | retriever | bm25-ident | -0.0075 | [-0.0157, 0.0008] | 27600 | 1 |
| A | breadcrumb | short | none | retriever | bm25-ident | -0.0044 | [-0.0310, 0.0221] | 3600 | 1 |
| A | breadcrumb | long | none | retriever | hybrid | -0.0033 | [-0.0098, 0.0031] | 26400 | 1 |
| A | breadcrumb | short | none | retriever | hybrid | n/a | [n/a, n/a] | 0 | 1 |
| A | breadcrumb | long | none | filter | off | -0.0059 | [-0.0108, -0.0010] | 54000 | 1 |
| A | breadcrumb | short | none | filter | off | -0.0146 | [-0.0407, 0.0115] | 3600 | 1 |
| A | breadcrumb | long | none | filter | on | -0.0042 | [-0.0107, 0.0022] | 40200 | 1 |
| A | breadcrumb | short | none | filter | on | -0.0133 | [-0.0476, 0.0210] | 1800 | 1 |
| A | retriever | bm25-default | dense | partition | recursive-json | -0.1469 | [-0.1759, -0.1178] | 4800 | 1 |
| A | retriever | bm25-ident | dense | partition | recursive-json | -0.0838 | [-0.1059, -0.0616] | 8400 | 1 |
| A | retriever | hybrid | dense | partition | recursive-json | 0.0044 | [-0.0161, 0.0248] | 8400 | 1 |
| A | retriever | bm25-default | dense | partition | leaf | -0.1811 | [-0.2112, -0.1511] | 4800 | 1 |
| A | retriever | bm25-ident | dense | partition | leaf | -0.1618 | [-0.1863, -0.1373] | 8400 | 1 |
| A | retriever | hybrid | dense | partition | leaf | -0.0095 | [-0.0314, 0.0124] | 8400 | 1 |
| A | retriever | bm25-default | dense | partition | operation | -0.1289 | [-0.1645, -0.0932] | 19200 | 1 |
| A | retriever | bm25-ident | dense | partition | operation | -0.0705 | [-0.0908, -0.0502] | 33600 | 1 |
| A | retriever | hybrid | dense | partition | operation | -0.0014 | [-0.0070, 0.0042] | 33600 | 1 |
| A | retriever | bm25-default | dense | partition | operation+component | -0.1159 | [-0.1496, -0.0823] | 19200 | 1 |
| A | retriever | bm25-ident | dense | partition | operation+component | -0.0691 | [-0.0893, -0.0489] | 33600 | 1 |
| A | retriever | hybrid | dense | partition | operation+component | -0.0090 | [-0.0155, -0.0026] | 33600 | 1 |
| A | retriever | bm25-default | dense | partition | window-512 | -0.0789 | [-0.1078, -0.0500] | 4800 | 1 |
| A | retriever | bm25-ident | dense | partition | window-512 | -0.0171 | [-0.0390, 0.0048] | 8400 | 1 |
| A | retriever | hybrid | dense | partition | window-512 | 0.0578 | [0.0362, 0.0795] | 8400 | 1 |
| A | retriever | bm25-default | dense | breadcrumb | none | -0.1238 | [-0.1502, -0.0974] | 26400 | 1 |
| A | retriever | bm25-ident | dense | breadcrumb | none | -0.0730 | [-0.0884, -0.0576] | 46200 | 1 |
| A | retriever | hybrid | dense | breadcrumb | none | 0.0013 | [-0.0049, 0.0076] | 46200 | 1 |
| A | retriever | bm25-default | dense | breadcrumb | long | -0.1282 | [-0.1546, -0.1019] | 26400 | 1 |
| A | retriever | bm25-ident | dense | breadcrumb | long | -0.0763 | [-0.0918, -0.0608] | 46200 | 1 |
| A | retriever | hybrid | dense | breadcrumb | long | 0.0007 | [-0.0056, 0.0069] | 46200 | 1 |
| A | retriever | bm25-default | dense | breadcrumb | short | n/a | [n/a, n/a] | 0 | 1 |
| A | retriever | bm25-ident | dense | breadcrumb | short | n/a | [n/a, n/a] | 0 | 1 |
| A | retriever | hybrid | dense | breadcrumb | short | n/a | [n/a, n/a] | 0 | 1 |
| A | retriever | bm25-default | dense | filter | off | -0.1260 | [-0.1515, -0.1005] | 52800 | 1 |
| A | retriever | bm25-ident | dense | filter | off | -0.0710 | [-0.0874, -0.0546] | 52800 | 1 |
| A | retriever | hybrid | dense | filter | off | 0.0034 | [-0.0020, 0.0088] | 52800 | 1 |
| A | retriever | bm25-default | dense | filter | on | n/a | [n/a, n/a] | 0 | 1 |
| A | retriever | bm25-ident | dense | filter | on | -0.0795 | [-0.0939, -0.0651] | 39600 | 1 |
| A | retriever | hybrid | dense | filter | on | -0.0022 | [-0.0097, 0.0052] | 39600 | 1 |
| A | filter | on | off | partition | recursive-json | -0.0608 | [-0.0789, -0.0427] | 7200 | 1 |
| A | filter | on | off | partition | leaf | -0.0567 | [-0.0731, -0.0403] | 8400 | 1 |
| A | filter | on | off | partition | operation | -0.0606 | [-0.0786, -0.0426] | 28800 | 1 |
| A | filter | on | off | partition | operation+component | -0.0594 | [-0.0771, -0.0417] | 28800 | 1 |
| A | filter | on | off | partition | window-512 | -0.0537 | [-0.0718, -0.0357] | 7200 | 1 |
| A | filter | on | off | breadcrumb | none | -0.0595 | [-0.0739, -0.0451] | 39600 | 1 |
| A | filter | on | off | breadcrumb | long | -0.0589 | [-0.0730, -0.0449] | 39600 | 1 |
| A | filter | on | off | breadcrumb | short | -0.0540 | [-0.0952, -0.0128] | 1200 | 1 |
| A | filter | on | off | retriever | dense | -0.0545 | [-0.0695, -0.0396] | 26400 | 1 |
| A | filter | on | off | retriever | bm25-default | n/a | [n/a, n/a] | 0 | 1 |
| A | filter | on | off | retriever | bm25-ident | -0.0626 | [-0.0753, -0.0500] | 27600 | 1 |
| A | filter | on | off | retriever | hybrid | -0.0602 | [-0.0766, -0.0437] | 26400 | 1 |
| B | partition | operation+component | operation | embedded_text | full | -0.0017 | [-0.0075, 0.0040] | 16800 | 1 |
| B | partition | operation+component | operation | embedded_text | descriptive | 0.0073 | [0.0011, 0.0134] | 16800 | 1 |
| B | partition | operation+component | operation | embedded_text | multi-view | -0.0025 | [-0.0079, 0.0030] | 16800 | 1 |
| B | partition | operation+component | operation | embedded_text | terse | 0.0022 | [-0.0057, 0.0101] | 16800 | 1 |
| B | partition | operation+component | operation | breadcrumb | none | 0.0003 | [-0.0041, 0.0047] | 33600 | 1 |
| B | partition | operation+component | operation | breadcrumb | long | 0.0024 | [-0.0020, 0.0068] | 33600 | 1 |
| B | partition | operation+component | operation | retriever | dense | 0.0009 | [-0.0030, 0.0048] | 19200 | 1 |
| B | partition | operation+component | operation | retriever | bm25-default | 0.0117 | [-0.0003, 0.0237] | 9600 | 1 |
| B | partition | operation+component | operation | retriever | bm25-ident | 0.0026 | [-0.0049, 0.0100] | 19200 | 1 |
| B | partition | operation+component | operation | retriever | hybrid | -0.0047 | [-0.0094, 0.0000] | 19200 | 1 |
| B | partition | operation+component | operation | filter | off | 0.0023 | [-0.0014, 0.0060] | 38400 | 1 |
| B | partition | operation+component | operation | filter | on | -0.0000 | [-0.0054, 0.0054] | 28800 | 1 |
| B | embedded_text | descriptive | full | partition | operation | -0.0010 | [-0.0068, 0.0047] | 33600 | 1 |
| B | embedded_text | multi-view | full | partition | operation | 0.0059 | [-0.0002, 0.0120] | 33600 | 1 |
| B | embedded_text | terse | full | partition | operation | -0.0458 | [-0.0598, -0.0318] | 33600 | 1 |
| B | embedded_text | descriptive | full | partition | operation+component | 0.0080 | [0.0014, 0.0146] | 33600 | 1 |
| B | embedded_text | multi-view | full | partition | operation+component | 0.0052 | [-0.0009, 0.0112] | 33600 | 1 |
| B | embedded_text | terse | full | partition | operation+component | -0.0419 | [-0.0554, -0.0283] | 33600 | 1 |
| B | embedded_text | descriptive | full | breadcrumb | none | 0.0042 | [-0.0018, 0.0102] | 33600 | 1 |
| B | embedded_text | multi-view | full | breadcrumb | none | 0.0064 | [0.0002, 0.0127] | 33600 | 1 |
| B | embedded_text | terse | full | breadcrumb | none | -0.0446 | [-0.0586, -0.0306] | 33600 | 1 |
| B | embedded_text | descriptive | full | breadcrumb | long | 0.0027 | [-0.0031, 0.0085] | 33600 | 1 |
| B | embedded_text | multi-view | full | breadcrumb | long | 0.0046 | [-0.0013, 0.0105] | 33600 | 1 |
| B | embedded_text | terse | full | breadcrumb | long | -0.0431 | [-0.0566, -0.0296] | 33600 | 1 |
| B | embedded_text | descriptive | full | retriever | dense | 0.0035 | [-0.0018, 0.0089] | 19200 | 1 |
| B | embedded_text | multi-view | full | retriever | dense | 0.0042 | [-0.0013, 0.0096] | 19200 | 1 |
| B | embedded_text | terse | full | retriever | dense | -0.0157 | [-0.0253, -0.0060] | 19200 | 1 |
| B | embedded_text | descriptive | full | retriever | bm25-default | 0.0055 | [-0.0088, 0.0199] | 9600 | 1 |
| B | embedded_text | multi-view | full | retriever | bm25-default | 0.0096 | [-0.0048, 0.0240] | 9600 | 1 |
| B | embedded_text | terse | full | retriever | bm25-default | -0.1475 | [-0.1809, -0.1140] | 9600 | 1 |
| B | embedded_text | descriptive | full | retriever | bm25-ident | -0.0001 | [-0.0097, 0.0095] | 19200 | 1 |
| B | embedded_text | multi-view | full | retriever | bm25-ident | 0.0056 | [-0.0041, 0.0153] | 19200 | 1 |
| B | embedded_text | terse | full | retriever | bm25-ident | -0.0539 | [-0.0738, -0.0340] | 19200 | 1 |
| B | embedded_text | descriptive | full | retriever | hybrid | 0.0060 | [-0.0003, 0.0123] | 19200 | 1 |
| B | embedded_text | multi-view | full | retriever | hybrid | 0.0048 | [-0.0013, 0.0109] | 19200 | 1 |
| B | embedded_text | terse | full | retriever | hybrid | -0.0101 | [-0.0181, -0.0022] | 19200 | 1 |
| B | embedded_text | descriptive | full | filter | off | 0.0037 | [-0.0012, 0.0086] | 38400 | 1 |
| B | embedded_text | multi-view | full | filter | off | 0.0056 | [0.0004, 0.0107] | 38400 | 1 |
| B | embedded_text | terse | full | filter | off | -0.0519 | [-0.0665, -0.0373] | 38400 | 1 |
| B | embedded_text | descriptive | full | filter | on | 0.0032 | [-0.0042, 0.0105] | 28800 | 1 |
| B | embedded_text | multi-view | full | filter | on | 0.0055 | [-0.0020, 0.0130] | 28800 | 1 |
| B | embedded_text | terse | full | filter | on | -0.0331 | [-0.0462, -0.0200] | 28800 | 1 |
| B | breadcrumb | long | none | partition | operation | -0.0009 | [-0.0053, 0.0035] | 33600 | 1 |
| B | breadcrumb | long | none | partition | operation+component | 0.0012 | [-0.0032, 0.0056] | 33600 | 1 |
| B | breadcrumb | long | none | embedded_text | full | 0.0006 | [-0.0051, 0.0063] | 16800 | 1 |
| B | breadcrumb | long | none | embedded_text | descriptive | -0.0009 | [-0.0063, 0.0045] | 16800 | 1 |
| B | breadcrumb | long | none | embedded_text | multi-view | -0.0012 | [-0.0065, 0.0041] | 16800 | 1 |
| B | breadcrumb | long | none | embedded_text | terse | 0.0021 | [-0.0058, 0.0101] | 16800 | 1 |
| B | breadcrumb | long | none | retriever | dense | 0.0007 | [-0.0031, 0.0046] | 19200 | 1 |
| B | breadcrumb | long | none | retriever | bm25-default | -0.0032 | [-0.0149, 0.0084] | 9600 | 1 |
| B | breadcrumb | long | none | retriever | bm25-ident | 0.0005 | [-0.0069, 0.0079] | 19200 | 1 |
| B | breadcrumb | long | none | retriever | hybrid | 0.0009 | [-0.0033, 0.0051] | 19200 | 1 |
| B | breadcrumb | long | none | filter | off | -0.0003 | [-0.0040, 0.0035] | 38400 | 1 |
| B | breadcrumb | long | none | filter | on | 0.0007 | [-0.0047, 0.0062] | 28800 | 1 |
| B | retriever | bm25-default | dense | partition | operation | -0.1059 | [-0.1446, -0.0673] | 19200 | 1 |
| B | retriever | bm25-ident | dense | partition | operation | -0.0542 | [-0.0773, -0.0312] | 33600 | 1 |
| B | retriever | hybrid | dense | partition | operation | -0.0008 | [-0.0045, 0.0029] | 33600 | 1 |
| B | retriever | bm25-default | dense | partition | operation+component | -0.0942 | [-0.1299, -0.0584] | 19200 | 1 |
| B | retriever | bm25-ident | dense | partition | operation+component | -0.0527 | [-0.0754, -0.0300] | 33600 | 1 |
| B | retriever | hybrid | dense | partition | operation+component | -0.0060 | [-0.0108, -0.0012] | 33600 | 1 |
| B | retriever | bm25-default | dense | embedded_text | full | -0.0679 | [-0.1013, -0.0345] | 9600 | 1 |
| B | retriever | bm25-ident | dense | embedded_text | full | -0.0437 | [-0.0646, -0.0227] | 16800 | 1 |
| B | retriever | hybrid | dense | embedded_text | full | -0.0054 | [-0.0112, 0.0004] | 16800 | 1 |
| B | retriever | bm25-default | dense | embedded_text | descriptive | -0.0652 | [-0.0979, -0.0326] | 9600 | 1 |
| B | retriever | bm25-ident | dense | embedded_text | descriptive | -0.0469 | [-0.0691, -0.0246] | 16800 | 1 |
| B | retriever | hybrid | dense | embedded_text | descriptive | -0.0031 | [-0.0080, 0.0018] | 16800 | 1 |
| B | retriever | bm25-default | dense | embedded_text | multi-view | -0.0613 | [-0.0926, -0.0301] | 9600 | 1 |
| B | retriever | bm25-ident | dense | embedded_text | multi-view | -0.0420 | [-0.0625, -0.0215] | 16800 | 1 |
| B | retriever | hybrid | dense | embedded_text | multi-view | -0.0048 | [-0.0101, 0.0005] | 16800 | 1 |
| B | retriever | bm25-default | dense | embedded_text | terse | -0.2057 | [-0.2612, -0.1502] | 9600 | 1 |
| B | retriever | bm25-ident | dense | embedded_text | terse | -0.0814 | [-0.1119, -0.0508] | 16800 | 1 |
| B | retriever | hybrid | dense | embedded_text | terse | -0.0002 | [-0.0067, 0.0063] | 16800 | 1 |
| B | retriever | bm25-default | dense | breadcrumb | none | -0.0981 | [-0.1346, -0.0616] | 19200 | 1 |
| B | retriever | bm25-ident | dense | breadcrumb | none | -0.0534 | [-0.0762, -0.0306] | 33600 | 1 |
| B | retriever | hybrid | dense | breadcrumb | none | -0.0035 | [-0.0076, 0.0007] | 33600 | 1 |
| B | retriever | bm25-default | dense | breadcrumb | long | -0.1020 | [-0.1399, -0.0640] | 19200 | 1 |
| B | retriever | bm25-ident | dense | breadcrumb | long | -0.0535 | [-0.0765, -0.0305] | 33600 | 1 |
| B | retriever | hybrid | dense | breadcrumb | long | -0.0033 | [-0.0073, 0.0008] | 33600 | 1 |
| B | retriever | bm25-default | dense | filter | off | -0.1000 | [-0.1368, -0.0633] | 38400 | 1 |
| B | retriever | bm25-ident | dense | filter | off | -0.0438 | [-0.0656, -0.0221] | 38400 | 1 |
| B | retriever | hybrid | dense | filter | off | -0.0015 | [-0.0040, 0.0011] | 38400 | 1 |
| B | retriever | bm25-default | dense | filter | on | n/a | [n/a, n/a] | 0 | 1 |
| B | retriever | bm25-ident | dense | filter | on | -0.0664 | [-0.0909, -0.0418] | 28800 | 1 |
| B | retriever | hybrid | dense | filter | on | -0.0059 | [-0.0119, 0.0001] | 28800 | 1 |
| B | filter | on | off | partition | operation | -0.0439 | [-0.0634, -0.0244] | 28800 | 1 |
| B | filter | on | off | partition | operation+component | -0.0431 | [-0.0623, -0.0238] | 28800 | 1 |
| B | filter | on | off | embedded_text | full | -0.0405 | [-0.0600, -0.0211] | 14400 | 1 |
| B | filter | on | off | embedded_text | descriptive | -0.0405 | [-0.0600, -0.0210] | 14400 | 1 |
| B | filter | on | off | embedded_text | multi-view | -0.0393 | [-0.0585, -0.0200] | 14400 | 1 |
| B | filter | on | off | embedded_text | terse | -0.0536 | [-0.0749, -0.0324] | 14400 | 1 |
| B | filter | on | off | breadcrumb | none | -0.0435 | [-0.0628, -0.0241] | 28800 | 1 |
| B | filter | on | off | breadcrumb | long | -0.0435 | [-0.0629, -0.0241] | 28800 | 1 |
| B | filter | on | off | retriever | dense | -0.0345 | [-0.0525, -0.0165] | 19200 | 1 |
| B | filter | on | off | retriever | bm25-default | n/a | [n/a, n/a] | 0 | 1 |
| B | filter | on | off | retriever | bm25-ident | -0.0570 | [-0.0781, -0.0360] | 19200 | 1 |
| B | filter | on | off | retriever | hybrid | -0.0389 | [-0.0589, -0.0190] | 19200 | 1 |

## Results per query style and per overlap bin

The carried configurations, the control cell and operation + full + dense on the grid decision set.

| cell | breakdown | group | queries | recall@10 | MRR |
|---|---|---|---|---|---|
| `operation.terse.long.hybrid.off` | style | human | 300 | 0.772 | 0.437 |
| `operation.terse.long.hybrid.off` | style | llm | 300 | 0.983 | 0.828 |
| `operation.terse.long.hybrid.off` | overlap | 0 to 0.2 | 402 | 0.820 | 0.512 |
| `operation.terse.long.hybrid.off` | overlap | 0.2 to 0.5 | 177 | 0.994 | 0.865 |
| `operation.terse.long.hybrid.off` | overlap | above 0.5 | 21 | 1.000 | 0.976 |
| `operation.multi-view.none.dense.off` | style | human | 300 | 0.822 | 0.563 |
| `operation.multi-view.none.dense.off` | style | llm | 300 | 0.987 | 0.889 |
| `operation.multi-view.none.dense.off` | overlap | 0 to 0.2 | 402 | 0.864 | 0.640 |
| `operation.multi-view.none.dense.off` | overlap | 0.2 to 0.5 | 177 | 0.983 | 0.892 |
| `operation.multi-view.none.dense.off` | overlap | above 0.5 | 21 | 1.000 | 0.976 |
| `recursive-json.none.dense.off` | style | human | 300 | 0.597 | 0.366 |
| `recursive-json.none.dense.off` | style | llm | 300 | 0.918 | 0.692 |
| `recursive-json.none.dense.off` | overlap | 0 to 0.2 | 402 | 0.672 | 0.434 |
| `recursive-json.none.dense.off` | overlap | 0.2 to 0.5 | 177 | 0.924 | 0.711 |
| `recursive-json.none.dense.off` | overlap | above 0.5 | 21 | 1.000 | 0.811 |
| `operation.full.none.dense.off` | style | human | 300 | 0.803 | 0.549 |
| `operation.full.none.dense.off` | style | llm | 300 | 0.972 | 0.829 |
| `operation.full.none.dense.off` | overlap | 0 to 0.2 | 402 | 0.846 | 0.620 |
| `operation.full.none.dense.off` | overlap | 0.2 to 0.5 | 177 | 0.972 | 0.818 |
| `operation.full.none.dense.off` | overlap | above 0.5 | 21 | 0.976 | 0.933 |

## Full-set measure and pointer recall

| cell | full set@10 (multi-operation queries) | pointer recall@10 (field-level queries) |
|---|---|---|
| `operation.terse.long.hybrid.off` | 0.750 | 0.333 |
| `operation.multi-view.none.dense.off` | 0.717 | 0.375 |
| `recursive-json.none.dense.off` | 0.567 | 0.633 |
| `operation.full.none.dense.off` | 0.700 | 0.358 |

Under operation+component a result list holds no component content, so a field-level gold pointer under components never counts for pointer recall there (ruling R22e).

## Filter false-negative rate (ruling R23)

Read literally, the card's clause counts only queries with no filterable term, which the filter never narrows, so the rate is zero for every cell by construction. Under ruling R23 it is the share of decision-set queries for which, after the rerun rule, some gold operation is outside the candidate set and no listed equivalent remains; F = on is disqualified under this reading when it exceeds 2%. The user ruled for this reading on 2026-11-18 (the card's Addendum 2 D).

| cell | rate under R23 | literal reading | queries rerun without the filter | disqualified under R23 |
|---|---|---|---|---|
| `leaf.long.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `leaf.long.dense.on` | 8.8% | 0.0% | 37 | yes |
| `leaf.long.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `leaf.none.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `leaf.none.dense.on` | 8.8% | 0.0% | 37 | yes |
| `leaf.none.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `leaf.short.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.descriptive.long.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.descriptive.long.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.descriptive.long.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.descriptive.none.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.descriptive.none.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.descriptive.none.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.full.long.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.full.long.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.full.long.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.full.none.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.full.none.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.full.none.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.multi-view.long.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.multi-view.long.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.multi-view.long.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.multi-view.none.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.multi-view.none.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.multi-view.none.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.terse.long.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.terse.long.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.terse.long.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.terse.none.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.terse.none.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation+component.terse.none.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation.descriptive.long.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation.descriptive.long.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation.descriptive.long.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation.descriptive.none.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation.descriptive.none.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation.descriptive.none.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation.full.long.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation.full.long.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation.full.long.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation.full.none.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation.full.none.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation.full.none.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation.multi-view.long.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation.multi-view.long.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation.multi-view.long.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation.multi-view.none.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation.multi-view.none.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation.multi-view.none.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation.terse.long.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation.terse.long.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation.terse.long.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `operation.terse.none.bm25-ident.on` | 8.8% | 0.0% | 37 | yes |
| `operation.terse.none.dense.on` | 8.8% | 0.0% | 37 | yes |
| `operation.terse.none.hybrid.on` | 8.8% | 0.0% | 37 | yes |
| `recursive-json.long.bm25-ident.on` | 8.5% | 0.0% | 37 | yes |
| `recursive-json.long.dense.on` | 8.5% | 0.0% | 37 | yes |
| `recursive-json.long.hybrid.on` | 8.5% | 0.0% | 37 | yes |
| `recursive-json.none.bm25-ident.on` | 8.5% | 0.0% | 37 | yes |
| `recursive-json.none.dense.on` | 8.5% | 0.0% | 37 | yes |
| `recursive-json.none.hybrid.on` | 8.5% | 0.0% | 37 | yes |
| `window-512.long.bm25-ident.on` | 7.3% | 0.0% | 37 | yes |
| `window-512.long.dense.on` | 7.3% | 0.0% | 37 | yes |
| `window-512.long.hybrid.on` | 7.3% | 0.0% | 37 | yes |
| `window-512.none.bm25-ident.on` | 7.3% | 0.0% | 37 | yes |
| `window-512.none.dense.on` | 7.3% | 0.0% | 37 | yes |
| `window-512.none.hybrid.on` | 7.3% | 0.0% | 37 | yes |

## Truncation and chunk sizes

Truncation per (partition, embedded text, breadcrumb), in the embedding model's own tokens; the breadcrumb and the text share its 512 tokens (ruling R24d).

| partition | embedded text | breadcrumb | truncated |
|---|---|---|---|
| leaf | n/a | long | 0.1% |
| leaf | n/a | none | 0.0% |
| operation | descriptive | long | 2.1% |
| operation | descriptive | none | 1.9% |
| operation | full | long | 37.7% |
| operation | full | none | 35.4% |
| operation | multi-view | long | 13.3% |
| operation | multi-view | none | 12.5% |
| operation | terse | long | 0.0% |
| operation | terse | none | 0.0% |
| operation+component | descriptive | long | 1.0% |
| operation+component | descriptive | none | 0.9% |
| operation+component | full | long | 23.9% |
| operation+component | full | none | 22.4% |
| operation+component | multi-view | long | 8.3% |
| operation+component | multi-view | none | 7.7% |
| operation+component | terse | long | 0.0% |
| operation+component | terse | none | 0.0% |
| recursive-json | n/a | long | 0.8% |
| recursive-json | n/a | none | 0.5% |
| window-512 | n/a | long | 3.2% |
| window-512 | n/a | none | 0.0% |

- recursive-json: W = 224 o200k_base tokens; 1017 of 21301 chunks over W (4.8%), counted and not cut (ruling R18).
- window-512: W = 224 o200k_base tokens.

## Not decisive

Small W-GURU documents, W-BIG and the pooled scope change no decision; they are reported here.

| stage | workload | condition | cell | embedding model | queries | recall@10 | per 1k |
|---|---|---|---|---|---|---|---|
| confirmation | w-big | own | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.640 | 0.098 |
| confirmation | w-big | own | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.652 | 0.102 |
| confirmation | w-big | own | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.580 | 0.103 |
| confirmation | w-big | own | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.592 | 0.099 |
| confirmation | w-big | own | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.548 | 0.365 |
| confirmation | w-big | w-big-all | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.612 | 0.092 |
| confirmation | w-big | w-big-all | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.620 | 0.095 |
| confirmation | w-big | w-big-all | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.528 | 0.090 |
| confirmation | w-big | w-big-all | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.522 | 0.085 |
| confirmation | w-big | w-big-all | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.532 | 0.341 |
| confirmation | w-guru | pool-1 | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.925 | 0.244 |
| confirmation | w-guru | pool-1 | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.936 | 0.244 |
| confirmation | w-guru | pool-1 | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 900 | 0.918 | 0.252 |
| confirmation | w-guru | pool-1 | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 900 | 0.912 | 0.250 |
| confirmation | w-guru | pool-1 | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.818 | 0.469 |
| confirmation | w-guru | pool-10 | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.821 | 0.172 |
| confirmation | w-guru | pool-10 | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.842 | 0.176 |
| confirmation | w-guru | pool-10 | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 900 | 0.754 | 0.169 |
| confirmation | w-guru | pool-10 | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 900 | 0.724 | 0.156 |
| confirmation | w-guru | pool-10 | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.722 | 0.411 |
| confirmation | w-guru | pool-30 | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.747 | 0.160 |
| confirmation | w-guru | pool-30 | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.778 | 0.171 |
| confirmation | w-guru | pool-30 | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 900 | 0.680 | 0.162 |
| confirmation | w-guru | pool-30 | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 900 | 0.665 | 0.157 |
| confirmation | w-guru | pool-30 | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.663 | 0.382 |
| confirmation | w-guru | w-guru-all | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.690 | 0.136 |
| confirmation | w-guru | w-guru-all | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.725 | 0.145 |
| confirmation | w-guru | w-guru-all | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 900 | 0.648 | 0.151 |
| confirmation | w-guru | w-guru-all | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 900 | 0.621 | 0.141 |
| confirmation | w-guru | w-guru-all | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | 900 | 0.607 | 0.353 |
| grid | w-guru | own | `leaf.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 0.728 | 1.403 |
| grid | w-guru | own | `leaf.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 0.705 | 1.379 |
| grid | w-guru | own | `leaf.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.665 | 1.382 |
| grid | w-guru | own | `leaf.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.795 | 1.961 |
| grid | w-guru | own | `leaf.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.752 | 1.865 |
| grid | w-guru | own | `leaf.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.787 | 1.655 |
| grid | w-guru | own | `leaf.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.748 | 1.628 |
| grid | w-guru | own | `leaf.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 0.747 | 1.658 |
| grid | w-guru | own | `leaf.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 0.730 | 1.670 |
| grid | w-guru | own | `leaf.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.685 | 1.657 |
| grid | w-guru | own | `leaf.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.848 | 1.868 |
| grid | w-guru | own | `leaf.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.798 | 1.764 |
| grid | w-guru | own | `leaf.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.843 | 1.942 |
| grid | w-guru | own | `leaf.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.800 | 1.855 |
| grid | w-guru | own | `leaf.short.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 0.718 | 1.574 |
| grid | w-guru | own | `leaf.short.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 0.730 | 1.596 |
| grid | w-guru | own | `leaf.short.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.688 | 1.616 |
| grid | w-guru | own | `operation+component.descriptive.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.descriptive.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.descriptive.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.descriptive.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.descriptive.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.descriptive.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.descriptive.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.descriptive.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.descriptive.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.descriptive.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.descriptive.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.descriptive.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.descriptive.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.descriptive.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.full.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.full.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.full.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.full.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.full.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.full.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.full.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.full.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.full.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.full.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.full.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.full.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.full.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.full.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.multi-view.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.multi-view.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.multi-view.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.multi-view.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.multi-view.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.multi-view.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.multi-view.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.multi-view.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.multi-view.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.multi-view.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.multi-view.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.multi-view.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.multi-view.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.terse.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.terse.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.terse.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.terse.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.terse.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.terse.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.terse.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.terse.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.terse.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.terse.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.terse.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation+component.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation+component.terse.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.descriptive.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.descriptive.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.descriptive.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.descriptive.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.descriptive.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.descriptive.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.descriptive.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.descriptive.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.descriptive.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.descriptive.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.descriptive.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.descriptive.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.descriptive.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.descriptive.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.full.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.full.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.full.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.full.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.full.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.full.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.full.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.full.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.full.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.full.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.full.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.full.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.full.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.multi-view.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.multi-view.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.multi-view.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.multi-view.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.multi-view.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.multi-view.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.multi-view.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.multi-view.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.multi-view.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.multi-view.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.multi-view.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.multi-view.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.multi-view.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.terse.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.terse.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.terse.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.terse.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.terse.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.terse.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.terse.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.terse.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.terse.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.terse.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.terse.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 1.000 | 0.345 |
| grid | w-guru | own | `operation.terse.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.933 | 0.397 |
| grid | w-guru | own | `recursive-json.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 0.835 | 0.464 |
| grid | w-guru | own | `recursive-json.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 0.853 | 0.461 |
| grid | w-guru | own | `recursive-json.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.803 | 0.442 |
| grid | w-guru | own | `recursive-json.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.913 | 0.518 |
| grid | w-guru | own | `recursive-json.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.867 | 0.500 |
| grid | w-guru | own | `recursive-json.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.923 | 0.506 |
| grid | w-guru | own | `recursive-json.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.868 | 0.484 |
| grid | w-guru | own | `recursive-json.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 0.850 | 0.478 |
| grid | w-guru | own | `recursive-json.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 0.857 | 0.472 |
| grid | w-guru | own | `recursive-json.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.807 | 0.453 |
| grid | w-guru | own | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.940 | 0.554 |
| grid | w-guru | own | `recursive-json.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.883 | 0.524 |
| grid | w-guru | own | `recursive-json.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.930 | 0.518 |
| grid | w-guru | own | `recursive-json.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.873 | 0.491 |
| grid | w-guru | own | `window-512.long.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 0.883 | 0.462 |
| grid | w-guru | own | `window-512.long.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 0.888 | 0.464 |
| grid | w-guru | own | `window-512.long.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.858 | 0.457 |
| grid | w-guru | own | `window-512.long.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.925 | 0.483 |
| grid | w-guru | own | `window-512.long.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.900 | 0.479 |
| grid | w-guru | own | `window-512.long.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.920 | 0.480 |
| grid | w-guru | own | `window-512.long.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.895 | 0.476 |
| grid | w-guru | own | `window-512.none.bm25-default.off` | BAAI/bge-small-en-v1.5 | 300 | 0.893 | 0.467 |
| grid | w-guru | own | `window-512.none.bm25-ident.off` | BAAI/bge-small-en-v1.5 | 300 | 0.887 | 0.464 |
| grid | w-guru | own | `window-512.none.bm25-ident.on` | BAAI/bge-small-en-v1.5 | 300 | 0.857 | 0.456 |
| grid | w-guru | own | `window-512.none.dense.off` | BAAI/bge-small-en-v1.5 | 300 | 0.950 | 0.498 |
| grid | w-guru | own | `window-512.none.dense.on` | BAAI/bge-small-en-v1.5 | 300 | 0.920 | 0.491 |
| grid | w-guru | own | `window-512.none.hybrid.off` | BAAI/bge-small-en-v1.5 | 300 | 0.947 | 0.494 |
| grid | w-guru | own | `window-512.none.hybrid.on` | BAAI/bge-small-en-v1.5 | 300 | 0.915 | 0.487 |
| recheck | w-big | own | `operation.multi-view.none.dense.off` | openai/text-embedding-3-large | 300 | 0.813 | 0.092 |
| recheck | w-big | own | `operation.terse.long.hybrid.off` | openai/text-embedding-3-large | 300 | 0.617 | 0.106 |
| recheck | w-guru | own | `operation.full.long.dense.off` | openai/text-embedding-3-large | 300 | 1.000 | 0.345 |
| recheck | w-guru | own | `operation.full.none.dense.off` | openai/text-embedding-3-large | 300 | 1.000 | 0.345 |
| recheck | w-guru | own | `operation.multi-view.none.dense.off` | openai/text-embedding-3-large | 300 | 1.000 | 0.345 |
| recheck | w-guru | own | `operation.terse.long.hybrid.off` | openai/text-embedding-3-large | 300 | 1.000 | 0.345 |

### W-BIG per specification

| stage | condition | cell | embedding model | specification | queries | recall@10 |
|---|---|---|---|---|---|---|
| confirmation | own | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.745 |
| confirmation | own | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.545 |
| confirmation | own | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.630 |
| confirmation | own | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.760 |
| confirmation | own | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.585 |
| confirmation | own | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.610 |
| confirmation | own | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.680 |
| confirmation | own | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.485 |
| confirmation | own | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.575 |
| confirmation | own | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.695 |
| confirmation | own | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.490 |
| confirmation | own | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.590 |
| confirmation | own | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.665 |
| confirmation | own | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.490 |
| confirmation | own | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.490 |
| confirmation | w-big-all | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.725 |
| confirmation | w-big-all | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.510 |
| confirmation | w-big-all | `operation.full.none.dense.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.600 |
| confirmation | w-big-all | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.740 |
| confirmation | w-big-all | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.540 |
| confirmation | w-big-all | `operation.multi-view.none.dense.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.580 |
| confirmation | w-big-all | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.640 |
| confirmation | w-big-all | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.375 |
| confirmation | w-big-all | `operation.terse.long.hybrid.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.570 |
| confirmation | w-big-all | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.665 |
| confirmation | w-big-all | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.365 |
| confirmation | w-big-all | `operation.terse.none.hybrid.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.535 |
| confirmation | w-big-all | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | github_api.github.com.json | 100 | 0.645 |
| confirmation | w-big-all | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | kubernetes_swagger.json | 100 | 0.460 |
| confirmation | w-big-all | `recursive-json.none.dense.off` | BAAI/bge-small-en-v1.5 | stripe_spec3.json | 100 | 0.490 |
| recheck | own | `operation.multi-view.none.dense.off` | openai/text-embedding-3-large | github_api.github.com.json | 100 | 0.860 |
| recheck | own | `operation.multi-view.none.dense.off` | openai/text-embedding-3-large | kubernetes_swagger.json | 100 | 0.755 |
| recheck | own | `operation.multi-view.none.dense.off` | openai/text-embedding-3-large | stripe_spec3.json | 100 | 0.825 |
| recheck | own | `operation.terse.long.hybrid.off` | openai/text-embedding-3-large | github_api.github.com.json | 100 | 0.665 |
| recheck | own | `operation.terse.long.hybrid.off` | openai/text-embedding-3-large | kubernetes_swagger.json | 100 | 0.570 |
| recheck | own | `operation.terse.long.hybrid.off` | openai/text-embedding-3-large | stripe_spec3.json | 100 | 0.615 |

## Spend

Logged spend USD 0.6682. OpenRouter credit balance USD 7.6572 before the run and USD 7.0173 after.

## Rulings for Gate 2

Every gap-filling ruling, the orchestrator's and each reported on a PRB ticket, for the user to rule on.

### R1 Breadcrumb and text for leaves and chunks (PRB-03).

Leaf segment text: its RFC 9535 Normalized Path plus its value, as phase 0 embedded it.
Long breadcrumb for a leaf: the document title, the owning operation's method and path when it
has one, and the leaf's full JSON Pointer.
Long breadcrumb for a window-512 or recursive-json chunk: the document title, the longest common
JSON Pointer prefix of the chunk's covered pointers, and the method and path when that prefix lies
inside one operation's subtree. Chunk text is the chunk's own text.

### R2 Filter on segments and chunks without an owning operation (PRB-05).

A chunk or leaf passes an extracted filter when any operation its covered pointers attribute to
(the scorer's attribution rule) passes it. A segment or chunk that attributes to no operation
(component segments, leaves outside every operation) is never excluded by the filter.

### R3 Operation+component expansion (PRB-01).

The operations that reference a component are those whose subtree reaches it through reference
edges, directly or through other components. Only operations inside the query's scope and
candidate set enter. They are ordered by their own retrieval score; operations with no score
follow in document order. The component's own text is never a separate result.

### R4 How many configurations are carried, and ties (PRB-07).

Carry the top two eligible cells by the card's primary ordering when two or more are eligible,
one when only one is. An exact tie is broken by the card's next criterion, then by its complexity
preference order, then by cell id, so the outcome is deterministic.

### R5 Freeze ordering: PHC-08 (contracts at 1.0) waits on PHC-01..06 only; the GPU cache filler

(PHC-07) changes no contract. PRB-08 waits on PHC-08 so its recorded-run paths can be exercised.

### R6 Layout of P1 experiment code (from #27's blocked report).

The card's directory experiments/phase_1/P1-retrieval/ is a uv workspace member: its own
pyproject.toml (distribution "p1-retrieval", import package "p1_retrieval" under src/), declaring
the experiment's own dependencies (bm25s, langchain-text-splitters, tiktoken, ...). The root
workspace lists it as a member and the root dev group includes it, so `uv run pytest` imports
p1_retrieval. The product package never depends on it. Run outputs (tables, manifest, cost log,
VERDICT.md) go in the same directory. Tests import p1_retrieval, never via sys.path.

### R7 Config edits. The implementer contract forbids editing pyproject; dependency and workspace-member

config is made by the orchestrator under the user's authority (or by an implementer on the
orchestrator's explicit instruction, said in the ship ledger). #29's member config was committed by
the orchestrator (90fe5fd), byte-identical to #27's.

### R8 bge-small query prefix and the cache key (from #17's Spec review).

The default LocalEmbedder for bge-small-en-v1.5 adds no prefix in either mode, matching phase 0's
control arm (query_prefix ""), the configuration the P1 card carries. The cache key changes
whenever the exact model input changes. A revision must be a 40-hex commit hash. BAAI's own ONNX
export at a pinned commit is accepted (the spec allows fastembed's files, it does not require them).
Cost if wrong: dense cells can be rerun with the instruction prefix at the cost of query embeddings.

### R9 Recorded-run gate (from #19's Spec review).

check_recordable returns a permit carrying the start commit; finish_run takes that permit for a
recorded run (None for scratch). Reachability is checked against origin/development when that ref
exists, else local development; neither resolving is one collected condition, reported with the
others. A run with a failed cell that the cap then stops has status `stopped`, failed cells listed.

### R10 Routing, spend and the factory-bypass scope (from #18's Spec review).

a) Criterion 7's scope is experiment code from phase 1 on plus the evaluation package;
experiments/phase_0 is a frozen record the harness never runs and is exempt (the test names the
exemption). The scan detects generic HTTP clients (httpx, requests, urllib.request, provider
SDKs) as well as the named clients, outside the client factory and the product's remote module.
b) A paid call whose reply has no usage.cost fails closed: cost estimated from the reply's token
usage at a per-model price the caller configures, logged marked estimated, counted toward the
cap; with neither cost nor a configured price, the call raises.
c) Data class is declared per workload as data in the evaluation package: W-REST restricted, W-PM
restricted (it holds the Twitter collection), W-GURU, W-SOC and W-BIG open. The client factory
takes the workload and looks its class up.
d) A client copies its routing at construction.
e) "Local model" means a listener on a loopback address. Hosted providers (Groq, OpenRouter) are
never accepted at a loopback address (Standards finding on #18): tests stand stubs up as local.
Other rulings recorded in ship ledgers: #15 provisional Entry shape (candidates carry texts and
filterable values); #15 Behaviour 5 source access belongs to #16; 1-based positions and three-part
versions (1.0 is written 1.0.0); #17 a cache root is refused only when git would track it.
f) (from #18 run-tests) Any reply that carries usage.cost is logged and counted toward the cap,
whatever the provider (a local stub reporting a cost is metered); a reply with no usage.cost is
estimated whenever a price is configured (configuring a price declares the call paid); with no
price, a paid hosted provider raises MissingCost and a local or Groq free call logs nothing.
g) (from #27 Spec re-reviews) bm25-ident keeps an acronym whole before a bare plural "s" (IDs,
URLs, APIs stay ids, urls, apis) and otherwise splits an acronym from the following capitalised
word, two-letter words included (getUserIDByName -> get, user, id, name; convertXMLToJSON ->
convert, xml, json; HTTPServer -> http, server)). Limit: a two-letter word ending in s (As, Is, Us)
after an acronym reads as a plural and is not split (URLAsString -> urlas, string); letter case
alone cannot tell them apart, and as/is are stopwords. Criterion 1's examples lose stopword and
one-letter parts under R11b (getUserById -> get, user, id), a ruled difference from the ticket
text that Gate 2 sees.

### R11 Retriever measurement rules (2026-11-12, from #27's Spec review).

a) Hybrid fusion: a member list contributes 1/(60 + rank) only for candidates it scores above zero
(BM25 score > 0; dense scores every admitted candidate); a candidate a list does not match gets
no term from it. Each member is read to its full admitted depth. No document-order bias.
b) Tokenizers: bm25-default is the library's default tokenizer as the spec says (bm25s defaults,
English stopwords included). bm25-ident splits identifiers (camelCase, snake_case, kebab-case,
path segments) and then applies exactly the same default rules (lower-case, Unicode letters,
the same stopword list and minimum token length), so the bm25-default vs bm25-ident contrast
isolates identifier splitting.
c) Constraints: a prefix constraint matches at path-segment boundaries ("/pets" admits "/pets" and
"/pets/{id}", not "/petstore"); exact match compares type and value (True is not 1). One shared
definition, used by the retrievers and by the filter (PRB-05).
d) Latency: a retriever's query latency includes embedding the query with the local embedder, not
served from the cache (the runner, PRB-08, times it that way).
Known gap for PRB-08 (#31): Entry carries one tuple of texts for both hybrid members; if the card's
breadcrumb fallback (breadcrumb only in the BM25 field) is carried, hybrid needs separate dense and
BM25 texts.

### R12 Unit graph decisions ratified (2026-11-12, from #16's implementer rulings).

a) Parameter and response units are the reusable ones (3.x components.parameters/responses, 2.0
top-level parameters/responses); inline parameters and responses stay inside their operation's
unit as its leaves. Reason: the operation partition is one unit per method + path with its own
content; splitting inline content into child units would make every operation segment gather
children. Spec 3's "every ... parameter and response" read as every reusable one.
b) Structural parent and child edges are emitted beside the parent and children fields.
c) ref.cycle is reported at info (spec 9: never error-level); cycles are found over references.
d) The parsed source document is held outside the serialised fields (spec 5), so equality and
serialisation ignore it.
e) The unit-count cap is enforced by the adapter (the loader cannot count units).
f) Units of an unknown-minor document (openapi 3.2.0) carry the declared version "3.2.0" and are
read under 3.1 rules.
g) A unit id's document part (and Hit.document) is the document's path relative to its workload
directory, the string queries.jsonl names (from #20's scorer).

### R13 Scoring measures (2026-11-12, from #20's Spec review).

a) Overlap: the share of a query's distinct content words found among the words of its gold
operations' path segments, operationIds and summaries (union over gold operations and candidate
files). Words: split at case and digit changes and non-letters, lower-cased, two or more
letters, minus the same English stopword list the BM25 tokenizers use (R11b). No plural folding
or other rule tuned against the measured values. The card's 2026-11-11 figures (0.11 / 0.45 /
0.35 / 0.39) were measured with a rule not recorded in the repo; VERDICT.md reports both.
b) Identifier flag: the query contains, case-insensitively as a whole token, the operationId of a
gold operation, or a literal path matching a gold operation's path template (a template
parameter matches any one concrete segment: /pets/42 matches /pets/{petId}).
c) Pointer recall: a hit counts for the gold pointer when one of its covered pointers equals the
gold pointer, is an ancestor of it (the hit contains the field) or is a descendant of it (the
hit lies inside the field). Reason: the gold pointer names where the answer lives; strict
containment would leave leaf segments unable to score on node-level gold pointers and the card's
"leaf wins pointer recall" hypothesis untestable. Score.pointer's description says so.
d) An operation segment's covered set includes the source pointers of its inherited values (the
path-level parameters section 2.1 copies into the operation), so they earn pointer recall.
e) Author: W-REST queries are labelled "restbench" and W-SOC queries "socbench" (two upstream
author groups), W-GURU, W-BIG and W-PM from query_meta.jsonl.
f) Pooled conditions (all W-GURU, the W-BIG union, seeded pools of 1, 10 and 30 including the
query's own document) are built by the runner (#31, PRB-08); the scorer only honours a scope.

### R14 The P1 analysis (2026-11-12, from #29's reviews). FLAG FOR GATE 2: a) touches a card statement. (flagged for Gate 2)

a) The card's models are not fully estimable: the grid never pairs bm25-default with F on, so the
R:F term (and P:H for conditional H = short cells) is rank-deficient, contrary to Addendum 1 C's
"estimable by construction". The pre-registered formula is kept; lme4 drops the inestimable
columns and the analysis records which. Each contrast is computed where it is estimable: the
retriever's levels compared at F off (all four retrievers), the filter's levels compared over
the three retrievers that run both F levels, short breadcrumb only over the cells that have it.
VERDICT.md states this as a limit of the card's analysis, for the user to rule on at Gate 2.
b) Reference levels are the card's control cell: P recursive-json, R dense, F off, H none; E full
(model B; operation + full + dense is the card's other named comparator).
c) A factor is inert when every pairwise contrast between its levels has its 95% interval inside
the 3-point margin (reference-independent); a level is inert when its contrast against the
reference is.
d) Effects on the recall scale are average marginal effects: emmeans counterfactual averaging over
the observed rows on the response scale (the mean of per-row predicted differences), not a
difference of back-transformed log-odds means.
e) Every fit step's outcome is recorded: step 1's warnings, errors and singularity; step 2's
optimizer spread; step 3 likewise; step 4 reached or not. Interactions: steps 1 to 3 report
each two-way interaction as simple effects (the effect of one factor within each level of the
other) so VERDICT.md can say which factors interact; no new decision criterion is invented.
f) The per-query table is a versioned data contract declared like every other (a Contract
subclass with schema_version, listed and schema-exported); R refuses a table by the same rule
as Contract (other major, or any part at 0.x), checking the version before the columns.
g) The analysis timeout is the card's run budget remainder, at most 4 hours; a timeout in steps 1
to 3 still falls back to step 4 rather than giving no analysis.

### R15 Corpus property tests when the corpus is not built (2026-11-12, spec Failure 44 vs the test hygiene

hook). Spec 44 requires them to be skipped and say so; the test-author's hook refuses skip markers.
They are not collected when the built corpus is absent (a conftest collection hook, not a skip
marker), and the run prints a terminal-summary line naming the missing corpus path and the tests not
collected, so they neither pass vacuously nor fail. Other corpus-reading tests (#20's loader tests)
fail naming the path.

### R16 The recorded run does not wait on the GPU cache filler (2026-11-12). Spec build 10: open workloads

"may be pre-filled on a Kaggle or Colab GPU by the evaluation package's cache filler"; the filler is
optional to the run. #21's Kaggle criteria are parked on the user (the upload is blocked by this
machine's permission settings), so #32 is unblocked from #21 and embeds on this machine's CPU unless
the user allows the upload before the run starts.

### R17 The unit graph, after #16's reviews (2026-11-12).

a) Document identity: a unit id's document part is the workload-relative path (R12g). The adapter
resolves relative-file references against the document's own location under a configured root
directory, and reattach(graph, root) loads graph.document relative to that root; so ids stay
machine-independent and the scorer's file match holds, while references and re-attachment work.
b) Inherited values follow OpenAPI's override rule: a path-level parameter is not inherited by an
operation that declares a parameter with the same name and in; path-level servers are not
inherited by an operation that declares its own servers.
c) A YAML value with no JSON form (binary, set, unknown tag) does not refuse the document: it is
kept as its string form and a diagnostic (warning) names its pointer. Only unparseable input and
caps refuse (spec 33, 34; rejected strict document failure).
d) A reference to a remote URL gets its own warning code, ref.remote (not ref.out_of_root, which spec
36 keeps for relative files outside the root); a non-pointer fragment is ref.dangling.
e) Ratified as built: an edge in a cycle reached only through optional properties carries no flag
(none of required-only, array, polymorphic applies) and the cycle is still reported; the alias cap
counts expansions of aliased containers (scalar aliases cannot grow a document); leaf class T is
assigned by the adapter's embeddable keys (spec 6); display names: path item "/<path>", parameter
and response by their component name, spec card info.title else the URI; size is the o200k_base
encode_ordinary count of the unit's minified subtree with descendant units cut.
f) Operations are the method entries under /paths, the units gold labels and the attribution rule
(/paths/<path>/<method>) name; callback and webhook operations stay inside their enclosing unit.
g) A non-string $ref, a path item that is not a mapping and an operation entry that is not a mapping
each get a diagnostic (structure warning) instead of passing as plain leaves.
h) Golden fixtures pin every field of every record exactly except free-text diagnostic messages;
sizes are derived in the test independently (tiktoken over the minified subtree, R17e); emission
order is not pinned (the spec names none); ref-edge paths in their emitted form (with /$ref).
i) Corpus property tests run over every built OpenAPI document (W-GURU, W-REST, W-BIG, W-SOC).

### R18 The recursive-json baseline (2026-11-12, from #25's Spec review). FLAG FOR GATE 2. (flagged for Gate 2)

a) recursive-json is stock LangChain RecursiveJsonSplitter: convert_lists on, max_chunk_size W
measured in o200k_base tokens, min_chunk_size at LangChain's own default derived from the maximum.
No post-pass re-cuts its chunks. The card pre-registers that splitter as the practitioner baseline
and the control cell's partition; criterion 2's "none exceeds W" came from the card's rationale for
W ("so neither baseline is cut off by the model"), and spec Behaviour 1 makes the card win on an
experimental choice. Chunks over W (1068 of 22789, 4.7 percent, at W = 224 on the 70 W-GURU
documents, measured 2026-11-12; corrects an earlier "about 1 percent": LangChain does not count the
ancestor keys it wraps a value in) are counted and reported, and model truncation is reported per
partition as the card requires. The difference is reported on #25.
b) calibrate_window counts through the repo's one definition of the model limit: the Embedder's
count_tokens and input_limit (LocalEmbedder pins the revision, clears truncation and padding on
its counter and reads the limit from the model's config). It takes no raw tokenizer, so W and
the truncation reported for embedded chunks come from the same counter. (Amended 2026-11-12
after #25's Standards review; supersedes "clears padding on the tokenizer it is given".)
c) Recording: calibrate_window returns W and its exceeding share, and the over-W counter returns the
count; the runner (#31, PRB-08) writes W, the share and the count into the run's configuration and
manifest. #31's implementer is told at claim time.

### R19 The P1 analysis's time limit and reproducibility (2026-11-12, from #29's Spec re-review). Supersedes (flagged for Gate 2)

R14g. FLAG FOR GATE 2.
a) No wall-clock time enters the analysis's decisions. Every fit and refit runs to lme4's own end under
fixed controls; step 2 refits across every available optimizer (they may run in parallel
processes). The step reached, the effects and every output are a function of the committed
tables and the seed only (criterion 7; card Addendum 1 C "can be rerun on its own").
b) The wall-clock limit (the run budget remainder, at most 4 hours, in a recorded run) is an outer
guard on the whole analysis process only. When it trips, the analysis fails as a whole: no
partial output is kept, the run records that the analysis did not finish (R9, stopped over
partial), and the analysis is rerun on its own from the committed tables, where the limit is a
parameter. A timeout never selects step 4. R14g's "a timeout in steps 1 to 3 still falls back to
step 4" is withdrawn: it made the step reached depend on the clock.
c) Step 2's spread is taken over the refits that returned, an optimizer that errors is recorded as
such, and fewer than two returned refits is not accepted.
d) Pairwise and simple-effect contrasts are computed wherever that contrast is estimable (R14a's
first sentence): within F on, hybrid and bm25-ident against dense are estimated; a factor's
inertness verdict still uses the comparison R14a names (retriever at F off).
e) The per-query table's value sets are the repo's own: workload and style from the evaluation
package's query types, retriever from the member's retriever levels; none is copied.
f) Gate 2 note (from #29's Spec re-review): with the outer guard failing the whole analysis, a slow fit (as
opposed to a failed one) leaves that run without a VERDICT.md until the analysis is rerun on its own;
the card says "a failed fit never blocks the verdict" and spec Behaviour 14 "a fit that reaches step 4
still yields a verdict". Measured: a card-sized table takes 36 min 45 s with step 1 clean.
g) Criterion 2's step-2 rejection is verified through the step-2 decision as a function of the refit
estimates: analysis.R runs main only when executed, so a test can source it and judge crafted
estimates (spread over 0.01, fewer than two returned) without a table that makes optimizers disagree.

### R20 The rule-tier filter (2026-11-12, from #28's implementation). FLAG FOR GATE 2. (flagged for Gate 2)

a) Zero candidates counts only the candidates the filter judges (those attributing to an operation; R2
exempts the rest). The rerun fires when no such candidate passes, so the same queries rerun under every
partition (38 of 900 on W-GURU) and F's rerun does not depend on P.
b) An operation's method and path are read from its pointer /paths/<path>/<method> (the gold labels' and the
attribution rule's identity); tags and enum values from its record's F values plus inherited F values.
c) Extraction names only values some operation of the scope holds, case-insensitive whole tokens; path-like
tokens hold "/". As built, 75 of 900 W-GURU queries (53 in the decision set) keep a filtered set without
a gold operation, mostly through short enum codes matching common words: the card's rule tier as written,
reported for PRB-07 and Gate 2, not changed.

### R21 The P1 member's PerQueryRow and the freeze (2026-11-12, #29 after #22 merged).

PerQueryRow is the P1 experiment member's own contract, outside the harness's frozen tier (R5, #22): it stays
at 0.1.0 while P1 is in flight and the recorded-run gate does not read it. The shared contract tests that
apply to every contract run over it (the serialised object carries its own schema_version; a reader refuses
another version by Contract's rule; the committed schema matches the code), through a list of their own; the
tests that assert the frozen tier is at 1.0 do not. The runner (#31) records its version in the manifest's
schema_versions.

### R22 The graph partitions (2026-11-12, from #24's implementation; text posted on #24). FLAG FOR GATE 2. (flagged for Gate 2)

a) A segment's hit text (what injected tokens count) is the text retrieval returns, independent of the
embedded view: an operation or component segment's minified subtree with $refs as pointers and an
operation's inherited values copied in; a leaf's RFC 9535 Normalized Path, ": ", and its value.
b) Component segments are component schemas only (3.x components/schemas, 2.0 definitions).
c) Expansion references start in an operation's subtree and its inherited $refs, follow every reference
sited under a referenced node, and stop at other files. W-GURU: 17049 operation-component pairs (6276
direct, 10773 transitive); 723 of 5113 component schemas reached by no operation.
d) The candidate set for expansion is the query's scope less what its filter excludes; unscored operations
follow in document order; a component never yields a result of its own.
e) Consequence for PRB-07 and Gate 2: an operation+component result list holds no component content, so a
field-level gold pointer under components never counts for pointer recall there (Addendum 1 B).
f) The leaf partition covers every leaf of every unit; a leaf's owner is the operation unit holding it.
g) Amended after #24's Spec review: an operation segment's hit text copies in the path-level PARAMETERS only, as
section 2.1 defines the operation level and phase 0 built it; path-level servers are not copied (no card
addendum licenses them). The covered pointers from jsonrag_eval.locators still name inherited servers' source
pointers (#20, outside #24); no gold pointer sits under a path item's servers, so no score changes; noted
for VERDICT.md.
h) expand_components reads each operation's own score from the ranking it is handed: the runner (#31) passes
the retriever's ranking at full admitted depth (every candidate scored), not a top-k cut, so referrers enter
by their own score and the list fills to k.

### R23 The filter false-negative rate (2026-11-12, from #28's Spec review; for #30 and #31). FLAG FOR GATE 2. (flagged for Gate 2)

The card's correctness clause ("the filter excludes the gold operation on under 2 percent of queries that
contain no filterable term") feeds the decision rule's disqualifier ("a filter false-negative rate above 2
percent"). Read on extraction, a query with no extracted term is never filtered, so the rate is zero by
construction and the disqualifier could never fire; that cannot be the card's intent. The rate is therefore
taken over the decision-set queries: the share for which, after the rerun rule (R20a), some gold operation is
outside the candidate set and none of its listed equivalents remains in it. A query with no extracted term
counts in the denominator and never as a false negative. VERDICT.md reports this rate beside the literal
reading (zero) and states that F = on is disqualified under this reading when it exceeds 2 percent; the user
rules. Implementer's survey on W-GURU (900 queries): 75 keep a filtered set without a gold operation, 53 in
the decision set.

### R24 Text builders: what the card leaves undefined (2026-11-14, from #26's Spec review). FLAG FOR GATE 2. (flagged for Gate 2)

a) Component schema segments (operation+component) read each E level by analogy with an operation: the
component's display name stands for method + path, its JSON Schema `title` for the summary, its
`description` for the description, and its property names for the parameter names. terse = display name +
title; descriptive = service title + display name + title + description + property names; full = the whole
schema minus examples; multi-view = max over the three. A part the schema lacks is left out.
b) "parent titles" in the long breadcrumb of an operation segment are the titles of its ancestors: the
document's info.title and the path item's `summary` when it has one (the path item's title-like field; its
description is not a title). Leaves and chunks keep R1.
c) Gate 2 note: "full: whole operation minus examples and requestBody" is read literally, as phase 0 built it:
Swagger 2.0 `in: body` and formData parameters stay (148 body parameters in 14 of 23 Swagger 2.0 W-GURU
documents), and x-example / x-examples / x-ms-examples stay (638 keys in 17 W-GURU documents).
d) Gate 2 note: the breadcrumb sits on the line above the text, so under bge-small's 512-token limit a long
breadcrumb pushes operation content out of a truncated text (the card: "embedded text and breadcrumb
compete for the same 512 tokens"); truncation is reported per (partition, embedded text, breadcrumb).

### R25 The decision rule and VERDICT.md (2026-11-14, from #30's implementation; the 17 implementer rulings are posted (flagged for Gate 2)

on #30). FLAG FOR GATE 2.
a) The 17 implementer rulings stand as posted (per 1k = mean recall@10 over mean injected tokens; a retriever's
p95 = its worst decision-set cell's p95; beat/tie/lose on recall@10 against the 3-point margin, exactly 3 a tie;
"order flips" = the two carried configurations swap on W-REST or W-SOC; disqualification and ranking read grid
rows on the decision set only; best E = full and best H = long take F from the first carried configuration).
b) The breadcrumb fallback needs, for each carried configuration with H other than none, its H = none twin in the
confirmation runs: the runner (#31) adds those twins to confirmation (the card's fallback cannot be judged
otherwise); until they exist VERDICT.md reports the fallback "not judged".
c) One VERDICT.md per recorded run, written by p1_retrieval.verdict.write_verdict after the analysis; the
run-records' lower-case verdict.md written before the analysis is retired (#34, built before #32).
d) Amended 2026-11-14 after #30's Spec review: the runner (#31) passes write_verdict EVERY orchestrator ruling
R1 onward (full text from this file; those marked FLAG FOR GATE 2 marked so in VERDICT.md) and every
implementer ruling the P1 tickets posted, as ticket criterion 12 and this file's header require; R13a's card
overlap figures travel in R13's text.
e) Gate 2 notes: the card's "Tuning workload: W-GURU (both styles separately)" is read as pooled recall@10 for
the margin and per-1k ordering, with human-style recall@5 the next criterion (the rule's own text);
write_verdict over a directory with no manifest (a scratch run) writes nothing and returns None, like a
partial or stopped run; the re-check judges W-GURU and W-REST and refuses when either is missing, and
VERDICT.md says when the W-BIG part of the re-check was skipped (Addendum 1 D).

### R26 Freezing the member contracts for the recorded run (2026-11-14, #31 claim). Amends R21.

#31's criterion ("both are at 1.0 and covered by the recorded run's version refusal") governs: #31 moves PerQueryRow
and CellSummary to 1.0.0 with their committed schemas, and the recorded run's gate (check_recordable or the card's
entry point) refuses while either is at 0.x, as it does for the frozen tier. The member-contract tests that pin 0.1.0
move to 1.0 in the same commit (as #22 did). R21's "stays at 0.1.0 while P1 is in flight" ends here.

### R27 #31's implementer rulings and the recorded run's time budget (2026-11-14, #31 hand-back; the 26 implementer (flagged for Gate 2)

rulings are posted on #31). FLAG FOR GATE 2.
a) The 26 implementer rulings stand as posted. The dry run is the card's: "A dry run on the first configuration
projects the total before the rest" (Spend) means real calls on the first configuration that embeds, cost
logged, the rest projected; no separate no-call estimate.
b) The card's budget is "240 minutes wall clock; embedding builds may run on a Kaggle or Colab GPU", so the card
expects the embedding vectors to be filled before the run's clock. The GPU filler (#21) is held on the user;
#32 fills the same on-disk cache with a scratch run of the card configuration on this machine's CPU (bge-small,
local onnxruntime; the re-check pointed at a loopback stub, so no paid call and no W-REST text leaves the
machine), then starts the recorded run from a clean tree. The recorded run re-reads every vector from the cache
keyed by (model revision, input hash), so the measures are the same as a cold run's; only the wall clock differs.
A recorded run that still overruns 240 minutes is recorded as stopped (R19b) and reported, never re-budgeted.
c) Spend risk carried to #32: if the rule carries a leaf configuration, the re-check is about 24M tokens (about
USD 3.2), over the USD 2.50 cap; the dry run's projection then stops the run before the next request, as the
card says. #32 reports this at Gate 2 rather than raising the cap; only the user can raise it.

### R28 (#13, 2026-11-16, one-shot resume)

Ruling: claims.md is hand-edited at the HumanMCP row and annotated ("Post-generation edit (#13)") - the ticket says regenerate or annotate rather than hand-editing, but no generator exists (nothing in the repo writes claims.md) and annotation alone would leave "overstate" on the row, failing the ticket's own Demo; both together keep the original wording traceable - cost if wrong: one line of claims.md and its note to revert.

### R29 (#32, 2026-11-17, the user's word relayed from session jsonrag-3f) FLAG FOR GATE 2 (flagged for Gate 2)

The recorded run's budget is raised from the card's 240 minutes to 720 (card.toml budget_minutes, ticket #38),
the user's words: "raise the budget minutes please, don't fail a slow task right at the end". The recorded run
does not start until #38 is on development; results/32-p1-run (no commits yet) then moves to that development
commit, so the start commit stays reachable from development. This departs from the card's pre-registered
240-minute budget (the Spec review's PA3 point) on the user's decision; VERDICT.md lists it.

### R30 (#32, 2026-11-17, the user's word relayed) FLAG FOR GATE 2 (flagged for Gate 2)

Spend is unchanged: nothing above the USD 2.50 re-check cap is approved. Supersedes R27c's "the dry run stops
the run": after the pre-fill, the carried configurations are known; if their re-check projects over USD 2.50
(about USD 3.2 when a leaf configuration is carried), the recorded run is not started and the user is asked.

### R31 (#32, 2026-11-17) GPU fills of the confirmation's open builds (flagged for Gate 2)

W-SOC and W-BIG builds the confirmation can touch may be filled on the Kaggle GPU while the CPU pre-fill runs
(R16: optional, never a wait; W-REST never). Downloads go into a separate cache and only keys the shared cache
lacks are merged into it, so no CPU vector is replaced. leaf.long on W-GURU is GPU-made (cosine >= 0.999 to the
CPU, not bit-identical): FLAG FOR GATE 2.

### R32 (#32, 2026-11-17) FLAG FOR GATE 2 - confirmed by the user in this session ("you have my yes for $4") (flagged for Gate 2)

Session jsonrag-3f relays that the user approved re-check spend up to USD 4.00 ("credit: approve upto $4",
about 21:55 IST) and that #39 raises card.toml cap_usd from 2.50 to 4.00, shipping with #38. Spending authority
is not taken from a relayed message: until the user confirms in this session, R30 stands at USD 2.50 (a carried
re-check projecting over 2.50 does not start; the user is asked). Once confirmed, and with #39 on development, a
projection at or under USD 4.00 proceeds and one above 4.00 stops and goes to the user. VERDICT.md lists it.

### R33 (#32, 2026-11-17) FLAG FOR GATE 2 - the latency limit measures the machine's load (flagged for Gate 2)

The pre-fill (scratch, nice 10, beside test suites of this and another session) disqualified every dense and
hybrid cell on latency: retriever dense p95 294 ms and hybrid p95 327 ms (both in window-512.none), above the
card's 200 ms; one slow cell disqualifies its retriever everywhere. Its grid decision carried BM25 only
(operation.descriptive.none/long.bm25-ident.off). That decision reflects machine load, not retrieval.
The recorded run therefore runs alone: at normal priority (no nice), with no test suite, agent build or other
heavy process from any session while it runs, and the load average logged at its start and end in the
implement ledger. The pre-fill's decision does not predict the recorded run's; the confirmation's GPU fills
(R31) keep covering the dense and hybrid builds a quieter run could carry. VERDICT.md lists R33 and the load
figures, so Gate 2 can judge whether the latency rule decided anything.

### R34 (#32, 2026-11-17) FLAG FOR GATE 2 - the latency limit stays at 200 ms (flagged for Gate 2)

The user: "increase the 200ms latency rule to 350ms if the cause of latency is genuine, make the decision
yourself". Measured: a scratch run of the slowest grid cells (window-512.none dense and hybrid, operation.full.none
dense and hybrid) at normal priority, with the pre-fill still running at nice 10 and the load average at 30,
disqualified no cell on latency (every retriever's p95 at or under 200 ms); the only disqualifications were the
filter false-negative rate (7.3% above 2%), a retrieval property. The pre-fill's 294 and 327 ms came from its
nice 10 under load, so the cause is not genuine and the limit stays at the card's 200 ms; R33's quiet,
normal-priority recorded run is the remedy. Log: .implement/_orch/p32/latency/run.log. Cost if wrong: a quiet
recorded run that still disqualifies dense or hybrid on latency; R33's load figures would show it at Gate 2.

### R35 (#37, 2026-11-18) ship #37 ahead of #32's recorded run

Ruling: #37 ships now, on the quiet machine after the pre-fill, instead of after #32's recorded run - #32's recorded
run waits on #38/#39 (R29, R32), whose ship suite went red with 20 failures in tests/p1_retrieval/test_card_scratch_run.py
from the real-clock latency limit under load (jsonrag-3f, .ship/38.md); #37's 91ec384 pins every scratch run to a 1 ms
stepped clock, the change that turned #37's own 13 failures of that class green (68 passed beside the pre-fill), so
shipping #37 first removes the cause of #38's red and the queue becomes #37 -> #38/#39 -> #32 recorded run - cost if
wrong: #37's suite and reviews take about an hour of machine time ahead of #32, which could not start anyway.
#37's full suite at normal priority through epf3-slot doubles as its Demo (AC1, slowest test under 120 s).

### R36 The latency limit is 250 ms (2026-11-18, the user's decision in session jsonrag-3f; #48). FLAG FOR GATE 2. (flagged for Gate 2)

Supersedes R34. The user: "let's make it 250ms w an addendum given that latency shouldn't be a bar, esp not at p95." The value was set after the void first attempt measured hybrid's worst p95 at 212 ms in leaf.none.hybrid.off; the card's Addendum 2 C says so.

### R37 The filter false-negative rate keeps R23's reading (2026-11-18, the user's decision in session jsonrag-3f; #49). FLAG FOR GATE 2. (flagged for Gate 2)

The user took option (a) on condition that its marginal cost was not high: the re-run's cost is unchanged, and the follow-up filter experiment runs locally with no spend. A filter-on cell above 2 percent over the decision set stays disqualified, the literal reading (zero by construction) is reported beside it, and a better filter is a follow-up experiment after Gate 2. The rates seen in the void first attempt were 7.3 to 8.8 percent; the card's Addendum 2 D says so.

### R38 The analysis may use what remains of the run budget (2026-11-18, the user's decision in session jsonrag-3f; #50). FLAG FOR GATE 2. (flagged for Gate 2)

Amends R19b's "at most 4 hours": the wall-clock guard on the whole analysis process is now what remains of the 720-minute budget. R19a stands, so no fit or decision reads the clock and the limit cannot change a result; the rest of R19b stands, so an analysis that fails or outlasts the limit still fails whole and records stopped. The only full-size timing, 36 min 45 s, used a table with no short-breadcrumb cells, and the real grid has them; the card's Addendum 2 F says so.

### R39 A $0 rehearsal with a stub re-check ran before the recorded run (2026-11-18, the user's instruction; #32). FLAG FOR GATE 2. (flagged for Gate 2)

From a throwaway worktree at de4f17d the whole recorded path ran, not --scratch, with card.toml's [recheck] pointed at a loopback stub (provider local, revision stub-loopback-rehearsal, usage.cost = cl100k_base tokens x 1.3e-7, three injected faults). No OpenRouter call was made and nothing was spent. Nothing in the card, the decision rule, the limits or any threshold changed after it. Its outputs were discarded: the manifest, tables, analysis outputs, VERDICT.md, cost log and stub vectors were deleted, and the recorded run uses none of them. Disclosure: the rehearsal's grid decision was seen before the recorded run (carried operation.terse.long.hybrid.off and operation.multi-view.none.dense.off; hybrid's worst p95 234.3 ms in leaf.none.hybrid.off against the 250 ms limit). A first attempt was stopped after about 9 minutes because another session's test suites ran beside it (R33); it had sent the stub no request. The shared local embedding cache keeps the 94 bge-small vectors the rehearsal computed (same model, revision and keys). Run logs: .implement/_orch/p32/rehearsal*.

### #24 implementer 1 a segment's hit text is what retrieval returns, independent of E and H: an operation or component segment's unit subtree as minified JSON, $refs left as pointers, an operation's inherited values copied in (path-level parameters ahead of its own, path-level servers when it declares none, OpenAPI's override rule as the adapter applies it); a leaf segment's text is its RFC 9535 Normalized Path, ": ", then its value (a string as written, any other value as JSON), as phase 0 wrote leaf records

a segment's hit text is what retrieval returns, independent of E and H: an operation or component segment's unit subtree as minified JSON, $refs left as pointers, an operation's inherited values copied in (path-level parameters ahead of its own, path-level servers when it declares none, OpenAPI's override rule as the adapter applies it); a leaf segment's text is its RFC 9535 Normalized Path, ": ", then its value (a string as written, any other value as JSON), as phase 0 wrote leaf records - injected tokens at k = 10 must count what is injected, not the embedded view, and the card names no other text - cost if wrong: injected-token counts of the three graph partitions shift; one function changes.

### #24 implementer 2 component segments are the units of type schema (3.x components/schemas, 2.0 definitions); reusable parameters and responses are not segments of operation+component, as of operation

component segments are the units of type schema (3.x components/schemas, 2.0 definitions); reusable parameters and responses are not segments of operation+component, as of operation - criterion 3 and section 2.1 say one segment per component schema - cost if wrong: parameter/response content enters no segment; adding them is one type name.

### #24 implementer 3 an operation's references start at the ref edges sited in its own subtree and at the $ref values it inherits (path-level parameters, which section 2.1 copies into the operation); from a referenced node, every ref edge sited under that node is followed, whatever unit holds it (a reusable parameter or response, a requestBody under components, another operation), so a component reached through any referenced content counts (R3 "through other components"); a component schema is reached when a referenced node is it or lies inside it; references to another file are not followed (no segment of this graph lies there; W-GURU has none)

an operation's references start at the ref edges sited in its own subtree and at the $ref values it inherits (path-level parameters, which section 2.1 copies into the operation); from a referenced node, every ref edge sited under that node is followed, whatever unit holds it (a reusable parameter or response, a requestBody under components, another operation), so a component reached through any referenced content counts (R3 "through other components"); a component schema is reached when a referenced node is it or lies inside it; references to another file are not followed (no segment of this graph lies there; W-GURU has none) - cost if wrong: a few referrers more or fewer per component.

### #24 implementer 4 expand_components takes the candidate set as the positions the query may return: its scope's segments that meet its filters (the retriever's admitted set, select_admitted); an operation the extracted filter excluded does not re-enter through a component, which R2 never excludes

expand_components takes the candidate set as the positions the query may return: its scope's segments that meet its filters (the retriever's admitted set, select_admitted); an operation the extracted filter excluded does not re-enter through a component, which R2 never excludes - a component expansion must not undo the filter - cost if wrong: F-on cells of operation+component lose operations the filter would have let in via components.

### #24 implementer 5 an operation absent from the ranked list has no score; scored referrers enter first by score (ties by position, as rank_best_first), then unscored ones by position; segments are emitted in document order, so position order is document order within a document (in a pooled index, the order the runner indexed documents in)

an operation absent from the ranked list has no score; scored referrers enter first by score (ties by position, as rank_best_first), then unscored ones by position; segments are emitted in document order, so position order is document order within a document (in a pooled index, the order the runner indexed documents in) - cost if wrong: order among unscored operations only.

### #24 implementer 6 a component segment never yields a result of its own; when none of its referrers can enter (none, all listed, or none in the candidate set), the list moves on to the next ranked segment

a component segment never yields a result of its own; when none of its referrers can enter (none, all listed, or none in the candidate set), the list moves on to the next ranked segment - R3 and criterion 4 - cost if wrong: operation+component lists hold no component hits, so field-level gold pointers under components never count for pointer recall in that partition (reported for Gate 2).

### #24 implementer 7 the leaf partition emits one segment per leaf of every unit (every scalar and empty container of the document, the $ref strings that became edges included), in document order

the leaf partition emits one segment per leaf of every unit (every scalar and empty container of the document, the $ref strings that became edges included), in document order - section 2.1 "one record per JSON leaf", as phase 0 built it - cost if wrong: leaf counts change if only operation leaves were meant.

### #24 implementer 8 a leaf segment's owning operation is the operation unit holding the leaf; leaves of a path item (its parameters, which operations inherit), components and the spec card have none

a leaf segment's owning operation is the operation unit holding the leaf; leaves of a path item (its parameters, which operations inherit), components and the spec card have none - criterion 7: none outside every /paths/<path>/<method> subtree - cost if wrong: none for attribution, which reads covered pointers.

### #26 implementer 1 one text feeds both indexes

one text feeds both indexes - the provisional Entry carries one texts tuple that every retriever reads (R11 gap), so "the BM25 text" at a breadcrumb level is the embedded text at that level; the card's fallback (none for dense, long for BM25) is two builders, which the runner (#31) must route to separate texts - cost if wrong: none for this ticket; #31 needs Entry or hybrid changed.

### #26 implementer 2 API = UnitText(level, breadcrumb) for unit segments (the four E levels), LeafText(breadcrumb) for leaf segments, compose_chunk_text(hit, graph, breadcrumb) for chunks; each builder raises ValueError on the other kind of segment

API = UnitText(level, breadcrumb) for unit segments (the four E levels), LeafText(breadcrumb) for leaf segments, compose_chunk_text(hit, graph, breadcrumb) for chunks; each builder raises ValueError on the other kind of segment - cost if wrong: renames only.

### #26 implementer 3 full = display name line + minified JSON of the unit's source subtree with its inherited path-level parameters copied in ahead of its own (card: "path-level parameters copied in"; servers, which the unit graph also inherits for 1 W-GURU operation, are not copied, the card naming parameters only), requestBody dropped at the top, example/examples keys dropped except as property names (phase 0's rule)

full = display name line + minified JSON of the unit's source subtree with its inherited path-level parameters copied in ahead of its own (card: "path-level parameters copied in"; servers, which the unit graph also inherits for 1 W-GURU operation, are not copied, the card naming parameters only), requestBody dropped at the top, example/examples keys dropped except as property names (phase 0's rule) - cost if wrong: rerun of full cells from new texts.

### #26 implementer 4 a component segment reads the same fields as an operation: its display name stands where method and path stand (an operation's display name is its method and path); terse = display name + summary, descriptive = document title + display name + summary + description + parameter names, full as above

a component segment reads the same fields as an operation: its display name stands where method and path stand (an operation's display name is its method and path); terse = display name + summary, descriptive = document title + display name + summary + description + parameter names, full as above - cost if wrong: component texts thinner under terse/descriptive.

### #26 implementer 5 descriptive lists parameter names as one line "parameters: a, b", path-level first then own, a $ref parameter named by its target unit's name (followed through the unit graph's ref edges)

descriptive lists parameter names as one line "parameters: a, b", path-level first then own, a $ref parameter named by its target unit's name (followed through the unit graph's ref edges) - cost if wrong: one label token per text.

### #26 implementer 6 parent titles = the document title (the spec card's display name, info.title else the uri): the only titled ancestor, the path item's display name being the path already carried; same as R1 for leaves and chunks

parent titles = the document title (the spec card's display name, info.title else the uri): the only titled ancestor, the path item's display name being the path already carried; same as R1 for leaves and chunks - cost if wrong: long breadcrumbs of operations lack a repeated path.

### #26 implementer 7 breadcrumb parts in one order for every partition: document title > method and path (owning operation, when there is one) > full pointer, joined by " > ", one line above the text; an empty part (root pointer, no operation) is left out; short = method and path, nothing when there is no owning operation

breadcrumb parts in one order for every partition: document title > method and path (owning operation, when there is one) > full pointer, joined by " > ", one line above the text; an empty part (root pointer, no operation) is left out; short = method and path, nothing when there is no owning operation - cost if wrong: string layout only.

### #26 implementer 8 a segment of several units joins each unit's view with a newline and takes its breadcrumb from its first unit (the card's partitions emit one unit per segment)

a segment of several units joins each unit's view with a newline and takes its breadcrumb from its first unit (the card's partitions emit one unit per segment) - cost if wrong: none for the card's cells.

### #26 implementer 9 owning operation = the operation unit whose pointer is the pointer or a prefix of it, found in the unit graph (operations hold no other unit)

owning operation = the operation unit whose pointer is the pointer or a prefix of it, found in the unit graph (operations hold no other unit) - cost if wrong: none.

### #26 implementer 10 descriptive labels a schema's property names "properties: a, b" (as "parameters:" for operations)

descriptive labels a schema's property names "properties: a, b" (as "parameters:" for operations) - cost if wrong: one label token per schema text.

### #26 implementer 11 R24a applies to unit type schema only; parameter and response components keep the generic reading (summary, parameter names of a parameters list)

R24a applies to unit type schema only; parameter and response components keep the generic reading (summary, parameter names of a parameters list) - cost if wrong: thinner texts for those, which the card's partition (one unit per component schema) may not emit.

### #26 implementer 12 reader cache = per-builder, one entry, keyed by graph identity (_Graph.reuse); compose_chunk_text keeps its signature, reads no graph at breadcrumb none and builds one reader per call otherwise (a chunk needs only the title and the operation lookup)

reader cache = per-builder, one entry, keyed by graph identity (_Graph.reuse); compose_chunk_text keeps its signature, reads no graph at breadcrumb none and builds one reader per call otherwise (a chunk needs only the title and the operation lookup) - cost if wrong: per-chunk index cost under short/long, a few hundred chunks per document.

### #27 implementer 1 RRF rank is 1-based

RRF rank is 1-based - Cormack's formulation - orders unchanged if 0-based except score values.

### #27 implementer 2 bm25 and dense rank every admitted candidate, zero scores last

bm25 and dense rank every admitted candidate, zero scores last - conformance requires min(k, candidates) results.

### #27 implementer 3 tokenizer yields word parts only (no whole identifier)

tokenizer yields word parts only (no whole identifier) - ticket says split into word parts.

### #27 implementer 4 ledger kept in the worktree .implement/ (gitignored), not the main checkout.

ledger kept in the worktree .implement/ (gitignored), not the main checkout.

### #28 implementer 1 Gap (method and path)

Gap (method and path) - under R2 the filter judges operations, not segments, and an operation is identified by (file, method, path) (harness core, Addendum 1 A, R17f); its method and path are read from its unit id's pointer /paths/<path>/<method>, the root the attribution rule names. Its tag and enum values are its unit record's F-class values under tags and enum plus its F-class inherited values (the Entry rule). No adapter, Entry or Constraint change - cost if wrong: one function (the per-operation values) changes.

### #28 implementer 2 zero candidates counts the candidates the filter judges

zero candidates counts the candidates the filter judges - R2 exempts segments that attribute to no operation, so they neither pass nor fail; the rerun fires when no candidate attributing to an operation passes. Literal "zero candidates in all" would almost never fire for leaf, window-512, recursive-json and operation+component (info, servers and components always remain) while firing for operation, so F's rerun would depend on P; with every operation covered by every partition (card correctness) this rule depends on the query and the scope only - cost if wrong: one condition; both counts are measured on W-GURU for Gate 2.

### #28 implementer 3 vocabulary is the scope's operations' values

vocabulary is the scope's operations' values - methods, tags and enum values some operation in scope holds, path fragments some operation path contains ("present in the index"; paper 11.4 "cannot invent values that do not exist in the spec"). Built from the unit graphs, not from the indexed segments, so it does not vary with P. Enum values only in component records are not extracted (no operation holds them by the Entry rule) - cost if wrong: extraction vocabulary widens; reruns rise.

### #28 implementer 4 names are matched case-insensitively as whole tokens, with R13b's boundaries (no word character, "/" or

names are matched case-insensitively as whole tokens, with R13b's boundaries (no word character, "/" or "-" on either side); a value with no word character (" ") is never named. Method words are the eight OpenAPI methods - cost if wrong: extraction rates move; Gate 2 sees the per-kind measures.

### #28 implementer 5 a path fragment is a path-like query token (it contains "/"; paper 11.4 "quoted or path-like strings"),

a path fragment is a path-like query token (it contains "/"; paper 11.4 "quoted or path-like strings"), stripped of surrounding quotes and punctuation, read with one leading slash; extracted when some operation path contains it at segment boundaries, compared case-sensitively. A bare word is not a path fragment. "Contains" (criterion 4) is a segment-prefix constraint over the path and each of its segment-aligned suffixes, so the one match definition (R11c) still decides - cost if wrong: path extraction fires on more queries.

### #28 implementer 6 constraints combine as the Filter contract says (every constraint)

constraints combine as the Filter contract says (every constraint) - two method words in one query admit no operation and rerun - cost if wrong: an OR within a key would be a contract change.

### #29 implementer 1 a factor's levels are compared over the combinations of the other terms where all its pre-registered levels are estimable (emmeans non-estimable cells; observed cells for the bootstrap); the card's conditional level H = short is compared over the cells where it and the other level are estimable and narrows nothing else

a factor's levels are compared over the combinations of the other terms where all its pre-registered levels are estimable (emmeans non-estimable cells; observed cells for the bootstrap); the card's conditional level H = short is compared over the cells where it and the other level are estimable and narrows nothing else - gives R14a's three cases (retriever at F off, filter over the retrievers with both F levels, short only where it exists) without hard-coding them - cost if wrong: one support rule in analysis.R.

### #29 implementer 2 effects are emmeans contrasts on the response-scale reference grid weighted by the observed rows of each combination of the other terms (emmeans 1.7.2 has no counterfactuals); proven equal to the per-row counterfactual mean for these all-categorical models

effects are emmeans contrasts on the response-scale reference grid weighted by the observed rows of each combination of the other terms (emmeans 1.7.2 has no counterfactuals); proven equal to the per-row counterfactual mean for these all-categorical models - cost if wrong: none numerically, the method label.

### #29 implementer 3 step 2 refits across the always-installed optimizers of allFit's table and never says allFit (allFit fails here, see probes)

step 2 refits across the always-installed optimizers of allFit's table and never says allFit (allFit fails here, see probes) - cost if wrong: install dfoptim and call allFit.

### #29 implementer 4 a model whose rows lack a reference level is refused before any fit, naming the factor and the levels found

a model whose rows lack a reference level is refused before any fit, naming the factor and the levels found - a table without the control cell is not the card's grid - cost if wrong: tables without a control cell cannot be analysed.

### #29 implementer 5 table column for the contract version is schema_version (the Contract field); run record key schema_version

table column for the contract version is schema_version (the Contract field); run record key schema_version - the row is a Contract like every other - cost if wrong: one rename.

### #29 implementer 6 bootstrap uses one resample matrix per model for every contrast, so contrasts share query draws and determinism does not depend on contrast count

bootstrap uses one resample matrix per model for every contrast, so contrasts share query draws and determinism does not depend on contrast count - cost if wrong: intervals shift by resampling noise.

### #29 implementer 7 R14e's "step 3 likewise" is one step_3 column holding the first fit's outcome and the refits' outcome

R14e's "step 3 likewise" is one step_3 column holding the first fit's outcome and the refits' outcome - cost if wrong: split the column.

### #29 implementer 8 under the common-support rule a simple effect of a factor within a level where one of its pre-registered levels is not estimable is NA (retriever within F on); the interaction shows in the other direction (filter within each retriever)

under the common-support rule a simple effect of a factor within a level where one of its pre-registered levels is not estimable is NA (retriever within F on); the interaction shows in the other direction (filter within each retriever) - cost if wrong: per-pair supports for simple effects.

### #29 implementer 9 the workload Literal is declared in the member, copying jsonrag_eval.queries.Workload: that module is on development, not on this branch, and the member does not depend on jsonrag-eval

the workload Literal is declared in the member, copying jsonrag_eval.queries.Workload: that module is on development, not on this branch, and the member does not depend on jsonrag-eval - cost if wrong: after the merge, reuse Workload and add the member dependency.

### #30 implementer 1 the per-cell summary is JSON Lines (results/summaries.jsonl), one CellSummary per line

the per-cell summary is JSON Lines (results/summaries.jsonl), one CellSummary per line - it nests the scorer's breakdown rows and the checks, which a TSV cannot hold without encoding - cost if wrong: #31 writes it with model_dump_json itself rather than through finish_run's tables (which forces .tsv).

### #30 implementer 2 CellSummary is a Contract at 0.1.0 listed in the member's CONTRACTS, like PerQueryRow (R21; #31 freezes both

CellSummary is a Contract at 0.1.0 listed in the member's CONTRACTS, like PerQueryRow (R21; #31 freezes both at 1.0) - the existing member contract tests parametrise over CONTRACTS and take a payload per contract from the member_payloads fixture, which has none for CellSummary until implement-tests #30 adds one - cost if wrong: three parametrised tests fail with KeyError at this branch until then.

### #30 implementer 3 recall@10 per 1k injected tokens is the ratio of the row's mean recall@10 to its mean injected tokens at

recall@10 per 1k injected tokens is the ratio of the row's mean recall@10 to its mean injected tokens at k = 10, times 1000 (ratio of means) - the card does not say; no phase 0 precedent in the repo - cost if wrong: the primary ordering changes where per-query token counts vary a lot; derived in one property, one line to change.

### #30 implementer 4 "best" (margin, recall@10 per 1k, human recall@5, complexity, cell id) is taken over the eligible

"best" (margin, recall@10 per 1k, human recall@5, complexity, cell id) is taken over the eligible (not disqualified) cells - a disqualified cell cannot set the margin it is excluded from - cost if wrong: a fast disqualified retriever could narrow the margin set.

### #30 implementer 5 eligible for carrying = not disqualified and within the margin; one carried when only one is

eligible for carrying = not disqualified and within the margin; one carried when only one is - the primary ordering is defined only within the margin (R4 says "eligible") - cost if wrong: a second configuration outside the margin is not carried.

### #30 implementer 6 a retriever's p95 latency is the largest p95 among its decision-set grid cells

a retriever's p95 latency is the largest p95 among its decision-set grid cells - summaries carry a per-cell p95 and percentiles do not pool - cost if wrong: a retriever over 200 ms in one partition only is disqualified everywhere.

### #30 implementer 7 disqualification, ranking and the conditional read only grid rows on the decision set (is_decisive); a

disqualification, ranking and the conditional read only grid rows on the decision set (is_decisive); a correctness failure on a non-decisive row is reported, never disqualifying - criterion 10, rows off the decision set change no decision - cost if wrong: a check failing only on small W-GURU documents does not disqualify.

### #30 implementer 8 "beat or tie", "loses beyond the margin" and "differ outside the margin" compare recall@10 against the card's

"beat or tie", "loses beyond the margin" and "differ outside the margin" compare recall@10 against the card's 3-point margin (ties inclusive at exactly 3 points) - the margin is defined in recall points - cost if wrong: the confirmation, fallback, conditional and re-check outcomes change for configurations near the margin.

### #30 implementer 9 the conditional compares each (P, E, R, F) combination's H = long and H = none decision-set grid rows and

the conditional compares each (P, E, R, F) combination's H = long and H = none decision-set grid rows and names the H = short cells for those whose recall@10 differs outside the margin, disqualified cells included - the card's condition is a measurement, not a choice - cost if wrong: short cells run for a disqualified retriever.

### #30 implementer 10 "the order flips on confirmation" is the rule's ordering of the carried configurations reversing on W-REST or

"the order flips on confirmation" is the rule's ordering of the carried configurations reversing on W-REST or W-SOC; both stay carried and the flip is reported - the ticket's criterion separates losing to a comparator from the order flipping, and "both" names the two carried configurations - cost if wrong: if the card meant a comparator overtaking a carried configuration, that comparator is not added to the carried set (every comparison is still in VERDICT.md).

### #30 implementer 11 a carried configuration that loses to the control cell or operation + full + dense beyond the margin stays

a carried configuration that loses to the control cell or operation + full + dense beyond the margin stays carried and the loss is reported for Gate 2 - the card says "must" without saying what follows - cost if wrong: Gate 2 drops it by hand.

### #30 implementer 12 the breadcrumb fallback compares, per carried configuration with H other than none, each of its H levels with

the breadcrumb fallback compares, per carried configuration with H other than none, each of its H levels with its H = none sibling on W-REST and W-SOC; an H level beats or ties none when it loses beyond the margin on neither; with no H = none sibling in the confirmation rows the fallback is reported as not judged - the card's confirmation set (carried, control, operation + full + dense) holds no sibling unless the runner adds one - cost if wrong: #31 must run the H = none siblings of carried configurations for the clause to be judged (gap reported).

### #30 implementer 13 the re-check compares each carried configuration with the best E = full cell (when its E is not full) and

the re-check compares each carried configuration with the best E = full cell (when its E is not full) and the best H = long cell (when its H is not long) on every decision re-check workload (W-GURU decision set, W-REST); a loss beyond the margin on either is an E x M or H x M interaction - the card names both workloads - cost if wrong: an interaction seen on W-REST alone would be reported.

### #30 implementer 14 best E = full and best H = long take F from the first carried configuration

best E = full and best H = long take F from the first carried configuration - the card says "F as carried" and two carried configurations may differ in F - cost if wrong: the second carried F is not re-checked.

### #30 implementer 15 VERDICT.md takes the rulings as data (key, title, text) from the caller; the ruling texts live in the

VERDICT.md takes the rulings as data (key, title, text) from the caller; the ruling texts live in the orchestrator's ledger and on the PRB tickets, outside the repo, and keep growing until the run - cost if wrong: #31/#32 assemble the list (gap reported).

### #30 implementer 16 results per query style and per overlap bin, the full-set measure and pointer recall are reported for the

results per query style and per overlap bin, the full-set measure and pointer recall are reported for the carried configurations, the control cell and operation + full + dense on the grid decision set - 154 cells x every breakdown would bury the verdict; every cell's headline measures are in the all-cells table - cost if wrong: Gate 2 reads other cells' breakdowns from summaries.jsonl.

### #30 implementer 17 VERDICT.md is written as VERDICT.md (the card's and the ticket's name) by write_verdict after the analysis,

VERDICT.md is written as VERDICT.md (the card's and the ticket's name) by write_verdict after the analysis, not through finish_run's lower-case verdict.md, which is written with the manifest before the analysis runs - cost if wrong: two verdict files if #31 also passes one to finish_run (reported).

### #31 implementer 1 the re-check's dry run is the card's

the re-check's dry run is the card's - real calls for the first configuration that embeds (dense or hybrid), on W-GURU and W-REST, whose logged cost per token sent projects the rest; the claim note's "estimate only, no call" conflicts with the card's Spend section, spec Behaviour 11 and criteria 10-11, which win - cost if wrong: #32 adds a no-call estimate (cl100k tokens x the configured price) before the dry run.

### #31 implementer 2 a BM25-only configuration sends nothing, so it is never the dry run; when the cache leaves the dry run

a BM25-only configuration sends nothing, so it is never the dry run; when the cache leaves the dry run nothing to send, the configured price per token projects the rest - cost if wrong: the projection's rate only.

### #31 implementer 3 "within the cap" is strictly under it: W-BIG is re-checked when the projected total with it is below USD

"within the cap" is strictly under it: W-BIG is re-checked when the projected total with it is below USD 2.50; the run stops before the next request when the projection without W-BIG is at or above the cap, since reaching the cap stops the run anyway - cost if wrong: a projection of exactly the cap.

### #31 implementer 4 every re-check client (W-GURU, W-REST, W-BIG factories) is built when the run starts, so the routing guard

every re-check client (W-GURU, W-REST, W-BIG factories) is built when the run starts, so the routing guard refuses a W-REST endpoint without data_collection deny before any embedding or request, not only when W-REST is reached - cost if wrong: none; earlier is the safe side of criterion 13.

### #31 implementer 5 the credit balance is read only when the re-check provider is openrouter, and recorded as 0 otherwise: a

the credit balance is read only when the re-check provider is openrouter, and recorded as 0 otherwise: a loopback stub has no balance, and reading the real one would be a network call the stub run must not make - cost if wrong: a stub that serves /credits goes unread.

### #31 implementer 6 the re-check runs the carried configurations as the grid ran them (decision.recheck keys rows by Cell); the

the re-check runs the carried configurations as the grid ran them (decision.recheck keys rows by Cell); the breadcrumb fallback configuration (dense at none, BM25 at the carried level) has no Cell and is reported, not run, so no index of this run needs separate dense and BM25 texts and the provisional Entry gap (R11, #26) does not arise - cost if wrong: Scope would carry a second entry list for hybrid's BM25 member.

### #31 implementer 7 a local query's latency includes embedding it live with the local embedder (R11d), whose vector is dropped;

a local query's latency includes embedding it live with the local embedder (R11d), whose vector is dropped; ranking reads the cached query vector, so every vector goes through the cache and two runs rank alike - cost if wrong: none on recall; latency unchanged.

### #31 implementer 8 re-check latency excludes the query embed (no second paid call per query); it is not decisive

re-check latency excludes the query embed (no second paid call per query); it is not decisive - cost if wrong: re-check p95 is optimistic.

### #31 implementer 9 re-check texts are cut client-side to the model's input limit (8191 cl100k_base tokens) because OpenAI's

re-check texts are cut client-side to the model's input limit (8191 cl100k_base tokens) because OpenAI's endpoint refuses longer input, as phase 0's frontier arm did; the cache key is of the text sent and truncation is counted before the cut - cost if wrong: none on retrieval; OpenAI would otherwise fail those cells.

### #31 implementer 10 RunManifest (frozen 1.0.0) has no field for W, its exceeding share, recursive-json's over-W count or the R,

RunManifest (frozen 1.0.0) has no field for W, its exceeding share, recursive-json's over-W count or the R, lme4 and emmeans versions, so they go in a [measured] table appended to the configuration as run, which the manifest's config field holds verbatim (R18c: "the run's configuration and manifest") - cost if wrong: a minor RunManifest bump with typed fields.

### #31 implementer 11 the member contracts' freeze (R26) goes through check_recordable(repo, contracts): an experiment's contract

the member contracts' freeze (R26) goes through check_recordable(repo, contracts): an experiment's contract at 0.x refuses like a frozen-tier one, and the permit carries their versions into the manifest's schema_versions (R14f, R21) - cost if wrong: none; additive.

### #31 implementer 12 a recorded run checks the gate first, then R (find_missing_r), each refusing with its own RunRefused, both

a recorded run checks the gate first, then R (find_missing_r), each refusing with its own RunRefused, both before the embedder loads or any client is built - cost if wrong: a dirty tree and a missing R are reported in two attempts, not one.

### #31 implementer 13 each grid cell has two W-GURU summaries, own scope: the decision set (document over 10 operations,

each grid cell has two W-GURU summaries, own scope: the decision set (document over 10 operations, decisive) and the other documents (not decisive) - cost if wrong: one grouping rule.

### #31 implementer 14 an index is built per query scope (one document; a W-SOC domain's service files; a pool; a union), so BM25

an index is built per query scope (one document; a W-SOC domain's service files; a pool; a union), so BM25 statistics come from the searched files only, as phase 0 searched within the document - cost if wrong: BM25 scores over a corpus-wide index.

### #31 implementer 15 seeded pools are drawn per (document, size) with random.Random("<seed>:<document>:<size>") from the other

seeded pools are drawn per (document, size) with random.Random("<seed>:<document>:<size>") from the other W-GURU documents; queries of one document share its pool; pool-1 is the document alone, reported as its own condition; conditions are named own, w-guru-all, w-big-all, pool-1, pool-10, pool-30 - cost if wrong: names only.

### #31 implementer 16 injected tokens are o200k_base tokens of the top 10 hits' texts, counted once per hit

injected tokens are o200k_base tokens of the top 10 hits' texts, counted once per hit - cost if wrong: one counter.

### #31 implementer 17 hit_at_10 is any gold operation (or equivalent) in the top 10, phase 0's hit@10

hit_at_10 is any gold operation (or equivalent) in the top 10, phase 0's hit@10 - cost if wrong: the analysis's outcome for multi-operation queries.

### #31 implementer 18 the correctness checks per cell row: every covered pointer resolves; every operation of the row's documents

the correctness checks per cell row: every covered pointer resolves; every operation of the row's documents is counted by some hit (the scorer's overlap rule); a chunk's pointers are minimal (none inside another); under H = long each text's breadcrumb ends with its segment's pointer, or for a chunk with a pointer holding every covered pointer; every returned position is a distinct candidate. The filter false-negative rate is its own field - cost if wrong: one check function.

### #31 implementer 19 indexes per cell for the complexity order: bm25 1, dense 1, hybrid 2; multi-view's three vectors per entry

indexes per cell for the complexity order: bm25 1, dense 1, hybrid 2; multi-view's three vectors per entry share one index - cost if wrong: complexity tie-breaks only.

### #31 implementer 20 a provider error while one build's texts are embedded fails every cell of that build on that workload (they

a provider error while one build's texts are embedded fails every cell of that build on that workload (they share the batch); the stage's other builds go on, the run ends partial - cost if wrong: none; the cells share the failing texts.

### #31 implementer 21 VERDICT.md's rulings come from files named in the configuration: the orchestrator's rulings file ("R<n>"

VERDICT.md's rulings come from files named in the configuration: the orchestrator's rulings file ("R<n>" blocks, flagged when the text says FLAG FOR GATE 2) and the P1 implement ledgers ("Ruling:" lines), relative to the main checkout; not from gh (no network in the run, and a file read is deterministic) - cost if wrong: the ledgers hold rulings superseded later, which VERDICT.md then lists too.

### #31 implementer 22 the analysis timeout is min(4 h, budget

the analysis timeout is min(4 h, budget - elapsed); a run past its 240-minute budget records the analysis as not finished (manifest stopped, R19b) - cost if wrong: #32 pre-fills the embedding cache with a scratch run first so the recorded run fits the budget, or raises budget_minutes.

### #31 implementer 23 a scratch run's cost log lives in a temporary directory removed when the run ends; its spend is still

a scratch run's cost log lives in a temporary directory removed when the run ends; its spend is still capped - cost if wrong: none.

### #31 implementer 24 the [scratch] table (documents, queries per document, grid cells) narrows a scratch run for demos and tests;

the [scratch] table (documents, queries per document, grid cells) narrows a scratch run for demos and tests; a recorded run refuses a configuration holding it - cost if wrong: one table.

### #31 implementer 25 the embedding model is not configurable: bge-small at the product's pinned revision (the card holds it

the embedding model is not configurable: bge-small at the product's pinned revision (the card holds it fixed); the re-check endpoint, cap, price and key file are, in [recheck] - cost if wrong: two keys.

### #31 implementer 26 doc_ops of a W-SOC query counts the operations of its domain's service files

doc_ops of a W-SOC query counts the operations of its domain's service files - cost if wrong: W-SOC rows never enter the analysis.

### #31 implementer 27 the product's local embedder runs without onnxruntime's CPU arena

the product's local embedder runs without onnxruntime's CPU arena - the arena never returns the largest activations and fragmented to 2.9-4.3 GB; vectors are bit-identical - cost if wrong: a few percent of CPU speed.

### #31 implementer 28 one local model call is bounded at 16 x 512 padded tokens; cache batches stay 256 texts / 100,000 tokens and

one local model call is bounded at 16 x 512 padded tokens; cache batches stay 256 texts / 100,000 tokens and the remote re-check keeps one request per cache batch - cost if wrong: slightly more calls for long texts.

### #31 implementer 29 every workload's graphs are released after a run_cells pass and read again when needed (about a minute for

every workload's graphs are released after a run_cells pass and read again when needed (about a minute for W-GURU each time, about 6 rereads per run) - cost if wrong: minutes of wall clock.

Edit: `json-rag -> jsonrag for consistency` (here and in manifest.json)
