"""Print the tables for report.md from answerability, dispositions, neardup, costs. python3 -I report_stats.py"""
import json, os, collections, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR
J = lambda n: [json.loads(l) for l in open(os.path.join(VDIR, n))]
B = int(sys.argv[1]) if len(sys.argv) > 1 else 1   # report_stats.py [batch]
sel = lambda r: (r.get("batch") or 1) == B
ans, disp, nd = [r for r in J("answerability.jsonl") if sel(r)], [r for r in J("dispositions.jsonl") if sel(r)], [r for r in J("neardup.jsonl") if sel(r)]
def table(key):
    c = collections.defaultdict(lambda: [0, 0])
    for a in ans:
        k = ("new" if a["is_new"] else "existing", a[key]) if key else ("new" if a["is_new"] else "existing",)
        c[k][0] += a["flagged"]; c[k][1] += 1
    print(f"\n| group | {key or 'all'} | flagged | n | rate |\n|---|---|---|---|---|")
    for k in sorted(c):
        print(f"| {k[0]} | {k[1] if len(k) > 1 else 'all'} | {c[k][0]} | {c[k][1]} | {c[k][0]/c[k][1]:.1%} |")
for k in [None, "style", "kind", "author"]:
    table(k)
isnew = {a["id"]: a["is_new"] for a in ans}
print("\n| group | source | disposition | n |\n|---|---|---|---|")
c = collections.Counter(("new" if isnew[d["id"]] else "existing", d["source"], d["disposition"]) for d in disp)
for k in sorted(c):
    print(f"| {k[0]} | {k[1]} | {k[2]} | {c[k]} |")
grp = lambda r: r["judgement"].split(":")[0]
print("\nneardup:", collections.Counter(grp(r) for r in nd))
ids = {a["id"] for a in ans}
cost = [l.split("\t") for l in open(os.path.join(VDIR, "costs.tsv")).read().splitlines()[1:] if l.split("\t")[0] in ids]
print("calls", len(cost), "USD", round(sum(float(x[4]) for x in cost), 6), "providers", collections.Counter(x[6] for x in cost))
