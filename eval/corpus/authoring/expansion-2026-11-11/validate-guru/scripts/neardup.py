"""Near-duplicates (VALIDATION.md section 1): BAAI/bge-small-en-v1.5, normalised, cosine >= 0.80,
every pair on the same document across the given sets (existing annotated queries always included).
uv run --with fastembed --with numpy python -I neardup.py [set ...]   -> ../neardup.jsonl (overwrites)
uv run ... neardup.py --batch 2 [set ...]  -> appends rows with "batch": 2; compares within the given sets only
(new documents: no existing annotated queries to compare against).
Proposal: rewrite the newer query, preferring a Claude-authored one; a second-author query is never
rewritten (drop instead); an existing-vs-existing pair is flagged for the user's review only.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR, BATCH1, load_sets
import numpy as np
from fastembed import TextEmbedding

TH = 0.80


def propose(a, b):
    if not a["is_new"] and not b["is_new"]:
        return None, "review", "both existing: existing queries are never rewritten or dropped; flag for user review"
    new = [x for x in (a, b) if x["is_new"]]
    if len(new) == 1:
        x = new[0]
    else:  # both new: prefer the Claude-authored one
        cl = [x for x in new if x["author"] == "claude"]
        x = cl[0] if cl else new[1]
    act = "rewrite" if x["author"] == "claude" else "drop"
    return x["id"], act, f"{x['id']} is the newer{' Claude-authored' if act == 'rewrite' else ' second-author'} query"


if __name__ == "__main__":
    argv = sys.argv[1:]
    batch = None
    if argv[:1] == ["--batch"]:
        batch, argv = int(argv[1]), argv[2:]
    sets = argv or BATCH1
    if batch is None and "existing" not in sets:
        sets = ["existing"] + sets
    rows = load_sets(sets)
    model = TextEmbedding("BAAI/bge-small-en-v1.5")
    E = np.array(list(model.embed([r["query"] for r in rows])))
    E = E / np.linalg.norm(E, axis=1, keepdims=True)
    S = E @ E.T
    out = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            if a["doc"] != b["doc"] or S[i, j] < TH:
                continue
            tid, act, why = propose(a, b)
            out.append({"a": a["id"], "b": b["id"], "cosine": round(float(S[i, j]), 4), "a_text": a["query"],
                        "b_text": b["query"], "a_author": a["author"], "b_author": b["author"],
                        "a_gold": a["gold_ops"], "b_gold": b["gold_ops"], "same_gold": a["gold_ops"] == b["gold_ops"],
                        "proposal": {"target": tid, "action": act, "reason": why},
                        **({"batch": batch} if batch else {})})
    out.sort(key=lambda r: -r["cosine"])
    with open(os.path.join(VDIR, "neardup.jsonl"), "a" if batch else "w") as f:
        for r in out:
            f.write(json.dumps(r) + "\n")
    print(len(rows), "queries;", len(out), "pairs >=", TH)
    for r in out:
        print(r["cosine"], r["same_gold"], r["proposal"]["action"], r["proposal"]["target"])
        print("  ", r["a"], r["a_author"], "|", r["a_text"]); print("  ", r["b"], r["b_author"], "|", r["b_text"])
