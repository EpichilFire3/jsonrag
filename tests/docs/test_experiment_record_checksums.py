"""The experiment records keep their bytes, so each stays the record of what was run.

Four directories are pinned by checksum. Each lists its files in its PROVENANCE.md, under the heading below, as a sha256 and
a path relative to the directory. The number of files each lists is written here, so a list that lost lines, or one that was
not read, fails too.

Every finished record is also compared with the commit before its tests were archived, which shows a file added to it and a
file no checksum covers. Git compares, so the commit must be in the clone: a shallow clone without it, or a source
download without a git checkout, skips that comparison with a reason that names what is missing (Behaviour 76)."""

import hashlib
import re
import shutil
import subprocess
from pathlib import Path

import pytest

EXPERIMENTS = Path(__file__).resolve().parents[2] / "experiments"
BEFORE_THE_ARCHIVE = "63c4d901d53d880708969d27ad111cb4c8675295"
HEADING = "File checksums (sha256, paths relative to this directory)"
LISTED_FILE = re.compile(r"^[ \t|`]*([0-9a-f]{64})[ \t|`*]+([^\s|`]+)", re.MULTILINE)


def read_listed_files(record):
    """Each (sha256, relative path) the checksum section of the record's PROVENANCE.md lists."""
    section = (record / "PROVENANCE.md").read_text(encoding="utf-8").partition(HEADING)[2]
    return LISTED_FILE.findall(re.split(r"^#{1,2} ", section, maxsplit=1, flags=re.MULTILINE)[0])


def require_commit_before_the_archive():
    """Skip, naming what is missing, unless git is on PATH and the commit before the archive is in the repository."""
    reason = (
        f"needs commit {BEFORE_THE_ARCHIVE[:8]} in a git repository: a shallow clone lacks the history, "
        "and a source download has no git checkout"
    )
    if shutil.which("git") is None or not EXPERIMENTS.is_dir():
        pytest.skip(reason)
    found = subprocess.run(
        ["git", "cat-file", "-e", f"{BEFORE_THE_ARCHIVE}^{{commit}}"],
        cwd=EXPERIMENTS,
        capture_output=True,
        check=False,
    )
    if found.returncode != 0:
        pytest.skip(reason)


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "no such file"


@pytest.mark.parametrize(
    ("record", "listed_files"),
    [
        pytest.param("phase_0/P0-embed-screen", 34, id="P0-embed-screen"),
        pytest.param("phase_0/P0-llm-frontier", 24, id="P0-llm-frontier"),
        pytest.param("phase_0/P0-llm-screen", 41, id="P0-llm-screen"),
        pytest.param("phase_1/P1-embed-followup", 33, id="P1-embed-followup"),
    ],
)
def test_every_file_a_pinned_record_lists_has_its_recorded_checksum(record, listed_files):
    listed = read_listed_files(EXPERIMENTS / record)
    changed = [path for sha256, path in listed if hash_file(EXPERIMENTS / record / path) != sha256]
    assert (len(listed), changed) == (listed_files, [])


@pytest.mark.parametrize(
    "record",
    [
        "phase_0/P0-embed-screen",
        "phase_0/P0-llm-frontier",
        "phase_0/P0-llm-screen",
        "phase_1/P1-embed-followup",
        "phase_1/P1-retrieval",
        "phase_2/P2-assembly",
        "phase_3/P3-agent",
    ],
)
def test_finished_record_is_as_it_was_before_the_archive(record):
    require_commit_before_the_archive()
    changed = subprocess.run(
        ["git", "diff", "--name-status", BEFORE_THE_ARCHIVE, "--", record],
        cwd=EXPERIMENTS,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert changed == ""
