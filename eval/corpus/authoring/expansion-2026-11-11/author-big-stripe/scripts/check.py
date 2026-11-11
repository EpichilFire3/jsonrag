"""Quality checks: word counts, opener frequency, brand mentions, literal paths/operationIds."""
import collections
import json
import re

OUT = "/home/sahil/projects/json-rag/.research/json-rag/query-growth/author-big-stripe"
qs = [json.loads(l) for l in open(f"{OUT}/queries.jsonl")]
meta = {m["id"]: m for m in (json.loads(l) for l in open(f"{OUT}/query_meta.jsonl"))}
eq = [json.loads(l) for l in open(f"{OUT}/gold_equiv.jsonl")]
n = len(qs)
print("n", n, collections.Counter((q["style"], meta[q["id"]]["kind"]) for q in qs))
op3 = collections.Counter(" ".join(q["query"].split()[:3]).lower() for q in qs)
print("top openers", op3.most_common(6))
op1 = collections.Counter(q["query"].split()[0].lower() for q in qs)
print("top first words", op1.most_common(8))
for q in qs:
    w = len(q["query"].split())
    lim = 50 if q["style"] == "human" else 45
    if w < 6 or w > lim:
        print("LENGTH", q["id"], w)
print("brand", sum("stripe" in q["query"].lower() for q in qs))
lit = [q["id"] for q in qs if q["style"] == "llm" and (re.search(r"/v1/", q["query"]) or re.search(r"\b(Get|Post|Delete)[A-Z][a-z]+[A-Z]", q["query"]))]
print("llm literal path/opId", len(lit), "of", sum(q["style"] == "llm" for q in qs), lit)
withe = [e["id"] for e in eq if any(e["equiv"])]
print("slots with equiv", len(withe), "total equiv", sum(len(x) for e in eq for x in e["equiv"]))
