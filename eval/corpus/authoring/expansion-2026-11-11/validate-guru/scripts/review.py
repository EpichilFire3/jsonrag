"""Print flagged queries with gold (+summary), equivalents and model picks, for the manual disposition.
python3 -I review.py [--sets ...] [--new|--existing]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR, BATCH1, load_sets
args = [a for a in sys.argv[1:] if not a.startswith("--")]
qs = {q["id"]: q for q in load_sets(args or BATCH1)}
ans = [json.loads(l) for l in open(os.path.join(VDIR, "answerability.jsonl"))]
summ = {}
def s(doc, m, p):
    if doc not in summ:
        summ[doc] = {}
        for l in open(os.path.join(VDIR, "ops", doc + ".txt")):
            h, oid, sm = (l.rstrip("\n").split(" | ", 2) + ["", ""])[:3]
            summ[doc][h] = f"{oid} | {sm}"
    return summ[doc].get(f"{m} {p}", "?")
for a in ans:
    if not a["flagged"] or a["id"] not in qs:
        continue
    if "--new" in sys.argv and not a["is_new"]: continue
    if "--existing" in sys.argv and a["is_new"]: continue
    q = qs[a["id"]]
    print(f"## {q['id']} [{q['author']}/{q['style']}/{q['kind']}] {q['doc'][:40]}  ptr={q['gold_pointer']}")
    print("Q:", q["query"])
    for i, g in enumerate(q["gold_ops"]):
        mark = "MISS" if g in a["missing_gold"] else "hit"
        print(f"  GOLD[{mark}] {g[0]} {g[1]} :: {s(q['doc'], *g)}")
        for e in q["equiv"][i]:
            print(f"     eq {e[0]} {e[1]}")
    for p in a["picks"]:
        print(f"  pick {p[0]} {p[1]} :: {s(q['doc'], *p)}")
