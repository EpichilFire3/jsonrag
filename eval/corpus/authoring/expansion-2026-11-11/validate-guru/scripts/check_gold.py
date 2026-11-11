"""Sanity: every gold op and equivalent appears in the doc's op list. Usage: python3 -I check_gold.py [set ...]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR, BATCH1, load_sets
sets = sys.argv[1:] or BATCH1
bad = 0
cache = {}
for q in load_sets(sets):
    if q["doc"] not in cache:
        cache[q["doc"]] = {tuple(l.split(" | ")[0].split(" ", 1)) for l in open(os.path.join(VDIR, "ops", q["doc"] + ".txt"))}
    allowed = cache[q["doc"]]
    for i, g in enumerate(q["gold_ops"]):
        for o in [g] + list(q["equiv"][i]):
            if tuple(o) not in allowed:
                bad += 1; print("MISSING", q["id"], o)
print("checked; missing:", bad)
