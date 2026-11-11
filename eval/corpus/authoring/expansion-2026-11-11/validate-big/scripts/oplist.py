"""Build the one-line-per-operation list for each W-BIG document.

Line: "METHOD path | operationId | summary" (summary trimmed to 120 chars;
falls back to the first line of description when the spec has no summary).
Usage: python3 -I oplist.py  -> writes ../ops/<doc>.txt
"""
import json, os, sys

ROOT = "/home/sahil/projects/json-rag/eval/corpus/data/w-big"
DOCS = ["stripe_spec3.json", "github_api.github.com.json", "kubernetes_swagger.json"]
METHODS = ["get", "put", "post", "delete", "patch", "head", "options"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ops")


def ops(doc):
    spec = json.load(open(os.path.join(ROOT, doc)))
    rows = []
    for path, item in spec["paths"].items():
        for m in METHODS:
            op = item.get(m)
            if not isinstance(op, dict):
                continue
            s = (op.get("summary") or "").strip()
            if not s:
                s = (op.get("description") or "").strip().split("\n")[0]
            s = " ".join(s.split())
            if len(s) > 120:
                s = s[:117].rstrip() + "..."
            rows.append((m.upper(), path, op.get("operationId", ""), s))
    return rows


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for d in DOCS:
        r = ops(d)
        with open(os.path.join(OUT, d.replace(".json", ".txt")), "w") as f:
            for m, p, oid, s in r:
                f.write(f"{m} {p} | {oid} | {s}\n")
        print(d, len(r))
