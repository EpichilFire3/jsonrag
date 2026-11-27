## recall@10 and MRR@10 per cell (decision-set rows: W-GURU decision set, W-REST, W-SOC; W-BIG all 300)

### w-guru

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

### w-rest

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

### w-soc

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

### w-big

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

### W-BIG per specification (recall@10, n = 100 each)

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

## #51 rule: does the lead (cell 1) lose to the best E = full cell (5 or 6) by more than 3 points?

| model | workload | lead recall@10 | best E = full | full minus lead, paired 95% CI | loses by > 3 points |
|---|---|---|---|---|---|
| bge-small | w-guru | 0.877 | cell 5: 0.887 | +0.010 [-0.016, +0.036] | no |
| bge-small | w-rest | 0.594 | cell 5: 0.619 | +0.024 [-0.024, +0.072] | no |
| nomic | w-guru | 0.847 | cell 5: 0.891 | +0.044 [+0.017, +0.072] | yes |
| nomic | w-rest | 0.610 | cell 5: 0.628 | +0.018 [-0.026, +0.061] | no |
| 3-large | w-guru | 0.917 | cell 6: 0.970 | +0.053 [+0.033, +0.074] | yes |
| 3-large | w-rest | 0.709 | cell 5: 0.734 | +0.025 [-0.016, +0.065] | no |

**Decision under nomic (W-GURU or W-REST): cell 7 operation.multi-view.none.dense.off takes the lead.**

## E x M interaction per level

d(model, level) = recall of the level's cell minus recall of the best E = full cell under that model, on the same workload. Holds under nomic when |d(nomic) - d(bge-small)| > 3 points and d(nomic) - d(bge-small) has the sign of d(3-large) - d(bge-small). Level cells: terse = cell 1 (cell 3 also shown), descriptive = cell 4, multi-view = cell 7; full is the reference.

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

## Cell 2 (breadcrumb fallback) beside cell 1

| model | workload | cell 1 | cell 2 | cell 2 minus cell 1, paired 95% CI |
|---|---|---|---|---|
| bge-small | w-guru | 0.877 | 0.872 | -0.006 [-0.019, +0.007] |
| bge-small | w-rest | 0.594 | 0.663 | +0.069 [+0.031, +0.109] |
| bge-small | w-soc | 0.777 | 0.792 | +0.015 [+0.003, +0.027] |
| nomic | w-guru | 0.847 | 0.852 | +0.005 [-0.012, +0.022] |
| nomic | w-rest | 0.610 | 0.618 | +0.008 [-0.020, +0.035] |
| nomic | w-soc | 0.764 | 0.782 | +0.018 [+0.004, +0.031] |

## #52 rule (on the lead cell the #51 rule selects)

Lead cell: 7 multi-view.none.dense.

| candidate | W-BIG pooled minus bge-small, paired 95% CI | per spec (point) | W-GURU decision set minus bge-small | all three conditions |
|---|---|---|---|---|
| nomic | -0.013 [-0.055, +0.030] | github -0.035; kubernetes -0.020; stripe +0.015 (1/3) | +0.000 [-0.020, +0.021] | fail |
| 3-large | +0.162 [+0.115, +0.210] | github +0.100; kubernetes +0.170; stripe +0.215 (3/3) | +0.061 [+0.040, +0.083] | PASS |

3-large minus nomic on W-BIG pooled, lead cell: +0.175 [+0.123, +0.227]

**Decision for P3: 3-large.**

## W-BIG, every cell: candidate minus bge-small, pooled (paired 95% CI)

| cell | nomic | 3-large |
|---|---|---|
| 1 terse.long.hybrid (lead) | -0.025 [-0.060, +0.010] | +0.037 [+0.005, +0.070] |
| 2 fallback (dense terse.none + BM25 terse.long) | -0.035 [-0.068, -0.002] | +0.032 [-0.003, +0.068] |
| 3 terse.none.hybrid | -0.027 [-0.062, +0.008] | +0.033 [-0.002, +0.068] |
| 4 descriptive.none.dense | -0.048 [-0.093, -0.003] | +0.150 [+0.102, +0.200] |
| 5 full.none.dense | -0.022 [-0.065, +0.022] | +0.167 [+0.120, +0.215] |
| 6 full.long.dense | -0.058 [-0.103, -0.013] | +0.173 [+0.122, +0.225] |
| 7 multi-view.none.dense | -0.013 [-0.055, +0.030] | +0.162 [+0.115, +0.210] |

## Per-cell recall@10 with a bootstrap 95% interval (queries resampled, 10,000, seed 20261127)

| model | workload | cell | n | recall@10 | 95% CI |
|---|---|---|---|---|---|
| bge-small | w-guru | 1 terse.long.hybrid (lead) | 600 | 0.877 | [0.852, 0.902] |
| bge-small | w-guru | 2 fallback (dense terse.none + BM25 terse.long) | 600 | 0.872 | [0.845, 0.897] |
| bge-small | w-guru | 3 terse.none.hybrid | 600 | 0.868 | [0.841, 0.894] |
| bge-small | w-guru | 4 descriptive.none.dense | 600 | 0.891 | [0.865, 0.914] |
| bge-small | w-guru | 5 full.none.dense | 600 | 0.887 | [0.863, 0.911] |
| bge-small | w-guru | 6 full.long.dense | 600 | 0.887 | [0.863, 0.912] |
| bge-small | w-guru | 7 multi-view.none.dense | 600 | 0.904 | [0.880, 0.926] |
| (naive) | w-guru | naive | 600 | 0.645 | [0.608, 0.682] |
| bge-small | w-rest | 1 terse.long.hybrid (lead) | 157 | 0.594 | [0.543, 0.646] |
| bge-small | w-rest | 2 fallback (dense terse.none + BM25 terse.long) | 157 | 0.663 | [0.613, 0.714] |
| bge-small | w-rest | 3 terse.none.hybrid | 157 | 0.661 | [0.612, 0.711] |
| bge-small | w-rest | 4 descriptive.none.dense | 157 | 0.663 | [0.613, 0.713] |
| bge-small | w-rest | 5 full.none.dense | 157 | 0.619 | [0.572, 0.666] |
| bge-small | w-rest | 6 full.long.dense | 157 | 0.599 | [0.552, 0.646] |
| bge-small | w-rest | 7 multi-view.none.dense | 157 | 0.643 | [0.594, 0.692] |
| (naive) | w-rest | naive | 157 | 0.564 | [0.512, 0.615] |
| bge-small | w-soc | 1 terse.long.hybrid (lead) | 550 | 0.777 | [0.761, 0.793] |
| bge-small | w-soc | 2 fallback (dense terse.none + BM25 terse.long) | 550 | 0.792 | [0.776, 0.809] |
| bge-small | w-soc | 3 terse.none.hybrid | 550 | 0.788 | [0.771, 0.805] |
| bge-small | w-soc | 4 descriptive.none.dense | 550 | 0.688 | [0.668, 0.708] |
| bge-small | w-soc | 5 full.none.dense | 550 | 0.685 | [0.665, 0.705] |
| bge-small | w-soc | 6 full.long.dense | 550 | 0.686 | [0.666, 0.707] |
| bge-small | w-soc | 7 multi-view.none.dense | 550 | 0.691 | [0.671, 0.711] |
| (naive) | w-soc | naive | 550 | 0.831 | [0.814, 0.847] |
| bge-small | w-big | 1 terse.long.hybrid (lead) | 300 | 0.580 | [0.527, 0.635] |
| bge-small | w-big | 2 fallback (dense terse.none + BM25 terse.long) | 300 | 0.592 | [0.537, 0.645] |
| bge-small | w-big | 3 terse.none.hybrid | 300 | 0.592 | [0.537, 0.645] |
| bge-small | w-big | 4 descriptive.none.dense | 300 | 0.670 | [0.618, 0.722] |
| bge-small | w-big | 5 full.none.dense | 300 | 0.640 | [0.588, 0.693] |
| bge-small | w-big | 6 full.long.dense | 300 | 0.665 | [0.613, 0.718] |
| bge-small | w-big | 7 multi-view.none.dense | 300 | 0.652 | [0.600, 0.705] |
| (naive) | w-big | naive | 300 | 0.423 | [0.370, 0.478] |
| nomic | w-guru | 1 terse.long.hybrid (lead) | 600 | 0.847 | [0.818, 0.874] |
| nomic | w-guru | 2 fallback (dense terse.none + BM25 terse.long) | 600 | 0.852 | [0.823, 0.879] |
| nomic | w-guru | 3 terse.none.hybrid | 600 | 0.847 | [0.818, 0.874] |
| nomic | w-guru | 4 descriptive.none.dense | 600 | 0.891 | [0.866, 0.915] |
| nomic | w-guru | 5 full.none.dense | 600 | 0.891 | [0.866, 0.915] |
| nomic | w-guru | 6 full.long.dense | 600 | 0.885 | [0.859, 0.909] |
| nomic | w-guru | 7 multi-view.none.dense | 600 | 0.904 | [0.880, 0.927] |
| nomic | w-rest | 1 terse.long.hybrid (lead) | 157 | 0.610 | [0.557, 0.662] |
| nomic | w-rest | 2 fallback (dense terse.none + BM25 terse.long) | 157 | 0.618 | [0.566, 0.670] |
| nomic | w-rest | 3 terse.none.hybrid | 157 | 0.620 | [0.568, 0.673] |
| nomic | w-rest | 4 descriptive.none.dense | 157 | 0.590 | [0.541, 0.640] |
| nomic | w-rest | 5 full.none.dense | 157 | 0.628 | [0.584, 0.670] |
| nomic | w-rest | 6 full.long.dense | 157 | 0.603 | [0.555, 0.650] |
| nomic | w-rest | 7 multi-view.none.dense | 157 | 0.615 | [0.569, 0.659] |
| nomic | w-soc | 1 terse.long.hybrid (lead) | 550 | 0.764 | [0.747, 0.781] |
| nomic | w-soc | 2 fallback (dense terse.none + BM25 terse.long) | 550 | 0.782 | [0.764, 0.799] |
| nomic | w-soc | 3 terse.none.hybrid | 550 | 0.782 | [0.765, 0.799] |
| nomic | w-soc | 4 descriptive.none.dense | 550 | 0.662 | [0.642, 0.682] |
| nomic | w-soc | 5 full.none.dense | 550 | 0.678 | [0.658, 0.698] |
| nomic | w-soc | 6 full.long.dense | 550 | 0.659 | [0.639, 0.679] |
| nomic | w-soc | 7 multi-view.none.dense | 550 | 0.677 | [0.658, 0.697] |
| nomic | w-big | 1 terse.long.hybrid (lead) | 300 | 0.555 | [0.502, 0.612] |
| nomic | w-big | 2 fallback (dense terse.none + BM25 terse.long) | 300 | 0.557 | [0.502, 0.613] |
| nomic | w-big | 3 terse.none.hybrid | 300 | 0.565 | [0.510, 0.620] |
| nomic | w-big | 4 descriptive.none.dense | 300 | 0.622 | [0.568, 0.677] |
| nomic | w-big | 5 full.none.dense | 300 | 0.618 | [0.565, 0.673] |
| nomic | w-big | 6 full.long.dense | 300 | 0.607 | [0.553, 0.662] |
| nomic | w-big | 7 multi-view.none.dense | 300 | 0.638 | [0.585, 0.692] |
| 3-large | w-guru | 1 terse.long.hybrid (lead) | 600 | 0.917 | [0.894, 0.938] |
| 3-large | w-guru | 2 fallback (dense terse.none + BM25 terse.long) | 600 | 0.905 | [0.882, 0.927] |
| 3-large | w-guru | 3 terse.none.hybrid | 600 | 0.903 | [0.880, 0.925] |
| 3-large | w-guru | 4 descriptive.none.dense | 600 | 0.968 | [0.954, 0.981] |
| 3-large | w-guru | 5 full.none.dense | 600 | 0.962 | [0.946, 0.975] |
| 3-large | w-guru | 6 full.long.dense | 600 | 0.970 | [0.957, 0.982] |
| 3-large | w-guru | 7 multi-view.none.dense | 600 | 0.965 | [0.950, 0.978] |
| 3-large | w-rest | 1 terse.long.hybrid (lead) | 157 | 0.709 | [0.660, 0.757] |
| 3-large | w-rest | 2 fallback (dense terse.none + BM25 terse.long) | 157 | 0.692 | [0.641, 0.741] |
| 3-large | w-rest | 3 terse.none.hybrid | 157 | 0.686 | [0.637, 0.732] |
| 3-large | w-rest | 4 descriptive.none.dense | 157 | 0.684 | [0.641, 0.727] |
| 3-large | w-rest | 5 full.none.dense | 157 | 0.734 | [0.691, 0.777] |
| 3-large | w-rest | 6 full.long.dense | 157 | 0.728 | [0.687, 0.770] |
| 3-large | w-rest | 7 multi-view.none.dense | 157 | 0.713 | [0.668, 0.759] |
| 3-large | w-big | 1 terse.long.hybrid (lead) | 300 | 0.617 | [0.563, 0.670] |
| 3-large | w-big | 2 fallback (dense terse.none + BM25 terse.long) | 300 | 0.623 | [0.568, 0.677] |
| 3-large | w-big | 3 terse.none.hybrid | 300 | 0.625 | [0.570, 0.678] |
| 3-large | w-big | 4 descriptive.none.dense | 300 | 0.820 | [0.777, 0.860] |
| 3-large | w-big | 5 full.none.dense | 300 | 0.807 | [0.763, 0.848] |
| 3-large | w-big | 6 full.long.dense | 300 | 0.838 | [0.798, 0.877] |
| 3-large | w-big | 7 multi-view.none.dense | 300 | 0.813 | [0.772, 0.855] |
