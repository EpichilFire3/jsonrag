# /// script
# requires-python = ">=3.10"
# dependencies = ["ruamel.yaml==0.19.1", "ruamel.yaml.clib==0.2.15"]
# ///
"""The original W-GURU target-draw method, copied verbatim from commit 8fe3b89.

Source: eval/corpus/authoring/lib.py (load_doc, operations, ptr_escape, op_pointer) and
eval/corpus/authoring/sample_guru.py (resolve .. make_slots). Function bodies are unchanged byte for byte;
only the imports and the module docstring differ. draw.py imports this module and extends the method.
Reads data, never executes it.
"""
import json
import random
import urllib.parse

from ruamel.yaml import YAML

HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
SEED = 20261109

def load_doc(path):
    """Parse JSON with json, YAML with ruamel.yaml typ='safe'."""
    with open(path, "rb") as f:
        raw = f.read()
    if path.endswith(".json"):
        return json.loads(raw)
    y = YAML(typ="safe")
    return y.load(raw)


def operations(doc):
    """List of (METHOD, path-template) as they appear in the spec."""
    out = []
    paths = doc.get("paths") or {}
    if not isinstance(paths, dict):
        return out
    for p, item in paths.items():
        if not isinstance(item, dict):
            continue
        for m in HTTP_METHODS:
            if isinstance(item.get(m), dict):
                out.append((m.upper(), p))
    return out


def ptr_escape(token):
    return token.replace("~", "~0").replace("/", "~1")


def op_pointer(method, path):
    return "/paths/" + ptr_escape(path) + "/" + method.lower()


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
