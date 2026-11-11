"""Shared helpers for building and validating the corpus. Reads data, never executes it."""
import hashlib
import json
import os

from ruamel.yaml import YAML

HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
CORPUS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_doc(path):
    """Parse JSON with json, YAML with ruamel.yaml typ='safe'."""
    with open(path, "rb") as f:
        raw = f.read()
    if path.endswith(".json"):
        return json.loads(raw)
    y = YAML(typ="safe")
    return y.load(raw)


def spec_version(doc):
    if not isinstance(doc, dict):
        return None
    if isinstance(doc.get("openapi"), str):
        return "openapi-" + doc["openapi"]
    if str(doc.get("swagger")) == "2.0":
        return "swagger-2.0"
    return None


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


def component_schema_count(doc):
    if "components" in doc:
        return len((doc.get("components") or {}).get("schemas") or {})
    return len(doc.get("definitions") or {})


def ptr_escape(token):
    return token.replace("~", "~0").replace("/", "~1")


def op_pointer(method, path):
    return "/paths/" + ptr_escape(path) + "/" + method.lower()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_jsonl(path, rows):
    keys = ["id", "workload", "doc", "style", "query", "gold_ops", "gold_pointer"]
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: r[k] for k in keys}, ensure_ascii=False) + "\n")
