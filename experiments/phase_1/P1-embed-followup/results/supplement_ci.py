"""Supplementary, run after harness-lock-2 and outside harness/ (a ruling in notes.md): paired bootstrap 95% intervals
(10,000 resamples over queries, seed 20261127, the harness' own routine) for the contrasts the rules use that harness/analyze.py
reports as points only: the E x M interaction shifts, and #52's per-specification differences. Reads results/perq only.
  python results/supplement_ci.py"""
import json
import sys
from pathlib import Path

import numpy as np

SUB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SUB / "harness"))
import analyze as A  # noqa: E402  (re-runs the analysis and rewrites results/analysis.md identically)

out = []
for w in ("w-guru", "w-rest", "w-soc"):
    for name, n in (("terse (cell 1)", 1), ("terse.none.hybrid (cell 3)", 3), ("descriptive (cell 4)", 4), ("multi-view (cell 7)", 7)):
        arrs = {}
        for m in ("bge-small", "nomic"):
            lvl, f5, f6 = A.get(m, w, n), A.get(m, w, 5), A.get(m, w, 6)
            best = f5 if A.mean(f5) >= A.mean(f6) else f6
            keys = sorted(lvl)
            arrs[m] = np.array([lvl[k][0] - best[k][0] for k in keys])
        shift = arrs["nomic"] - arrs["bge-small"]
        idx = np.random.default_rng(A.SEED).integers(0, len(shift), size=(A.RESAMPLES, len(shift)))
        lo, hi = np.percentile(shift[idx].mean(axis=1), [2.5, 97.5])
        out.append(f"| {w} | {name} | {shift.mean():+.3f} [{lo:+.3f}, {hi:+.3f}] |")
print("| workload | level | nomic shift (d nomic - d bge-small), paired 95% CI |\n|---|---|---|\n" + "\n".join(out))
print()
lead = 7
rows = []
for cand in ("nomic", "3-large"):
    cd, bge = A.get(cand, "w-big", lead), A.get("bge-small", "w-big", lead)
    for s in A.SPECS:
        rows.append(f"| {cand} | {s} | {A.fc(A.contrast(cd, bge, s))} |")
print("| candidate | W-BIG specification | minus bge-small, paired 95% CI |\n|---|---|---|\n" + "\n".join(rows))
