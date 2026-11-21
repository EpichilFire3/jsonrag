"""Aggregate scores, paired statistics, partition orders, Kendall tau, hit agreement, A/A floor, decision rule.

Usage: analyze.py <out.json> <control-tag> <tag> [<tag> ...] [--aa <aa-tag>]
Units of analysis:
  decision strata (card: Decision rule): workload level, W-GURU (all 500 queries) and W-REST (157).
  reported strata (card: both query styles reported separately): w-guru/llm, w-guru/human, w-rest/benchmark.
Order key: recall@10 (MRR order reported beside it). Margin: 3 points (experiments.md section 3).
Statistics: paired bootstrap CI over queries (10,000 resamples, seed 20261109) and paired sign-flip permutation
test (10,000 resamples). A model contributes to a workload only if it has scores for it.
Decision (decisive reading): for a partition pair on a workload, if any model's recall@10 difference exceeds the
margin, every model that ran on that workload must give that difference the same sign (a sign of exactly 0 is not
a flip). The robust reading (a flip only when two models exceed the margin with opposite signs) is reported too.
Second model if unstable: largest Kendall distance to the control's order on W-GURU; tie -> higher mean recall@10
over the three partitions on W-GURU.
"""
import itertools
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
PARTITIONS = ("window-512", "operation", "leaf")
DECIDE = (("w-guru", None), ("w-rest", None))
REPORT = (("w-guru", "llm"), ("w-guru", "human"), ("w-rest", "benchmark"))
MARGIN = 0.03
B = 10000
SEED = 20261109
METRICS = ("r@5", "r@10", "r@20", "rr", "hit@10")


def load(tag):
    out = {}
    for line in open(os.path.join(SUB, "cache", "scores", tag + ".jsonl")):
        r = json.loads(line)
        out[(r["workload"], r["partition"], r["id"])] = r
    return out


def ids_for(sc, w, s):
    return sorted({k[2] for k, r in sc.items() if k[0] == w and (s is None or r["style"] == s)})


def vec(sc, w, p, metric, ids):
    return np.array([sc[(w, p, i)][metric] for i in ids])


def boot_ci(x, rng):
    idx = rng.integers(0, len(x), size=(B, len(x)))
    m = x[idx].mean(axis=1)
    return [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))]


def perm_p(d, rng):
    if not np.any(d):
        return 1.0
    obs = abs(d.mean())
    signs = rng.choice([-1.0, 1.0], size=(B, len(d)))
    null = np.abs((signs * d).mean(axis=1))
    return float((1 + (null >= obs - 1e-12).sum()) / (B + 1))


def kendall(o1, o2):
    pos1 = {p: i for i, p in enumerate(o1)}
    pos2 = {p: i for i, p in enumerate(o2)}
    conc = disc = 0
    for a, b in itertools.combinations(PARTITIONS, 2):
        s = (pos1[a] - pos1[b]) * (pos2[a] - pos2[b])
        conc += s > 0
        disc += s < 0
    return (conc - disc) / 3.0, int(disc)


def sname(w, s):
    return w if s is None else "%s/%s" % (w, s)


def main():
    argv = sys.argv[1:]
    aa = None
    if "--aa" in argv:
        i = argv.index("--aa")
        aa = argv[i + 1]
        del argv[i:i + 2]
    out_path, tags = argv[0], argv[1:]
    ctrl = tags[0]
    scores = {t: load(t) for t in tags + ([aa] if aa else [])}
    rng = np.random.default_rng(SEED)
    res = {"tags": tags, "aa": aa, "margin": MARGIN, "cells": {}, "pairs": {}, "orders": {}, "orders_mrr": {},
           "kendall": {}, "agreement": {}, "model_deltas": {}, "aa_floor": {}, "decision": {}, "coverage": {}}
    for w, s in DECIDE + REPORT:
        st = sname(w, s)
        present = [t for t in tags if any(k[0] == w for k in scores[t])]
        res["coverage"][st] = present
        ids = ids_for(scores[ctrl], w, s)
        for t in present:
            assert ids_for(scores[t], w, s) == ids, (t, st)
            for p in PARTITIONS:
                cell = {"n": len(ids)}
                for m in METRICS:
                    x = vec(scores[t], w, p, m, ids)
                    cell[m] = float(x.mean())
                    if m in ("r@10", "rr"):
                        cell[m + "_ci"] = boot_ci(x, rng)
                res["cells"]["%s|%s|%s" % (st, t, p)] = cell
            for key, store in (("r@10", res["orders"]), ("rr", res["orders_mrr"])):
                means = {p: res["cells"]["%s|%s|%s" % (st, t, p)][key] for p in PARTITIONS}
                store["%s|%s" % (st, t)] = sorted(PARTITIONS, key=lambda p: (-means[p], PARTITIONS.index(p)))
            for a, b in itertools.combinations(PARTITIONS, 2):
                for m in ("r@10", "rr"):
                    d = vec(scores[t], w, a, m, ids) - vec(scores[t], w, b, m, ids)
                    res["pairs"]["%s|%s|%s-%s|%s" % (st, t, a, b, m)] = {
                        "delta": float(d.mean()), "ci": boot_ci(d, rng), "p": perm_p(d, rng)}
        for t1, t2 in itertools.combinations(present, 2):
            for key, store in (("r@10", res["orders"]), ("rr", res["orders_mrr"])):
                tau, dist = kendall(store["%s|%s" % (st, t1)], store["%s|%s" % (st, t2)])
                res["kendall"]["%s|%s~%s|%s" % (st, t1, t2, key)] = {"tau": tau, "distance": dist}
            for p in PARTITIONS:
                h1 = vec(scores[t1], w, p, "hit@10", ids)
                h2 = vec(scores[t2], w, p, "hit@10", ids)
                po = float((h1 == h2).mean())
                pa, pb = h1.mean(), h2.mean()
                pe = pa * pb + (1 - pa) * (1 - pb)
                res["agreement"]["%s|%s~%s|%s" % (st, t1, t2, p)] = {
                    "agree": po, "kappa": float((po - pe) / (1 - pe)) if pe < 1 else 1.0}
        for t in present[1:]:
            for p in PARTITIONS:
                for m in ("r@10", "rr"):
                    d = vec(scores[t], w, p, m, ids) - vec(scores[ctrl], w, p, m, ids)
                    res["model_deltas"]["%s|%s-vs-%s|%s|%s" % (st, t, ctrl, p, m)] = {
                        "delta": float(d.mean()), "ci": boot_ci(d, rng), "p": perm_p(d, rng)}
        if aa and any(k[0] == w for k in scores[aa]):
            for p in PARTITIONS:
                for m in ("r@10", "rr"):
                    d = vec(scores[aa], w, p, m, ids) - vec(scores[ctrl], w, p, m, ids)
                    res["aa_floor"]["%s|%s|%s" % (st, p, m)] = {
                        "delta": float(d.mean()), "max_abs_query": float(np.abs(d).max()),
                        "queries_changed": int((d != 0).sum()), "ci": boot_ci(d, rng)}

    flips_lit, flips_rob = [], []
    for w, s in DECIDE:
        st = sname(w, s)
        present = res["coverage"][st]
        for a, b in itertools.combinations(PARTITIONS, 2):
            ds = {t: res["pairs"]["%s|%s|%s-%s|r@10" % (st, t, a, b)]["delta"] for t in present}
            big = {t: d for t, d in ds.items() if abs(d) > MARGIN}
            if not big:
                continue
            signs = {int(np.sign(d)) for d in ds.values() if np.sign(d) != 0}
            if len(signs) > 1:
                flips_lit.append({"workload": st, "pair": "%s-%s" % (a, b), "deltas": ds})
            if any(d > MARGIN for d in big.values()) and any(d < -MARGIN for d in big.values()):
                flips_rob.append({"workload": st, "pair": "%s-%s" % (a, b), "deltas": ds})
    stable = not flips_lit
    res["decision"].update({"flips_literal": flips_lit, "flips_robust": flips_rob, "stable": stable,
                            "stable_robust": not flips_rob})
    cand = []
    for t in res["coverage"]["w-guru"][1:]:
        dist = res["kendall"]["w-guru|%s~%s|r@10" % (ctrl, t)]["distance"]
        r10 = float(np.mean([res["cells"]["w-guru|%s|%s" % (t, p)]["r@10"] for p in PARTITIONS]))
        cand.append({"arm": t, "kendall_distance_w_guru": dist, "mean_r10_w_guru": r10})
    cand.sort(key=lambda c: (-c["kendall_distance_w_guru"], -c["mean_r10_w_guru"]))
    res["decision"]["candidates"] = cand
    res["decision"]["carry"] = [ctrl] if stable else [ctrl, cand[0]["arm"]]
    json.dump(res, open(out_path, "w"), indent=1)

    for w, s in DECIDE + REPORT:
        st = sname(w, s)
        print("\n##", st, "n=%d" % len(ids_for(scores[ctrl], w, s)))
        for t in res["coverage"][st]:
            line = ["%-13s" % t]
            for p in PARTITIONS:
                c = res["cells"]["%s|%s|%s" % (st, t, p)]
                line.append("%s r10=%.3f [%.3f,%.3f] mrr=%.3f" % (p, c["r@10"], c["r@10_ci"][0], c["r@10_ci"][1], c["rr"]))
            print(" | ".join(line), "| order:", " > ".join(res["orders"]["%s|%s" % (st, t)]))
        for t in res["coverage"][st]:
            print("   %-13s" % t, "  ".join("%s %+.3f [%+.3f,%+.3f] p=%.4f" % (
                pr, res["pairs"]["%s|%s|%s|r@10" % (st, t, pr)]["delta"], *res["pairs"]["%s|%s|%s|r@10" % (st, t, pr)]["ci"],
                res["pairs"]["%s|%s|%s|r@10" % (st, t, pr)]["p"])
                for pr in ("window-512-operation", "window-512-leaf", "operation-leaf")))
    if aa:
        print("\nA/A floor (%s vs %s):" % (aa, ctrl))
        for k, v in res["aa_floor"].items():
            print("  %-40s delta %+.4f max|q| %.3f changed %d" % (k, v["delta"], v["max_abs_query"], v["queries_changed"]))
    print("\nstable (decisive):", stable, "flips:", [(f["workload"], f["pair"]) for f in flips_lit])
    print("stable (robust):", not flips_rob, "flips:", [(f["workload"], f["pair"]) for f in flips_rob])
    print("candidates:", cand)
    print("carry:", res["decision"]["carry"])


if __name__ == "__main__":
    main()
