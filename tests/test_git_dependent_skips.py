"""The tests that read git history beyond the checked-out commit, or need a git checkout at all, skip with a reason that
names what is missing when they run in a shallow clone or in a source download without .git; in a full clone they run as
before (Behaviour 76).

The tests under test are the suite's own: the history test compares each finished experiment record with commit
63c4d901 through git diff, and two licence tests list the tracked files through git ls-files and git grep. Each case
here lays out a small source tree in a toy repository (tests/conftest.py's toy_repo: git with no global or system
configuration and a ceiling at the test's temporary directory): a copy of the suite's top-level files, its conftest,
plugins and helpers among them, and of tests/docs, an empty-but-present directory per finished record, and a REUSE.toml
at the root. That tree is committed on top of the toy repository's first commit, and then read in one of three forms:

- a source download: the tree copied without .git;
- a shallow clone: git clone --depth 1 over file://, which holds the second commit alone;
- a full clone: git clone over file://.

The suite's tests then run in a separate pytest process in that tree, and their outcomes and skip reasons are read from
its JUnit report. The reason is free text, so it is read by markers in any case: a source download lacks git or a
checkout or a repository; a shallow clone lacks the history, the commit 63c4d901, or is named shallow."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

TESTS = Path(__file__).resolve().parent
HISTORY_FILE = "tests/docs/test_experiment_record_checksums.py"
HISTORY_TEST = "test_finished_record_is_as_it_was_before_the_archive"
RECORDS = (
    "phase_0/P0-embed-screen",
    "phase_0/P0-llm-frontier",
    "phase_0/P0-llm-screen",
    "phase_1/P1-embed-followup",
    "phase_1/P1-retrieval",
    "phase_2/P2-assembly",
    "phase_3/P3-agent",
)
HISTORY_CASES = tuple(f"{HISTORY_TEST}[{record}]" for record in RECORDS)
LICENCES_FILE = "tests/docs/test_repository_licences.py"
CHECKOUT_CASES = (
    "test_repository_holds_one_reuse_file_at_its_root",
    "test_no_code_file_carries_a_licence_header",
)
NODES = (
    f"{HISTORY_FILE}::{HISTORY_TEST}",
    *(f"{LICENCES_FILE}::{name}" for name in CHECKOUT_CASES),
)
NAMES_THE_MISSING_CHECKOUT = r"\bgit\b|checkout|repositor"
NAMES_THE_MISSING_HISTORY = r"histor|shallow|63c4d901|\bcommit"


def lay_out_tree(repo):
    """Commit the source tree the suite's git tests read on top of the toy repository's first commit."""
    (repo.path / "tests").mkdir()
    for path in TESTS.glob("*.py"):
        shutil.copy2(path, repo.path / "tests" / path.name)
    shutil.copytree(TESTS / "docs", repo.path / "tests" / "docs", ignore=shutil.ignore_patterns("__pycache__"))
    for record in RECORDS:
        repo.write(f"experiments/{record}/README.md", "A finished record.\n")
    repo.write("REUSE.toml", 'version = 1\n\n[[annotations]]\npath = "**"\nSPDX-License-Identifier = "MIT"\n')
    repo.commit_all("Lay out the source tree")


def clone(repo, target, *options):
    subprocess.run(
        ["git", "clone", "--quiet", *options, f"file://{repo.path}", str(target)],
        check=True,
        capture_output=True,
    )
    return target


def run_suite_tests(root, report):
    """Run the suite's git tests in a separate pytest process rooted at root; each case's (outcome, skip reason)."""
    environment = {name: value for name, value in os.environ.items() if not name.startswith(("PYTEST_", "COV_CORE_"))}
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
            f"--rootdir={root}",
            f"--junitxml={report}",
            *(f"{root}/{node}" for node in NODES),
        ],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    return {case.get("name"): read_outcome(case) for case in ElementTree.parse(report).getroot().iter("testcase")}


def read_outcome(case):
    """("skipped", reason), ("failed", ""), ("error", "") or ("passed", "") for one JUnit test case."""
    skipped = case.find("skipped")
    if skipped is not None:
        return ("skipped", skipped.get("message", ""))
    if case.find("failure") is not None:
        return ("failed", "")
    if case.find("error") is not None:
        return ("error", "")
    return ("passed", "")


def named(outcomes, cases, marker):
    """For each case, whether it skipped and whether its reason matches the marker in any case."""
    found = {name: outcomes.get(name, ("not run", "")) for name in cases}
    return {name: (status, bool(re.search(marker, reason, re.IGNORECASE))) for name, (status, reason) in found.items()}


def source_download(toy_repo, tmp_path):
    lay_out_tree(toy_repo)
    target = tmp_path / "download"
    shutil.copytree(toy_repo.path, target, ignore=shutil.ignore_patterns(".git"))
    return target


def test_history_test_skips_in_a_source_download_naming_the_missing_git_checkout(toy_repo, tmp_path):
    outcomes = run_suite_tests(source_download(toy_repo, tmp_path), tmp_path / "report.xml")
    assert named(outcomes, HISTORY_CASES, NAMES_THE_MISSING_CHECKOUT) == dict.fromkeys(HISTORY_CASES, ("skipped", True))


def test_checkout_tests_skip_in_a_source_download_naming_the_missing_git_checkout(toy_repo, tmp_path):
    outcomes = run_suite_tests(source_download(toy_repo, tmp_path), tmp_path / "report.xml")
    assert named(outcomes, CHECKOUT_CASES, NAMES_THE_MISSING_CHECKOUT) == dict.fromkeys(
        CHECKOUT_CASES, ("skipped", True)
    )


def test_history_test_skips_in_a_shallow_clone_naming_the_missing_history(toy_repo, tmp_path):
    lay_out_tree(toy_repo)
    shallow = clone(toy_repo, tmp_path / "shallow", "--depth", "1")
    outcomes = run_suite_tests(shallow, tmp_path / "report.xml")
    assert named(outcomes, HISTORY_CASES, NAMES_THE_MISSING_HISTORY) == dict.fromkeys(HISTORY_CASES, ("skipped", True))


def test_checkout_tests_run_and_pass_in_a_full_clone(toy_repo, tmp_path):
    lay_out_tree(toy_repo)
    full = clone(toy_repo, tmp_path / "full")
    outcomes = run_suite_tests(full, tmp_path / "report.xml")
    assert {name: outcomes.get(name, ("not run", ""))[0] for name in CHECKOUT_CASES} == dict.fromkeys(
        CHECKOUT_CASES, "passed"
    )
