# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Download every entry of a lock file into data/ and check its sha256: unseen_sources.lock.json (the GeoJSON files,
under data/unseen/) or, named as the one argument, another lock of the same shape such as crd_cyclonedx_sources.lock.json.

Downloads are untrusted data: they are only hashed and stored, never executed or imported.
Exits non-zero, listing every failure, if a download fails or its sha256 differs from the lock.
"""

import hashlib
import json
import os
import pathlib
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")


def fetch(entry):
    dest = os.path.join(DATA, entry["target"])
    if os.path.exists(dest) and hashlib.sha256(pathlib.Path(dest).read_bytes()).hexdigest() == entry["sha256"]:
        return "cached"
    try:
        with urllib.request.urlopen(entry["raw_url"], timeout=120) as reply:
            body = reply.read()
    except Exception as exc:  # noqa: BLE001  any download failure becomes a status string; main() reports it
        return f"download failed: {exc}"
    got = hashlib.sha256(body).hexdigest()
    if got != entry["sha256"]:
        return f"SHA256 MISMATCH: expected {entry['sha256']}, got {got}"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest + ".part", "wb") as file:
        file.write(body)
    os.replace(dest + ".part", dest)
    return "fetched"


def main():
    lock = sys.argv[1] if len(sys.argv) > 1 else "unseen_sources.lock.json"
    with open(os.path.join(HERE, lock), encoding="utf-8") as file:
        entries = json.load(file)["entries"]
    results = [(entry, fetch(entry)) for entry in entries]
    bad = [
        f"{entry['target']} <- {entry['raw_url']}: {status}"
        for entry, status in results
        if status not in ("cached", "fetched")
    ]
    print(f"{len(entries)} lock entries: {sum(status == 'fetched' for _, status in results)} fetched")
    if bad:
        print("FETCH FAILED:", *bad, sep="\n  ", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
