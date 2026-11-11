"""Cosine of a proposed rewrite against every other query on the same document (bge-small, normalised).
uv run --with fastembed --with numpy python -I check_rewrite.py ID "new text" [ID "new text" ...]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BATCH1, load_sets
import numpy as np
from fastembed import TextEmbedding
sets = os.environ.get("SETS", ",".join(BATCH1)).split(",")
rows = load_sets(sets)
byid = {r["id"]: r for r in rows}
m = TextEmbedding("BAAI/bge-small-en-v1.5")
args = sys.argv[1:]
for qid, text in zip(args[::2], args[1::2]):
    doc = byid[qid]["doc"]
    others = [r for r in rows if r["doc"] == doc and r["id"] != qid]
    E = np.array(list(m.embed([text] + [r["query"] for r in others])))
    E = E / np.linalg.norm(E, axis=1, keepdims=True)
    s = E[1:] @ E[0]
    i = int(np.argmax(s))
    print(qid, "max cosine", round(float(s[i]), 4), "vs", others[i]["id"], "|", others[i]["query"])
