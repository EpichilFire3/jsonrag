"""Parse every APIs-guru document with ruamel.yaml (safe) and record version and operation counts.

Usage: python -I guru_census.py <repo_root> <out_jsonl>
"""
import json
import os
import subprocess
import sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import load_doc, operations, spec_version  # noqa: E402

BIG = 20_000_000


def census(path_rel):
    root = os.environ["GURU_ROOT"]
    rec = {"path": path_rel, "bytes": os.path.getsize(os.path.join(root, path_rel))}
    try:
        doc = load_doc(os.path.join(root, path_rel))
        v = spec_version(doc)
        rec["version"] = v
        ok = v is not None and (v.startswith("openapi-3.") or v == "swagger-2.0")
        rec["parsed"] = True
        rec["eligible"] = bool(ok)
        rec["operations"] = len(operations(doc)) if ok else None
        info = doc.get("info") or {}
        rec["provider"] = info.get("x-providerName")
        rec["service"] = info.get("x-serviceName")
        rec["preferred"] = info.get("x-preferred")
        rec["title"] = info.get("title")
    except Exception as e:  # record, don't stop
        rec.update(parsed=False, eligible=False, error=f"{type(e).__name__}: {str(e)[:200]}")
    return rec


def main():
    if sys.argv[1] == "--one":
        os.environ["GURU_ROOT"] = sys.argv[2]
        print(json.dumps(census(sys.argv[3])))
        return
    root, out = sys.argv[1], sys.argv[2]
    os.environ["GURU_ROOT"] = root
    files = []
    for d, _, fs in os.walk(os.path.join(root, "APIs")):
        for f in fs:
            if f in ("openapi.yaml", "swagger.yaml"):
                files.append(os.path.relpath(os.path.join(d, f), root))
    files.sort()
    small = [f for f in files if os.path.getsize(os.path.join(root, f)) <= BIG]
    big = [f for f in files if f not in set(small)]
    with open(out, "w") as fo:
        with Pool(3, maxtasksperchild=25) as pool:
            for i, rec in enumerate(pool.imap_unordered(census, small, chunksize=4)):
                fo.write(json.dumps(rec) + "\n")
                if i % 500 == 0:
                    print(i, flush=True)
        for f in big:
            # one fresh process per large file, capped at 2.5 GB address space and 15 min
            cmd = f"ulimit -v 2500000; exec {sys.executable} -I {os.path.abspath(__file__)} --one {root} {f}"
            try:
                r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=900)
                rec = json.loads(r.stdout) if r.returncode == 0 else None
            except subprocess.TimeoutExpired:
                rec = None
            if rec is None:
                rec = {"path": f, "bytes": os.path.getsize(os.path.join(root, f)), "parsed": False,
                       "eligible": False, "error": "not parsed within 2.5 GB / 15 min on this machine"}
            fo.write(json.dumps(rec) + "\n")
            print("big", f, rec.get("parsed"), flush=True)
    print("done", len(files))


if __name__ == "__main__":
    main()
