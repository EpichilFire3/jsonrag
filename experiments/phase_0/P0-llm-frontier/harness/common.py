"""Shared paths, corpus access and token counting for the P0-llm-screen harness.

The main repo is read-only: corpus files are read from eval/corpus/data and corpuslib is imported from there.
Everything this harness writes goes under the subrepo.
"""
import copy
import functools
import hashlib
import json
import os
import sys
from urllib.parse import unquote

SUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.abspath(os.path.join(SUB, "..", ".."))
CORPUS = os.path.join(MAIN, "eval", "corpus")
GURU = os.path.join(CORPUS, "data", "w-guru")
KEYS = "/home/sahil/.config/jsonrag/keys.env"
WORK = os.path.join(SUB, "work")          # gitignored: renders, raw responses, cache
CACHE = os.path.join(WORK, "cache")
SEED = 20261109

sys.path.insert(0, CORPUS)
import corpuslib  # noqa: E402  (read-only import from the main repo)

HTTP_METHODS = corpuslib.HTTP_METHODS


def read_key(name):
    """Return one key's value from keys.env without touching os.environ or printing it."""
    with open(KEYS, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith(name + "="):
                v = line.split("=", 1)[1].strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                    v = v[1:-1]
                return v or None
    return None


@functools.lru_cache(maxsize=None)
def load_doc(name):
    return corpuslib.load_doc(os.path.join(GURU, name))


def queries():
    with open(os.path.join(GURU, "queries.jsonl"), encoding="utf-8") as f:
        return [json.loads(line) for line in f]


@functools.lru_cache(maxsize=1)
def encoder():
    import tiktoken
    return tiktoken.get_encoding("o200k_base")


def ntok(text):
    return len(encoder().encode(text, disallowed_special=()))


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ptr_get(doc, ref):
    """Resolve a local '#/...' JSON pointer (URI fragment form, percent-decoded per RFC 6901 section 6);
    raise KeyError if it does not resolve."""
    if not ref.startswith("#"):
        raise KeyError(ref)
    node = doc
    for tok in ref[1:].split("/")[1:] if ref != "#" else []:
        tok = unquote(tok).replace("~1", "/").replace("~0", "~")
        if isinstance(node, list):
            node = node[int(tok)]
        else:
            node = node[tok]
    return node


def deref_shallow(doc, node, depth=0):
    """Follow a chain of local $ref until a non-$ref node (used for parameter objects)."""
    while isinstance(node, dict) and isinstance(node.get("$ref"), str) and depth < 50:
        node = ptr_get(doc, node["$ref"])
        depth += 1
    return node


def operation_unit(doc, method, path):
    """The 'operation' unit of experiments.md 2.1: method + path + the operation object, $refs left as
    pointers, path-level parameters copied in (unless the operation overrides the same name+in)."""
    item = doc["paths"][path]
    op = copy.deepcopy(item[method.lower()])
    path_params = item.get("parameters") or []
    if path_params:
        own = op.get("parameters") or []
        keys = set()
        for p in own:
            r = deref_shallow(doc, p)
            if isinstance(r, dict):
                keys.add((r.get("name"), r.get("in")))
        merged = []
        for p in path_params:
            r = deref_shallow(doc, p)
            if isinstance(r, dict) and (r.get("name"), r.get("in")) in keys:
                continue
            merged.append(copy.deepcopy(p))
        op["parameters"] = merged + own
    unit = {"method": method.upper(), "path": path}
    for k, v in op.items():
        if k not in unit:
            unit[k] = v
    return unit


def is_swagger2(doc):
    return str(doc.get("swagger")) == "2.0"
# Edit: `json-rag -> jsonrag for consistency`
