"""Run the main repo's eval/corpus/verify.py unchanged, but write its VALIDATION.json into the subrepo.

verify.py would write data/VALIDATION.json inside the main repo; the main repo is read-only for this
experiment, so its module-level open() is redirected for that one path. Every check is verify.py's own.
Usage: python harness/verify_corpus.py <out.json>
"""
import builtins
import os
import sys

from common import CORPUS

sys.path.insert(0, CORPUS)
import verify  # noqa: E402

target = os.path.join(verify.DATA, "VALIDATION.json")
out = os.path.abspath(sys.argv[1])


def _open(path, mode="r", *a, **k):
    if os.path.abspath(str(path)) == os.path.abspath(target) and "w" in mode:
        path = out
    return builtins.open(path, mode, *a, **k)


verify.open = _open
verify.main()
