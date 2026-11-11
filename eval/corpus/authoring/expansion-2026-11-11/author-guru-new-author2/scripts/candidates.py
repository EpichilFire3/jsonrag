"""For each slot, list operations of the same document that could be equivalents of a gold op:
same method and (normalized path equal after dropping version segments and parameter names, or same
last literal segment, or same summary, or operationId equal after dropping a version suffix).
This only narrows the manual check; the decision is made by reading the query and the operations."""
import json, os, re, sys
from ruamel.yaml import YAML
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QG = os.path.dirname(OUT)
GURU = "/home/sahil/projects/json-rag-wt12/eval/corpus/data/w-guru"
M = ["get", "put", "post", "delete", "options", "head", "patch", "trace"]
_docs = {}
def ops(doc):
    if doc not in _docs:
        d = YAML(typ="safe").load(open(os.path.join(GURU, doc)))
        _docs[doc] = [(m.upper(), p, o) for p, it in (d.get("paths") or {}).items() if isinstance(it, dict)
                      for m in M if isinstance(it.get(m), dict) for o in [it[m]]]
    return _docs[doc]
def norm(p):
    p = re.sub(r"\{[^}]*\}", "{}", p)
    p = re.sub(r"/v\d+(beta\d*|alpha\d*)?(?=/|$)", "", p)
    return p.rstrip("/").lower()
def last_lit(p):
    segs = [s for s in p.split("/") if s and not s.startswith("{")]
    return segs[-1].lower() if segs else ""
def stem(oid):
    return re.sub(r"(_?v\d+|deprecated)$", "", (oid or "").lower())
fin = {}
calls = os.path.join(OUT, "calls.jsonl")
if os.path.exists(calls):
    for l in open(calls):
        r = json.loads(l)
        if r.get("final"): fin[r["id"]] = r["query"]
want = sys.argv[1] if len(sys.argv) > 1 else None
for l in open(os.path.join(QG, "draw", "briefs", "guru_new.jsonl")):
    s = json.loads(l)
    if s.get("author") != "author2" or (want and want not in s["id"] and want not in s["doc"]):
        continue
    print(f"\n{s['id']} [{s['style']}/{s['kind']}] {s['doc']}" + (f" field={s['field']['name']}" if s.get('field') else ""))
    print("  Q:", fin.get(s["id"], "(pending)"))
    for gm, gp in s["gold_ops"]:
        g = [o for m, p, o in ops(s["doc"]) if m == gm and p == gp][0]
        print(f"  G: {gm} {gp} | {g.get('operationId')} | {(g.get('summary') or '')[:80]}")
        for m, p, o in ops(s["doc"]):
            if (m, p) == (gm, gp):
                continue
            hit = []
            if norm(p) == norm(gp): hit.append("path")
            if m == gm and last_lit(p) == last_lit(gp) and last_lit(p): hit.append("seg")
            if (o.get("summary") or "").strip() and (o.get("summary") or "").strip().lower() == (g.get("summary") or "").strip().lower(): hit.append("summary")
            if o.get("operationId") and stem(o.get("operationId")) == stem(g.get("operationId")): hit.append("oid")
            if hit:
                print(f"     ~ {m} {p} | {o.get('operationId')} | {(o.get('summary') or '')[:70]} [{','.join(hit)}]{' DEPRECATED' if o.get('deprecated') else ''}")
