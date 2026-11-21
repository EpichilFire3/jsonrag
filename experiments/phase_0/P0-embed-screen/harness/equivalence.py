"""Card: Equivalence check. The 200-unit W-GURU sample (embed_local.py sample200, fixed by seed) embedded on this
machine's CPU must match the Kaggle GPU vectors for the same unit ids with per-unit cosine >= 0.999.

Usage: equivalence.py <arm> [<kaggle-tag>]   Prints min/mean cosine; exits 1 below 0.999.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from embed_local import sample200_ids  # noqa: E402

name = sys.argv[1]
ktag = sys.argv[2] if len(sys.argv) > 2 else name
E = os.path.join(SUB, "cache", "emb")
want = sample200_ids()
loc = np.load(os.path.join(E, name, "w-guru.sample200.npy"))
loc_side = json.load(open(os.path.join(E, name, "w-guru.sample200.json")))
assert loc.shape[0] == 200 == len(want)
# sample200 rows are in units-file order: leaf, then window-512, then operation, each in file order
order = []
for p in ("leaf", "window-512", "operation"):
    ids = open(os.path.join(E, ktag, "w-guru.%s.ids.txt" % p)).read().split("\n")[:-1]
    pos = {u: i for i, u in enumerate(ids)}
    v = np.load(os.path.join(E, ktag, "w-guru.%s.npy" % p), mmap_mode="r")
    ws = set(want)
    sel = [u for u in ids if u in ws]
    order += [(u, np.asarray(v[pos[u]])) for u in sel]
import hashlib  # noqa: E402
assert len(order) == 200
assert hashlib.sha256("\n".join(u for u, _ in order).encode()).hexdigest() == loc_side["ids_sha256"], "sample id order differs"
kag = np.stack([x for _, x in order])
cos = (loc * kag).sum(axis=1) / np.linalg.norm(loc, axis=1) / np.linalg.norm(kag, axis=1)
worst = int(np.argmin(cos))
print(json.dumps({"arm": name, "kaggle_tag": ktag, "n": 200, "min_cos": float(cos.min()), "mean_cos": float(cos.mean()),
                  "below_0.999": int((cos < 0.999).sum()), "worst_id": order[worst][0], "local_revision": loc_side["revision"]}))
sys.exit(0 if cos.min() >= 0.999 else 1)
