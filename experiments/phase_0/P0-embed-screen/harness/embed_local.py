"""Embed on this machine's CPU with harness/ortembed.py (the same routine the Kaggle kernel runs on CUDA).

Usage: embed_local.py <arm> <workload> <what> [<what> ...] [--threads N] [--tok-budget N] [--tag T]
  <what> is a partition (window-512, operation, leaf), 'queries', or 'sample200' (the equivalence sample).
Writes cache/emb/<tag>/<workload>.<what>.npy (row order = units file order, or queries.jsonl order) and a sidecar
<workload>.<what>.json. The file is the cache entry: it is keyed by (model repo, revision, onnx file, cap, prefix,
sha256 of the exact input list) and reused when the key matches. --tag defaults to the arm name (A/A uses another).
Refuses partitioner output whose hash differs from harness/units.sha256.json.
"""
import hashlib
import json
import os
import sys
import time

import numpy as np

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from ortembed import Embedder  # noqa: E402

UNITS = os.path.join(SUB, "cache", "units")
MAIN = os.environ.get("MAIN_REPO", "/home/sahil/projects/jsonrag")
CORPUS = os.path.join(MAIN, "eval", "corpus", "data")
EXPECTED = json.load(open(os.path.join(HERE, "units.sha256.json")))
PARTITIONS = ("window-512", "operation", "leaf")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def sample200_ids():
    """The 200-unit W-GURU equivalence sample: fixed by seed, stratified 80 leaf / 60 window / 60 operation."""
    rng = np.random.default_rng(20261109)
    out = []
    for p, n in (("leaf", 80), ("window-512", 60), ("operation", 60)):
        ids = [json.loads(line)["id"] for line in open(os.path.join(UNITS, "w-guru.%s.jsonl" % p))]
        out += [ids[i] for i in sorted(rng.choice(len(ids), size=n, replace=False))]
    return out


def inputs(arm, workload, what):
    if what == "queries":
        qs = [json.loads(line) for line in open(os.path.join(CORPUS, workload, "queries.jsonl"))]
        return [q["id"] for q in qs], [arm["query_prefix"] + q["query"] for q in qs]
    if what == "sample200":
        assert workload == "w-guru"
        want = set(sample200_ids())
        ids, texts = [], []
        for p in ("leaf", "window-512", "operation"):
            path = os.path.join(UNITS, "w-guru.%s.jsonl" % p)
            assert sha(path) == EXPECTED["w-guru.%s" % p], "units hash mismatch %s" % path
            for line in open(path):
                u = json.loads(line)
                if u["id"] in want:
                    ids.append(u["id"])
                    texts.append(arm["doc_prefix"] + u["text"])
        return ids, texts
    assert what in PARTITIONS, what
    path = os.path.join(UNITS, "%s.%s.jsonl" % (workload, what))
    if sha(path) != EXPECTED["%s.%s" % (workload, what)]:
        raise SystemExit("units hash mismatch for %s.%s: partitioner output differs from the locked one" % (workload, what))
    us = [json.loads(line) for line in open(path)]
    return [u["id"] for u in us], [arm["doc_prefix"] + u["text"] for u in us]


def main():
    args = [a for a in sys.argv[1:]]
    opt = {}
    for k in ("--threads", "--tok-budget", "--tag"):
        if k in args:
            i = args.index(k)
            opt[k] = args[i + 1]
            del args[i:i + 2]
    name, workload, whats = args[0], args[1], args[2:]
    arm = json.load(open(os.path.join(SUB, "arms", name, "arm.json")))
    tag = opt.get("--tag", name)
    out = os.path.join(SUB, "cache", "emb", tag)
    os.makedirs(out, exist_ok=True)
    e = None
    for what in whats:
        ids, texts = inputs(arm, workload, what)
        key = hashlib.sha256(json.dumps([arm["repo"], arm["revision"], arm["onnx_file"], min(int(arm["native_max"]), 2048),
                                         texts]).encode()).hexdigest()
        npy, side = os.path.join(out, "%s.%s.npy" % (workload, what)), os.path.join(out, "%s.%s.json" % (workload, what))
        if os.path.exists(npy) and os.path.exists(side) and json.load(open(side)).get("key") == key:
            print("cached", tag, workload, what, flush=True)
            continue
        if e is None:
            e = Embedder(arm, os.path.join(SUB, "cache", "models"), threads=int(opt.get("--threads", 12)),
                         tok_budget=int(opt.get("--tok-budget", 16384)))
        t0 = time.time()
        last = [t0]

        def prog(d, n):
            if time.time() - last[0] > 60:
                last[0] = time.time()
                print("  %s %s %s %d/%d %.0fs" % (tag, workload, what, d, n, time.time() - t0), flush=True)
        v = e.embed(texts, progress=prog)
        dt = time.time() - t0
        np.save(npy, v)
        json.dump({"key": key, "arm": name, "tag": tag, "repo": arm["repo"], "revision": arm["revision"],
                   "workload": workload, "what": what, "n": len(ids), "dim": int(v.shape[1]), "cap": e.cap,
                   "where": "local CPU onnxruntime", "seconds": dt, "ids_sha256": hashlib.sha256("\n".join(ids).encode()).hexdigest(),
                   "tok_budget": e.tok_budget, "load": os.getloadavg()[0]}, open(side, "w"), indent=1)
        print("done", tag, workload, what, len(ids), "%.1fs" % dt, flush=True)


if __name__ == "__main__":
    main()
# Edit: `json-rag -> jsonrag for consistency`
