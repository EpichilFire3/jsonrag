"""One-off: assemble eval/corpus/annotations/ from the original working corpus (.experiment/_corpus, now deleted).

Kept for the record; not needed to reproduce data/. It joined the kept 300 w-guru queries (lines copied
byte-for-byte) with the 200 queries written for the 20 replacement docs, and wrote the w-guru sampling and licence
records, w-pm queries/query_meta/auth_fixtures and w-rest gold corrections.
"""
import json
import os
import shutil
import sys

OLD = sys.argv[1]  # .experiment/_corpus
ANN = sys.argv[2]  # eval/corpus/annotations
T = os.path.join(OLD, ".tools")

repl = json.load(open(os.path.join(T, "guru_replacement.json")))
records = json.load(open(os.path.join(T, "guru_licence_records.json")))
removed = set(repl["removed"])
sample = json.load(open(os.path.join(OLD, "w-guru", "sample.json")))

# queries + query_meta: kept lines verbatim, then replacement docs in doc_no order
kept_q = [ln for ln in open(os.path.join(OLD, "w-guru", "queries.jsonl"), encoding="utf-8") if json.loads(ln)["doc"] not in removed]
kept_ids = {json.loads(ln)["id"] for ln in kept_q}
kept_m = [ln for ln in open(os.path.join(OLD, "w-guru", "query_meta.jsonl"), encoding="utf-8") if json.loads(ln)["id"] in kept_ids]
authored = {}
for f in ("guru_part6.jsonl", "guru_part7.jsonl"):
    for ln in open(os.path.join(T, "authored", f), encoding="utf-8"):
        r = json.loads(ln)
        authored[r["id"]] = r
keys = ["id", "workload", "doc", "style", "query", "gold_ops", "gold_pointer"]
new_q, new_m = [], []
for ln in open(os.path.join(T, "guru_briefs_new.jsonl"), encoding="utf-8"):
    b = json.loads(ln)
    for s in b["slots"]:
        a = authored[s["id"]]
        assert (a["persona"] is None) == (s["style"] == "llm"), s["id"]
        row = {"id": s["id"], "workload": "w-guru", "doc": s["doc"], "style": s["style"], "query": " ".join(a["query"].split()),
               "gold_ops": [list(t["op"]) for t in s["targets"]], "gold_pointer": s["field"]["pointer"] if s["field"] else None}
        new_q.append(json.dumps({k: row[k] for k in keys}, ensure_ascii=False) + "\n")
        new_m.append(json.dumps({"id": s["id"], "kind": s["kind"], "persona": a["persona"]}, ensure_ascii=False) + "\n")
assert len(kept_q) == 300 and len(new_q) == 200
open(os.path.join(ANN, "w-guru", "queries.jsonl"), "w", encoding="utf-8").writelines(kept_q + new_q)
open(os.path.join(ANN, "w-guru", "query_meta.jsonl"), "w", encoding="utf-8").writelines(kept_m + new_m)

kept_docs = []
for i, d in enumerate(sample["docs"], 1):
    if d["doc"] not in removed:
        kept_docs.append({**d, "doc_no": i, "status": "original draw"})
new_docs = [{**d, "status": "replacement"} for d in repl["new_docs"]]
out = {
    "seed": sample["seed"], "population": sample["population"], "strata": sample["strata"],
    "per_quartile_original": sample["per_quartile"],
    "replacement": {
        "seed2": repl["seed2"],
        "reason": "licence audit 2026-11-09: 19 sampled docs had no licence and 1 was AGPL; removed with their 200 queries",
        "removed": repl["removed"],
        "quota": {"Q1": 6, "Q2": 5, "Q3": 4, "Q4": 5},
        "rule": "see eval/corpus/README.md (w-guru) and authoring/replace_guru.py",
        "walk": repl["walk"],
    },
    "docs": kept_docs + new_docs,
}
json.dump(out, open(os.path.join(ANN, "w-guru", "sample.json"), "w"), indent=1)
lic = {d["doc"]: records[d["doc"]] for d in kept_docs + new_docs}
json.dump(lic, open(os.path.join(ANN, "w-guru", "licences.json"), "w"), indent=1)

for f in ("queries.jsonl", "query_meta.jsonl", "auth_fixtures.json"):
    shutil.copyfile(os.path.join(OLD, "w-pm", f), os.path.join(ANN, "w-pm", f))
shutil.copyfile(os.path.join(OLD, "w-rest", "gold_corrections.json"), os.path.join(ANN, "w-rest", "gold_corrections.json"))
print("ok", len(kept_q) + len(new_q), len(lic))
