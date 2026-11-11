"""Temporary git repositories, run directories and run endings for the run tests.

The run gate reads git in the repository it is given, and a recorded run reads the corpus checksum
list there, so each test builds its own repository through git itself: an integration branch named
`development` (.spec/p1-harness-core.md, requirement 24), a .gitignore that ignores the corpus data
directory the way the pinned corpus is ignored, and the corpus checksum list at
eval/corpus/SHA256SUMS. Git runs with no global or system configuration, a fixed identity, a pinned
commit date and a ceiling at the test's temporary directory, all set in the environment so the code
under test runs git the same way, and neither the user's git settings, the clock, nor a repository
above the test reaches a result.

A ToyRepository method arranges one working tree, one HEAD position or one broken repository; the
tests choose among them in their parametrize tables.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

PINNED_COMMIT_DATE = "1794225600 +0000"
CHECKSUM_LIST_PATH = "eval/corpus/SHA256SUMS"
CORPUS_CHECKSUM_LIST = (
    "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08  data/openapi/petstore.json\n"
    "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae  data/postman/acme.postman_collection.json\n"
)
GIT_LOCATION_VARIABLES = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
)
RUN_END_DEFAULTS = {
    "config": '[run]\npartition = "operation"\n',
    "model_revisions": {"BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"},
    "cost_usd": 0.4375,
    "credit_before": 12.5,
    "credit_after": 12.0625,
    "diagnostics": (),
    "tables": {"operation-bge-small": "query,recall_at_10\nq-001,0.82\n"},
    "failed_cells": (),
    "stopped": False,
    "verdict": None,
}


class ToyRepository:
    """A git repository built for one test, with `development` as its integration branch."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def git(self, *args: str) -> str:
        """Run git in the repository and return what it printed."""
        completed = subprocess.run(
            ["git", *args],
            cwd=self.path,
            capture_output=True,
            text=True,
            check=True,
        )
        return completed.stdout.strip()

    def head(self) -> str:
        """The commit HEAD points at."""
        return self.git("rev-parse", "HEAD")

    def write(self, relative: str, text: str) -> None:
        """Write a file in the working tree, byte for byte as UTF-8, without staging it."""
        target = self.path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))

    def commit_all(self, message: str) -> str:
        """Stage every change in the working tree, commit it, and return the new commit."""
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message", message)
        return self.head()

    # Working trees. Each leaves HEAD at the tip of development.

    def leave_as_committed(self) -> None:
        """The tree exactly as the last commit left it."""

    def modify_tracked_file(self) -> None:
        self.write("README.md", "Edited after the last commit.\n")

    def stage_change(self) -> None:
        self.write("README.md", "Edited and staged, never committed.\n")
        self.git("add", "README.md")

    def add_untracked_file(self) -> None:
        self.write("notes.txt", "Scratch notes, never added.\n")

    def delete_tracked_file(self) -> None:
        (self.path / "README.md").unlink()

    def add_ignored_corpus_file(self) -> None:
        self.write("eval/corpus/data/openapi/petstore.json", '{"openapi": "3.0.3"}\n')

    # HEAD positions. Each leaves the tree clean.

    def commit_off_development(self) -> None:
        """HEAD on a branch whose last commit development has not merged."""
        self.git("checkout", "--quiet", "-b", "feat/toy-experiment")
        self.write("experiment.toml", 'partition = "operation"\n')
        self.commit_all("Try an experiment development has not merged")

    def commit_orphan_history(self) -> None:
        """HEAD on a history that shares no commit with development."""
        self.git("checkout", "--quiet", "--orphan", "unrelated")
        self.write("unrelated.txt", "A history that shares no commit with development.\n")
        self.commit_all("Start a history unrelated to development")

    def drop_development(self) -> None:
        """No development ref at all: the branch is renamed to main."""
        self.git("branch", "--move", "development", "main")

    def detach_at_older_commit(self) -> None:
        """HEAD detached at a commit development has since moved past."""
        self.write("CHANGELOG.md", "A second commit on development.\n")
        self.commit_all("Move development on")
        self.git("checkout", "--quiet", "--detach", "HEAD~1")

    def check_out_merged_branch(self) -> None:
        """HEAD on a branch development merged and then moved past."""
        self.git("checkout", "--quiet", "-b", "feat/merged-experiment")
        self.write("experiment.toml", 'partition = "operation"\n')
        self.commit_all("Add an experiment development will merge")
        self.git("checkout", "--quiet", "development")
        self.git("merge", "--quiet", "--ff-only", "feat/merged-experiment")
        self.write("CHANGELOG.md", "Development moved past the merge.\n")
        self.commit_all("Move development past the merge")
        self.git("checkout", "--quiet", "feat/merged-experiment")

    # Broken repositories, where git itself fails.

    def corrupt_index(self) -> None:
        """git status fails: the index is not an index."""
        (self.path / ".git" / "index").write_bytes(b"not a git index\n")

    def unborn_head(self) -> None:
        """git rev-parse HEAD fails: HEAD names a branch with no commit."""
        self.git("symbolic-ref", "HEAD", "refs/heads/unborn")

    def remove_git_directory(self) -> None:
        """Every git command fails: the directory is no longer a repository."""
        shutil.rmtree(self.path / ".git")


@pytest.fixture
def toy_repo(tmp_path, monkeypatch):
    """A clean repository whose HEAD is the tip of `development`, holding one commit with a README,
    a .gitignore that ignores eval/corpus/data/, and the corpus checksum list."""
    global_config = tmp_path / "gitconfig"
    global_config.write_text("", encoding="utf-8")
    for name in GIT_LOCATION_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Toy Runner")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "toy-runner@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Toy Runner")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "toy-runner@example.invalid")
    monkeypatch.setenv("GIT_AUTHOR_DATE", PINNED_COMMIT_DATE)
    monkeypatch.setenv("GIT_COMMITTER_DATE", PINNED_COMMIT_DATE)
    path = tmp_path / "repo"
    path.mkdir()
    repo = ToyRepository(path)
    repo.git("init", "--quiet")
    repo.git("symbolic-ref", "HEAD", "refs/heads/development")
    repo.write("README.md", "A toy repository for the run tests.\n")
    repo.write(".gitignore", "eval/corpus/data/\n")
    repo.write(CHECKSUM_LIST_PATH, CORPUS_CHECKSUM_LIST)
    repo.commit_all("Start the toy repository")
    return repo


@pytest.fixture
def run_directory(tmp_path):
    """An empty directory for a run to write its tables, manifest and verdict into."""
    directory = tmp_path / "run"
    directory.mkdir()
    return directory


@pytest.fixture
def run_end_fields():
    """Build the fields of a RunEnd: a run that finished its one cell, holding no verdict, changed by
    the fields given. A test passes every field it asserts on, so its expectation is in its own
    file."""

    def build(**changes):
        return {**RUN_END_DEFAULTS, **changes}

    return build
