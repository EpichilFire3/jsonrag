"""Add a rewrite proposal to each near-duplicate pair. All W-BIG queries are Claude-authored, so the
choice is: an id already proposed for rewrite (dispositions or an earlier pair) first, then the id in
more pairs, then the newer (higher slot number). Also records how the two golds relate.
python3 -I neardup_propose.py"""
import json, os
from collections import Counter
HERE = os.path.dirname(os.path.abspath(__file__)); VDIR = os.path.normpath(os.path.join(HERE, "..")); QG = os.path.dirname(VDIR)
gold = {}
for s in ["author-big-stripe", "author-big-github", "author-big-k8s"]:
    for l in open(os.path.join(QG, s, "queries.jsonl")):
        q = json.loads(l); gold[q["id"]] = q["gold_ops"]
pairs = [json.loads(l) for l in open(os.path.join(VDIR, "neardup.jsonl"))]
deg = Counter([p["a"] for p in pairs] + [p["b"] for p in pairs])
chosen = {json.loads(l)["id"] for l in open(os.path.join(VDIR, "dispositions.jsonl")) if json.loads(l)["disposition"] == "rewrite"}
for p in pairs:
    ga = {tuple(x) for x in gold[p["a"]]}; gb = {tuple(x) for x in gold[p["b"]]}
    if ga & gb:
        rel = "shared gold op"
    elif {x[1] for x in ga} & {x[1] for x in gb}:
        rel = "same path, different method"
    else:
        rel = "different gold ops"
    p["gold_relation"] = rel
    if p["a"] in chosen and p["b"] not in chosen:
        pick = p["a"]
    elif p["b"] in chosen:
        pick = p["b"]
    else:
        pick = max([p["a"], p["b"]], key=lambda i: (deg[i], i))
    chosen.add(pick)
    p["propose_rewrite"] = pick
    p["note"] = ("same template phrasing on " + rel + "; rewrite to vary wording and name the distinguishing resource")
with open(os.path.join(VDIR, "neardup.jsonl"), "w") as f:
    for p in pairs:
        f.write(json.dumps(p) + "\n")
print(Counter(p["gold_relation"] for p in pairs))
print(sorted({p["propose_rewrite"] for p in pairs}))
