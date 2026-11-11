"""Print each author2 document's operation list (method, path, operationId, summary) for the equivalence pass."""
import json, os, sys
from ruamel.yaml import YAML
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QG = os.path.dirname(OUT)
MAIN = os.path.abspath(os.path.join(QG, "..", "..", ".."))
GURU = "/home/sahil/projects/json-rag-wt12/eval/corpus/data/w-guru"
M = ["get", "put", "post", "delete", "options", "head", "patch", "trace"]
docs = []
for l in open(os.path.join(QG, "draw", "briefs", "guru_new.jsonl")):
    r = json.loads(l)
    if r.get("author") == "author2" and r["doc"] not in docs:
        docs.append(r["doc"])
want = sys.argv[1] if len(sys.argv) > 1 else None
for d in docs:
    if want and want not in d:
        continue
    y = YAML(typ="safe"); doc = y.load(open(os.path.join(GURU, d)))
    ops = [(m.upper(), p, o) for p, it in (doc.get("paths") or {}).items() if isinstance(it, dict)
           for m in M if isinstance(it.get(m), dict) for o in [it[m]]]
    print(f"=== {d} ({len(ops)} ops)")
    for m, p, o in ops:
        s = (o.get("summary") or o.get("description") or "").strip().replace("\n", " ")[:110]
        print(f"{m} {p} | {o.get('operationId')} | {s}")
