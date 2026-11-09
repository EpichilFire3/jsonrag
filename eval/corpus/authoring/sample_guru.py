"""Stratified sample of 50 APIs-guru documents and seeded query targets.

Population: documents from guru_census.jsonl that parsed with ruamel.yaml (safe), are OpenAPI 3.x or
Swagger 2.0, have at least one operation, and are not marked info.x-preferred: false (one document per
API, so older versions of the same API are not sampled twice; ties broken by first path).
Strata: rank-based operation-count quartiles (sort by (operations, path), cut into 4 equal groups).
Draw: random.Random(SEED).sample over each quartile's sorted list; 13, 13, 12, 12.
Targets: per document, random.Random(f"{SEED}:{doc}") picks 10 slots (5 llm, 5 human), 2 field-level
slots, 1 two-operation slot (when the document has >= 2 operations).
"""
import json
import os
import random
import urllib.parse
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import CORPUS, load_doc, op_pointer, operations, ptr_escape  # noqa: E402

SEED = 20261109
TOOLS = os.path.dirname(os.path.abspath(__file__))
GURU = os.path.join(CORPUS, ".src", "guru")
OUT = os.path.join(CORPUS, "w-guru")
PER_Q = [13, 13, 12, 12]


def resolve(doc, node, seen=0):
    """Follow a local $ref chain; return (node, pointer-of-node or None)."""
    ptr = None
    while isinstance(node, dict) and isinstance(node.get("$ref"), str) and node["$ref"].startswith("#/") and seen < 10:
        ptr = urllib.parse.unquote(node["$ref"][1:])  # URI fragment: percent-decode before use as a pointer
        cur = doc
        for tok in ptr.split("/")[1:]:
            tok = tok.replace("~1", "/").replace("~0", "~")
            cur = cur[int(tok)] if isinstance(cur, list) else cur[tok]
        node, seen = cur, seen + 1
    return node, ptr


def schema_fields(doc, schema, base_ptr, where, out, depth=0):
    schema, p = resolve(doc, schema)
    if p:
        base_ptr = p
    if not isinstance(schema, dict) or depth > 1:
        return
    if schema.get("type") == "array" and isinstance(schema.get("items"), dict):
        return schema_fields(doc, schema["items"], base_ptr + "/items", where, out, depth)
    for key in ("allOf",):
        for i, sub in enumerate(schema.get(key) or []):
            schema_fields(doc, sub, f"{base_ptr}/{key}/{i}", where, out, depth)
    for name, prop in (schema.get("properties") or {}).items():
        if not isinstance(prop, dict):
            continue
        rp, _ = resolve(doc, prop)
        desc = (rp.get("description") if isinstance(rp, dict) else None) or prop.get("description") or ""
        typ = rp.get("type") if isinstance(rp, dict) else None
        enum = rp.get("enum") if isinstance(rp, dict) else None
        out.append({"pointer": f"{base_ptr}/properties/{ptr_escape(name)}", "name": name, "where": where,
                    "type": typ, "description": desc[:300], "enum": enum[:12] if isinstance(enum, list) else None})


def field_candidates(doc, method, path):
    """Parameters and request/response schema properties of one operation, as source pointers."""
    out = []
    op_ptr = op_pointer(method, path)
    item = doc["paths"][path]
    op = item[method.lower()]
    for scope_ptr, params in ((op_ptr, op.get("parameters")), ("/paths/" + ptr_escape(path), item.get("parameters"))):
        for i, prm in enumerate(params or []):
            rp, p = resolve(doc, prm)
            if not isinstance(rp, dict):
                continue
            ptr = p or f"{scope_ptr}/parameters/{i}"
            if rp.get("in") == "body":
                schema_fields(doc, rp.get("schema"), ptr + "/schema", "request body", out)
                continue
            sch = rp.get("schema") if isinstance(rp.get("schema"), dict) else rp
            sch, _ = resolve(doc, sch)
            out.append({"pointer": ptr, "name": rp.get("name"), "where": f"{rp.get('in')} parameter",
                        "type": sch.get("type") if isinstance(sch, dict) else None,
                        "description": (rp.get("description") or "")[:300],
                        "enum": (sch.get("enum") or [])[:12] if isinstance(sch, dict) and isinstance(sch.get("enum"), list) else None})
    rb, p = resolve(doc, op.get("requestBody"))
    if isinstance(rb, dict):
        base = p or op_ptr + "/requestBody"
        for ct, media in (rb.get("content") or {}).items():
            if isinstance(media, dict) and "schema" in media:
                schema_fields(doc, media["schema"], f"{base}/content/{ptr_escape(ct)}/schema", "request body", out)
                break
    for code, resp in (op.get("responses") or {}).items():
        if not str(code).startswith("2"):
            continue
        rr, p = resolve(doc, resp)
        if not isinstance(rr, dict):
            continue
        base = p or f"{op_ptr}/responses/{ptr_escape(str(code))}"
        if "schema" in rr:
            schema_fields(doc, rr["schema"], base + "/schema", f"response {code}", out)
        for ct, media in (rr.get("content") or {}).items():
            if isinstance(media, dict) and "schema" in media:
                schema_fields(doc, media["schema"], f"{base}/content/{ptr_escape(ct)}/schema", f"response {code}", out)
                break
        break
    seen, uniq = set(), []
    for f in out:
        if f["pointer"] not in seen and f["name"]:
            seen.add(f["pointer"])
            uniq.append(f)
    return uniq


BOILERPLATE = {"api-version", "subscriptionid", "resourcegroupname", "key", "access_token", "uploadtype",
               "upload_protocol", "fields", "callback", "alt", "prettyprint", "quotauser", "oauth_token",
               "$.xgafv", "action", "version"}


def is_boilerplate(field):
    """Transport, auth-signing and versioning parameters shared by every operation of a family."""
    if not field["where"].endswith("parameter"):
        return False
    n = str(field["name"]).lower()
    return n.startswith("x-amz-") or n in BOILERPLATE


def op_brief(doc, method, path):
    op = doc["paths"][path][method.lower()]
    params = []
    for prm in (op.get("parameters") or []) + (doc["paths"][path].get("parameters") or []):
        rp, _ = resolve(doc, prm)
        if isinstance(rp, dict) and rp.get("name"):
            params.append(f"{rp['name']}({rp.get('in')})")
    return {"op": [method, path], "operationId": op.get("operationId"), "summary": (op.get("summary") or "")[:200],
            "description": " ".join((op.get("description") or "").split())[:400], "tags": op.get("tags"),
            "params": params[:15]}


def make_slots(doc, name, ops, doc_no):
    """Seeded targets for one document's 10 query slots (method shared by the original draw and replacements)."""
    r = random.Random(f"{SEED}:{name}")
    styles = ["llm"] * 5 + ["human"] * 5
    r.shuffle(styles)
    slot_ids = list(range(10))
    field_slots = set(r.sample(slot_ids, 2))
    two_slot = r.choice([i for i in slot_ids if i not in field_slots]) if len(ops) >= 2 else None
    targets = r.sample(ops, 10) if len(ops) >= 10 else [r.choice(ops) for _ in range(10)]
    slots = []
    for i in range(10):
        m, p = targets[i]
        slot = {"id": f"guru-{doc_no:02d}-{i + 1:02d}", "doc": name, "style": styles[i],
                "kind": "op", "targets": [op_brief(doc, m, p)], "field": None}
        if i in field_slots:
            cands = field_candidates(doc, m, p)
            tries = 0
            while not cands and tries < 20:  # this op has no fields: redraw the op
                m, p = r.choice(ops)
                cands = field_candidates(doc, m, p)
                tries += 1
            if cands:
                first = r.choice(cands)
                # A boilerplate pick (transport/auth-signing/versioning) is redrawn with its own RNG.
                fr = random.Random(f"{SEED}:{name}:field:{i}")
                good = [first] if not is_boilerplate(first) else [c for c in cands if not is_boilerplate(c)]
                tries = 0
                while not good and tries < 50:
                    m, p = fr.choice(ops)
                    good = [c for c in field_candidates(doc, m, p) if not is_boilerplate(c)]
                    tries += 1
                if good:
                    slot["kind"] = "field"
                    slot["targets"] = [op_brief(doc, m, p)]
                    slot["field"] = fr.choice(good)
        if i == two_slot:
            tag = (doc["paths"][p][m.lower()].get("tags") or [None])[0]
            pool = [o for o in ops if o != (m, p) and (doc["paths"][o[1]][o[0].lower()].get("tags") or [None])[0] == tag]
            pool = pool or [o for o in ops if o != (m, p)]
            m2, p2 = r.choice(pool)
            slot["kind"] = "two-op"
            slot["targets"].append(op_brief(doc, m2, p2))
        slots.append(slot)
    return slots


def main():
    recs = [json.loads(line) for line in open(os.path.join(TOOLS, "guru_census.jsonl"))]
    pop, seen = [], set()
    for r in sorted(recs, key=lambda r: r["path"]):
        if not r["eligible"] or not r["operations"] or r.get("preferred") is False:
            continue
        key = (r.get("provider"), r.get("service"))
        if key in seen:
            continue
        seen.add(key)
        pop.append(r)
    pop.sort(key=lambda r: (r["operations"], r["path"]))
    n = len(pop)
    quart = [pop[i * n // 4:(i + 1) * n // 4] for i in range(4)]
    rng = random.Random(SEED)
    sample = []
    for qi, (group, k) in enumerate(zip(quart, PER_Q), 1):
        picks = rng.sample(sorted(group, key=lambda r: r["path"]), k)
        for r in sorted(picks, key=lambda r: r["path"]):
            sample.append({"quartile": qi, **r})
    strata = [{"quartile": i + 1, "docs": len(g), "min_ops": g[0]["operations"], "max_ops": g[-1]["operations"]}
              for i, g in enumerate(quart)]

    briefs, docs_meta = [], []
    for s in sample:
        name = s["path"][len("APIs/"):].replace("/", "__")
        shutil.copyfile(os.path.join(GURU, s["path"]), os.path.join(OUT, name))
        doc = load_doc(os.path.join(OUT, name))
        ops = operations(doc)
        assert len(ops) == s["operations"]
        slots = make_slots(doc, name, ops, len(docs_meta) + 1)
        info = doc.get("info") or {}
        docs_meta.append({"doc": name, "source_path": s["path"], "quartile": s["quartile"], "operations": len(ops),
                          "version": s["version"], "title": info.get("title"), "bytes": s["bytes"]})
        briefs.append({"doc": name, "title": info.get("title"),
                       "api_description": " ".join(str(info.get("description") or "").split())[:300], "slots": slots})

    json.dump({"seed": SEED, "population": n, "strata": strata, "per_quartile": PER_Q, "docs": docs_meta},
              open(os.path.join(OUT, "sample.json"), "w"), indent=1)
    with open(os.path.join(TOOLS, "guru_briefs.jsonl"), "w") as f:
        for b in briefs:
            f.write(json.dumps(b, ensure_ascii=False, default=str) + "\n")
    print(json.dumps(strata), n)
    for d in docs_meta:
        print(d["quartile"], d["operations"], d["doc"])


if __name__ == "__main__":
    main()
