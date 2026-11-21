"""Deterministic grader: does the planned request validate against the source operation?

A response is valid when all of these hold:
  1. parse      the reply is one JSON object (a single surrounding Markdown code fence is stripped; nothing
                else is repaired; an unparseable reply is invalid and never retried);
  2. operation  method equals the gold method (case-insensitive) and path equals the gold path template;
  3. params     every path placeholder has a value in path_params; every required query, header and cookie
                parameter is present (header names case-insensitive); every declared parameter that is
                present validates against its schema after string-to-type coercion (values travel as strings
                on the wire); undeclared extra parameters are ignored;
  4. body       a required body (OAS3 requestBody.required, Swagger 2.0 body parameter required, required
                formData parameters) is present and non-null; a present body validates against the declared
                schema of the JSON media type (OAS3: application/json, then any +json or */*, then a form type),
                Swagger 2.0 body parameter schema, or the formData parameters as an object.
Schemas are validated with jsonschema (Draft 4 for Swagger 2.0 and OAS 3.0, Draft 2020-12 for OAS 3.1) against
the whole source document, after these OpenAPI-to-JSON-Schema conversions: nullable / x-nullable -> null
allowed; readOnly properties are not required in a request; Swagger 'type: file' accepts anything. Formats
are not asserted.
"""
import copy
import functools
import json
import re

import jsonschema
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4, DRAFT202012

from common import deref_shallow, is_swagger2, load_doc, ptr_get

URN = "urn:doc"
PARAM_KEYS = {"path": "path_params", "query": "query", "header": "headers", "cookie": "cookies"}
SW_SCHEMA_KEYS = {"type", "format", "items", "enum", "minimum", "maximum", "exclusiveMinimum",
                  "exclusiveMaximum", "minLength", "maxLength", "pattern", "minItems", "maxItems",
                  "uniqueItems", "multipleOf", "default"}


def parse(text):
    if not isinstance(text, str):
        return None
    t = text.strip()
    m = re.match(r"^```[A-Za-z0-9_-]*\s*\n(.*)\n```$", t, re.S)
    if m:
        t = m.group(1).strip()
    try:
        v = json.loads(t)
    except (ValueError, RecursionError):
        return None
    return v if isinstance(v, dict) else None


def _convert(node, doc):
    """OpenAPI schema dialect -> JSON Schema, applied to a deep copy of the whole document."""
    if isinstance(node, dict):
        out = {k: _convert(v, doc) for k, v in node.items()}
        if out.get("type") == "file":
            out.pop("type")
        if out.get("nullable") is True or out.get("x-nullable") is True:
            t = out.get("type")
            if isinstance(t, str):
                out["type"] = [t, "null"]
            if "enum" in out and None not in out["enum"]:
                out["enum"] = list(out["enum"]) + [None]
            if not t and any(k in out for k in ("allOf", "oneOf", "anyOf", "$ref")):
                out = {"anyOf": [{k: v for k, v in out.items() if k not in ("nullable", "x-nullable")},
                                 {"type": "null"}]}
        props = out.get("properties")
        req = out.get("required")
        if isinstance(props, dict) and isinstance(req, list):
            keep = []
            for r in req:
                ps = props.get(r)
                try:
                    ps = deref_shallow(doc, ps) if isinstance(ps, dict) else ps
                except (KeyError, IndexError, ValueError):
                    pass
                if not (isinstance(ps, dict) and ps.get("readOnly") is True):
                    keep.append(r)
            out["required"] = keep
        return out
    if isinstance(node, list):
        return [_convert(v, doc) for v in node]
    return node


@functools.lru_cache(maxsize=None)
def _prepared(name):
    doc = load_doc(name)
    conv = _convert(json.loads(json.dumps(doc, default=str)), doc)
    v31 = str(doc.get("openapi", "")).startswith("3.1")
    spec = DRAFT202012 if v31 else DRAFT4
    cls = jsonschema.Draft202012Validator if v31 else jsonschema.Draft4Validator
    registry = Registry().with_resource(URN, Resource.from_contents(conv, default_specification=spec))
    return conv, cls, registry


def _rebase(node):
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k == "$ref" and isinstance(v, str) and v.startswith("#"):
                out[k] = URN + v
            else:
                out[k] = _rebase(v)
        return out
    if isinstance(node, list):
        return [_rebase(v) for v in node]
    return node


def validate(name, schema, value):
    """Return None if value validates against schema (a node of the prepared doc), else a short error."""
    conv, cls, registry = _prepared(name)
    s = _rebase(_convert(json.loads(json.dumps(schema, default=str)), conv))
    try:
        err = jsonschema.exceptions.best_match(cls(s, registry=registry).iter_errors(value))
    except (jsonschema.exceptions._WrappedReferencingError, RecursionError) as e:  # noqa: SLF001
        return f"grader-error {type(e).__name__}"
    if err is None:
        return None
    return f"{'/'.join(str(p) for p in err.absolute_path)}: {err.message[:120]}"


def _schema_type(schema, doc):
    try:
        s = deref_shallow(doc, schema) if isinstance(schema, dict) else schema
    except (KeyError, IndexError, ValueError):
        return None, None
    if not isinstance(s, dict):
        return None, None
    t = s.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), None)
    return t, s


def _coerce(value, schema, doc):
    t, s = _schema_type(schema, doc)
    if isinstance(value, str):
        if t == "integer" and re.fullmatch(r"-?\d+", value.strip()):
            return int(value)
        if t == "number":
            try:
                return float(value) if not re.fullmatch(r"-?\d+", value.strip()) else int(value)
            except ValueError:
                return value
        if t == "boolean" and value.lower() in ("true", "false"):
            return value.lower() == "true"
        if t == "array":
            items = s.get("items", {})
            return [_coerce(x.strip(), items, doc) for x in value.split(",")] if value else []
    if isinstance(value, list) and t == "array":
        items = s.get("items", {})
        return [_coerce(x, items, doc) for x in value]
    return value


def _param_schema(p, swagger2):
    if swagger2:
        return {k: v for k, v in p.items() if k in SW_SCHEMA_KEYS}
    if "schema" in p:
        return p["schema"]
    content = p.get("content") or {}
    for mt in content.values():
        if isinstance(mt, dict) and "schema" in mt:
            return mt["schema"]
    return {}


def _lookup(d, name, ci):
    if not isinstance(d, dict):
        return False, None
    if name in d:
        return True, d[name]
    if ci:
        for k, v in d.items():
            if isinstance(k, str) and k.lower() == name.lower():
                return True, v
    return False, None


def _pick_media(content):
    if not isinstance(content, dict) or not content:
        return None, None
    keys = list(content)
    order = ([k for k in keys if k.split(";")[0].strip().lower() == "application/json"]
             + [k for k in keys if "+json" in k.lower() or k.strip() == "*/*"]
             + [k for k in keys if "form" in k.lower()]
             + [k for k in keys if "json" in k.lower()])
    for k in order:
        mt = content[k]
        if isinstance(mt, dict):
            return k, mt.get("schema")
    return keys[0], None


def grade(doc_name, unit, gold, text):
    """Return (valid: bool, reason: str). unit is the pointers-policy operation unit."""
    doc = load_doc(doc_name)
    sw = is_swagger2(doc)
    req = parse(text)
    if req is None:
        return False, "unparseable"
    gm, gp = gold
    if str(req.get("method", "")).upper() != gm.upper() or req.get("path") != gp:
        return False, f"wrong-operation {str(req.get('method'))[:10]} {str(req.get('path'))[:80]}"
    params = []
    for p in unit.get("parameters") or []:
        try:
            r = deref_shallow(doc, p)
        except (KeyError, IndexError, ValueError):
            continue
        if isinstance(r, dict):
            params.append(r)
    declared_path = {p.get("name") for p in params if p.get("in") == "path"}
    for ph in re.findall(r"{([^}]+)}", gp):
        found, val = _lookup(req.get("path_params"), ph, False)
        if not found or val is None or val == "":
            return False, f"missing-param path:{ph}"
        if ph not in declared_path:
            continue
    form_fields, form_required = {}, []
    for p in params:
        where, name = p.get("in"), p.get("name")
        if where == "formData":
            form_fields[name] = p
            if p.get("required"):
                form_required.append(name)
            continue
        if where == "body" or where not in PARAM_KEYS:
            continue
        found, val = _lookup(req.get(PARAM_KEYS[where]), name, where == "header")
        if not found or val is None:
            if p.get("required") or where == "path":
                return False, f"missing-param {where}:{name}"
            continue
        schema = _param_schema(p, sw)
        err = validate(doc_name, schema, _coerce(val, schema, doc))
        if err:
            return False, f"invalid-param {where}:{name} {err}"
    body = req.get("body")
    if sw:
        bp = next((p for p in params if p.get("in") == "body"), None)
        if bp is not None:
            if body is None:
                return (False, "missing-body") if bp.get("required") else (True, "ok")
            err = validate(doc_name, bp.get("schema", {}), body)
            if err:
                return False, f"invalid-body {err}"
        elif form_fields:
            if form_required and not isinstance(body, dict):
                return False, "missing-body formData"
            for name in form_required:
                if name not in body or body[name] is None:
                    return False, f"missing-body-field {name}"
            if isinstance(body, dict):
                for name, val in body.items():
                    if name in form_fields:
                        schema = _param_schema(form_fields[name], True)
                        err = validate(doc_name, schema, _coerce(val, schema, doc))
                        if err:
                            return False, f"invalid-body-field {name} {err}"
        return True, "ok"
    rb = unit.get("requestBody")
    if rb is None:
        return True, "ok"
    try:
        rb = deref_shallow(doc, rb)
    except (KeyError, IndexError, ValueError):
        return True, "ok"
    if body is None:
        return (False, "missing-body") if rb.get("required") else (True, "ok")
    mt, schema = _pick_media(rb.get("content"))
    if schema is None:
        return True, "ok"
    err = validate(doc_name, schema, body)
    if err:
        return False, f"invalid-body {err}"
    return True, "ok"
