"""Merge authored queries, validation dispositions and equivalence sets into the #12 worktree annotations.

Usage: python3 integrate.py [--with-new]   (--with-new adds the guru_new batches once validated)
Writes eval/corpus/annotations/{w-guru,w-big}/{queries,query_meta,gold_equiv,validation}.jsonl in the worktree.
"""
import json
import os
import sys

Q = os.path.dirname(os.path.abspath(__file__))
WT = "/home/sahil/projects/json-rag-wt12/eval/corpus/annotations"
QKEYS = ["id", "workload", "doc", "style", "query", "gold_ops", "gold_pointer"]
MKEYS = ["id", "kind", "persona", "author"]
EXTRA_REWRITES = {  # id -> new text, decided in the session (Claude-authored only)
    "big-github-095": ("One of the groups I manage needs a new name, and it should stop being hidden from the rest "
                       "of the company. While you're at it, which groups have I been added to overall?"),
}


def rows(path):
    return [json.loads(line) for line in open(path, encoding="utf-8")] if os.path.exists(path) else []


def dump(path, items):
    with open(path, "w", encoding="utf-8") as f:
        for r in items:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def dispositions(vdir):
    out = {}
    for d in rows(os.path.join(Q, vdir, "dispositions.jsonl")):
        out.setdefault(d["id"], []).append(d)
    return out


def merge(workload, author_dirs, vdirs, existing_q=(), existing_m=(), existing_e=()):
    disp = {}
    for v in vdirs:
        for k, ds in dispositions(v).items():
            disp.setdefault(k, []).extend(ds)
    q = {r["id"]: r for r in existing_q}
    m = {r["id"]: dict(r, author=r.get("author", "claude")) for r in existing_m}
    e = {r["id"]: r for r in existing_e}
    new_ids = set()
    for a in author_dirs:
        for r in rows(os.path.join(Q, a, "queries.jsonl")):
            assert r["id"] not in q, r["id"]
            q[r["id"]] = r
            new_ids.add(r["id"])
        for r in rows(os.path.join(Q, a, "query_meta.jsonl")):
            m[r["id"]] = r
        for r in rows(os.path.join(Q, a, "gold_equiv.jsonl")):
            e[r["id"]] = r
    log = []
    for i, ds in sorted(disp.items()):
        for d in ds:
            act = d["disposition"]
            if act == "drop":
                assert i in new_ids and m[i]["author"] != "claude", f"drop only new second-author queries: {i}"
                q.pop(i, None); m.pop(i, None); e.pop(i, None)
            elif act == "rewrite":
                assert i in new_ids and m[i]["author"] == "claude", f"rewrite only new Claude queries: {i}"
                q[i]["query"] = d["new_text"]
            elif act == "add-equiv":
                gold = q[i]["gold_ops"]
                row = e.get(i) or {"id": i, "equiv": [[] for _ in gold]}
                eq = d["equiv"]
                flat = all(isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x) for x in eq)
                per_gold = [eq] + [[] for _ in gold[1:]] if flat else eq
                assert len(per_gold) == len(gold), i
                for k, alts in enumerate(per_gold):
                    for op in alts:
                        if op not in row["equiv"][k]:
                            row["equiv"][k].append(op)
                e[i] = row
            log.append({"id": i, "workload": workload, "source": d.get("source", "answerability"),
                        "disposition": act, "reason": d.get("reason", "")})
    for i, text in EXTRA_REWRITES.items():
        if i in q:
            q[i]["query"] = text
            log.append({"id": i, "workload": workload, "source": "neardup", "disposition": "rewrite",
                        "reason": "same-gold near-duplicate; rewritten in the session"})
    ids = sorted(q)
    dump(os.path.join(WT, workload, "queries.jsonl"), [{k: q[i][k] for k in QKEYS} for i in ids])
    dump(os.path.join(WT, workload, "query_meta.jsonl"), [{k: m[i].get(k) for k in MKEYS} for i in ids])
    dump(os.path.join(WT, workload, "gold_equiv.jsonl"), [{"id": i, "equiv": e[i]["equiv"]} for i in ids if i in e])
    dump(os.path.join(WT, workload, "validation.jsonl"), log)
    return len(ids), len(new_ids & set(ids)), len(log)


if __name__ == "__main__":
    with_new = "--with-new" in sys.argv
    os.makedirs(os.path.join(WT, "w-big"), exist_ok=True)
    guru_authors = ["author-guru-existing-claude", "author-guru-existing-author2"]
    if with_new:
        guru_authors += ["author-guru-new-claude", "author-guru-new-author2"]
    g = merge("w-guru", guru_authors, ["validate-guru"],
              rows(os.path.join(Q, "guru_queries.orig.jsonl")),
              rows(os.path.join(Q, "guru_query_meta.orig.jsonl")),
              rows(os.path.join(Q, "equiv-existing", "gold_equiv.jsonl")))
    b = merge("w-big", ["author-big-stripe", "author-big-github", "author-big-k8s"], ["validate-big"])
    print("w-guru queries %d (new %d), dispositions %d" % g)
    print("w-big queries %d (new %d), dispositions %d" % b)
