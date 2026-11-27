"""The card's analysis from results/perq/*.json: recall@10 and MRR@10 per cell, model and workload (W-BIG also per
specification), the naive floor, the #51 rule, the E x M interaction per level, cell 2 beside cell 1, the #52 rule, and a
paired bootstrap 95% interval (10,000 resamples over queries, seed 20261127) for every contrast a rule uses. The rules act
on the point estimates and the 3-point margin. Writes results/analysis.md and results/analysis.json.
  python harness/analyze.py"""
import json

import numpy as np

from common import SUB

PERQ = SUB / "results" / "perq"
MARGIN = 0.03
EPS = 1e-9
SEED = 20261127
RESAMPLES = 10_000
MODELS = ("bge-small", "nomic", "3-large")
WORKLOADS = ("w-guru", "w-rest", "w-soc", "w-big")
LABEL = {1: "1 terse.long.hybrid (lead)", 2: "2 fallback (dense terse.none + BM25 terse.long)", 3: "3 terse.none.hybrid",
         4: "4 descriptive.none.dense", 5: "5 full.none.dense", 6: "6 full.long.dense", 7: "7 multi-view.none.dense"}


def load(model, workload, name):
    f = PERQ / f"{model}.{workload}.{name}.json"
    return json.loads(f.read_text()) if f.exists() else None


def cellname(n):
    return "naive" if n == "naive" else f"c{n}"


def get(model, workload, n):
    return load("bge-small" if n == "naive" else model, workload, cellname(n))


def mean(d, i=0, spec=None):
    v = [x[i] for x in d.values() if spec is None or x[2] == spec]
    return float(np.mean(v)) if v else None


def contrast(a, b, spec=None, i=0):
    """a minus b over the queries both scored (they must be the same set); point estimate and paired bootstrap 95% CI."""
    keys = sorted(k for k in a if spec is None or a[k][2] == spec)
    assert set(keys) == {k for k in b if spec is None or b[k][2] == spec}, "different query sets"
    d = np.array([a[k][i] - b[k][i] for k in keys])
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(d), size=(RESAMPLES, len(d)))
    boot = d[idx].mean(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(d.mean()), float(lo), float(hi)


def fmt(x):
    return "n/a" if x is None else f"{x:.3f}"


def fc(c):
    return f"{c[0]:+.3f} [{c[1]:+.3f}, {c[2]:+.3f}]"


out = {}
md = []
SPECS = sorted({x[2] for x in (get("bge-small", "w-big", 1) or {}).values() if x[2]})


def present(model, w, n):
    return get(model, w, n) is not None


# ---- 1. recall tables
md.append("## recall@10 and MRR@10 per cell (decision-set rows: W-GURU decision set, W-REST, W-SOC; W-BIG all 300)\n")
for w in WORKLOADS:
    rows = []
    for n in (1, 2, 3, 4, 5, 6, 7, "naive"):
        cells = []
        for m in MODELS:
            d = get(m, w, n)
            cells.append(f"{fmt(mean(d))} / {fmt(mean(d, 1))}" if d else "-")
        rows.append(f"| {LABEL.get(n, 'naive bm25-default terse.long')} | " + " | ".join(cells) + " |")
    md.append(f"### {w}\n\n| cell | bge-small (recall / MRR) | nomic | 3-large |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")
if SPECS:
    md.append("### W-BIG per specification (recall@10, n = 100 each)\n")
    head = "| cell | model | " + " | ".join(SPECS) + " | pooled |\n|---|---|" + "---|" * (len(SPECS) + 1)
    rows = []
    for n in (1, 2, 3, 4, 5, 6, 7, "naive"):
        for m in MODELS if n != "naive" else ("bge-small",):
            d = get(m, "w-big", n)
            if d:
                rows.append(f"| {LABEL.get(n, 'naive')} | {m if n != 'naive' else '(model-free)'} | " + " | ".join(fmt(mean(d, 0, s)) for s in SPECS) + f" | {fmt(mean(d))} |")
    md.append(head + "\n" + "\n".join(rows) + "\n")

# ---- 2. #51 rule
md.append("## #51 rule: does the lead (cell 1) lose to the best E = full cell (5 or 6) by more than 3 points?\n")
rule51 = {}
rows = []
for m in MODELS:
    for w in ("w-guru", "w-rest"):
        c = {n: get(m, w, n) for n in (1, 5, 6)}
        if not all(c.values()):
            continue
        best = max((5, 6), key=lambda n: mean(c[n]))
        gap = mean(c[best]) - mean(c[1])
        ci = contrast(c[best], c[1])
        loses = gap > MARGIN + EPS
        rule51[f"{m}.{w}"] = {"best_full": best, "lead": mean(c[1]), "best_full_recall": mean(c[best]), "gap": gap, "ci": ci, "loses_by_more_than_margin": loses}
        rows.append(f"| {m} | {w} | {fmt(mean(c[1]))} | cell {best}: {fmt(mean(c[best]))} | {fc(ci)} | {'yes' if loses else 'no'} |")
md.append("| model | workload | lead recall@10 | best E = full | full minus lead, paired 95% CI | loses by > 3 points |\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
under_nomic = [v["loses_by_more_than_margin"] for k, v in rule51.items() if k.startswith("nomic.")]
if len(under_nomic) == 2:
    lead = 7 if any(under_nomic) else 1
    md.append(f"**Decision under nomic (W-GURU or W-REST): {'cell 7 operation.multi-view.none.dense.off takes the lead' if lead == 7 else 'the lead stands (cell 1)'}.**\n")
else:
    lead = None
    md.append("Decision under nomic: not computable yet (rows missing).\n")
out["rule51"], out["lead_cell"] = rule51, lead

# ---- 3. interaction
md.append("## E x M interaction per level\n\nd(model, level) = recall of the level's cell minus recall of the best E = full cell under that model, on the same workload. "
          "Holds under nomic when |d(nomic) - d(bge-small)| > 3 points and d(nomic) - d(bge-small) has the sign of d(3-large) - d(bge-small). "
          "Level cells: terse = cell 1 (cell 3 also shown), descriptive = cell 4, multi-view = cell 7; full is the reference.\n")
inter = {}
rows = []
LEVELS = (("terse (cell 1)", 1), ("terse.none.hybrid (cell 3)", 3), ("descriptive (cell 4)", 4), ("multi-view (cell 7)", 7))
for w in ("w-guru", "w-rest", "w-soc"):
    for name, n in LEVELS:
        d = {}
        for m in MODELS:
            c, f5, f6 = get(m, w, n), get(m, w, 5), get(m, w, 6)
            if c and f5 and f6:
                d[m] = mean(c) - max(mean(f5), mean(f6))
        if "bge-small" not in d or "nomic" not in d:
            continue
        shift_n = d["nomic"] - d["bge-small"]
        shift_l = d["3-large"] - d["bge-small"] if "3-large" in d else None
        holds = None
        if shift_l is not None:
            holds = abs(shift_n) > MARGIN + EPS and np.sign(shift_n) == np.sign(shift_l) and abs(shift_l) > 0
        inter[f"{w}.{n}"] = {"d": d, "shift_nomic": shift_n, "shift_3large": shift_l, "holds": None if holds is None else bool(holds)}
        rows.append(f"| {w} | {name} | {fmt(d['bge-small'])} | {fmt(d['nomic'])} | {fmt(d.get('3-large'))} | {shift_n:+.3f} | "
                    f"{'n/a' if shift_l is None else f'{shift_l:+.3f}'} | {'n/a (no 3-large)' if holds is None else ('YES' if holds else 'no')} |")
md.append("| workload | level | d bge-small | d nomic | d 3-large | nomic shift | 3-large shift | holds under nomic |\n|---|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
out["interaction"] = inter

# ---- 4. cell 2 beside cell 1
md.append("## Cell 2 (breadcrumb fallback) beside cell 1\n")
rows = []
c2 = {}
for m in ("bge-small", "nomic"):
    for w in ("w-guru", "w-rest", "w-soc"):
        a, b = get(m, w, 1), get(m, w, 2)
        if a and b:
            ci = contrast(b, a)
            c2[f"{m}.{w}"] = {"cell1": mean(a), "cell2": mean(b), "diff": ci}
            rows.append(f"| {m} | {w} | {fmt(mean(a))} | {fmt(mean(b))} | {fc(ci)} |")
md.append("| model | workload | cell 1 | cell 2 | cell 2 minus cell 1, paired 95% CI |\n|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
out["cell2"] = c2

# ---- 5. #52
md.append("## #52 rule (on the lead cell the #51 rule selects)\n")
rule52 = {}
if lead is not None:
    md.append(f"Lead cell: {LABEL[lead]}.\n")
    rows = []
    passing = []
    for cand in ("nomic", "3-large"):
        bge, cd = get("bge-small", "w-big", lead), get(cand, "w-big", lead)
        gb, gc = get("bge-small", "w-guru", lead), get(cand, "w-guru", lead)
        if not (bge and cd and gb and gc):
            continue
        pooled = contrast(cd, bge)
        specs = {s: contrast(cd, bge, s) for s in SPECS}
        wins = sum(v[0] > 0 for v in specs.values())
        guru = contrast(gc, gb)
        ok = pooled[0] > MARGIN + EPS and wins >= 2 and guru[0] >= -MARGIN - EPS
        rule52[cand] = {"pooled": pooled, "specs": specs, "spec_wins": wins, "guru": guru, "passes": bool(ok)}
        if ok:
            passing.append(cand)
        rows.append(f"| {cand} | {fc(pooled)} | " + "; ".join(f"{s.split('_')[0].split('.')[0]} {v[0]:+.3f}" for s, v in specs.items()) +
                    f" ({wins}/3) | {fc(guru)} | {'PASS' if ok else 'fail'} |")
    md.append("| candidate | W-BIG pooled minus bge-small, paired 95% CI | per spec (point) | W-GURU decision set minus bge-small | all three conditions |\n|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
    choice = "bge-small (no candidate passes)"
    if passing:
        choice = "nomic"
        if "3-large" in passing:
            vs = contrast(get("3-large", "w-big", lead), get("nomic", "w-big", lead))
            rule52["3-large_vs_nomic"] = vs
            md.append(f"3-large minus nomic on W-BIG pooled, lead cell: {fc(vs)}\n")
            if "nomic" not in passing or vs[0] > MARGIN + EPS:
                choice = "3-large"
        elif "nomic" not in passing:
            choice = "bge-small"
    md.append(f"**Decision for P3: {choice}.**\n")
    rule52["choice"] = choice
out["rule52"] = rule52

# ---- 6. every cell on W-BIG vs bge-small
md.append("## W-BIG, every cell: candidate minus bge-small, pooled (paired 95% CI)\n")
rows = []
for n in (1, 2, 3, 4, 5, 6, 7):
    cells = []
    for cand in ("nomic", "3-large"):
        a, b = get(cand, "w-big", n), get("bge-small", "w-big", n)
        cells.append(fc(contrast(a, b)) if a and b else "-")
    rows.append(f"| {LABEL[n]} | " + " | ".join(cells) + " |")
md.append("| cell | nomic | 3-large |\n|---|---|---|\n" + "\n".join(rows) + "\n")

# ---- 7. confidence intervals per cell mean
md.append(f"## Per-cell recall@10 with a bootstrap 95% interval (queries resampled, 10,000, seed {SEED})\n")
rows = []
cis = {}
for m in MODELS:
    for w in WORKLOADS:
        for n in (1, 2, 3, 4, 5, 6, 7, "naive"):
            d = get(m, w, n)
            if not d or (n == "naive" and m != "bge-small"):
                continue
            v = np.array([x[0] for x in d.values()])
            idx = np.random.default_rng(SEED).integers(0, len(v), size=(RESAMPLES, len(v)))
            lo, hi = np.percentile(v[idx].mean(axis=1), [2.5, 97.5])
            cis[f"{m}.{w}.{cellname(n)}"] = [float(v.mean()), float(lo), float(hi), len(v)]
            rows.append(f"| {m if n != 'naive' else '(naive)'} | {w} | {LABEL.get(n, 'naive')} | {len(v)} | {v.mean():.3f} | [{lo:.3f}, {hi:.3f}] |")
md.append("| model | workload | cell | n | recall@10 | 95% CI |\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
out["cell_means"] = cis

(SUB / "results" / "analysis.md").write_text("\n".join(md))
(SUB / "results" / "analysis.json").write_text(json.dumps(out, indent=1, default=float))
print("\n".join(md[: ]))
