"""Index and look up operations in the Stripe spec without reading it whole.

Usage (run with python3 -I):
  ops.py list [REGEX]          one line per operation whose "METHOD path opId summary" matches REGEX
  ops.py show METHOD PATH      description, parameters and request-body fields of one operation
  ops.py field POINTER         the schema node at a JSON pointer (truncated)
"""
import json
import re
import sys

SPEC = "/home/sahil/projects/json-rag/eval/corpus/data/w-big/stripe_spec3.json"
METHODS = ("get", "put", "post", "delete", "patch", "head", "options")


def load():
    with open(SPEC) as f:
        return json.load(f)


def ops(spec):
    for path, item in spec["paths"].items():
        for m, op in item.items():
            if m in METHODS:
                yield m.upper(), path, op


def strip(s, n=400):
    s = re.sub(r"<[^>]+>", "", s or "")
    return s[:n]



def deref(spec, node):
    seen = 0
    while isinstance(node, dict) and "$ref" in node and seen < 10:
        ref = node["$ref"].lstrip("#/").split("/")
        node = spec
        for p in ref:
            node = node[p.replace("~1", "/").replace("~0", "~")]
        seen += 1
    return node


def main():
    spec = load()
    cmd = sys.argv[1]
    if cmd == "list":
        rx = re.compile(sys.argv[2], re.I) if len(sys.argv) > 2 else None
        for m, p, op in ops(spec):
            line = f"{m} {p} {op.get('operationId','')} [{op.get('summary','')}]"
            if op.get("deprecated"):
                line += " DEPRECATED"
            if rx is None or rx.search(line):
                print(line)
    elif cmd == "show":
        m, p = sys.argv[2].lower(), sys.argv[3]
        op = spec["paths"][p][m]
        print(op.get("operationId"), "|", op.get("summary"), "| deprecated:", op.get("deprecated", False))
        print("DESC:", strip(op.get("description"), 1500))
        for prm in op.get("parameters", []):
            prm = deref(spec, prm)
            print(f"  param {prm['in']} {prm['name']} req={prm.get('required', False)}: {strip(prm.get('description'), 200)}")
        rb = op.get("requestBody", {}).get("content", {})
        for ct, c in rb.items():
            sch = deref(spec, c.get("schema", {}))
            for k, v in sch.get("properties", {}).items():
                v = deref(spec, v)
                print(f"  body {k}: {strip(v.get('description'), 160)}")
            break
        for code, r in op.get("responses", {}).items():
            r = deref(spec, r)
            for ct, c in r.get("content", {}).items():
                s = c.get("schema", {})
                print(f"  resp {code}: {s.get('$ref', json.dumps(s)[:200])}")
                break
    elif cmd == "field":
        ptr = sys.argv[2].lstrip("/").split("/")
        node = spec
        for p in ptr:
            p = p.replace("~1", "/").replace("~0", "~")
            node = node[int(p)] if isinstance(node, list) else node[p]
        print(json.dumps(node, indent=1)[:2500])


if __name__ == "__main__":
    main()
