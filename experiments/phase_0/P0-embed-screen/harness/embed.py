"""Embed the probe partitions and the queries with one arm's model. Usage: embed.py <arm-dir> [--no-cache --tag X]

The arm is selected only by arms/<name>/arm.json (model, prefixes, max_tokens). Writes
cache/emb/<arm>/<workload>.<partition>.npy (unit order of the units file), <workload>.queries.npy,
and cache/emb/<arm>/stats.json (unit hashes checked, truncation counts, dims, timings).
Embeddings are cached by (model, sha256(prefixed text)) in cache/emb/<arm>/store.npz.
"""
import hashlib
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
UNITS = os.path.join(SUB, "cache", "units")
MAIN = os.environ.get("MAIN_REPO", "/home/sahil/projects/jsonrag")
CORPUS = os.path.join(MAIN, "eval", "corpus", "data")
WORKLOADS = ("w-rest", "w-guru")
PARTITIONS = ("window-512", "operation", "leaf")
# Recorded at harness lock: the partitioner output every arm must embed.
EXPECTED = os.path.join(HERE, "units.sha256.json")
TOKEN_BUDGET = 16384  # padded tokens per batch (RAM bound, about 2 GB free)


def main():
    arm_dir = os.path.abspath(sys.argv[1])
    no_cache = "--no-cache" in sys.argv
    tag = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else os.path.basename(arm_dir)
    arm = json.load(open(os.path.join(arm_dir, "arm.json")))
    out = os.path.join(SUB, "cache", "emb", tag)
    os.makedirs(out, exist_ok=True)

    expected = json.load(open(EXPECTED))
    for key, h in expected.items():
        got = hashlib.sha256(open(os.path.join(UNITS, key + ".jsonl"), "rb").read()).hexdigest()
        if got != h:
            raise SystemExit("units hash mismatch for %s: partitioner output differs from the locked one" % key)

    from fastembed import TextEmbedding
    from tokenizers import Tokenizer
    t0 = time.time()
    model = TextEmbedding(arm["model"], cache_dir=os.path.join(SUB, "cache", "models"),
                          threads=int(os.environ.get("EMBED_THREADS", "12")))
    inner = model.model
    native_max = inner.tokenizer.truncation["max_length"]
    cap = min(native_max, arm.get("max_tokens") or native_max)
    inner.tokenizer.enable_truncation(max_length=cap)
    counter = Tokenizer.from_file(os.path.join(inner._model_dir, "tokenizer.json"))
    counter.no_truncation()
    counter.no_padding()
    load_s = time.time() - t0

    store_path = os.path.join(out, "store.npz")
    store = {}
    if os.path.exists(store_path) and not no_cache:
        z = np.load(store_path)
        store = dict(zip(z["keys"].tolist(), z["vecs"]))

    def embed(texts, prefix):
        full = [prefix + t for t in texts]
        keys = [hashlib.sha256((arm["model"] + "\0" + t).encode()).hexdigest() for t in full]
        lens = [len(e.ids) for e in counter.encode_batch(full)]
        todo = sorted({k: i for i, k in enumerate(keys) if k not in store}.values(), key=lambda i: lens[i])
        j = 0
        while j < len(todo):
            L = min(lens[todo[j]], cap)
            n = 1
            while j + n < len(todo) and (n + 1) * min(lens[todo[j + n]], cap) <= TOKEN_BUDGET and n < 256:
                n += 1
            batch = todo[j:j + n]
            vecs = list(model.embed([full[i] for i in batch], batch_size=len(batch)))
            for i, v in zip(batch, vecs):
                store[keys[i]] = np.asarray(v, dtype=np.float32)
            j += n
            del L
        mat = np.stack([store[k] for k in keys]).astype(np.float32)
        assert np.isfinite(mat).all(), "non-finite embedding"
        mat /= np.linalg.norm(mat, axis=1, keepdims=True)
        trunc_native = sum(1 for x in lens if x > native_max)
        trunc_cap = sum(1 for x in lens if x > cap)
        return mat, {"n": len(texts), "trunc_native": trunc_native, "trunc_cap": trunc_cap,
                     "tokens_max": max(lens), "tokens_median": float(np.median(lens))}

    stats = {"arm": tag, "model": arm["model"], "native_max": native_max, "cap": cap, "load_s": load_s,
             "units_sha256": expected, "cells": {}}
    for w in WORKLOADS:
        qs = [json.loads(line) for line in open(os.path.join(CORPUS, w, "queries.jsonl"))]
        t1 = time.time()
        qm, qst = embed([q["query"] for q in qs], arm.get("query_prefix", ""))
        np.save(os.path.join(out, "%s.queries.npy" % w), qm)
        qst["seconds"] = time.time() - t1
        stats["cells"]["%s.queries" % w] = qst
        for p in PARTITIONS:
            units = [json.loads(line) for line in open(os.path.join(UNITS, "%s.%s.jsonl" % (w, p)))]
            t1 = time.time()
            m, st = embed([u["text"] for u in units], arm.get("doc_prefix", ""))
            np.save(os.path.join(out, "%s.%s.npy" % (w, p)), m)
            st["seconds"] = time.time() - t1
            st["dim"] = int(m.shape[1])
            stats["cells"]["%s.%s" % (w, p)] = st
            print(tag, w, p, json.dumps(st), flush=True)
            np.savez(store_path, keys=np.array(list(store.keys())), vecs=np.stack(list(store.values())))
    json.dump(stats, open(os.path.join(out, "stats.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
# Edit: `json-rag -> jsonrag for consistency`
