"""Print final queries next to their slot (style, kind, gold operationIds, field) for review."""
import json, os, sys
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QG = os.path.dirname(OUT)
fin = {}
for l in open(os.path.join(OUT, "calls.jsonl")):
    r = json.loads(l)
    if r.get("final"):
        fin[r["id"]] = r
for l in open(os.path.join(QG, "draw", "briefs", "guru_existing.jsonl")):
    s = json.loads(l)
    if s.get("author") != "author2" or s["id"] not in fin:
        continue
    if len(sys.argv) > 1 and sys.argv[1] not in s["doc"]:
        continue
    r = fin[s["id"]]
    ops = " + ".join(f"{t['method']} {t['operationId'] or t['path']}" for t in s["targets"])
    fld = f" field={s['field']['name']}({s['field']['location']})" if s.get("field") else ""
    print(f"{s['id']} [{s['style']}/{s['kind']}] {ops}{fld}\n   Q: {r['query']}\n   P: {r.get('persona')}")
