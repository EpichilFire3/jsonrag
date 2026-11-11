"""Resolve picks that are not in the operation list but fill a listed template's path parameters with
concrete values (e.g. GET /v1/country_specs/JP -> GET /v1/country_specs/{country}), then recompute flags.
Rewrites ../answerability.jsonl in place, keeping the raw picks as `picks_raw`.
python3 -I rescore.py"""
import json, os, re
HERE = os.path.dirname(os.path.abspath(__file__)); VDIR = os.path.normpath(os.path.join(HERE, "..")); QG = os.path.dirname(VDIR)
tmpl = {}
for f in os.listdir(os.path.join(VDIR, "ops")):
    doc = f.replace(".txt", ".json"); tmpl[doc] = []
    for l in open(os.path.join(VDIR, "ops", f)):
        mp = l.split(" | ", 1)[0]; m, p = mp.split(" ", 1)
        tmpl[doc].append((m, p))
qs = {}
for s in ["author-big-stripe", "author-big-github", "author-big-k8s"]:
    eq = {json.loads(l)["id"]: json.loads(l)["equiv"] for l in open(os.path.join(QG, s, "gold_equiv.jsonl"))}
    for l in open(os.path.join(QG, s, "queries.jsonl")):
        q = json.loads(l); q["equiv"] = eq[q["id"]]; qs[q["id"]] = q

def fits(tp, pp):
    """Template path tp vs pick path pp, segment-wise, case-insensitive. Returns the number of parameter
    slots filled with a concrete value, or None when they do not fit."""
    a, b = tp.split("/"), pp.split("/")
    if len(a) != len(b):
        return None
    filled = 0
    for x, y in zip(a, b):
        if x.lower() == y.lower():
            continue
        if x.startswith("{") and x.endswith("}") and y and "{" not in y:
            filled += 1
            continue
        return None
    return filled

def resolve(doc, m, p):
    """Exact match first; else strip a trailing operationId/query string and match case-insensitively,
    allowing at most one parameter slot filled with a concrete value (GET /v1/country_specs/JP)."""
    m = m.strip()
    if " " in m and m.split(None, 1)[0].upper() in ("GET", "PUT", "POST", "DELETE", "PATCH", "HEAD", "OPTIONS"):
        m, p = m.split(None, 1)   # ["METHOD /path", "operationId"] shape
    m = m.upper()
    if (m, p) in set(tmpl[doc]):
        return [m, p], False
    p2 = p.split()[0].split("?")[0] if p.split() else p
    if len(p2) > 1:
        p2 = p2.rstrip("/") if not any(t[1] == p2 for t in tmpl[doc]) else p2
    hits = [(a, b) for a, b in tmpl[doc] if a == m and fits(b, p2) is not None and fits(b, p2) <= 1]
    exact = [h for h in hits if fits(h[1], p2) == 0]
    if len(exact) == 1:
        return list(exact[0]), True
    if len(hits) == 1:
        return list(hits[0]), True
    return [m, p], False

rows = [json.loads(l) for l in open(os.path.join(VDIR, "answerability.jsonl"))]
changed = 0
for r in rows:
    raw = r.get("picks_raw") or r["picks"]
    q = qs[r["id"]]
    res = [resolve(q["doc"], m, p) for m, p in raw]
    picks = [x for x, _ in res]
    ps = {tuple(x) for x in picks}
    miss = []
    for i, g in enumerate(q["gold_ops"]):
        ok = {tuple(g)} | {tuple(e) for e in q["equiv"][i]}
        if not ok & ps:
            miss.append(g)
    fl = bool(miss)
    r["flagged_strict"] = r.get("flagged_strict", r["flagged"])
    if fl != r["flagged_strict"]:
        changed += 1
    r["picks_raw"] = raw; r["picks"] = picks; r["resolved"] = any(c for _, c in res)
    r["flagged"] = fl; r["missing_gold"] = miss
with open(os.path.join(VDIR, "answerability.jsonl"), "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
print(len(rows), "rows;", sum(r["flagged"] for r in rows), "flagged;", changed, "unflagged by resolving filled-in templates")
