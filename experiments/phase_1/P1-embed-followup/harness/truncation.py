"""Truncation: the share of each model's dense-member texts over its input limit, per workload and build, counted in the
model's own tokens by the same rule as jsonrag.embedding_cache.flag_truncated (count > input_limit; special tokens and the
mode's prefix included). Writes results/truncation.json and prints a table.
  python harness/truncation.py <workload>..."""
import json
import os
import sys

import tiktoken
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from common import *  # noqa: F403
from embedder_core import model_dir
from nomic import ARM, MODELS_DIR, PREFIX

enc = tiktoken.get_encoding("cl100k_base")


def tok(path):
    t = Tokenizer.from_file(path)
    t.no_padding()
    t.no_truncation()
    return t


counters = {
    "bge-small": lambda texts, t=tok(hf_hub_download(BGE[0], "tokenizer.json", revision=BGE[1])): [len(e.ids) for e in t.encode_batch(texts)],
    "nomic": lambda texts, t=tok(os.path.join(model_dir(MODELS_DIR, ARM), "tokenizer.json")): [len(e.ids) for e in t.encode_batch([PREFIX["document"] + x for x in texts])],
    "3-large": lambda texts: [len(enc.encode(x, disallowed_special=())) for x in texts],
}
out = {}
for w in sys.argv[1:] or WORKLOADS:
    corpus = Corpus(w)
    per_build = {b.id: list(dict.fromkeys(corpus.doc_texts(b))) for b in DENSE_BUILDS}
    union = list(dict.fromkeys(t for texts in per_build.values() for t in texts))
    for model, count in counters.items():
        limit = MODELS[model][2]
        shares = {}
        for name, texts in {**per_build, "all": union}.items():
            n = count(texts)
            shares[name] = [sum(x > limit for x in n), len(n)]
        out[f"{model}.{w}"] = shares
        print(f"{model:9s} {w:7s} limit {limit:5d} " + "  ".join(f"{k.split('operation.')[-1]}={v[0]}/{v[1]} ({v[0]/v[1]:.1%})" for k, v in shares.items()), flush=True)
path = SUB / "results" / "truncation.json"
path.parent.mkdir(exist_ok=True)
old = json.loads(path.read_text()) if path.exists() else {}
old.update(out)
path.write_text(json.dumps(old, indent=1))
