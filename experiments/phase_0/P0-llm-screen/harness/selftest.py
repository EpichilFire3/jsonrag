"""Harness correctness checks, run before any LLM call and at the end.

1. Renders: for every task and every render, the text round-trips to the policy's data; inline-stub leaves no
   local $ref and every $circular pointer resolves; the stub-pretty render is within the 6,000-token limit.
2. Grader, positive: a synthetic request built from the operation schema (gold method and path, every path
   placeholder, every required parameter, a minimal body satisfying the schema) grades valid on every task.
3. Grader, negative: the same request with a wrong path, with a required non-path parameter or the required
   body removed, and as unparseable text, each grades invalid.
Exit code 0 only if every check passes. Prints one line per failure.
"""
import copy
import json
import os
import re
import sys

from common import SUB, deref_shallow, is_swagger2, load_doc, ntok, operation_unit, ptr_get
from grade import _pick_media, grade
from render import RENDERS, inline_stub, leftover_refs, render, roundtrip_ok


def synth(doc, schema, depth=0, stack=()):
    """A minimal instance of an OpenAPI schema (required properties only)."""
    if depth > 30 or not isinstance(schema, dict):
        return "x"
    if "$ref" in schema:
        ref = schema["$ref"]
        if ref in stack:
            return None
        return synth(doc, ptr_get(doc, ref), depth + 1, stack + (ref,))
    if "enum" in schema and schema["enum"]:
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    if "example" in schema and not isinstance(schema["example"], (dict, list)) and schema.get("type") not in (
            "object", "array"):
        ex = schema["example"]
        t = schema.get("type")
        if (t == "string" and isinstance(ex, str)) or (t == "integer" and isinstance(ex, int)) or (
                t == "number" and isinstance(ex, (int, float))) or (t == "boolean" and isinstance(ex, bool)):
            return ex
    if "allOf" in schema:
        out = {}
        for s in schema["allOf"]:
            v = synth(doc, s, depth + 1, stack)
            if isinstance(v, dict):
                out.update(v)
            elif v is not None and not (isinstance(s, dict) and set(s) <= {"description", "title", "example"}):
                return v
        rest = {k: v for k, v in schema.items() if k != "allOf"}
        if rest.get("properties") or rest.get("required"):
            v = synth(doc, rest, depth + 1, stack)
            if isinstance(v, dict):
                out.update(v)
        return out
    for k in ("oneOf", "anyOf"):
        if k in schema and schema[k]:
            return synth(doc, schema[k][0], depth + 1, stack)
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), "string")
    if t == "object" or (t is None and ("properties" in schema or "required" in schema)):
        props = schema.get("properties") or {}
        out = {}
        for r in schema.get("required") or []:
            ps = props.get(r, {})
            try:
                rs = deref_shallow(doc, ps)
            except KeyError:
                rs = ps
            if isinstance(rs, dict) and rs.get("readOnly"):
                continue
            out[r] = synth(doc, ps, depth + 1, stack)
        mp = schema.get("minProperties") or 0
        for name, ps in props.items():
            if len(out) >= mp:
                break
            out.setdefault(name, synth(doc, ps, depth + 1, stack))
        return out
    if t == "array":
        n = max(schema.get("minItems") or 0, 1)
        return [synth(doc, schema.get("items", {}), depth + 1, stack) for _ in range(n)]
    if t == "integer":
        return max(int(schema.get("minimum", 1) or 1), 1) if schema.get("minimum") is not None else 1
    if t == "number":
        return float(schema.get("minimum", 1) or 1)
    if t == "boolean":
        return True
    if t == "file":
        return "x"
    if schema.get("pattern"):
        import exrex  # selftest only: a string matching the pattern
        for _ in range(20):
            cand = exrex.getone(schema["pattern"], limit=8)
            if re.search(schema["pattern"], cand) and len(cand) >= (schema.get("minLength") or 0):
                return cand
    fmt = schema.get("format")
    s = {"date-time": "2026-01-01T00:00:00Z", "date": "2026-01-01", "uuid": "00000000-0000-4000-8000-000000000000",
         "email": "a@example.com", "uri": "https://example.com", "url": "https://example.com"}.get(fmt, "x")
    n = schema.get("minLength") or 0
    return s + "x" * max(0, n - len(s))


def param_schema(p, sw):
    if sw:
        return {k: v for k, v in p.items() if k not in ("name", "in", "required", "description")}
    if "schema" in p:
        return p["schema"]
    for mt in (p.get("content") or {}).values():
        return mt.get("schema", {})
    return {}


def build_request(doc, unit, gold):
    sw = is_swagger2(doc)
    req = {"method": gold[0], "path": gold[1], "path_params": {}, "query": {}, "headers": {}, "body": None}
    params = [deref_shallow(doc, p) for p in unit.get("parameters") or []]
    byname = {(p.get("in"), p.get("name")): p for p in params}
    for ph in re.findall(r"{([^}]+)}", gold[1]):
        p = byname.get(("path", ph))
        req["path_params"][ph] = synth(doc, param_schema(p, sw)) if p else "x"
    form = {}
    for p in params:
        where = p.get("in")
        if where == "body":
            req["body"] = synth(doc, p.get("schema", {}))
        elif where == "formData":
            if p.get("required"):
                form[p["name"]] = synth(doc, param_schema(p, sw))
        elif where in ("query", "header", "cookie") and p.get("required"):
            key = {"query": "query", "header": "headers", "cookie": "cookies"}[where]
            req.setdefault(key, {})[p["name"]] = synth(doc, param_schema(p, sw))
    if form:
        req["body"] = form
    if not sw and unit.get("requestBody") is not None:
        rb = deref_shallow(doc, unit["requestBody"])
        _, schema = _pick_media(rb.get("content"))
        req["body"] = synth(doc, schema) if schema is not None else "x"
    return req


def main():
    tasks = json.load(open(os.path.join(SUB, "harness", "tasks.json")))["tasks"]
    fails, checks = [], 0
    for t in tasks:
        doc = load_doc(t["doc"])
        unit = operation_unit(doc, *t["gold_op"])
        for r in RENDERS:
            text = render(doc, unit, r)
            checks += 1
            if not roundtrip_ok(doc, unit, r, text):
                fails.append(f"{t['id']} {r}: round-trip failed")
            if r == "stub-pretty" and ntok(text) > 6000:
                fails.append(f"{t['id']}: stub-pretty over 6000 tokens")
        refs, circ = leftover_refs(inline_stub(doc, unit))
        checks += 1
        if refs:
            fails.append(f"{t['id']}: inline-stub left {len(refs)} $ref")
        for c in circ:
            try:
                ptr_get(doc, c)
            except (KeyError, IndexError, ValueError):
                fails.append(f"{t['id']}: $circular {c} does not resolve")
        good = build_request(doc, unit, t["gold_op"])
        ok, why = grade(t["doc"], unit, t["gold_op"], json.dumps(good))
        checks += 1
        if not ok:
            fails.append(f"{t['id']} positive: graded invalid: {why}")
        fenced = "```json\n" + json.dumps(good, indent=2) + "\n```"
        ok, why = grade(t["doc"], unit, t["gold_op"], fenced)
        checks += 1
        if not ok:
            fails.append(f"{t['id']} positive (fenced): graded invalid: {why}")
        bad = dict(good, path=good["path"] + "/x")
        checks += 1
        if grade(t["doc"], unit, t["gold_op"], json.dumps(bad))[0]:
            fails.append(f"{t['id']} negative wrong-path graded valid")
        checks += 1
        if grade(t["doc"], unit, t["gold_op"], "Here is the request: " + json.dumps(good))[0]:
            fails.append(f"{t['id']} negative unparseable graded valid")
        # drop a required non-path param, else the body when it is required
        dropped = None
        for key in ("query", "headers", "cookies"):
            if good.get(key):
                dropped = copy.deepcopy(good)
                dropped[key].pop(next(iter(dropped[key])))
                break
        if dropped is None:
            sw = is_swagger2(doc)
            params = [deref_shallow(doc, p) for p in unit.get("parameters") or []]
            body_req = any(p.get("in") == "body" and p.get("required") for p in params) or any(
                p.get("in") == "formData" and p.get("required") for p in params)
            if not sw and unit.get("requestBody") is not None:
                body_req = bool(deref_shallow(doc, unit["requestBody"]).get("required"))
            if body_req:
                dropped = dict(good, body=None)
        if dropped is not None:
            checks += 1
            if grade(t["doc"], unit, t["gold_op"], json.dumps(dropped))[0]:
                fails.append(f"{t['id']} negative missing-required graded valid")
    for f in fails:
        print("FAIL", f)
    print(f"selftest: {checks} checks, {len(fails)} failures")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
