"""Postman Collection v2.1 helpers: walk items, features, effective auth."""
import json


def is_v21(c):
    s = ((c.get("info") or {}).get("schema") or "") if isinstance(c, dict) else ""
    return "v2.1" in s


def is_folder(it):
    return isinstance(it, dict) and isinstance(it.get("item"), list)


def walk(items, path=(), folder_chain=()):
    """Yield (item, folder_path_names, folder_chain_objects, index_path) for every request."""
    for i, it in enumerate(items or []):
        if not isinstance(it, dict):
            continue
        if is_folder(it):
            yield from walk(it["item"], path + (it.get("name", ""),), folder_chain + (it,))
        elif "request" in it:
            yield it, path, folder_chain


def max_depth(items, d=0):
    m = d
    for it in items or []:
        if is_folder(it):
            m = max(m, max_depth(it["item"], d + 1))
    return m


def folders(items):
    for it in items or []:
        if is_folder(it):
            yield it
            yield from folders(it["item"])


def request_auth(it):
    r = it.get("request")
    if isinstance(r, dict):
        return r.get("auth")
    return None  # request given as a URL string has no auth


def effective_auth(it, chain, coll):
    """Postman rule: request auth if set and not 'inherit'; else nearest ancestor folder auth
    that is set and not 'inherit'; else collection auth; else 'noauth'. A 'noauth' found on the
    way is a set value and stops the search."""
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


def features(c):
    reqs = list(walk(c.get("item")))
    fl = list(folders(c.get("item")))
    inherit = sum(1 for it, _, _ in reqs if request_auth(it) is None or (request_auth(it) or {}).get("type") == "inherit")
    return {
        "requests": len(reqs),
        "folders": len(fl),
        "depth": max_depth(c.get("item")),
        "coll_vars": len(c.get("variable") or []),
        "folder_vars": sum(len(f.get("variable") or []) for f in fl),
        "coll_auth": (c.get("auth") or {}).get("type"),
        "folder_auth": sum(1 for f in fl if (f.get("auth") or {}).get("type")),
        "req_inherit_or_absent": inherit,
        "req_explicit_inherit": sum(1 for it, _, _ in reqs if (request_auth(it) or {}).get("type") == "inherit"),
        "req_noauth": sum(1 for it, _, _ in reqs if (request_auth(it) or {}).get("type") == "noauth"),
        "has_ids": sum(1 for it, _, _ in reqs if it.get("id")),
    }
