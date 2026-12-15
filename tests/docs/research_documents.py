"""The research documents under docs/research/jsonrag, and the readings shared by tests/docs/test_research_paper.py,
tests/docs/test_frozen_research_documents.py and tests/docs/test_measurements_document.py.

The rework of the paper branched from development at BEFORE_THE_REWORK, the commit that holds the last version of the
old paper and the frozen documents as they were. Git reads that commit, so it must be in the clone: a shallow clone
without it, or a source download without a git checkout, skips a test that compares, with a reason that names what is
missing. A frozen document is compared on its non-blank lines: each line it had is matched in order at its earliest
place, and the lines it gained are read as runs of consecutive added non-blank lines, so a status line wrapped over two
lines is one run. Headings are read outside fenced code, as tests/docs/documentation_files.py reads them. The repository
root, the collapsing of text onto one line and the check for a git checkout are
tests/docs/test_repository_licences.py's.
"""

import re
import subprocess

import pytest
from documentation_files import HEADING, blank_code_blocks
from test_repository_licences import ROOT, collapse, require_checkout

RESEARCH = ROOT / "docs" / "research" / "jsonrag"
PAPER = RESEARCH / "paper.md"
SURVEY = RESEARCH / "survey-2026-11-07.md"
EXPERIMENT_PLAN = RESEARCH / "experiments.md"
MATRIX = RESEARCH / "matrix.md"
CLAIM_LEDGER = RESEARCH / "claims.md"
MEASUREMENTS = RESEARCH / "measurements.md"
FINDINGS_LOG = ROOT / "docs" / "FINDINGS.md"
BEFORE_THE_REWORK = "5c69ee226ef18ac5636c79f86cc6869ec5a57787"


def require_commit_before_the_rework():
    """Skip, naming what is missing, unless git is on PATH, the root is in a git checkout and the commit before the
    rework is in the repository."""
    require_checkout()
    found = subprocess.run(
        ["git", "cat-file", "-e", f"{BEFORE_THE_REWORK}^{{commit}}"], cwd=ROOT, capture_output=True, check=False
    )
    if found.returncode != 0:
        pytest.skip(
            f"needs commit {BEFORE_THE_REWORK[:8]} in a git repository: a shallow clone lacks the history, "
            "and a source download has no git checkout"
        )


def git(*args):
    """What git printed, run at the repository root; the test skips, naming what is missing, when the commit before the
    rework or git is not there, and fails, saying what git said, when git fails."""
    require_commit_before_the_rework()
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False)
    assert done.returncode == 0, f"git {' '.join(args)} failed: {done.stderr}"
    return done.stdout


def read_before_the_rework(path):
    """The text of a file as it was at BEFORE_THE_REWORK."""
    return git("show", f"{BEFORE_THE_REWORK}:{path.relative_to(ROOT).as_posix()}")


def missing(markers, text):
    """The markers, each a pattern, that the text lacks, in any case."""
    return [marker for marker in markers if not re.search(marker, text, re.IGNORECASE)]


def read_headings(text):
    """Each heading outside fenced code, as (offset, level, title)."""
    return [(found.start(), len(found.group(1)), found.group(2)) for found in HEADING.finditer(blank_code_blocks(text))]


def read_section(text, offset):
    """The block, code blanked, from the heading at offset up to the next heading of its level or higher."""
    headings = read_headings(text)
    level = next(heading_level for start, heading_level, _ in headings if start == offset)
    ends = [start for start, heading_level, _ in headings if start > offset and heading_level <= level]
    blanked = blank_code_blocks(text)
    return blanked[offset : ends[0] if ends else len(blanked)]


def read_heading_lines(text):
    """Each heading outside fenced code, as (line number, level, title)."""
    lines = blank_code_blocks(text).splitlines()
    found = [(number, HEADING.fullmatch(line)) for number, line in enumerate(lines)]
    return [(number, len(match.group(1)), match.group(2)) for number, match in found if match]


def match_lines(before, after):
    """Match each non-blank line of before, in order, at its earliest place among the non-blank lines of after.
    Returns the line numbers in after of the non-blank lines left unmatched, and the lines of before never matched."""
    kept = [line for line in before.splitlines() if line.strip()]
    position = 0
    added = []
    for number, line in enumerate(after.splitlines()):
        if line.strip() and position < len(kept) and line == kept[position]:
            position += 1
        elif line.strip():
            added.append(number)
    return added, kept[position:]


def read_added_runs(before, after):
    """The runs of consecutive added non-blank lines of after (blank lines between them do not break a run), each as
    (first line number, last line number, text on one line)."""
    lines = after.splitlines()
    added = set(match_lines(before, after)[0])
    runs = []
    current = []
    for number, line in enumerate(lines):
        if line.strip() and number in added:
            current.append(number)
        elif line.strip() and current:
            runs.append(current)
            current = []
    runs.extend([current] if current else [])
    return [(run[0], run[-1], collapse("\n".join(lines[number] for number in run))) for run in runs]
