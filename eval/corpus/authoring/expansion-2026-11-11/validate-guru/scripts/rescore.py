"""Re-score ../answerability.jsonl in place from the stored model picks (no API calls): resolves filled-in
path parameters to listed templates (answer.resolve) and recomputes flagged/missing_gold.
python3 -I rescore.py [set ...]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR, BATCH1, load_sets
from answer import resolve, listed_ops, flagged
qs = {q["id"]: q for q in load_sets(sys.argv[1:] or BATCH1)}
p = os.path.join(VDIR, "answerability.jsonl")
rows = [json.loads(l) for l in open(p)]
ch = 0
for r in rows:
    if r["id"] not in qs:
        continue
    q = qs[r["id"]]
    raw = [tuple(x) for x in r.get("picks_raw", r["picks"])]
    picks = resolve(raw, listed_ops(q["doc"]))
    fl, miss = flagged(q, picks)
    if fl != r["flagged"]:
        ch += 1; print(r["id"], r["flagged"], "->", fl)
    r.update(picks_raw=raw, picks=picks, flagged=fl, missing_gold=miss)
with open(p, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
print("changed", ch, "flagged now", sum(r["flagged"] for r in rows), "/", len(rows))
