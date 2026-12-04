"""The tests of the three finished experiments, phases 1 to 3, are in one zip archive outside the experiment directories and no
longer in the test tree (.epf3/spec/mvp.md, Behaviour 34; ticket criterion 1).

An experiment's tests were the directory of the test tree named as its package is: p1_retrieval, p2_assembly, p3_<name>. The
note's words are given nowhere, so what is read is the archive's name, a word for unpacking and the runner."""

import re
import zipfile
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
PAGES = TESTS.parent / "docs" / "experiments"
ARCHIVE = PAGES / "experiment-tests.zip"
EXPERIMENT_TEST = re.compile(r"(?:^|/)(p[1-3])_\w+/(?:.+/)?test_\w+\.py$")


def test_test_tree_holds_no_test_of_a_finished_experiment():
    paths = [path.relative_to(TESTS).as_posix() for path in TESTS.rglob("test_*.py")]
    assert [path for path in paths if EXPERIMENT_TEST.search(path)] == []


def test_archive_holds_the_tests_of_all_three_finished_experiments():
    with zipfile.ZipFile(ARCHIVE) as archive:
        found = [EXPERIMENT_TEST.search(name) for name in archive.namelist()]
    assert {match.group(1) for match in found if match} == {"p1", "p2", "p3"}


def test_every_file_of_the_archive_unpacks_intact():
    with zipfile.ZipFile(ARCHIVE) as archive:
        first_damaged = archive.testzip()
    assert first_damaged is None


def test_archive_is_the_only_one_under_docs():
    assert list(PAGES.parent.rglob("*.zip")) == [ARCHIVE]


def test_note_beside_the_archive_says_how_to_unpack_it_and_run_its_tests():
    note = (PAGES / "README.md").read_text(encoding="utf-8")
    markers = (r"experiment-tests\.zip", r"unzip|unpack|extract", r"\bpytest\b")
    assert [marker for marker in markers if not re.search(marker, note, re.IGNORECASE)] == []
