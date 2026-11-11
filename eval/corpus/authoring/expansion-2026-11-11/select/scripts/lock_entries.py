"""Write sources.lock.json entries for the expansion docs, from fresh raw downloads at the pinned commit.

Same shape and key order as the existing w-guru entries (make_lock.py: no commit_date, no inputs_to).
Downloads are hashed and stored, never executed. Usage:
  python -I lock_entries.py <licences.json (expansion)> <raw download dir> <guru_root> <out lock_entries.json>
"""
import hashlib
import json
import os
import subprocess
import sys
import urllib.parse

G, GC = "APIs-guru/openapi-directory", "f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49"  # gitleaks:allow (pinned git commit, not a secret)


def raw(repo, commit, path):
    return f"https://raw.githubusercontent.com/{repo}/{commit}/{urllib.parse.quote(path)}"


def main():
    lic_p, dl, guru_root, out = sys.argv[1:5]
    lic = json.load(open(lic_p))
    os.makedirs(dl, exist_ok=True)
    entries = []
    for name, r in lic.items():
        url = raw(G, GC, r["source_path"])
        dest = os.path.join(dl, name)
        subprocess.run(["curl", "-sSfL", "--proto", "=https", "-o", dest, url], check=True, timeout=300)
        body = open(dest, "rb").read()
        assert body == open(os.path.join(guru_root, r["source_path"]), "rb").read(), f"clone differs: {name}"
        entries.append({"workload": "w-guru", "target": f"w-guru/{name}", "raw_url": url,
                        "repo": f"https://github.com/{G}", "commit": GC, "path": r["source_path"],
                        "licence": r["licence"], "holder": r["holder"], "licence_source": r["statement_url"],
                        "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body), "transform": "copy"})
    json.dump(entries, open(out, "w"), indent=1, ensure_ascii=False)
    print(len(entries), "entries")


if __name__ == "__main__":
    main()
