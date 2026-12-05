"""P0-llm-frontier comparison (added at this experiment's lock; not part of the copied harness).

Reads the frontier arm from runs/frontier.tsv and the two carried arms read-only from the P0-llm-screen
subrepo (runs/control.tsv = DeepSeek, runs/medium.tsv = Gemma, filtered on the model each arm finally used).
Statistics reuse analyze.py's functions unchanged (paired bootstrap 10,000 resamples, sign-flip test
10,000 permutations, seed 20261109).

Per arm: validity per render, C1 = stub-minified - pointers-minified, C2 = stub-compact - stub-pretty,
A/A = stub-minified rep2 - rep1, over tasks with all five cells. Between arms: frontier effect minus each
carried arm's effect, paired by task over tasks both completed.

Decision rule (card, applied to point estimates, as P0-llm-screen applied its rule):
  floor     = |A/A delta| of the frontier arm, in points.
  agree(E)  = sign(frontier E) equals sign(carried E) for both carried arms, or |frontier E| <= floor.
  diverge(E)= for both carried arms sign(carried E) != 0 and sign(frontier E) == -sign(carried E), and
              |frontier E| > 3 points.
  overall   = agree if agree(C1) and agree(C2); diverge if diverge(C1) or diverge(C2); otherwise
              'neither' (the rule as written covers neither case; reported as such, decision to the user).
Usage: python harness/compare.py [--frontier-tsv runs/frontier.tsv] [--out comparison.json]
"""
import argparse
import json
import os
import statistics

import numpy as np

from analyze import MARGIN, RENDERS, boot_ci, effect, perm_p, sign
from common import SEED, SUB

SRC = "/home/sahil/projects/jsonrag/.experiment/P0-llm-screen"
CARRIED = {"deepseek": (os.path.join(SRC, "runs", "control.tsv"), "deepseek/deepseek-v4.1-flash"),
           "gemma": (os.path.join(SRC, "runs", "medium.tsv"), "google/gemma-4-31b-it")}
CELLS = [(r, "rep1") for r in RENDERS] + [("stub-minified", "rep2")]
CONTRASTS = {"C1": ("stub-minified", "pointers-minified"), "C2": ("stub-compact", "stub-pretty")}


def load(path, model):
    lines = open(path).read().splitlines()
    hdr = lines[0].split("\t")
    rows = {}
    for line in lines[1:]:
        r = dict(zip(hdr, line.split("\t")))
        if r["requested_model"] != model or r["valid"] not in ("0", "1"):
            continue
        rows.setdefault((r["task"], r["render"], r["rep"]), r)
    tasks = sorted({k[0] for k in rows if all((k[0], c, rep) in rows for c, rep in CELLS)})
    v = {f"{c}|{rep}": [int(rows[(t, c, rep)]["valid"]) for t in tasks] for c, rep in CELLS}
    return rows, tasks, v


def tokens(rows, tasks):
    out = {}
    allrows = [rows[(t, c, rep)] for t in tasks for c, rep in CELLS]
    for c in RENDERS + ("all",):
        rr = [r for r in allrows if c == "all" or r["render"] == c]
        f = lambda k: np.asarray([float(r[k] or 0) for r in rr])  # noqa: E731
        out[c] = {"n": len(rr), "input_mean": float(f("prompt_tokens").mean()),
                  "input_p90": float(np.percentile(f("prompt_tokens"), 90)),
                  "output_mean": float(f("completion_tokens").mean()),
                  "output_p90": float(np.percentile(f("completion_tokens"), 90)),
                  "reasoning_mean": float(f("reasoning_tokens").mean()),
                  "cap_hit_share": float(np.mean([int(r["cap_hit"]) for r in rr])),
                  "cost_mean": float(f("cost_usd").mean())}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frontier-tsv", default=os.path.join(SUB, "runs", "frontier.tsv"))
    ap.add_argument("--frontier-model", default="anthropic/claude-sonnet-5")
    ap.add_argument("--out", default=os.path.join(SUB, "comparison.json"))
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    arms = {"frontier": (a.frontier_tsv, a.frontier_model), **CARRIED}
    data, res = {}, {"arms": {}, "vs_carried": {}, "decision": {}}
    for name, (path, model) in arms.items():
        rows, tasks, v = load(path, model)
        data[name] = (tasks, v)
        out = {"model": model, "source": path, "tasks_complete": len(tasks),
               "providers": sorted({r["provider"] for r in rows.values()}),
               "resolved_models": sorted({r["resolved_model"] for r in rows.values()}),
               "validity": {c: 100 * statistics.mean(v[f"{c}|rep1"]) for c in RENDERS}}
        for e, (hi, lo) in CONTRASTS.items():
            out[e] = effect(v[f"{hi}|rep1"], v[f"{lo}|rep1"], rng)
        out["AA"] = effect(v["stub-minified|rep2"], v["stub-minified|rep1"], rng)
        out["tokens"] = tokens(rows, tasks)
        out["cost_logged_fresh"] = sum(float(r["cost_usd"]) for r in rows.values() if r["cached"] == "0")
        res["arms"][name] = out
    ft, fv = data["frontier"]
    for name in CARRIED:
        ct, cv = data[name]
        common = sorted(set(ft) & set(ct))
        fi, ci = [ft.index(t) for t in common], [ct.index(t) for t in common]
        res["vs_carried"][name] = {}
        for e, (hi, lo) in CONTRASTS.items():
            df = [fv[f"{hi}|rep1"][i] - fv[f"{lo}|rep1"][i] for i in fi]
            dc = [cv[f"{hi}|rep1"][i] - cv[f"{lo}|rep1"][i] for i in ci]
            dd = [x - y for x, y in zip(df, dc)]
            lo_, hi_ = boot_ci(dd, rng)
            res["vs_carried"][name][e] = {"delta": 100 * statistics.mean(dd), "ci": [lo_, hi_],
                                          "p": perm_p(dd, rng), "n": len(dd)}
    floor = abs(res["arms"]["frontier"]["AA"]["delta"])
    dec = {"floor_points": floor, "margin": MARGIN}
    overall_agree, overall_div = True, False
    for e in CONTRASTS:
        f = res["arms"]["frontier"][e]["delta"]
        cs = {n: res["arms"][n][e]["delta"] for n in CARRIED}
        agree = all(sign(f) == sign(c) for c in cs.values()) or abs(f) <= floor + 1e-9
        div = all(sign(c) != 0 and sign(f) == -sign(c) for c in cs.values()) and abs(f) > MARGIN + 1e-9
        dec[e] = {"frontier": f, "carried": cs, "agree": agree, "diverge": div}
        overall_agree &= agree
        overall_div |= div
    dec["outcome"] = "diverge" if overall_div else ("agree" if overall_agree else "neither")
    res["decision"] = dec
    json.dump(res, open(a.out, "w"), indent=1)
    print("arm        n  " + "  ".join(f"{c:>17s}" for c in RENDERS) + "   C1 [CI] p            C2 [CI] p            AA")
    for n, r in res["arms"].items():
        c1, c2, aa = r["C1"], r["C2"], r["AA"]
        print(f"{n:9s} {r['tasks_complete']:2d} " + "  ".join(f"{r['validity'][c]:17.1f}" for c in RENDERS)
              + f"   {c1['delta']:+5.1f} [{c1['ci'][0]:+.1f},{c1['ci'][1]:+.1f}] {c1['p']:.3f}"
              + f"   {c2['delta']:+5.1f} [{c2['ci'][0]:+.1f},{c2['ci'][1]:+.1f}] {c2['p']:.3f}"
              + f"   {aa['delta']:+.1f} (disc {aa['discordant']}/{aa['n']})")
    print(json.dumps({"vs_carried": res["vs_carried"], "decision": dec}, indent=1))


if __name__ == "__main__":
    main()
# Edit: `json-rag -> jsonrag for consistency`
