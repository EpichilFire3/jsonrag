"""Build the author-big-github outputs from the brief and authored.py, then validate."""
import json, os, sys, collections, re
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
BRIEF = os.path.join(OUT, "..", "draw", "briefs", "big_github.jsonl")
SPEC = "/home/sahil/projects/json-rag/eval/corpus/data/w-big/github_api.github.com.json"
sys.path.insert(0, HERE)
from authored import Q, E

briefs = [json.loads(l) for l in open(BRIEF)]
spec = json.load(open(SPEC))
ops = {(m.upper(), p) for p, item in spec["paths"].items() for m in item
       if m in {"get", "put", "post", "delete", "patch", "head", "options", "trace"}}

qf = open(os.path.join(OUT, "queries.jsonl"), "w")
mf = open(os.path.join(OUT, "query_meta.jsonl"), "w")
ef = open(os.path.join(OUT, "gold_equiv.jsonl"), "w")
rf = open(os.path.join(OUT, "reasons.jsonl"), "w")
problems = []
openers = collections.Counter()
brand = 0
for b in briefs:
    s = b["id"][-3:]
    query, persona = Q[s]
    if (b["style"] == "human") != (persona is not None):
        problems.append((b["id"], "persona/style mismatch"))
    n = len(query.split())
    if n < 6 or n > (50 if b["style"] == "human" else 45):
        problems.append((b["id"], f"word count {n}"))
    openers[" ".join(re.sub(r"[^\w' -]", "", query).lower().split()[:3])] += 1
    if re.search(r"github", query, re.I):
        brand += 1
    for g in b["gold_ops"]:
        assert tuple(g) in ops, g
    qf.write(json.dumps({"id": b["id"], "workload": b["workload"], "doc": b["doc"], "style": b["style"],
                         "query": query, "gold_ops": b["gold_ops"], "gold_pointer": b["gold_pointer"]}) + "\n")
    mf.write(json.dumps({"id": b["id"], "kind": b["kind"], "persona": persona,
                         "author": b["author"] or "claude"}) + "\n")
    eq = E.get(s, [[] for _ in b["gold_ops"]])
    assert len(eq) == len(b["gold_ops"]), b["id"]
    eq_out = []
    for g, lst in zip(b["gold_ops"], eq):
        row = []
        for m, p, reason in lst:
            assert (m, p) in ops, (m, p)
            assert [m, p] != g
            row.append([m, p])
            rf.write(json.dumps({"id": b["id"], "gold": g, "equiv": [m, p], "reason": reason}) + "\n")
        eq_out.append(row)
    ef.write(json.dumps({"id": b["id"], "equiv": eq_out}) + "\n")
for f in (qf, mf, ef, rf):
    f.close()
print("problems:", problems)
print("brand mentions:", brand)
print("top openers:", openers.most_common(8))
print("by style/kind:", collections.Counter((b["style"], b["kind"]) for b in briefs))
print("slots with equivalents:", sorted(E))
