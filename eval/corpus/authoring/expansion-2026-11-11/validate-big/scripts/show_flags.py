"""Print flagged queries with gold, equivalents and the model's picks (with op summaries) for manual triage.
python3 -I show_flags.py [prefix]"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); VDIR = os.path.normpath(os.path.join(HERE, "..")); QG = os.path.dirname(VDIR)
summ = {}
for f in os.listdir(os.path.join(VDIR, "ops")):
    for l in open(os.path.join(VDIR, "ops", f)):
        mp, oid, s = (l.rstrip("\n").split(" | ", 2) + ["", ""])[:3]
        summ[(f, mp)] = s
qs = {}
for s in ["author-big-stripe", "author-big-github", "author-big-k8s"]:
    eq = {json.loads(l)["id"]: json.loads(l)["equiv"] for l in open(os.path.join(QG, s, "gold_equiv.jsonl"))}
    for l in open(os.path.join(QG, s, "queries.jsonl")):
        q = json.loads(l); q["equiv"] = eq[q["id"]]; qs[q["id"]] = q
pre = sys.argv[1] if len(sys.argv) > 1 else ""
for l in open(os.path.join(VDIR, "answerability.jsonl")):
    a = json.loads(l)
    if not a["flagged"] or not a["id"].startswith(pre):
        continue
    q = qs[a["id"]]; f = q["doc"].replace(".json", ".txt")
    print(f"## {a['id']} [{a['style']}/{a['kind']}] {q['query']}")
    if q["gold_pointer"]: print("   ptr:", q["gold_pointer"])
    for i, g in enumerate(q["gold_ops"]):
        k = f"{g[0]} {g[1]}"; print("   GOLD", k, "|", summ.get((f, k), "?"), "| eq:", q["equiv"][i])
    for p in a["picks"]:
        k = f"{p[0]} {p[1]}"; print("   pick", k, "|", summ.get((f, k), "NOT IN LIST"))
