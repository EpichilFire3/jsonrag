"""Near-duplicates (VALIDATION.md section 1): bge-small-en-v1.5, normalised, cosine >= 0.80,
within each document. No existing annotated W-BIG queries exist, so only the new sets are compared.
uv run --with fastembed --with numpy python -I neardup.py
"""
import json, os
import numpy as np
from fastembed import TextEmbedding

HERE = os.path.dirname(os.path.abspath(__file__))
VDIR = os.path.normpath(os.path.join(HERE, ".."))
QG = os.path.normpath(os.path.join(VDIR, ".."))
SETS = ["author-big-stripe", "author-big-github", "author-big-k8s"]
ANN = "/home/sahil/projects/json-rag/eval/corpus/annotations/w-big/queries.jsonl"

rows = []
for s in SETS:
    meta = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(QG, s, "query_meta.jsonl"))}
    for l in open(os.path.join(QG, s, "queries.jsonl")):
        q = json.loads(l)
        rows.append({"id": q["id"], "doc": q["doc"], "query": q["query"], "author": meta[q["id"]]["author"], "src": s})
if os.path.exists(ANN):
    for l in open(ANN):
        q = json.loads(l)
        rows.append({"id": q["id"], "doc": q["doc"], "query": q["query"], "author": "existing", "src": "annotations"})

model = TextEmbedding("BAAI/bge-small-en-v1.5")
E = np.array(list(model.embed([r["query"] for r in rows])))
E = E / np.linalg.norm(E, axis=1, keepdims=True)
S = E @ E.T
out = []
maxes = {}
for i in range(len(rows)):
    for j in range(i + 1, len(rows)):
        if rows[i]["doc"] != rows[j]["doc"]:
            continue
        c = float(S[i, j])
        maxes[rows[i]["doc"]] = max(maxes.get(rows[i]["doc"], 0), c)
        if c >= 0.80:
            out.append({"a": rows[i]["id"], "b": rows[j]["id"], "cosine": round(c, 4),
                        "a_text": rows[i]["query"], "b_text": rows[j]["query"],
                        "a_author": rows[i]["author"], "b_author": rows[j]["author"]})
out.sort(key=lambda r: -r["cosine"])
with open(os.path.join(VDIR, "neardup.jsonl"), "w") as f:
    for r in out:
        f.write(json.dumps(r) + "\n")
print(len(rows), "queries;", len(out), "pairs >= 0.80; max cosine per doc:", {k: round(v, 4) for k, v in maxes.items()})
for r in out:
    print(r["cosine"], r["a"], "|", r["a_text"]); print("      ", r["b"], "|", r["b_text"])
