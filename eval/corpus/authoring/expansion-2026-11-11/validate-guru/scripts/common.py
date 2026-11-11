"""Shared loaders for the W-GURU validation (VALIDATION.md). Batch-agnostic: pass set names.

Set names: "existing" (eval/corpus/annotations/w-guru) or any author-* directory under query-growth/.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
VDIR = os.path.normpath(os.path.join(HERE, ".."))
QG = os.path.normpath(os.path.join(VDIR, ".."))
REPO = os.path.normpath(os.path.join(QG, "..", "..", ".."))
ANN = os.path.join(REPO, "eval", "corpus", "annotations", "w-guru")
DOC_ROOTS = [os.path.join(REPO, "eval", "corpus", "data", "w-guru"),
             "/home/sahil/projects/json-rag-wt12/eval/corpus/data/w-guru",  # ticket worktree: batch-2 documents
             os.path.join(QG, "select", "downloads")]
BATCH1 = ["existing", "author-guru-existing-claude", "author-guru-existing-author2"]
BATCH2 = ["author-guru-new-claude", "author-guru-new-author2"]


def jl(p):
    return [json.loads(l) for l in open(p) if l.strip()] if os.path.exists(p) else []


def doc_path(doc):
    for r in DOC_ROOTS:
        p = os.path.join(r, doc)
        if os.path.exists(p):
            return p
    for r in DOC_ROOTS:  # nested download dirs
        for dp, _, fs in os.walk(r):
            if doc in fs:
                return os.path.join(dp, doc)
    raise FileNotFoundError(doc)


def load_set(name):
    """Return query dicts with equiv, kind, author, set, is_new."""
    if name == "existing":
        qs = jl(os.path.join(ANN, "queries.jsonl"))
        meta = {m["id"]: m for m in jl(os.path.join(ANN, "query_meta.jsonl"))}
        eq = {e["id"]: e["equiv"] for e in jl(os.path.join(QG, "equiv-existing", "gold_equiv.jsonl"))}
        author, is_new = "existing", False
    else:
        d = os.path.join(QG, name)
        qs = jl(os.path.join(d, "queries.jsonl"))
        meta = {m["id"]: m for m in jl(os.path.join(d, "query_meta.jsonl"))}
        eq = {e["id"]: e["equiv"] for e in jl(os.path.join(d, "gold_equiv.jsonl"))}
        author, is_new = None, True
    out = []
    for q in qs:
        m = meta.get(q["id"], {})
        q["kind"] = m.get("kind")
        q["persona"] = m.get("persona")
        a = author or m.get("author") or "claude"
        q["author"] = "claude" if a == "claude" else ("existing" if a == "existing" else "author2")
        q["author_raw"] = a
        q["equiv"] = eq.get(q["id"]) or [[] for _ in q["gold_ops"]]
        q["set"] = name
        q["is_new"] = is_new
        out.append(q)
    return out


def load_sets(names):
    rows = []
    for n in names:
        rows += load_set(n)
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)), "duplicate ids across sets"
    return rows
