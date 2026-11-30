"""Card: Equivalence check. A 200-unit W-GURU sample embedded with nomic on this machine's CPU and on the Kaggle GPU (same
revision, same pooling); per-unit cosine similarity must be at least 0.999.
  equivalence.py sample          write cache/equiv/sample200.jsonl: 200 W-GURU decision-set operations (seed 20261127), each as its
                                 full.none text (the longest form of the unit, the hardest case), unique by text
  equivalence.py local <threads> embed the sample on CPU into cache/equiv/local.npy (not into the shared cache)
  equivalence.py compare <kaggle-out-dir>   per-unit cosine against the Kaggle vectors (nomic.w-guru.document.npy by sha)"""
import json
import random
import sys
import time

import numpy as np

from common import *  # noqa: F403

EQ = SUB / "cache" / "equiv"
mode = sys.argv[1]
EQ.mkdir(parents=True, exist_ok=True)
if mode == "sample":
    corpus = Corpus("w-guru")
    build = Build("operation", "full", "none")
    texts = list(dict.fromkeys(corpus.doc_texts(build)))
    picked = random.Random(20261127).sample(texts, 200)
    write_jsonl(EQ / "sample200.jsonl", [{"sha": sha(t), "text": t} for t in picked])
    print("sample", len(picked))
elif mode == "local":
    from nomic import NomicEmbedder

    rows = [json.loads(line) for line in open(EQ / "sample200.jsonl")]  # noqa: F405
    emb = NomicEmbedder(threads=int(sys.argv[2]))
    t0 = time.time()
    vec = emb.embed([r["text"] for r in rows], "document")
    np.save(EQ / "local.npy", vec)
    (EQ / "local.json").write_text(json.dumps({"seconds": time.time() - t0, "tokens": sum(emb.count_tokens([r["text"] for r in rows], "document")),  # noqa: F405
                                              "route": "local-cpu"}))
    print("embedded", vec.shape, "%.0fs" % (time.time() - t0))
else:
    out = Path(sys.argv[2])  # noqa: F405
    rows = [json.loads(line) for line in open(EQ / "sample200.jsonl")]  # noqa: F405
    local = np.load(EQ / "local.npy")
    shas = open(out / "nomic.w-guru.document.sha.txt").read().split("\n")[:-1]
    kag = np.load(out / "nomic.w-guru.document.npy", mmap_mode="r")
    where = {s: i for i, s in enumerate(shas)}
    gpu = np.stack([np.asarray(kag[where[r["sha"]]]) for r in rows])
    cos = (local * gpu).sum(1) / np.linalg.norm(local, axis=1) / np.linalg.norm(gpu, axis=1)
    worst = int(np.argmin(cos))
    res = {"n": len(rows), "min_cos": float(cos.min()), "mean_cos": float(cos.mean()), "below_0.999": int((cos < 0.999).sum()),
           "worst_sha": rows[worst]["sha"], "pass": bool(cos.min() >= 0.999)}
    (EQ / "result.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res))
    sys.exit(0 if res["pass"] else 1)
