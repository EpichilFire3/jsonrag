"""Append one row to results.tsv (append only). Columns: ts arm stage commit harness_tag n metric median spread unit load status note."""
import os
import subprocess
import time

from common import SUB

COLS = "ts arm stage commit harness_tag n metric median spread unit load status note".split()


def tag() -> str:
    done = subprocess.run(["git", "-C", str(SUB), "tag", "--list", "harness-lock*", "--sort=-creatordate"], capture_output=True, text=True, timeout=30)
    tags = done.stdout.split()
    return tags[0] if tags else "unlocked"


def commit() -> str:
    return subprocess.run(["git", "-C", str(SUB), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=30).stdout.strip()


def load_label(nice: str = "none") -> str:
    return f"{os.getloadavg()[0]:.2f}/nice{nice}"


def append(arm, stage, n, metric, median, spread, unit, status="ok", note="", load=None, harness_tag=None):
    path = SUB / "results.tsv"
    if not path.exists():
        path.write_text("\t".join(COLS) + "\n")
    row = [time.strftime("%Y-%m-%dT%H:%M:%S"), arm, stage, commit(), harness_tag or tag(), str(n), metric, str(median), str(spread), unit,
           load or load_label(), status, note.replace("\t", " ").replace("\n", " ")]
    with open(path, "a") as f:
        f.write("\t".join(row) + "\n")


if __name__ == "__main__":
    import sys

    append(*sys.argv[1:])
