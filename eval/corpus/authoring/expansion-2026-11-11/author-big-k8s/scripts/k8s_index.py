"""Index the Kubernetes Swagger 2.0 spec and look operations up.

Usage (run with python3 -I):
  k8s_index.py build                 -> writes ops.json next to this script
  k8s_index.py kind <Kind> [action]  -> every op whose GVK kind matches (all groups/versions)
  k8s_index.py op <METHOD> <path>    -> one op plus its same-kind siblings with the same action
  k8s_index.py grep <regex>          -> ops whose path/operationId/description match
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = "/home/sahil/projects/json-rag/eval/corpus/data/w-big/kubernetes_swagger.json"
IDX = os.path.join(HERE, "ops.json")
METHODS = ("get", "put", "post", "delete", "patch", "head", "options")


def build():
    with open(SPEC) as f:
        spec = json.load(f)
    ops = []
    for path, item in spec["paths"].items():
        for m, op in item.items():
            if m not in METHODS:
                continue
            gvk = op.get("x-kubernetes-group-version-kind") or {}
            ops.append({
                "method": m.upper(), "path": path, "operationId": op.get("operationId"),
                "summary": op.get("summary", ""), "description": op.get("description", ""),
                "tags": op.get("tags", []), "action": op.get("x-kubernetes-action"),
                "group": gvk.get("group"), "version": gvk.get("version"), "kind": gvk.get("kind"),
            })
    with open(IDX, "w") as f:
        json.dump(ops, f)
    print(len(ops), "operations")


def load():
    if not os.path.exists(IDX):
        build()
    with open(IDX) as f:
        return json.load(f)


def show(o):
    print(f"{o['method']:6} {o['path']}\n       {o['operationId']} | {o['action']} | "
          f"{o['group']}/{o['version']}/{o['kind']} | {o['description'][:90]}")


def main(argv):
    cmd = argv[0] if argv else "build"
    if cmd == "build":
        return build()
    ops = load()
    if cmd == "kind":
        for o in ops:
            if o["kind"] == argv[1] and (len(argv) < 3 or o["action"] == argv[2]):
                show(o)
    elif cmd == "op":
        m, p = argv[1].upper(), argv[2]
        g = [o for o in ops if o["method"] == m and o["path"] == p]
        if not g:
            print("not found"); return
        g = g[0]; show(g); print("-- same kind, same action:")
        for o in ops:
            if o is not g and o["kind"] == g["kind"] and o["action"] == g["action"]:
                show(o)
    elif cmd == "grep":
        r = re.compile(argv[1], re.I)
        for o in ops:
            if r.search(o["path"]) or r.search(o["operationId"] or "") or r.search(o["description"]):
                show(o)


if __name__ == "__main__":
    main(sys.argv[1:])
