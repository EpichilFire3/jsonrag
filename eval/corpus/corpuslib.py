"""Shared helpers for fetch.py, build.py and verify.py. Reads fetched files as data; never executes them."""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
CACHE = os.path.join(DATA, ".cache")
ANN = os.path.join(HERE, "annotations")
LOCK = os.path.join(HERE, "sources.lock.json")
SUMS = os.path.join(HERE, "SHA256SUMS")
WORKLOADS = ("w-rest", "w-soc", "w-big", "w-guru", "w-pm")
HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
QUERY_KEYS = ["id", "workload", "doc", "style", "query", "gold_ops", "gold_pointer"]


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_lock():
    return json.load(open(LOCK, encoding="utf-8"))["entries"]


def data_files():
    """Every built data file, relative to data/ (cache and VALIDATION.json excluded)."""
    out = []
    for w in WORKLOADS:
        for d, _, fs in os.walk(os.path.join(DATA, w)):
            out += [os.path.relpath(os.path.join(d, f), DATA) for f in fs]
    return sorted(out)


# ---- OpenAPI -------------------------------------------------------------------------------------------------

def load_doc(path):
    """Parse JSON with json, YAML with ruamel.yaml typ='safe'."""
    with open(path, "rb") as f:
        raw = f.read()
    if path.endswith(".json"):
        return json.loads(raw)
    from ruamel.yaml import YAML
    return YAML(typ="safe").load(raw)


def spec_version(doc):
    if not isinstance(doc, dict):
        return None
    if isinstance(doc.get("openapi"), str):
        return "openapi-" + doc["openapi"]
    if str(doc.get("swagger")) == "2.0":
        return "swagger-2.0"
    return None


def operations(doc):
    out = []
    paths = doc.get("paths") or {}
    if not isinstance(paths, dict):
        return out
    for p, item in paths.items():
        if isinstance(item, dict):
            out += [(m.upper(), p) for m in HTTP_METHODS if isinstance(item.get(m), dict)]
    return out


def component_schema_count(doc):
    if "components" in doc:
        return len((doc.get("components") or {}).get("schemas") or {})
    return len(doc.get("definitions") or {})


def ptr_escape(token):
    return token.replace("~", "~0").replace("/", "~1")


def _schema_refs(node, prefix, acc):
    if isinstance(node, dict):
        r = node.get("$ref")
        if isinstance(r, str) and r.startswith(prefix):
            acc.add(r[len(prefix):].split("/")[0])
        for v in node.values():
            _schema_refs(v, prefix, acc)
    elif isinstance(node, list):
        for v in node:
            _schema_refs(v, prefix, acc)


def cyclic_schemas(doc):
    """Component schemas on a local $ref cycle (Tarjan SCC of size > 1, or a self-reference)."""
    if "components" in doc:
        schemas, prefix = (doc.get("components") or {}).get("schemas") or {}, "#/components/schemas/"
    else:
        schemas, prefix = doc.get("definitions") or {}, "#/definitions/"
    graph = {}
    for name, s in schemas.items():
        acc = set()
        _schema_refs(s, prefix, acc)
        graph[name] = {a.replace("~1", "/").replace("~0", "~") for a in acc} & set(schemas)
    index, low, stack, on, out, counter = {}, {}, [], set(), set(), [0]
    sys.setrecursionlimit(100000)

    def strong(v):
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in graph[v]:
            if w not in index:
                strong(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1 or v in graph[v]:
                out.update(comp)

    for v in graph:
        if v not in index:
            strong(v)
    return len(out)


# ---- Postman -------------------------------------------------------------------------------------------------

def is_v21(c):
    return isinstance(c, dict) and "v2.1" in ((c.get("info") or {}).get("schema") or "")


def _is_folder(it):
    return isinstance(it, dict) and isinstance(it.get("item"), list)


def walk(items, path=(), chain=()):
    """Yield (request item, folder names, folder objects) for every request, depth first."""
    for it in items or []:
        if not isinstance(it, dict):
            continue
        if _is_folder(it):
            yield from walk(it["item"], path + (it.get("name", ""),), chain + (it,))
        elif "request" in it:
            yield it, path, chain


def _max_depth(items, d=0):
    m = d
    for it in items or []:
        if _is_folder(it):
            m = max(m, _max_depth(it["item"], d + 1))
    return m


def _folders(items):
    for it in items or []:
        if _is_folder(it):
            yield it
            yield from _folders(it["item"])


def request_auth(it):
    r = it.get("request")
    return r.get("auth") if isinstance(r, dict) else None


def effective_auth(it, chain, coll):
    """Request auth if set and not 'inherit'; else nearest ancestor folder auth set and not 'inherit'; else the
    collection auth; else 'noauth'. An explicit 'noauth' is a set value and stops inheritance."""
    a = request_auth(it)
    if isinstance(a, dict) and a.get("type") and a["type"] != "inherit":
        return a["type"], "request"
    for depth in range(len(chain) - 1, -1, -1):
        fa = chain[depth].get("auth")
        if isinstance(fa, dict) and fa.get("type") and fa["type"] != "inherit":
            return fa["type"], f"folder:{'/'.join(f.get('name', '') for f in chain[:depth + 1])}"
    ca = coll.get("auth")
    if isinstance(ca, dict) and ca.get("type") and ca["type"] != "inherit":
        return ca["type"], "collection"
    return "noauth", "default"


def gold_key(it, path):
    """Item id if present, else folder path + name joined by '/', each segment escaped ~ -> ~0, / -> ~1."""
    if it.get("id"):
        return it["id"]
    return "/".join(ptr_escape(s) for s in list(path) + [it.get("name", "")])


def pm_features(c):
    reqs = list(walk(c.get("item")))
    fl = list(_folders(c.get("item")))
    inherit = sum(1 for it, _, _ in reqs if request_auth(it) is None or (request_auth(it) or {}).get("type") == "inherit")
    return {
        "requests": len(reqs), "folders": len(fl), "depth": _max_depth(c.get("item")),
        "coll_vars": len(c.get("variable") or []), "folder_vars": sum(len(f.get("variable") or []) for f in fl),
        "coll_auth": (c.get("auth") or {}).get("type"),
        "folder_auth": sum(1 for f in fl if (f.get("auth") or {}).get("type")),
        "req_inherit_or_absent": inherit,
        "req_explicit_inherit": sum(1 for it, _, _ in reqs if (request_auth(it) or {}).get("type") == "inherit"),
        "req_noauth": sum(1 for it, _, _ in reqs if (request_auth(it) or {}).get("type") == "noauth"),
        "has_ids": sum(1 for it, _, _ in reqs if it.get("id")),
    }


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: r[k] for k in QUERY_KEYS}, ensure_ascii=False) + "\n")
