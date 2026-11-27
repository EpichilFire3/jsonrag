"""Token volume of the nomic job files in the nomic tokenizer (prefix included, untruncated): the dry-run projection's input."""
import glob
import json
import sys

import numpy as np
from tokenizers import Tokenizer

from common import SUB
from nomic import ARM, MODELS_DIR, PREFIX
import os
from embedder_core import model_dir

tok = Tokenizer.from_file(os.path.join(model_dir(MODELS_DIR, ARM), "tokenizer.json"))
tok.no_padding(); tok.no_truncation()
tot = {}
for f in sorted(glob.glob(str(SUB / "cache/jobs/nomic.*.jsonl"))):
    stem = os.path.basename(f)[:-6]
    mode = stem.split(".")[2]
    rows = [json.loads(l) for l in open(f)]
    n = np.array([len(e.ids) for e in tok.encode_batch([PREFIX[mode] + r["text"] for r in rows])])
    quad = float((n.astype(float) ** 2).sum())
    print(f"{stem:28s} n={len(n):6d} tokens={n.sum():10d} max={n.max():6d} >512={np.mean(n>512):.3f} >2048={np.mean(n>2048):.3f} >8192={np.mean(n>8192):.4f}")
    tot[stem] = (int(n.sum()), len(n))
print("TOTAL tokens", sum(v[0] for v in tot.values()), "texts", sum(v[1] for v in tot.values()))
