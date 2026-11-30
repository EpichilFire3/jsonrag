# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Download every sources.lock.json entry into data/.cache/<sha256> and check its sha256.

Downloads are untrusted data: they are only hashed and stored, never executed or imported.
Exits non-zero, listing every failure, if any download fails or its sha256 differs from the lock.
"""

import hashlib
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from corpuslib import CACHE, LOCK, LockEntry, hash_file, load_json


def fetch(e: LockEntry):
    dest = os.path.join(CACHE, e.sha256)
    if os.path.exists(dest) and hash_file(dest) == e.sha256:
        return "cached", e
    try:
        with urllib.request.urlopen(e.raw_url, timeout=120) as r:
            body = r.read()
    except Exception as exc:  # noqa: BLE001  any download failure becomes a status string; main() reports it
        return f"download failed: {exc}", e
    got = hashlib.sha256(body).hexdigest()
    if got != e.sha256:
        return f"SHA256 MISMATCH: expected {e.sha256}, got {got}", e
    tmp = dest + ".part"
    with open(tmp, "wb") as f:
        f.write(body)
    os.replace(tmp, dest)
    return "fetched", e


def main():
    os.makedirs(CACHE, exist_ok=True)
    entries = [LockEntry(**e) for e in load_json(LOCK, encoding="utf-8")["entries"]]
    counts, bad = {}, []
    with ThreadPoolExecutor(8) as pool:
        for status, e in pool.map(fetch, entries):
            key = status if status in ("cached", "fetched") else "failed"
            counts[key] = counts.get(key, 0) + 1
            if key == "failed":
                bad.append(f"{e.target} <- {e.raw_url}: {status}")
    print(f"{len(entries)} lock entries: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    if bad:
        print("FETCH FAILED:", *bad, sep="\n  ", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
