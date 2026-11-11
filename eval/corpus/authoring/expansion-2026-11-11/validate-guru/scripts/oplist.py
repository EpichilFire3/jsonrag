"""Write ../ops/<doc>.txt: one line per operation, "METHOD path | operationId | summary"
(summary trimmed to 120 chars; first line of description when there is no summary).
Usage: <venv python> -I oplist.py [set ...]   (default: batch 1 sets)
Documents are parsed with ruamel.yaml typ=safe, never executed.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR, BATCH1, load_sets, doc_path
from ruamel.yaml import YAML

M = ["get", "put", "post", "delete", "patch", "head", "options", "trace"]


def ops(path):
    y = YAML(typ="safe")
    spec = y.load(open(path))
    rows = []
    for p, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for m in M:
            op = item.get(m)
            if not isinstance(op, dict):
                continue
            s = (op.get("summary") or "").strip() or (op.get("description") or "").strip().split("\n")[0]
            s = " ".join(str(s).split())
            if len(s) > 120:
                s = s[:117].rstrip() + "..."
            rows.append((m.upper(), p, op.get("operationId") or "", s))
    return rows


if __name__ == "__main__":
    sets = sys.argv[1:] or BATCH1
    docs = sorted({q["doc"] for q in load_sets(sets)})
    od = os.path.join(VDIR, "ops")
    os.makedirs(od, exist_ok=True)
    for d in docs:
        r = ops(doc_path(d))
        with open(os.path.join(od, d + ".txt"), "w") as f:
            for m, p, oid, s in r:
                f.write(f"{m} {p} | {oid} | {s}\n")
        print(len(r), d)
