"""Embed job files on this machine's CPU into the shared embedding cache.
Usage: embed_local.py <model: nomic|bge-small> <threads> <job.jsonl>...
A job file is cache/jobs/<model>.<workload>.<mode>.jsonl of {"sha","text"}. Only texts the cache lacks are embedded;
each batch is written as it returns. Appends a line per job to cache/embed_log.tsv (route, seconds, texts, tokens)."""
import sys
import time
from pathlib import Path

import numpy as np

from common import *  # noqa: F403
from jsonrag.protocols import CacheKey

model, threads, files = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
name, revision, limit = MODELS[model]
c = cache()
if model == "nomic":
    from nomic import NomicEmbedder

    emb = NomicEmbedder(threads=threads)
else:
    from jsonrag.local_embedder import LocalEmbedder
    import onnxruntime

    emb = LocalEmbedder()
BATCH = 128
for f in files:
    mode = Path(f).stem.rsplit(".", 1)[1]
    rows = [json.loads(line) for line in open(f)]  # noqa: F405
    keys = [CacheKey(name, revision, mode, r["sha"]) for r in rows]
    have = c.get(keys)
    todo = [(k, r["text"]) for k, r, h in zip(keys, rows, have, strict=True) if h is None]
    for _, t in todo[:3]:
        pass
    # sorted by length so a batch pads little; the core sorts again inside a batch
    todo.sort(key=lambda x: -len(x[1]))
    t0 = time.time()
    tokens = sum(emb.count_tokens([t for _, t in todo], mode)) if todo else 0
    done = 0
    for i in range(0, len(todo), BATCH):
        part = todo[i:i + BATCH]
        vec = emb.embed([t for _, t in part], mode)
        assert vec.shape[0] == len(part) and np.isfinite(vec).all()
        c.put([k for k, _ in part], vec)
        done += len(part)
        print(f"{f}: {done}/{len(todo)} {time.time() - t0:.0f}s", flush=True)
    dt = time.time() - t0
    with open(SUB / "cache" / "embed_log.tsv", "a") as log:  # noqa: F405
        log.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')}\t{model}\tlocal-cpu\t{Path(f).name}\t{len(rows)}\t{len(todo)}\t{tokens}\t{dt:.1f}\n")
    print("job", f, "texts", len(rows), "embedded", len(todo), "tokens", tokens, "s %.1f" % dt, flush=True)
