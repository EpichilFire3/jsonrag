"""Score one arm's embeddings: dense exact cosine within the query's document, operation attribution rule.

Usage: score.py <tag> [<query-tag>]. Reads unit vectors from cache/emb/<tag>/ and query vectors from
cache/emb/<query-tag>/ (default: the same tag; the A/A rebuild 'control-aa' reuses the control's query vectors).
Writes cache/scores/<tag>.jsonl (one row per query x partition). A workload whose vectors are absent is skipped
and named on stdout (the frontier arm may lack W-REST, card: Compute).
recall@k: |gold ops attributed by the top k units| / |gold ops| (duplicates count once).
MRR: 1 / rank of the first unit attributed to any gold op (0 if none in the top 1000).
hit@10: any gold op in the top 10.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
UNITS = os.path.join(SUB, "cache", "units")
MAIN = os.environ.get("MAIN_REPO", "/home/sahil/projects/jsonrag")
CORPUS = os.path.join(MAIN, "eval", "corpus", "data")
WORKLOADS = ("w-rest", "w-guru")
PARTITIONS = ("window-512", "operation", "leaf")
KS = (5, 10, 20)
MRR_DEPTH = 1000


def main():
    tag = sys.argv[1]
    qtag = sys.argv[2] if len(sys.argv) > 2 else tag
    emb = os.path.join(SUB, "cache", "emb", tag)
    qemb = os.path.join(SUB, "cache", "emb", qtag)
    os.makedirs(os.path.join(SUB, "cache", "scores"), exist_ok=True)
    rows = []
    for w in WORKLOADS:
        qs = [json.loads(line) for line in open(os.path.join(CORPUS, w, "queries.jsonl"))]
        need = [os.path.join(qemb, "%s.queries.npy" % w)] + [os.path.join(emb, "%s.%s.npy" % (w, p)) for p in PARTITIONS]
        if not all(os.path.exists(f) for f in need):
            print(tag, w, "skipped: vectors absent", [os.path.basename(f) for f in need if not os.path.exists(f)])
            continue
        qm = np.load(os.path.join(qemb, "%s.queries.npy" % w))
        assert qm.shape[0] == len(qs)
        for p in PARTITIONS:
            units = [json.loads(line) for line in open(os.path.join(UNITS, "%s.%s.jsonl" % (w, p)))]
            um = np.load(os.path.join(emb, "%s.%s.npy" % (w, p)))
            assert um.shape[0] == len(units) and um.shape[1] == qm.shape[1]
            assert np.isfinite(um).all() and np.allclose(np.linalg.norm(um, axis=1), 1, atol=1e-3)
            bydoc = {}
            for i, u in enumerate(units):
                bydoc.setdefault(u["doc"], []).append(i)
            for qi, q in enumerate(qs):
                idx = np.array(bydoc[q["doc"]])
                s = um[idx] @ qm[qi]
                order = idx[np.argsort(-s, kind="stable")]
                gold = {tuple(g) for g in q["gold_ops"]}
                row = {"id": q["id"], "workload": w, "style": q["style"], "partition": p, "arm": tag}
                for k in KS:
                    got = set()
                    for i in order[:k]:
                        got |= {tuple(x) for x in units[i]["ops"]}
                    row["r@%d" % k] = len(gold & got) / len(gold)
                row["hit@10"] = 1.0 if row["r@10"] > 0 else 0.0
                rr = 0.0
                for r, i in enumerate(order[:MRR_DEPTH], 1):
                    if gold & {tuple(x) for x in units[i]["ops"]}:
                        rr = 1.0 / r
                        break
                row["rr"] = rr
                rows.append(row)
    with open(os.path.join(SUB, "cache", "scores", "%s.jsonl" % tag), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(tag, len(rows), "rows")


if __name__ == "__main__":
    main()
# Edit: `json-rag -> jsonrag for consistency`
