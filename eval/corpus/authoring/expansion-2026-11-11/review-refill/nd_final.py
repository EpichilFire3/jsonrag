"""Near-duplicate check (cosine >= 0.80, bge-small-en-v1.5, same doc) of the final #12 refills and rewrites."""
import json, sys
import numpy as np
from fastembed import TextEmbedding
QG = "/home/sahil/projects/json-rag/.research/json-rag/query-growth"
WT = "/home/sahil/projects/json-rag-wt12/eval/corpus/annotations"
touched = {json.loads(l)["id"] for l in open(f"{QG}/author-refill/queries.jsonl")}
for w in ("w-guru", "w-big"):
    for l in open(f"{WT}/{w}/validation.jsonl"):
        r = json.loads(l)
        if r["disposition"] == "rewrite":
            touched.add(r["id"])
rows = [json.loads(l) for w in ("w-guru", "w-big") for l in open(f"{WT}/{w}/queries.jsonl")]
E = np.array(list(TextEmbedding("BAAI/bge-small-en-v1.5").embed([r["query"] for r in rows])))
E /= np.linalg.norm(E, axis=1, keepdims=True)
S = E @ E.T
out = []
for i, a in enumerate(rows):
    for j in range(i + 1, len(rows)):
        b = rows[j]
        if a["doc"] == b["doc"] and S[i, j] >= 0.80 and (a["id"] in touched or b["id"] in touched):
            out.append({"a": a["id"], "b": b["id"], "cosine": round(float(S[i, j]), 4), "same_gold": a["gold_ops"] == b["gold_ops"],
                        "a_text": a["query"], "b_text": b["query"]})
print(len(touched), "touched ids;", len(out), "pairs")
for r in out: print(json.dumps(r, ensure_ascii=False))
json.dump(out, open("nd_final.json", "w"), indent=1, ensure_ascii=False)
