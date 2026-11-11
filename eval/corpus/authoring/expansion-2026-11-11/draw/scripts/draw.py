# /// script
# requires-python = ">=3.10"
# dependencies = ["ruamel.yaml==0.19.1", "ruamel.yaml.clib==0.2.15"]
# ///
"""Seeded query targets ("slots") for ticket #12: grow the P1 decision query set and add W-BIG queries.

Same method as the original W-GURU draw (commit 8fe3b89, eval/corpus/authoring/sample_guru.py, copied verbatim
into method_8fe3b89.py), extended:

1. guru_existing: the 20 W-GURU documents with more than 10 operations get slots <docprefix>-11..-20.
   random.Random(f"20261111:{doc}:v2") shuffles 5 llm + 5 human styles, picks 2 field slots and 1 two-op slot,
   and samples 10 targets without replacement from operations not yet a gold op of the doc's existing 10
   queries (fill from the least-used gold ops when fewer than 10 remain). Field redraws use
   random.Random(f"20261111:{doc}:field:{i}:v2"), i = 0-based index among the 10 new slots.
2. big_<spec>: 100 slots per W-BIG spec. random.Random(f"20261111:big:{spec}") shuffles 50 llm + 50 human,
   picks 20 field slots and 10 two-op slots, and samples 100 targets uniformly without replacement.
   Field redraws use random.Random(f"20261111:big:{spec}:field:{i}"). Per-spec boilerplate lists extend the
   original one.
3. Authors: random.Random(f"20261111:author:{doc}").sample(range(10), 5) marks 5 of a W-GURU doc's 10 new slots
   "author2"; the rest are "claude". W-BIG slots carry author null (no rule given yet).
4. guru_new (optional, --new-docs): fresh W-GURU documents, ids guru-71.. in the order given, slots -01..-10,
   drawn by the original make_slots (seed f"20261109:{doc}") unchanged, plus the author rule above.

Rerunning with the same inputs gives byte-identical outputs. Reads corpus files as data (json, ruamel.yaml safe).
Writes only under ../briefs and ../draw_record.json.

Usage:
  uv run draw.py                                  # guru_existing + 3 W-BIG files
  uv run draw.py --new-docs PATH [PATH ...] [--lock LOCK.json]   # also briefs/guru_new.jsonl
  uv run draw.py --check-original                 # replay the original 500-query draw against annotations
"""
import argparse
import hashlib
import json
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import method_8fe3b89 as M  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
BRIEFS = os.path.join(OUT, "briefs")
REPO = os.path.abspath(os.path.join(OUT, "..", "..", "..", ".."))
CORPUS = os.path.join(REPO, "eval", "corpus")
DATA = os.path.join(CORPUS, "data")
ANN = os.path.join(CORPUS, "annotations", "w-guru")

SEED2 = 20261111
BIG_SPECS = [("stripe", "stripe_spec3.json"), ("github", "github_api.github.com.json"),
             ("k8s", "kubernetes_swagger.json")]
BIG_BOILERPLATE = {
    "stripe_spec3.json": ["expand", "starting_after", "ending_before", "limit"],
    "github_api.github.com.json": ["per_page", "page", "accept"],
    "kubernetes_swagger.json": ["pretty", "dryRun", "fieldManager", "fieldValidation", "continue", "limit", "watch",
                                "resourceVersion", "resourceVersionMatch", "timeoutSeconds", "allowWatchBookmarks",
                                "sendInitialEvents", "labelSelector", "fieldSelector", "gracePeriodSeconds",
                                "orphanDependents", "propagationPolicy"],
}
# Amendment 2026-11-11: generic envelope fields, matched in every location (parameters, request body, response).
BIG_ENVELOPE = {
    "stripe_spec3.json": ["has_more", "total_count", "object", "url", "data"],
    "github_api.github.com.json": ["total_count", "url", "html_url", "node_id"],
    "kubernetes_swagger.json": ["apiVersion", "kind", "metadata", "items"],
}
AMENDMENTS = [{
    "date": "2026-11-11",
    "reason": "generic envelope fields carry no retrieval signal",
    "change": "W-BIG field draws also treat the per-spec envelope list (BIG_ENVELOPE / boilerplate.<spec>_envelope) "
              "as boilerplate, in any location; affected field slots are redrawn with the existing field-redraw "
              "seed random.Random(f'20261111:big:{spec}:field:{i}'). The main-RNG sequence is unchanged, so only "
              "field slots can change. guru_existing and Stripe `version` are unaffected.",
}]
DESC_MAX = 600
PARAM_DESC_MAX = 160


# ---------------------------------------------------------------- boilerplate

def boilerplate_fn(extra, envelope=()):
    """Original rule (parameters only: X-Amz-* or the original list), plus a per-spec list.

    The per-spec names also match request-body properties, because Stripe sends `expand` (and GitHub/K8s
    nothing else on the list) in form bodies as well as in the query string. Response fields never match.
    """
    extra_l = {n.lower() for n in extra}
    env_l = {n.lower() for n in envelope}

    def is_bp(field):
        if M.is_boilerplate(field):
            return True
        if str(field["name"]).lower() in env_l:
            return True
        if not extra_l:
            return False
        if field["where"].endswith("parameter") or field["where"] == "request body":
            return str(field["name"]).lower() in extra_l
        return False
    return is_bp


# ---------------------------------------------------------------- generalised slot draw

def first_tag(doc, op):
    return (doc["paths"][op[1]][op[0].lower()].get("tags") or [None])[0]


def draw_slots(doc, ops, *, r, field_seed, n, n_field, n_two, target_fn, redraw_pool, second_pool_fn, is_bp, stats):
    """The original make_slots loop, parameterised. With n=10, n_field=2, n_two=1, target_fn and pools as in
    the original, it consumes both RNGs in the same order and returns the same draw (checked by
    --check-original and on every --new-docs run).

    Returns a list of dicts: style, kind, ops [(M, p), ...], field (candidate dict or None).
    """
    styles = ["llm"] * (n // 2) + ["human"] * (n // 2)
    r.shuffle(styles)
    slot_ids = list(range(n))
    field_slots = set(r.sample(slot_ids, n_field))
    rest = [i for i in slot_ids if i not in field_slots]
    if len(ops) < 2:
        two_slots = set()
    elif n_two == 1:
        two_slots = {r.choice(rest)}
    else:
        two_slots = set(r.sample(rest, n_two))
    targets = target_fn(r)
    slots = []
    for i in range(n):
        m, p = targets[i]
        slot = {"style": styles[i], "kind": "op", "ops": [(m, p)], "field": None}
        if i in field_slots:
            cands = M.field_candidates(doc, m, p)
            tries = 0
            while not cands and tries < 20:  # this op has no fields: redraw the op
                m, p = r.choice(redraw_pool)
                cands = M.field_candidates(doc, m, p)
                tries += 1
                stats["op_redraw_no_fields"] += 1
            if cands:
                first = r.choice(cands)
                fr = random.Random(field_seed(i))
                if is_bp(first):
                    stats["boilerplate_redraws"] += 1
                    stats["boilerplate_names"][str(first["name"])] += 1
                good = [first] if not is_bp(first) else [c for c in cands if not is_bp(c)]
                tries = 0
                while not good and tries < 50:
                    m, p = fr.choice(redraw_pool)
                    good = [c for c in M.field_candidates(doc, m, p) if not is_bp(c)]
                    tries += 1
                    stats["boilerplate_op_redraws"] += 1
                if good:
                    slot["kind"] = "field"
                    slot["ops"] = [(m, p)]
                    slot["field"] = fr.choice(good)
                else:
                    stats["field_fallback_to_op"] += 1
            else:
                stats["field_fallback_to_op"] += 1
        if i in two_slots:
            m2, p2 = r.choice(second_pool_fn((m, p)))
            slot["kind"] = "two-op"
            slot["ops"].append((m2, p2))
        slots.append(slot)
    return slots


def new_stats():
    return {"op_redraw_no_fields": 0, "boilerplate_redraws": 0, "boilerplate_op_redraws": 0,
            "field_fallback_to_op": 0, "boilerplate_names": Counter()}


def original_params(doc, ops):
    """target_fn / pools of the original make_slots."""
    def target_fn(r):
        return r.sample(ops, 10) if len(ops) >= 10 else [r.choice(ops) for _ in range(10)]

    def second(op):
        tag = first_tag(doc, op)
        pool = [o for o in ops if o != op and first_tag(doc, o) == tag]
        return pool or [o for o in ops if o != op]
    return target_fn, ops, second


# ---------------------------------------------------------------- briefs

def short(text, k):
    return " ".join(str(text or "").split())[:k]


def param_list(doc, method, path):
    item = doc["paths"][path]
    op = item[method.lower()]
    seen, out = set(), []
    for prm in (op.get("parameters") or []) + (item.get("parameters") or []):  # operation level wins
        rp, _ = M.resolve(doc, prm)
        if not isinstance(rp, dict) or not rp.get("name"):
            continue
        key = (rp["name"], rp.get("in"))
        if key in seen:
            continue
        seen.add(key)
        if rp.get("in") == "body":
            continue  # Swagger 2.0 body: reported under requestBody
        out.append({"name": rp["name"], "in": rp.get("in"), "required": bool(rp.get("required", False)),
                    "description": short(rp.get("description"), PARAM_DESC_MAX)})
    return out


def top_props(doc, schema, depth=0):
    schema, _ = M.resolve(doc, schema)
    if not isinstance(schema, dict) or depth > 3:
        return []
    if schema.get("type") == "array" and isinstance(schema.get("items"), dict):
        return top_props(doc, schema["items"], depth + 1)
    names = list((schema.get("properties") or {}).keys())
    for key in ("allOf", "oneOf", "anyOf"):
        for sub in schema.get(key) or []:
            names += top_props(doc, sub, depth + 1)
    return list(dict.fromkeys(names))


def body_props(doc, method, path):
    item = doc["paths"][path]
    op = item[method.lower()]
    for prm in (op.get("parameters") or []) + (item.get("parameters") or []):
        rp, _ = M.resolve(doc, prm)
        if isinstance(rp, dict) and rp.get("in") == "body":
            return top_props(doc, rp.get("schema"))
    rb, _ = M.resolve(doc, op.get("requestBody"))
    if isinstance(rb, dict):
        for media in (rb.get("content") or {}).values():
            if isinstance(media, dict) and "schema" in media:
                return top_props(doc, media["schema"])
    return None


def target_brief(doc, method, path):
    op = doc["paths"][path][method.lower()]
    t = {"method": method, "path": path, "operationId": op.get("operationId"),
         "summary": short(op.get("summary"), 300), "description": short(op.get("description"), DESC_MAX),
         "tags": op.get("tags"), "parameters": param_list(doc, method, path),
         "requestBody": body_props(doc, method, path)}
    if op.get("deprecated"):
        t["deprecated"] = True
    return t


def slot_brief(doc, sid, workload, name, slot, author):
    f = slot["field"]
    return {"id": sid, "workload": workload, "doc": name, "style": slot["style"], "kind": slot["kind"],
            "author": author, "gold_ops": [[m, p] for m, p in slot["ops"]],
            "gold_pointer": f["pointer"] if f else None,
            "field": None if not f else {"name": f["name"], "location": f["where"], "type": f["type"],
                                         "enum": f["enum"], "description": f["description"]},
            "targets": [target_brief(doc, m, p) for m, p in slot["ops"]]}


def authors_for(name):
    a2 = set(random.Random(f"{SEED2}:author:{name}").sample(range(10), 5))
    return ["author2" if i in a2 else "claude" for i in range(10)], sorted(a2)


# ---------------------------------------------------------------- io helpers

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    return sha256_file(path)


def counts(rows):
    c = {"slots": len(rows), "by_style": Counter(), "by_kind": Counter(), "by_author": Counter(),
         "by_kind_style": Counter(), "by_author_style": Counter()}
    for r in rows:
        c["by_style"][r["style"]] += 1
        c["by_kind"][r["kind"]] += 1
        c["by_author"][str(r["author"])] += 1
        c["by_kind_style"][f"{r['kind']}/{r['style']}"] += 1
        c["by_author_style"][f"{r['author']}/{r['style']}"] += 1
    return {k: (dict(sorted(v.items())) if isinstance(v, Counter) else v) for k, v in c.items()}


def stats_out(st):
    return {**{k: v for k, v in st.items() if k != "boilerplate_names"},
            "boilerplate_names": dict(sorted(st["boilerplate_names"].items()))}


def load_existing():
    queries = [json.loads(ln) for ln in open(os.path.join(ANN, "queries.jsonl"), encoding="utf-8")]
    meta = {json.loads(ln)["id"]: json.loads(ln) for ln in open(os.path.join(ANN, "query_meta.jsonl"), encoding="utf-8")}
    sample = json.load(open(os.path.join(ANN, "sample.json"), encoding="utf-8"))
    return queries, meta, sample


# ---------------------------------------------------------------- draws

def draw_guru_existing(record):
    queries, _, sample = load_existing()
    by_doc = {}
    for q in queries:
        by_doc.setdefault(q["doc"], []).append(q)
    docs = []
    for d in sample["docs"]:
        qs = by_doc[d["doc"]]
        prefix = {q["id"].rsplit("-", 1)[0] for q in qs}
        assert len(prefix) == 1 and len(qs) == 10, d["doc"]
        docs.append((prefix.pop(), d["doc"]))
    rows, per_doc, st = [], [], new_stats()
    for prefix, name in sorted(docs):
        doc = M.load_doc(os.path.join(DATA, "w-guru", name))
        ops = M.operations(doc)
        if len(ops) <= 10:
            continue
        used = Counter(tuple(op) for q in by_doc[name] for op in q["gold_ops"])
        unused = [o for o in ops if o not in used]
        fill_order = sorted((o for o in ops if o in used), key=lambda o: (used[o], ops.index(o)))
        n_fill = max(0, 10 - len(unused))

        def target_fn(r, unused=unused, fill_order=fill_order, n_fill=n_fill):
            if not n_fill:
                return r.sample(unused, 10)
            t = r.sample(unused, len(unused)) + fill_order[:n_fill]
            r.shuffle(t)
            return t

        redraw_pool = unused or ops

        def second(op, doc=doc, ops=ops, unused=unused):
            tag = first_tag(doc, op)
            same = [o for o in ops if o != op and first_tag(doc, o) == tag]
            return ([o for o in same if o in unused] or same
                    or [o for o in unused if o != op] or [o for o in ops if o != op])

        r = random.Random(f"{SEED2}:{name}:v2")
        slots = draw_slots(doc, ops, r=r, field_seed=lambda i, name=name: f"{SEED2}:{name}:field:{i}:v2",
                           n=10, n_field=2, n_two=1, target_fn=target_fn, redraw_pool=redraw_pool,
                           second_pool_fn=second, is_bp=boilerplate_fn([]), stats=st)
        authors, a2 = authors_for(name)
        new_targets = Counter(o for s in slots for o in s["ops"])
        for i, s in enumerate(slots):
            rows.append(slot_brief(doc, f"{prefix}-{i + 11:02d}", "w-guru", name, s, authors[i]))
        per_doc.append({"prefix": prefix, "doc": name, "operations": len(ops), "used_before": len(used),
                        "unused_before": len(unused), "filled_from_least_used": [list(o) for o in fill_order[:n_fill]],
                        "new_slot_ops_already_used_before": sum(1 for o in new_targets if o in used),
                        "duplicate_ops_within_new_slots": sum(v - 1 for v in new_targets.values() if v > 1),
                        "author2_slots": [f"{prefix}-{i + 11:02d}" for i in a2]})
    assert len(per_doc) == 20, len(per_doc)
    path = os.path.join(BRIEFS, "guru_existing.jsonl")
    record["files"]["briefs/guru_existing.jsonl"] = {"sha256": write_jsonl(path, rows), **counts(rows),
                                                     "redraws": stats_out(st)}
    record["guru_existing_docs"] = per_doc


def draw_big(record):
    changed_all = {}
    for short_name, spec in BIG_SPECS:
        doc = M.load_doc(os.path.join(DATA, "w-big", spec))
        ops = M.operations(doc)

        def target_fn(r, ops=ops):
            return r.sample(ops, 100)

        def second(op, doc=doc, ops=ops):
            tag = first_tag(doc, op)
            pool = [o for o in ops if o != op and first_tag(doc, o) == tag]
            return pool or [o for o in ops if o != op]

        def run(envelope, st):
            r = random.Random(f"{SEED2}:big:{spec}")
            return draw_slots(doc, ops, r=r, field_seed=lambda i: f"{SEED2}:big:{spec}:field:{i}",
                              n=100, n_field=20, n_two=10, target_fn=target_fn, redraw_pool=ops,
                              second_pool_fn=second, is_bp=boilerplate_fn(BIG_BOILERPLATE[spec], envelope),
                              stats=st)

        st = new_stats()
        slots = run(BIG_ENVELOPE[spec], st)
        before = run((), new_stats())  # pre-amendment draw, only to record which slots the amendment changed
        rows = [slot_brief(doc, f"big-{short_name}-{i + 1:03d}", "w-big", spec, s, None) for i, s in enumerate(slots)]
        changed = []
        for i, (a, b) in enumerate(zip(before, slots)):
            if a != b:
                assert a["kind"] == "field" and (a["style"], a["kind"]) == (b["style"], b["kind"]), i
                changed.append({"id": rows[i]["id"],
                                "before": {"op": list(a["ops"][0]), "field": a["field"]["name"],
                                           "pointer": a["field"]["pointer"]},
                                "after": {"op": list(b["ops"][0]), "field": b["field"]["name"],
                                          "pointer": b["field"]["pointer"]}})
        changed_all[spec] = changed
        all_ops = Counter(o for s in slots for o in s["ops"])
        path = os.path.join(BRIEFS, f"big_{short_name}.jsonl")
        record["files"][f"briefs/big_{short_name}.jsonl"] = {
            "sha256": write_jsonl(path, rows), **counts(rows), "operations_in_spec": len(ops),
            "distinct_gold_ops": len(all_ops), "redraws": stats_out(st)}
    return changed_all


def draw_guru_new(record, paths, lock_path=None):
    """lock_path: optional lock-entries JSON list; each doc must match an entry whose target basename is the
    doc's filename, and its sha256 must equal the entry's (doc = target filename under w-guru/)."""
    lock = None
    if lock_path:
        lock = {os.path.basename(e["target"]): e for e in json.load(open(lock_path, encoding="utf-8"))}
    rows, per_doc, st = [], [], new_stats()
    for k, path in enumerate(paths, 71):
        name = os.path.basename(path)
        digest = sha256_file(path)
        entry = None
        if lock is not None:
            entry = lock[name]
            assert entry["target"] == f"w-guru/{name}", entry["target"]
            assert digest == entry["sha256"], f"sha256 mismatch for {name}"
        doc = M.load_doc(path)
        ops = M.operations(doc)
        orig = M.make_slots(doc, name, ops, k)  # the original method, unchanged
        target_fn, pool, second = original_params(doc, ops)
        mine = draw_slots(doc, ops, r=random.Random(f"{M.SEED}:{name}"),
                          field_seed=lambda i, name=name: f"{M.SEED}:{name}:field:{i}", n=10, n_field=2, n_two=1,
                          target_fn=target_fn, redraw_pool=pool, second_pool_fn=second,
                          is_bp=M.is_boilerplate, stats=st)
        for a, b in zip(orig, mine):  # the generalised loop must reproduce make_slots exactly
            assert (a["style"], a["kind"], [tuple(t["op"]) for t in a["targets"]], a["field"]) == \
                   (b["style"], b["kind"], [tuple(o) for o in b["ops"]], b["field"]), a["id"]
        authors, a2 = authors_for(name)
        for i, s in enumerate(mine):
            rows.append(slot_brief(doc, f"guru-{k:02d}-{i + 1:02d}", "w-guru", name, s, authors[i]))
        per_doc.append({"prefix": f"guru-{k:02d}", "doc": name, "source": os.path.relpath(path, REPO),
                        "sha256": digest, "sha256_matches_lock": entry is not None,
                        "lock_target": entry["target"] if entry else None,
                        "raw_url": entry["raw_url"] if entry else None, "operations": len(ops),
                        "author2_slots": [f"guru-{k:02d}-{i + 1:02d}" for i in a2]})
    out = os.path.join(BRIEFS, "guru_new.jsonl")
    record["files"]["briefs/guru_new.jsonl"] = {"sha256": write_jsonl(out, rows), **counts(rows),
                                                "redraws": stats_out(st)}
    record["guru_new_docs"] = per_doc


def check_original():
    """Replay the original draw on all 50 W-GURU docs with the generalised loop; compare with annotations."""
    queries, meta, sample = load_existing()
    qmap = {q["id"]: q for q in queries}
    bad = 0
    for d in sample["docs"]:
        name, k = d["doc"], d["doc_no"]
        doc = M.load_doc(os.path.join(DATA, "w-guru", name))
        ops = M.operations(doc)
        target_fn, pool, second = original_params(doc, ops)
        slots = draw_slots(doc, ops, r=random.Random(f"{M.SEED}:{name}"),
                           field_seed=lambda i, name=name: f"{M.SEED}:{name}:field:{i}", n=10, n_field=2, n_two=1,
                           target_fn=target_fn, redraw_pool=pool, second_pool_fn=second,
                           is_bp=M.is_boilerplate, stats=new_stats())
        for i, s in enumerate(slots):
            sid = f"guru-{k:02d}-{i + 1:02d}"
            q = qmap[sid]
            got = (s["style"], s["kind"], [list(o) for o in s["ops"]], s["field"]["pointer"] if s["field"] else None)
            want = (q["style"], meta[sid]["kind"], q["gold_ops"], q["gold_pointer"])
            if got != want:
                bad += 1
                print("MISMATCH", sid, got, want)
    print(f"check-original: {500 - bad}/500 slots reproduce the annotations")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-docs", nargs="+", default=None, help="fresh W-GURU documents, in id order (guru-71..)")
    ap.add_argument("--lock", default=None, help="lock-entries JSON to verify --new-docs sha256 and target names")
    ap.add_argument("--check-original", action="store_true")
    a = ap.parse_args()
    if a.check_original:
        sys.exit(1 if check_original() else 0)
    os.makedirs(BRIEFS, exist_ok=True)
    inputs = [os.path.join(ANN, f) for f in ("queries.jsonl", "query_meta.jsonl", "sample.json")]
    inputs += [os.path.join(DATA, "w-big", s) for _, s in BIG_SPECS]
    record = {
        "ticket": "#12 Grow the P1 decision query set and add W-BIG queries",
        "method_source": "commit 8fe3b89 eval/corpus/authoring/sample_guru.py + lib.py (verbatim in scripts/method_8fe3b89.py)",
        "seeds": {
            "guru_existing_slots": "random.Random(f'20261111:{doc}:v2')",
            "guru_existing_field_redraw": "random.Random(f'20261111:{doc}:field:{i}:v2'), i = 0-based new-slot index",
            "big_slots": "random.Random(f'20261111:big:{spec}')",
            "big_field_redraw": "random.Random(f'20261111:big:{spec}:field:{i}'), i = 0-based slot index",
            "author": "random.Random(f'20261111:author:{doc}').sample(range(10), 5) -> author2",
            "guru_new_slots": "random.Random(f'20261109:{doc}') (original make_slots, unchanged)",
            "guru_new_field_redraw": "random.Random(f'20261109:{doc}:field:{i}') (original)",
        },
        "rules": {
            "rng_call_order": "shuffle styles; sample field slots; choose/sample two-op slots among the rest; draw "
                              "targets; per slot in order: field redraws (main RNG for no-field ops, field RNG for "
                              "the field pick and boilerplate op redraws), then the two-op second op (main RNG)",
            "guru_existing_targets": "unused = doc operations (spec order) not in any gold_ops of the doc's existing "
                                     "10 queries; r.sample(unused, 10); if fewer than 10, r.sample(unused, all) + the "
                                     "least-used gold ops (sorted by use count, then spec order), then r.shuffle",
            "guru_existing_redraw_pool": "op redraws (no fields / only boilerplate) draw from unused ops "
                                         "(all ops if none unused)",
            "guru_existing_second_op": "first non-empty of: unused ops sharing the first op's first tag; any op "
                                       "sharing it; unused ops; any other op",
            "big_targets": "r.sample(all spec operations, 100), uniform, without replacement",
            "big_second_op": "ops sharing the first op's first tag, else any other op (original rule)",
            "field_candidates": "original: parameters (op and path level) and request/first-2xx-response schema "
                                "properties, local $refs followed, one nesting level; gold_pointer = where defined",
            "boilerplate": "original: parameter named X-Amz-* or in the original list; W-BIG adds the per-spec "
                           "list, matched case-insensitively on parameters and request-body properties, and (amendment "
                           "2026-11-11) the per-spec envelope list, matched in any location including responses",
            "author": "W-GURU new slots only; W-BIG author is null (no rule specified)",
            "brief_trims": {"description": DESC_MAX, "summary": 300, "parameter_description": PARAM_DESC_MAX},
        },
        "boilerplate": {"original": sorted(M.BOILERPLATE) + ["x-amz-* (prefix)"], **BIG_BOILERPLATE,
                        **{f"{k}_envelope": v for k, v in BIG_ENVELOPE.items()}},
        "inputs_sha256": {os.path.relpath(p, REPO): sha256_file(p) for p in inputs},
        "files": {},
    }
    draw_guru_existing(record)
    changed = draw_big(record)
    record["amendments"] = [{**AMENDMENTS[0], "changed_slots_count": {k: len(v) for k, v in changed.items()},
                             "changed_slots": changed}]
    if a.new_docs:
        draw_guru_new(record, a.new_docs, a.lock)
        record["guru_new_invocation"] = {"new_docs": [os.path.relpath(p, REPO) for p in a.new_docs],
                                         "lock": os.path.relpath(a.lock, REPO) if a.lock else None}
    with open(os.path.join(OUT, "draw_record.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(record, fh, indent=1, ensure_ascii=False, default=str)
        fh.write("\n")
    for f, v in record["files"].items():
        print(f, v["slots"], v["by_style"], v["by_kind"], v["by_author"], v["redraws"])


if __name__ == "__main__":
    main()
