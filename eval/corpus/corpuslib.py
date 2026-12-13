"""Shared helpers for fetch.py, build.py and verify.py. Reads fetched files as data; never executes them."""

import hashlib
import json
import os
import sys
from dataclasses import asdict, dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
CACHE = os.path.join(DATA, ".cache")
ANN = os.path.join(HERE, "annotations")
LOCK = os.path.join(HERE, "sources.lock.json")
SUMS = os.path.join(HERE, "SHA256SUMS")
WORKLOADS = ("w-rest", "w-soc", "w-big", "w-guru", "w-pm")
# Lock targets whose upstream, github.com/Brightspace/Postman-Collections, was deleted (checked 2026-12-13). No fetch can
# restore them, so a cache or a build without them says that, not "run fetch.py".
UPSTREAM_GONE = (
    "w-pm/Brightspace__Test-Data-Setup.postman_collection.json",
    "w-pm/Brightspace__Data-Hub.postman_collection.json",
    "w-pm/Brightspace__Notification-Settings.postman_collection.json",
)
HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")


@dataclass(frozen=True)
class LockEntry:
    """One sources.lock.json entry. Every key is a field, so LockEntry(**entry) rejects an unknown key."""

    workload: str
    target: str
    raw_url: str
    repo: str
    commit: str
    path: str
    licence: str
    holder: str
    licence_source: str
    sha256: str
    bytes: int
    transform: str
    commit_date: str | None = None
    inputs_to: list[str] = field(default_factory=list)
    fetch_only: bool = False
    note: str | None = None


@dataclass(frozen=True)
class Query:
    """One queries.jsonl row; field order is the key order written and checked."""

    id: str
    workload: str
    doc: str
    style: str
    query: str
    gold_ops: list[list[str]]
    gold_pointer: str | None


@dataclass(frozen=True)
class GoldEquiv:
    """One gold_equiv.jsonl row: per gold op, the other ops of the same doc that answer the query equally well."""

    id: str
    equiv: list[list[list[str]]]


# Workloads whose queries on a doc with more than EQUIV_MIN_OPS - 1 operations each carry one gold_equiv row.
EQUIV_WORKLOADS = ("w-guru", "w-big")
EQUIV_MIN_OPS = 11


@dataclass(frozen=True)
class CollectionStats:
    """Shape of one Postman collection; field order is the key order in w-pm/sources.json."""

    requests: int
    folders: int
    depth: int
    coll_vars: int
    folder_vars: int
    coll_auth: str | None
    folder_auth: int
    req_inherit_or_absent: int
    req_explicit_inherit: int
    req_noauth: int
    has_ids: int


def hash_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def list_data_files():
    """Every built data file, relative to data/ (cache and VALIDATION.json excluded)."""
    out = []
    for w in WORKLOADS:
        for d, _, fs in os.walk(os.path.join(DATA, w)):
            out += [os.path.relpath(os.path.join(d, f), DATA) for f in fs]
    return sorted(out)


def load_json(path, **open_kwargs):
    with open(path, **open_kwargs) as f:
        return json.load(f)


def dump_json(obj, path):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1)


def read_lines(path, **open_kwargs):
    with open(path, **open_kwargs) as f:
        return list(f)


def load_doc(path):
    with open(path, "rb") as f:
        raw = f.read()
    if path.endswith(".json"):
        return json.loads(raw)
    from ruamel.yaml import YAML

    return YAML(typ="safe").load(raw)


def detect_spec_version(doc):
    if not isinstance(doc, dict):
        return None
    if isinstance(doc.get("openapi"), str):
        return "openapi-" + doc["openapi"]
    if str(doc.get("swagger")) == "2.0":
        return "swagger-2.0"
    return None


def list_operations(doc):
    out = []
    paths = doc.get("paths") or {}
    if not isinstance(paths, dict):
        return out
    for p, item in paths.items():
        if isinstance(item, dict):
            out += [(m.upper(), p) for m in HTTP_METHODS if isinstance(item.get(m), dict)]
    return out


def find_schemas(doc):
    if "components" in doc:
        return (doc.get("components") or {}).get("schemas") or {}, "#/components/schemas/"
    return doc.get("definitions") or {}, "#/definitions/"


def _collect_refs(node, prefix, acc):
    if isinstance(node, dict):
        r = node.get("$ref")
        if isinstance(r, str) and r.startswith(prefix):
            acc.add(r[len(prefix) :].split("/")[0])
        for v in node.values():
            _collect_refs(v, prefix, acc)
    elif isinstance(node, list):
        for v in node:
            _collect_refs(v, prefix, acc)


def count_cyclic_schemas(doc):
    """Component schemas on a local $ref cycle (Tarjan SCC of size > 1, or a self-reference)."""
    schemas, prefix = find_schemas(doc)
    graph = {}
    for name, s in schemas.items():
        acc = set()
        _collect_refs(s, prefix, acc)
        graph[name] = {a.replace("~1", "/").replace("~0", "~") for a in acc} & set(schemas)
    index, low, stack, on, out, counter = {}, {}, [], set(), set(), [0]
    # visit() recurses once per schema on a DFS path, so the worst case is the schema count, and Stripe's 1,538 is
    # over the default limit of 1,000. The deepest path measured on the pinned w-big specs is 24 (Stripe).
    sys.setrecursionlimit(max(sys.getrecursionlimit(), len(graph) + 100))

    def visit(v):
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in graph[v]:
            if w not in index:
                visit(w)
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
            visit(v)
    return len(out)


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


def _measure_depth(items, d=0):
    m = d
    for it in items or []:
        if _is_folder(it):
            m = max(m, _measure_depth(it["item"], d + 1))
    return m


def _iter_folders(items):
    for it in items or []:
        if _is_folder(it):
            yield it
            yield from _iter_folders(it["item"])


def get_request_auth(it):
    r = it.get("request")
    return r.get("auth") if isinstance(r, dict) else None


def resolve_auth(it, chain, coll):
    """Request auth if set and not 'inherit'; else nearest ancestor folder auth set and not 'inherit'; else the
    collection auth; else 'noauth'. An explicit 'noauth' is a set value and stops inheritance."""
    a = get_request_auth(it)
    if isinstance(a, dict) and a.get("type") and a["type"] != "inherit":
        return a["type"], "request"
    for depth in range(len(chain) - 1, -1, -1):
        fa = chain[depth].get("auth")
        if isinstance(fa, dict) and fa.get("type") and fa["type"] != "inherit":
            return fa["type"], f"folder:{'/'.join(f.get('name', '') for f in chain[: depth + 1])}"
    ca = coll.get("auth")
    if isinstance(ca, dict) and ca.get("type") and ca["type"] != "inherit":
        return ca["type"], "collection"
    return "noauth", "default"


def derive_gold_key(it, path):
    """Item id if present, else folder path + name joined by '/', each segment escaped ~ -> ~0, / -> ~1."""
    if it.get("id"):
        return it["id"]
    return "/".join(s.replace("~", "~0").replace("/", "~1") for s in list(path) + [it.get("name", "")])


def measure_collection(c) -> CollectionStats:
    reqs = list(walk(c.get("item")))
    fl = list(_iter_folders(c.get("item")))
    inherit = sum(
        1 for it, _, _ in reqs if get_request_auth(it) is None or (get_request_auth(it) or {}).get("type") == "inherit"
    )
    return CollectionStats(
        requests=len(reqs),
        folders=len(fl),
        depth=_measure_depth(c.get("item")),
        coll_vars=len(c.get("variable") or []),
        folder_vars=sum(len(f.get("variable") or []) for f in fl),
        coll_auth=(c.get("auth") or {}).get("type"),
        folder_auth=sum(1 for f in fl if (f.get("auth") or {}).get("type")),
        req_inherit_or_absent=inherit,
        req_explicit_inherit=sum(1 for it, _, _ in reqs if (get_request_auth(it) or {}).get("type") == "inherit"),
        req_noauth=sum(1 for it, _, _ in reqs if (get_request_auth(it) or {}).get("type") == "noauth"),
        has_ids=sum(1 for it, _, _ in reqs if it.get("id")),
    )


def write_jsonl(path, rows: list[Query]):
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in rows)
