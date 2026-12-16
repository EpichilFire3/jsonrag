"""The experiment records keep their bytes, so each stays the record of what was run.

Four directories are pinned by checksum. Each lists its files in its PROVENANCE.md, under the heading below, as a sha256 and
a path relative to the directory. The number of files each lists is written here, so a list that lost lines, or one that was
not read, fails too.

Every finished record is also compared with the commit before its tests were archived, which shows a file added to it and a
file no checksum covers. Two edits are allowed since: the name json-rag written jsonrag, with a trace line
"Edit: `json-rag -> jsonrag for consistency`" in the file or, for a file that takes no comment, in a markdown file of its
record; and, in a record's pyproject.toml only, the pin `requires-python = ">=3.12,<3.13"` widened to
`">=3.12,<3.15"`, with a trace line "Edit: `requires-python <3.13 -> <3.15 ...`" above it. A checksum list changes with
the files it lists. Git compares, so the commit must be in the clone: a shallow clone
without it, or a source download without a git checkout, skips that comparison with a reason that names what is
missing."""

import hashlib
import re
import shutil
import subprocess
from pathlib import Path

import pytest

EXPERIMENTS = Path(__file__).resolve().parents[2] / "experiments"
BEFORE_THE_ARCHIVE = "63c4d901d53d880708969d27ad111cb4c8675295"
HEADING = "File checksums (sha256, paths relative to this directory)"
TRACE = "Edit: `json-rag -> jsonrag for consistency`"
PIN_TRACE = "Edit: `requires-python <3.13 -> <3.15 "
OLD_PIN = 'requires-python = ">=3.12,<3.13"'
NEW_PIN = 'requires-python = ">=3.12,<3.15"'
SHA256 = re.compile(r"\b[0-9a-f]{64}\b")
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


def git(*args):
    return subprocess.run(["git", *args], cwd=EXPERIMENTS, capture_output=True, text=True, check=True).stdout


def without_the_edits(text, is_checksum_list, is_pyproject):
    """The text with the allowed edits' trace lines dropped, the widened pin as it was and, in a checksum list, every
    sha256 blanked."""
    lines = [line for line in text.splitlines() if TRACE not in line and PIN_TRACE not in line]
    if is_pyproject:
        lines = [NEW_PIN if line == OLD_PIN else line for line in lines]
    kept = "\n".join(lines).rstrip()
    return SHA256.sub("<sha256>", kept) if is_checksum_list else kept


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
    changed = git("diff", "--name-status", BEFORE_THE_ARCHIVE, "--", record).splitlines()
    assert [line for line in changed if not line.startswith("M\t")] == []
    differs = []
    for line in changed:
        path = line.partition("\t")[2]
        is_checksum_list = path.endswith("/PROVENANCE.md")
        before = git("show", f"{BEFORE_THE_ARCHIVE}:{path}").replace("json-rag", "jsonrag")
        after = (EXPERIMENTS.parent / path).read_text(encoding="utf-8")
        is_pyproject = path.endswith("/pyproject.toml")
        if without_the_edits(after, is_checksum_list, is_pyproject) != without_the_edits(
            before, is_checksum_list, is_pyproject
        ):
            differs.append(path)
    assert differs == []
