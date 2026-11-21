"""Analysis of runs/*.tsv: validity per cell, C1 and C2 effects, the A/A floor, the decision rule, tokens, cost.

Usage: python harness/analyze.py [--out analysis.json] [--arms control,kimi,medium,small]

Definitions (fixed at harness lock):
  validity      share of tasks whose rep1 reply grades valid, per (arm, render), over the tasks for which the arm
                has all five cells (complete paired blocks).
  C1 effect     validity(stub-minified) - validity(pointers-minified), in points; positive favours inline-stub.
  C2 effect     validity(stub-compact) - validity(stub-pretty), in points; negative means compact costs accuracy.
  A/A floor     validity(stub-minified rep2) - validity(stub-minified rep1), per arm; also the discordant share.
  Intervals     paired bootstrap over tasks, 10,000 resamples, 95 percent percentile interval, seed 20261109;
                paired sign-flip permutation test, 10,000 permutations, two-sided.
  Between arms  C1/C2 of an arm minus the control's, paired by task over tasks both arms completed.
  Decision      stable iff, for C1 and for C2 separately, no two arms' effects have strictly opposite signs (an
                effect of exactly 0 contradicts no sign) and max - min <= 3 points (the card's margin).
                Stable -> the cheaper large arm (mean logged cost per call). Unstable -> control plus the arm with
                the largest |C1 - C1_control| or |C2 - C2_control|.
"""
import argparse
import json
import os
import statistics

import numpy as np

from common import SEED, SUB

RENDERS = ("pointers-minified", "stub-minified", "stub-pretty", "stub-compact")
MARGIN = 3.0
B = 10_000


def load(arm, model=None):
    path = os.path.join(SUB, "runs", f"{arm}.tsv")
    if not os.path.exists(path):
        return None
    rows = {}
    lines = open(path).read().splitlines()
    hdr = lines[0].split("\t")
    for line in lines[1:]:
        r = dict(zip(hdr, line.split("\t")))
        if model and r["requested_model"] != model:
            continue
        rows.setdefault((r["task"], r["render"], r["rep"]), r)
    return rows


def boot_ci(diffs, rng):
    d = np.asarray(diffs, dtype=float)
    n = len(d)
    idx = rng.integers(0, n, size=(B, n))
    means = d[idx].mean(axis=1) * 100
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def perm_p(diffs, rng):
    d = np.asarray(diffs, dtype=float)
    obs = abs(d.mean())
    if not d.any():
        return 1.0
    signs = rng.choice([-1.0, 1.0], size=(B, len(d)))
    return float((np.abs((signs * d).mean(axis=1)) >= obs - 1e-12).mean())


def effect(a, b, rng):
    """a, b: lists of 0/1 paired by task. Returns dict with delta (points), CI, p, discordant."""
    diffs = [x - y for x, y in zip(a, b)]
    lo, hi = boot_ci(diffs, rng)
    return {"delta": 100 * statistics.mean(diffs), "ci": [lo, hi], "p": perm_p(diffs, rng),
            "discordant": sum(1 for x in diffs if x), "n": len(diffs)}


def pct(xs, q):
    return float(np.percentile(np.asarray(xs, dtype=float), q)) if xs else None


def sign(x):
    return 0 if abs(x) < 1e-9 else (1 if x > 0 else -1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(SUB, "analysis.json"))
    ap.add_argument("--arms", default="control,kimi,medium,small")
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    res = {"arms": {}}
    vec = {}
    for arm in a.arms.split(","):
        cfg = json.load(open(os.path.join(SUB, "arms", arm, "arm.json")))
        final = os.path.join(SUB, "arms", arm, "FINAL_MODEL")
        model = open(final).read().strip() if os.path.exists(final) else cfg["model"]
        rows = load(arm, model)
        if not rows:
            continue
        cells = [(r, "rep1") for r in RENDERS] + [("stub-minified", "rep2")]
        tasks = sorted({k[0] for k in rows if all((k[0], c, rep) in rows for c, rep in cells)})
        if not tasks:
            continue
        v = {f"{c}|{rep}": [int(rows[(t, c, rep)]["valid"]) for t in tasks] for c, rep in cells}
        vec[arm] = (tasks, v)
        out = {"model": model, "tasks_complete": len(tasks),
               "providers": sorted({rows[k]["provider"] for k in rows}),
               "resolved_models": sorted({rows[k]["resolved_model"] for k in rows}),
               "validity": {c: 100 * statistics.mean(v[f"{c}|rep1"]) for c in RENDERS},
               "C1": effect(v["stub-minified|rep1"], v["pointers-minified|rep1"], rng),
               "C2": effect(v["stub-compact|rep1"], v["stub-pretty|rep1"], rng),
               "AA": effect(v["stub-minified|rep2"], v["stub-minified|rep1"], rng)}
        out["AA"]["rep2_validity"] = 100 * statistics.mean(v["stub-minified|rep2"])
        reasons = {}
        for k, r in rows.items():
            if k[2] == "rep1" and k[0] in tasks and r["valid"] == "0":
                cat = r["reason"].split(" ")[0]
                reasons.setdefault(k[1], {}).setdefault(cat, 0)
                reasons[k[1]][cat] += 1
        out["invalid_reasons"] = reasons
        tok = {}
        allrows = [rows[(t, c, rep)] for t in tasks for c, rep in cells]
        for c in RENDERS + ("all",):
            rr = [r for r in allrows if c == "all" or r["render"] == c]
            f = lambda key: [float(r[key] or 0) for r in rr]  # noqa: E731
            tok[c] = {"n": len(rr),
                      "input_mean": statistics.mean(f("prompt_tokens")), "input_p90": pct(f("prompt_tokens"), 90),
                      "input_o200k_mean": statistics.mean(f("input_o200k")),
                      "output_mean": statistics.mean(f("completion_tokens")),
                      "output_p90": pct(f("completion_tokens"), 90),
                      "reasoning_mean": statistics.mean(f("reasoning_tokens")),
                      "reasoning_p90": pct(f("reasoning_tokens"), 90),
                      "cap_hit_share": statistics.mean(int(r["cap_hit"]) for r in rr),
                      "cost_mean": statistics.mean(f("cost_usd"))}
        out["tokens"] = tok
        out["cost_per_call_mean"] = tok["all"]["cost_mean"]
        out["cost_logged_fresh"] = sum(float(r["cost_usd"]) for r in rows.values() if r["cached"] == "0")
        out["cost_projected_200"] = tok["all"]["cost_mean"] * 200
        res["arms"][arm] = out
    # between-arm differences against the control, paired by task
    if "control" in vec:
        ct, cv = vec["control"]
        for arm, (tasks, v) in vec.items():
            if arm == "control":
                continue
            common = sorted(set(tasks) & set(ct))
            ia = [tasks.index(t) for t in common]
            ic = [ct.index(t) for t in common]
            for name, (hi, lo) in {"C1": ("stub-minified", "pointers-minified"),
                                   "C2": ("stub-compact", "stub-pretty")}.items():
                da = [v[f"{hi}|rep1"][i] - v[f"{lo}|rep1"][i] for i in ia]
                dc = [cv[f"{hi}|rep1"][i] - cv[f"{lo}|rep1"][i] for i in ic]
                dd = [x - y for x, y in zip(da, dc)]
                lo_, hi_ = boot_ci(dd, rng)
                res["arms"][arm][f"{name}_vs_control"] = {"delta": 100 * statistics.mean(dd), "ci": [lo_, hi_],
                                                          "p": perm_p(dd, rng), "n": len(dd)}
    # decision rule (point estimates, as the card states it)
    arms = list(res["arms"])
    dec = {"arms": arms}
    stable = True
    for e in ("C1", "C2"):
        vals = {x: res["arms"][x][e]["delta"] for x in arms}
        signs = {sign(v) for v in vals.values()} - {0}
        spread = max(vals.values()) - min(vals.values()) if vals else 0
        ok = len(signs) <= 1 and spread <= MARGIN + 1e-9
        dec[e] = {"values": vals, "signs_conflict": len(signs) > 1, "spread": spread, "stable": ok}
        stable &= ok
    dec["stable"] = stable
    large = [x for x in arms if x in ("control", "kimi")]
    dec["cheapest_large"] = min(large, key=lambda x: res["arms"][x]["cost_per_call_mean"]) if large else None
    if "control" in res["arms"]:
        div = {}
        for x in arms:
            if x == "control":
                continue
            div[x] = max(abs(res["arms"][x]["C1"]["delta"] - res["arms"]["control"]["C1"]["delta"]),
                         abs(res["arms"][x]["C2"]["delta"] - res["arms"]["control"]["C2"]["delta"]))
        dec["divergence_from_control"] = div
        dec["most_divergent"] = max(div, key=div.get) if div else None
    dec["aa_floor_points"] = {x: abs(res["arms"][x]["AA"]["delta"]) for x in arms}
    dec["aa_floor_max"] = max(dec["aa_floor_points"].values()) if arms else None
    dec["floor_exceeds_margin"] = bool(arms) and dec["aa_floor_max"] > MARGIN + 1e-9
    dec["carry"] = [dec["cheapest_large"]] if stable else ["control", dec.get("most_divergent")]
    res["decision"] = dec
    json.dump(res, open(a.out, "w"), indent=1)
    # human-readable summary
    print("arm      n  " + "  ".join(f"{c:>17s}" for c in RENDERS) + "   C1 [CI] p        C2 [CI] p        AA")
    for x in arms:
        r = res["arms"][x]
        c1, c2, aa = r["C1"], r["C2"], r["AA"]
        print(f"{x:8s} {r['tasks_complete']:2d} " + "  ".join(f"{r['validity'][c]:17.1f}" for c in RENDERS)
              + f"   {c1['delta']:+5.1f} [{c1['ci'][0]:+.1f},{c1['ci'][1]:+.1f}] {c1['p']:.3f}"
              + f"   {c2['delta']:+5.1f} [{c2['ci'][0]:+.1f},{c2['ci'][1]:+.1f}] {c2['p']:.3f}"
              + f"   {aa['delta']:+.1f} (disc {aa['discordant']}/{aa['n']})")
    print(json.dumps(dec, indent=1))


if __name__ == "__main__":
    main()
