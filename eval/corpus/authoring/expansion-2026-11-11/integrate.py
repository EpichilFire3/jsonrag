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
OUTSIDE_RULE = {"guru-54-06"}  # add-equiv proposed for an original query on a doc with at most 10 operations
FRAG = ("spotcheck-screen", "second-author fragment with no request (mechanical screen after the spot check, read in full)")
EXTRA_DROPS = {  # id -> (source, reason); second-author queries only
    "guru-76-09": ("spotcheck-agent", "unnatural: noun-phrase fragment, not a request"),
    "guru-41-13": ("spotcheck-agent", "unnatural: fragment, not a request"),
    "guru-75-01": ("spotcheck-agent", "unnatural: list of keywords"),
    "guru-70-20": ("spotcheck-agent", "unnatural: persona cannot mean the gold; restates the summary"),
    "guru-43-11": ("spotcheck-agent", "ambiguous: fits DeleteRule as well as the gold"),
    "guru-42-15": ("spotcheck-agent", "ambiguous: also reads as DeleteSnapshot or DeleteWorkgroup"),
    "guru-36-12": FRAG, "guru-44-16": FRAG, "guru-63-11": FRAG, "guru-81-07": FRAG, "guru-89-06": FRAG,
}
EXTRA_REWRITES = {  # id -> new text, decided in the session (Claude-authored only)
    "big-github-095": ("One of the groups I manage needs a new name, and it should stop being hidden from the rest "
                       "of the company. While you're at it, which groups have I been added to overall?"),
}

FINAL_REWRITES = {  # id -> new text; same-gold near-duplicates found by the final local check (review-refill/nd_final.py)
    "guru-32-14": ("A standby app server has to reach our SignalR service with the backup credentials rather than "
                   "the main ones. Where can I look those up?"),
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
            elif act == "add-equiv" and i not in new_ids and i in OUTSIDE_RULE:
                act, d = "keep", dict(d, reason="equivalent not applied: the doc has at most 10 operations, outside "
                                       "the equivalence rule, and original queries stay unchanged; " + d.get("reason", ""))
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
            if act == "review":
                act, d = "keep", dict(d, reason="known ambiguous: /test and /liveness are both undescribed and "
                                       "guru-63-17 asks nearly the same with gold /liveness; agent spot check: keep")
            log.append({"id": i, "workload": workload, "source": d.get("source", "answerability"),
                        "disposition": act, "reason": d.get("reason", "")})
    for i, why in EXTRA_DROPS.items():
        if i in q:
            assert i in new_ids and m[i]["author"] != "claude", f"drop only new second-author queries: {i}"
            q.pop(i); m.pop(i, None); e.pop(i, None)
            log.append({"id": i, "workload": workload, "source": why[0], "disposition": "drop", "reason": why[1]})
    if workload == "w-guru":
        for r in rows(os.path.join(Q, "author-refill", "queries.jsonl")):
            assert r["id"] not in q, r["id"]
            q[r["id"]] = r
            log.append({"id": r["id"], "workload": workload, "source": "refill", "disposition": "rewrite",
                        "reason": "slot of a dropped second-author query refilled by Claude (same gold); agent-reviewed"})
        for r in rows(os.path.join(Q, "author-refill", "query_meta.jsonl")):
            m[r["id"]] = r
        for r in rows(os.path.join(Q, "author-refill", "gold_equiv.jsonl")):
            e[r["id"]] = r
    refilled = {r["id"] for r in rows(os.path.join(Q, "author-refill", "queries.jsonl"))} if workload == "w-guru" else set()
    for v in vdirs:
        for r in rows(os.path.join(Q, v, "neardup.jsonl")):
            if {r["a"], r["b"]} & refilled:
                continue  # the pair's text was dropped and refilled; the final check below covers the refill
            if r.get("same_gold") is False or r.get("gold_relation") == "different gold ops":
                for i in (r["a"], r["b"]):
                    if i in q:
                        log.append({"id": i, "workload": workload, "source": "neardup", "disposition": "keep",
                                    "reason": "near-duplicate (cosine %.2f) of %s with a different gold; kept"
                                    % (r["cosine"], r["b"] if i == r["a"] else r["a"])})
    for r in rows(os.path.join(Q, "spotcheck-agent", "verdicts.jsonl")):
        if r["id"] in q and r["verdict"] == "pass":
            log.append({"id": r["id"], "workload": workload, "source": "spotcheck-agent", "disposition": "keep",
                        "reason": "agent spot check (Claude, read-only): pass"})
    final = os.path.join(Q, "review-refill", "nd_final.json")
    for r in (json.load(open(final, encoding="utf-8")) if os.path.exists(final) else []):
        for i in (r["a"], r["b"]):
            if i not in q:
                continue
            other = r["b"] if i == r["a"] else r["a"]
            if r["same_gold"] and i in FINAL_REWRITES:
                q[i]["query"] = FINAL_REWRITES[i]
                log.append({"id": i, "workload": workload, "source": "neardup-final", "disposition": "rewrite",
                            "reason": "same-gold near-duplicate (cosine %.2f) of %s in the final check; refill reworded"
                            % (r["cosine"], other)})
            elif not r["same_gold"]:
                log.append({"id": i, "workload": workload, "source": "neardup-final", "disposition": "keep",
                            "reason": "near-duplicate (cosine %.2f) of %s with a different gold in the final check "
                            "of refills and rewrites; kept" % (r["cosine"], other)})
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
