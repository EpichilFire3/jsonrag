"""Record info.license, contact and x-origin for every doc in the w-guru population.

Same logic as 8fe3b89:eval/corpus/authoring/lic_census.py; only the input/output paths became arguments.
Usage: python -I lic_census.py <repo_root> <guru_census.jsonl> <out guru_licences.jsonl>
"""
import json, os, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import load_doc
ROOT = sys.argv[1]
def one(path):
    try:
        d = load_doc(os.path.join(ROOT, path)); info = d.get("info") or {}
        lic = info.get("license") if isinstance(info.get("license"), dict) else None
        org = info.get("x-origin")
        urls = [o.get("url") for o in org if isinstance(o, dict)] if isinstance(org, list) else []
        c = info.get("contact") if isinstance(info.get("contact"), dict) else {}
        return {"path": path, "license": {k: str(v) for k, v in (lic or {}).items()} or None, "origin": urls,
                "contact": c.get("name"), "provider": info.get("x-providerName"), "tos": str(info.get("termsOfService") or "") or None}
    except Exception as e:
        return {"path": path, "error": str(e)[:100]}
if __name__ == "__main__":
    recs = [json.loads(l) for l in open(sys.argv[2])]
    paths = sorted(r["path"] for r in recs if r["eligible"] and r["operations"] and r.get("preferred") is not False and r["bytes"] < 20_000_000)
    with Pool(3, maxtasksperchild=25) as p, open(sys.argv[3], "w") as f:
        for r in p.imap_unordered(one, paths, chunksize=4):
            f.write(json.dumps(r) + "\n")
