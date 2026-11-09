"""Import the Kaggle kernel output into cache/emb/<tag>/ after verifying it (card: one vector of the right dimension
per unit id). Usage: kaggle_import.py <download-dir>

For every (tag, partition) item in run.json: the ids file must equal the hash-checked units file's id list in order,
the matrix must be (n_units, dim) with the arm's dimension, finite, unit norm. Exits 1 on any failure.
"""
import hashlib
import json
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
UNITS = os.path.join(SUB, "cache", "units")
EXPECTED = json.load(open(os.path.join(HERE, "units.sha256.json")))
DIM = {"control": 384, "long-context": 768, "code-aware": 768}

src = sys.argv[1]
run = json.load(open(os.path.join(src, "run.json")))
ok = True
for it in run["items"]:
    if "error" in it:
        print("ITEM ERROR", it)
        ok = False
        continue
    tag, p = it["tag"], it["partition"]
    upath = os.path.join(UNITS, "w-guru.%s.jsonl" % p)
    assert hashlib.sha256(open(upath, "rb").read()).hexdigest() == EXPECTED["w-guru.%s" % p]
    want = [json.loads(line)["id"] for line in open(upath)]
    ids = open(os.path.join(src, "%s.w-guru.%s.ids.txt" % (tag, p))).read().split("\n")[:-1]
    v = np.load(os.path.join(src, "%s.w-guru.%s.npy" % (tag, p)))
    bad = []
    if ids != want:
        bad.append("ids differ from units file")
    if v.shape != (len(want), DIM[it["arm"]]):
        bad.append("shape %s != (%d, %d)" % (v.shape, len(want), DIM[it["arm"]]))
    if not np.isfinite(v).all():
        bad.append("non-finite")
    elif not np.allclose(np.linalg.norm(v, axis=1), 1, atol=1e-3):
        bad.append("not unit norm")
    if bad:
        print("FAIL", tag, p, bad)
        ok = False
        continue
    d = os.path.join(SUB, "cache", "emb", tag)
    os.makedirs(d, exist_ok=True)
    shutil.copyfile(os.path.join(src, "%s.w-guru.%s.npy" % (tag, p)), os.path.join(d, "w-guru.%s.npy" % p))
    shutil.copyfile(os.path.join(src, "%s.w-guru.%s.ids.txt" % (tag, p)), os.path.join(d, "w-guru.%s.ids.txt" % p))
    json.dump(dict(it, where="Kaggle GPU (%s)" % run.get("device"), ort=run.get("ort"),
                   ids_sha256=hashlib.sha256("\n".join(ids).encode()).hexdigest()),
              open(os.path.join(d, "w-guru.%s.json" % p), "w"), indent=1)
    print("OK", tag, p, v.shape, "%.1fs" % it["seconds"])
sys.exit(0 if ok else 1)
