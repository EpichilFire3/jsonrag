"""Gate step 'it builds': harness/ortembed.py on an arm's pinned files must reproduce fastembed 0.9.1 on the same
files (specific_model_path) for a fixed sample of W-REST units (every 97th leaf, every 13th window, every 7th
operation). Prints min cosine; exits 1 if below 0.99999. Usage: check_fastembed.py <arm>"""
import json, os, sys
import numpy as np
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); SUB = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from ortembed import Embedder, model_dir  # noqa: E402
from fastembed import TextEmbedding  # noqa: E402
name = sys.argv[1]
arm = json.load(open(os.path.join(SUB, "arms", name, "arm.json")))
U = os.path.join(SUB, "cache", "units")
texts = []
for p, step in (("leaf", 97), ("window-512", 13), ("operation", 7)):
    texts += [json.loads(l)["text"] for i, l in enumerate(open(os.path.join(U, "w-rest.%s.jsonl" % p))) if i % step == 0]
texts = [arm["doc_prefix"] + t for t in texts]
root = os.path.join(SUB, "cache", "models")
e = Embedder(arm, root, threads=12)
mine = e.embed(texts)
fe = TextEmbedding(arm["model"], specific_model_path=model_dir(root, arm), threads=12, lazy_load=False)
fe.model.tokenizer.enable_truncation(max_length=e.cap)
ref = np.stack(list(fe.embed(texts, batch_size=2))).astype(np.float32)  # 2: nomic at 2,048 tokens OOMs at 16 on 7.6 GB
ref /= np.linalg.norm(ref, axis=1, keepdims=True)
cos = (mine * ref).sum(axis=1)
lens = e.count(texts)
print(json.dumps({"arm": name, "n": len(texts), "cap": e.cap, "min_cos": float(cos.min()), "mean_cos": float(cos.mean()),
                  "over_cap": sum(1 for x in lens if x > e.cap)}))
sys.exit(0 if cos.min() >= 0.99999 else 1)
