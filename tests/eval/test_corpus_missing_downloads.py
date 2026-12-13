"""What eval/corpus/build.py and eval/corpus/verify.py say about a download the corpus cache does not hold (ticket #199,
Corpus and code): three Brightspace collections, whose upstream is deleted, are named as gone with no advice to fetch
them, and any other missing file is named as one to fetch.

Each case runs the script in a copy of eval/corpus under the test's temporary directory, never in the real corpus. The
copy has an empty cache, and its source list and checksum list are cut to the files the case is about, so those files
are all that is missing. No download is made and no corpus document is read.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest

CORPUS = Path(__file__).resolve().parents[2] / "eval" / "corpus"
GONE = (
    "w-pm/Brightspace__Test-Data-Setup.postman_collection.json",
    "w-pm/Brightspace__Data-Hub.postman_collection.json",
    "w-pm/Brightspace__Notification-Settings.postman_collection.json",
)
FETCHABLE = "w-rest/spotify_oas.json"
SECONDS = 60

each_script = pytest.mark.parametrize("script", ["build.py", "verify.py"])


def copy_corpus(directory, targets):
    """A copy of eval/corpus whose two lists hold the targets alone and whose cache is there and empty."""
    corpus = directory / "corpus"
    shutil.copytree(CORPUS, corpus, ignore=shutil.ignore_patterns("data", "__pycache__"))
    (corpus / "data" / ".cache").mkdir(parents=True)

    if targets is None:
        return corpus

    lock_path = corpus / "sources.lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    lock["entries"] = [entry for entry in lock["entries"] if entry["target"] in targets]
    assert sorted(entry["target"] for entry in lock["entries"]) == sorted(targets)
    lock_path.write_text(json.dumps(lock), encoding="utf-8")

    sums_path = corpus / "SHA256SUMS"
    lines = sums_path.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if line.endswith(tuple(targets))]
    assert len(kept) == len(targets), kept
    sums_path.write_text("".join(f"{line}\n" for line in kept), encoding="utf-8")
    return corpus


def run_without(directory, script, targets):
    """What the script prints, on both streams, in a corpus whose cache lacks the targets.

    With targets None the lists are kept whole: the state of a fresh clone, where nothing is built or cached and every
    line of SHA256SUMS names a missing file.
    """
    corpus = copy_corpus(directory, targets)
    assert list((corpus / "data").iterdir()) == [corpus / "data" / ".cache"]
    assert list((corpus / "data" / ".cache").iterdir()) == []
    completed = subprocess.run(
        [sys.executable, str(corpus / script)],
        cwd=directory,
        capture_output=True,
        text=True,
        timeout=SECONDS,
        check=False,
    )
    return completed.stdout + completed.stderr


def find_unnamed(targets, output):
    """The targets whose file name the output does not hold."""
    return [target for target in targets if PurePosixPath(target).name not in output]


ADVICE = re.compile(
    r"(?:\b(?:re-?run|run|rerun|running|execute|try|use|python3?|uv)\b[^\n]*\bfetch\.py\b)"
    r"|(?:\bfetch\.py\b[^\n]*\b(?:again|first)\b)",
    re.IGNORECASE,
)


def find_advice_to_fetch(output):
    """The lines that tell the reader to run fetch.py (a line that only names it, to say it cannot help, is not one)."""
    return [line for line in output.splitlines() if ADVICE.search(line)]


@each_script
def test_deleted_downloads_are_named_as_gone_without_advice_to_fetch_them(tmp_path, script):
    output = run_without(tmp_path, script, GONE)
    assert find_unnamed(GONE, output) == [], output
    assert "upstream" in output.lower(), output
    assert "gone" in output.lower(), output
    assert find_advice_to_fetch(output) == [], output
    assert "Traceback" not in output


@each_script
def test_a_fresh_clone_names_the_deleted_downloads_as_gone_with_no_advice_to_fetch_them(tmp_path, script):
    sums = (CORPUS / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert len(sums) > len(GONE)
    assert all(any(line.endswith(target) for line in sums) for target in GONE)

    output = run_without(tmp_path, script, None)

    assert find_unnamed(GONE, output) == [], output
    assert "upstream" in output.lower(), output
    assert "gone" in output.lower(), output
    assert "Traceback" not in output
    for line in output.splitlines():
        if any(PurePosixPath(target).name in line for target in GONE):
            assert ADVICE.search(line) is None, line


@each_script
def test_another_missing_download_is_named_as_one_to_fetch(tmp_path, script):
    output = run_without(tmp_path, script, (FETCHABLE,))
    assert find_unnamed((FETCHABLE,), output) == [], output
    assert "fetch.py" in output, output
    assert "gone" not in output.lower()
    assert "Traceback" not in output


@each_script
def test_a_missing_download_is_still_one_to_fetch_beside_those_whose_upstream_is_deleted(tmp_path, script):
    output = run_without(tmp_path, script, (*GONE, FETCHABLE))
    assert find_unnamed((*GONE, FETCHABLE), output) == [], output
    assert "fetch.py" in output, output
    assert "upstream" in output.lower(), output
    assert "Traceback" not in output
