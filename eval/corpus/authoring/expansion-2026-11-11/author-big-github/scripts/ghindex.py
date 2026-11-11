"""Index operations of the GitHub spec and look them up.
Usage:
  python3 -I ghindex.py build                 # writes ops.tsv next to this script
  python3 -I ghindex.py grep REGEX            # search method/path/opId/summary
  python3 -I ghindex.py show METHOD PATH      # show summary/description/params/body props
  python3 -I ghindex.py ptr JSONPOINTER       # show the node at a pointer (truncated)
"""
import json, sys, os, re
SPEC = "/home/sahil/projects/json-rag/eval/corpus/data/w-big/github_api.github.com.json"
HERE = os.path.dirname(os.path.abspath(__file__))
IDX = os.path.join(HERE, "ops.tsv")
METHODS = {"get", "put", "post", "delete", "patch", "head", "options", "trace"}

def load():
    with open(SPEC) as f:
        return json.load(f)

def resolve(spec, node, depth=0):
    while isinstance(node, dict) and "$ref" in node and depth < 10:
        ref = node["$ref"]
        cur = spec
        for p in ref.lstrip("#/").split("/"):
            cur = cur[p.replace("~1", "/").replace("~0", "~")]
        node = cur; depth += 1
    return node

def build():
    spec = load()
    with open(IDX, "w") as out:
        for path, item in spec["paths"].items():
            for m, op in item.items():
                if m not in METHODS: continue
                out.write("\t".join([m.upper(), path, op.get("operationId", ""),
                    (op.get("summary") or "").replace("\t", " "), ",".join(op.get("tags", [])),
                    "deprecated" if op.get("deprecated") else ""]) + "\n")
    print(sum(1 for _ in open(IDX)), "ops")

def grep(rx):
    r = re.compile(rx, re.I)
    for line in open(IDX):
        if r.search(line): print(line.rstrip("\n"))

def show(method, path):
    spec = load()
    op = spec["paths"][path][method.lower()]
    print(op.get("operationId"), "|", op.get("summary"))
    print("DESC:", (op.get("description") or "")[:1500])
    for p in op.get("parameters", []):
        p = resolve(spec, p); print("  param", p.get("in"), p.get("name"), p.get("required", False), (p.get("description") or "")[:150])
    rb = op.get("requestBody")
    if rb:
        rb = resolve(spec, rb)
        for ct, c in rb.get("content", {}).items():
            s = resolve(spec, c.get("schema", {}))
            print("  body", ct, "required:", s.get("required"))
            for k, v in (s.get("properties") or {}).items():
                v = resolve(spec, v); print("    ", k, v.get("type"), v.get("enum", ""), (v.get("description") or "")[:200])
    for code, r in op.get("responses", {}).items():
        r = resolve(spec, r)
        for ct, c in (r.get("content") or {}).items():
            print("  resp", code, ct, json.dumps(c.get("schema"))[:200])

def ptr(p):
    spec = load(); cur = spec
    for part in p.lstrip("/").split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    print(json.dumps(cur, indent=1)[:2500])

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "build": build()
    elif cmd == "grep": grep(sys.argv[2])
    elif cmd == "show": show(sys.argv[2], sys.argv[3])
    elif cmd == "ptr": ptr(sys.argv[2])
