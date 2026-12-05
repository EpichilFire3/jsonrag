"""Build the three probe partitions (window-512, operation E=full H=none, leaf) for W-REST and W-GURU.

Model-independent: run once, output hashed; every arm reads the same files (embed.py checks the hash).
Reads the corpus read-only from the main repo; writes only under <subrepo>/cache/units/.
"""
import hashlib
import json
import os
import sys

import jsonpointer
import tiktoken

MAIN = os.environ.get("MAIN_REPO", "/home/sahil/projects/jsonrag")
CORPUS = os.path.join(MAIN, "eval", "corpus")
sys.path.insert(0, CORPUS)
sys.dont_write_bytecode = True
from corpuslib import HTTP_METHODS, load_doc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
OUT = os.path.join(SUB, "cache", "units")
WORKLOADS = ("w-rest", "w-guru")
PARTITIONS = ("window-512", "operation", "leaf")
# W measured once by measure_window.py before any embedding (card: Held fixed); the partition keeps its name.
WINDOW = json.load(open(os.path.join(HERE, "window.json")))["W"] if os.path.exists(os.path.join(HERE, "window.json")) else 512
ENC = tiktoken.get_encoding("o200k_base")


def esc(tok):
    return str(tok).replace("~", "~0").replace("/", "~1")


def norm_name(s):
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == "'":
            out.append("\\'")
        elif ch in "\b\f\n\r\t":
            out.append({"\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}[ch])
        elif ord(ch) < 0x20:
            out.append("\\u%04x" % ord(ch))
        else:
            out.append(ch)
    return "'" + "".join(out) + "'"


def serialise(doc):
    """Minified JSON identical to json.dumps(separators=(',',':'), ensure_ascii=False), with the char span of
    every node keyed by RFC 6901 pointer and the child list of every container."""
    parts, spans, kids = [], {}, {}
    pos = [0]

    def emit(s):
        parts.append(s)
        pos[0] += len(s)

    def rec(node, ptr):
        start = pos[0]
        if isinstance(node, dict):
            kids[ptr] = []
            emit("{")
            for i, (k, v) in enumerate(node.items()):
                if i:
                    emit(",")
                emit(json.dumps(k, ensure_ascii=False) + ":")
                c = ptr + "/" + esc(k)
                kids[ptr].append(c)
                rec(v, c)
            emit("}")
        elif isinstance(node, list):
            kids[ptr] = []
            emit("[")
            for i, v in enumerate(node):
                if i:
                    emit(",")
                c = ptr + "/" + str(i)
                kids[ptr].append(c)
                rec(v, c)
            emit("]")
        else:
            emit(json.dumps(node, ensure_ascii=False))
        spans[ptr] = (start, pos[0])

    rec(doc, "")
    return "".join(parts), spans, kids


def comp_key(ptr, swagger):
    toks = ptr.split("/")
    if swagger:
        if len(toks) >= 3 and toks[1] in ("definitions", "parameters", "responses"):
            return "/".join(toks[:3])
    elif len(toks) >= 4 and toks[1] == "components":
        return "/".join(toks[:4])
    return None


def refs_in(node, acc):
    if isinstance(node, dict):
        r = node.get("$ref")
        if isinstance(r, str) and r.startswith("#/"):
            acc.add(r[1:])
        for v in node.values():
            refs_in(v, acc)
    elif isinstance(node, list):
        for v in node:
            refs_in(v, acc)
    return acc


def doc_model(doc):
    """Operations, op pointers, and op -> transitively referenced components."""
    swagger = "swagger" in doc
    paths = doc.get("paths") or {}
    ops = []
    for p, item in paths.items():
        if isinstance(item, dict):
            ops += [(m.upper(), p) for m in HTTP_METHODS if isinstance(item.get(m), dict)]
    # component -> components it refs
    comp_nodes = {}
    if swagger:
        for sect in ("definitions", "parameters", "responses"):
            for name, v in (doc.get(sect) or {}).items():
                comp_nodes["/%s/%s" % (sect, esc(name))] = v
    else:
        for sect, d in (doc.get("components") or {}).items():
            if isinstance(d, dict):
                for name, v in d.items():
                    comp_nodes["/components/%s/%s" % (esc(sect), esc(name))] = v
    comp_refs = {c: {comp_key(r, swagger) for r in refs_in(v, set())} - {None} for c, v in comp_nodes.items()}
    op_comps = {}
    for m, p in ops:
        item = paths[p]
        seeds = refs_in(item[m.lower()], set())
        for k, v in item.items():  # path-level fields (parameters, servers...) apply to every method
            if k not in HTTP_METHODS:
                refs_in(v, seeds)
        todo = [comp_key(r, swagger) for r in seeds]
        seen = set()
        while todo:
            c = todo.pop()
            if c is None or c in seen:
                continue
            seen.add(c)
            todo += list(comp_refs.get(c, ()))
        op_comps[(m, p)] = seen
    comp_ops = {}
    for op, cs in op_comps.items():
        for c in cs:
            comp_ops.setdefault(c, set()).add(op)
    return swagger, ops, comp_ops


def op_ptr(m, p):
    return "/paths/%s/%s" % (esc(p), m.lower())


def leaf_ops(ptr, swagger, opset, comp_ops):
    toks = ptr.split("/")
    if len(toks) >= 4 and toks[1] == "paths":
        p = toks[2].replace("~1", "/").replace("~0", "~")
        if (toks[3].upper(), p) in opset:
            return {(toks[3].upper(), p)}
        return set()
    c = comp_key(ptr, swagger)
    return set(comp_ops.get(c, ())) if c else set()


def strip_examples(node, parent_key=None):
    if isinstance(node, dict):
        return {k: strip_examples(v, k) for k, v in node.items()
                if not (k in ("example", "examples") and parent_key != "properties")}
    if isinstance(node, list):
        return [strip_examples(v, parent_key) for v in node]
    return node


def build_doc(workload, docname):
    raw = load_doc(os.path.join(CORPUS, "data", workload, docname))
    doc = json.loads(json.dumps(raw, ensure_ascii=False, default=str))  # canonical JSON view of the YAML
    swagger, ops, comp_ops = doc_model(doc)
    opset = set(ops)
    text, spans, kids = serialise(doc)
    assert text == json.dumps(doc, separators=(",", ":"), ensure_ascii=False)
    units = {k: [] for k in PARTITIONS}

    # operation, E = full, H = none: METHOD path line, then the operation minus examples and requestBody,
    # path-level parameters copied in, $refs left as pointers.
    for m, p in ops:
        item = doc["paths"][p]
        o = {k: v for k, v in item[m.lower()].items() if k != "requestBody"}
        if isinstance(item.get("parameters"), list):
            own = o.get("parameters") or []
            o["parameters"] = list(item["parameters"]) + list(own)
        o = strip_examples(o)
        units["operation"].append({"ptr": op_ptr(m, p), "ops": [[m, p]],
                                   "text": "%s %s\n%s" % (m, p, json.dumps(o, separators=(",", ":"), ensure_ascii=False))})

    # window-512: fixed W-token o200k_base windows over the minified JSON, no overlap (W from window.json).
    toks = ENC.encode(text, disallowed_special=())
    dec, offs = ENC.decode_with_offsets(toks)
    assert dec == text
    op_spans = [(spans[op_ptr(m, p)], (m, p)) for m, p in ops]
    comp_spans = [(spans[c], c) for c in comp_ops if c in spans]
    for i in range(0, len(toks), WINDOW):
        s = offs[i]
        e = offs[i + WINDOW] if i + WINDOW < len(toks) else len(text)
        hit = {op for (a, b), op in op_spans if a < e and s < b}
        for (a, b), c in comp_spans:
            if a < e and s < b:
                hit |= comp_ops[c]
        ptr = ""
        while True:  # deepest node whose span contains the chunk
            nxt = [c for c in kids.get(ptr, ()) if spans[c][0] <= s and e <= spans[c][1]]
            if not nxt:
                break
            ptr = nxt[0]
        units["window-512"].append({"ptr": ptr, "ops": sorted([list(x) for x in hit]), "text": text[s:e],
                                    "span": [s, e]})

    # leaf: one record per JSON leaf (scalars and empty containers) with its RFC 9535 Normalized Path.
    def walk(node, ptr, npath):
        if isinstance(node, dict) and node:
            for k, v in node.items():
                walk(v, ptr + "/" + esc(k), npath + "[" + norm_name(k) + "]")
        elif isinstance(node, list) and node:
            for i, v in enumerate(node):
                walk(v, ptr + "/" + str(i), npath + "[%d]" % i)
        else:
            val = node if isinstance(node, str) else json.dumps(node, ensure_ascii=False)
            units["leaf"].append({"ptr": ptr, "ops": sorted([list(x) for x in leaf_ops(ptr, swagger, opset, comp_ops)]),
                                  "text": "%s: %s" % (npath, val)})
    walk(doc, "", "$")

    # correctness: every pointer resolves; union of units covers every operation
    for part, us in units.items():
        covered = set()
        for u in us:
            jsonpointer.resolve_pointer(doc, u["ptr"])
            covered |= {tuple(x) for x in u["ops"]}
        missing = opset - covered
        if missing:
            raise SystemExit("coverage failure %s %s %s: %d ops uncovered, e.g. %s"
                             % (workload, docname, part, len(missing), sorted(missing)[:3]))
    return ops, units


def main():
    os.makedirs(OUT, exist_ok=True)
    manifest = {}
    for w in WORKLOADS:
        qs = [json.loads(line) for line in open(os.path.join(CORPUS, "data", w, "queries.jsonl"))]
        docs = sorted({q["doc"] for q in qs})
        per = {k: [] for k in PARTITIONS}
        allops = {}
        for d in docs:
            ops, units = build_doc(w, d)
            allops[d] = [list(o) for o in ops]
            for k, us in units.items():
                for i, u in enumerate(us):
                    u["id"] = "%s|%s|%d" % (d, k, i)
                    u["doc"] = d
                    per[k].append(u)
        for q in qs:  # every gold op exists in the unit model
            for g in q["gold_ops"]:
                assert g in allops[q["doc"]], (q["id"], g)
        for k, us in per.items():
            path = os.path.join(OUT, "%s.%s.jsonl" % (w, k))
            with open(path, "w") as f:
                for u in us:
                    f.write(json.dumps(u, ensure_ascii=False, sort_keys=True) + "\n")
            manifest["%s.%s" % (w, k)] = {"units": len(us), "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest()}
        manifest["%s.ops" % w] = sum(len(v) for v in allops.values())
        manifest["%s.docs" % w] = len(docs)
    json.dump(manifest, open(os.path.join(OUT, "MANIFEST.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(manifest, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
# Edit: `json-rag -> jsonrag for consistency`
