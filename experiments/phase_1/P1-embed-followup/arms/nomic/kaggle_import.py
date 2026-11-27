"""Import the Kaggle kernel output into the shared embedding cache under nomic's own model/revision, after verifying it: the
sha list equals the job file's, one finite unit-norm row of dimension 768 per sha. Skips shas the cache already holds (never
overwrites). Usage: kaggle_import.py <download-dir>. Exit 1 on any failure."""
import json
import sys
from pathlib import Path

import numpy as np

from common import *  # noqa: F403
from jsonrag.protocols import CacheKey

src = Path(sys.argv[1])
run = json.load(open(src / "run.json"))
c = cache()  # noqa: F405
name, revision, _ = NOMIC  # noqa: F405
ok = True
for item in run["items"]:
    if "error" in item:
        print("ITEM ERROR", item)
        ok = False
        continue
    stem = item["job"]
    mode = stem.split(".")[2]
    want = [json.loads(line)["sha"] for line in open(SUB / "cache" / "jobs" / f"{stem}.jsonl")]  # noqa: F405
    got = open(src / f"{stem}.sha.txt").read().split("\n")[:-1]
    v = np.load(src / f"{stem}.npy")
    bad = []
    if got != want:
        bad.append("sha list differs from the job file")
    if v.shape != (len(want), 768):
        bad.append(f"shape {v.shape}")
    if not np.isfinite(v).all():
        bad.append("non-finite")
    elif not np.allclose(np.linalg.norm(v, axis=1), 1, atol=1e-3):
        bad.append("not unit norm")
    if item.get("revision") != revision:
        bad.append("revision")
    if bad:
        print("FAIL", stem, bad)
        ok = False
        continue
    keys = [CacheKey(name, revision, mode, s) for s in want]
    have = c.get(keys)
    todo = [i for i, h in enumerate(have) if h is None]
    for start in range(0, len(todo), 4096):
        part = todo[start:start + 4096]
        c.put([keys[i] for i in part], v[part])
    print("OK", stem, v.shape, "imported", len(todo), "already cached", len(want) - len(todo), "gpu %.0fs" % item["seconds"], flush=True)
sys.exit(0 if ok else 1)
