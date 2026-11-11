"""Temporary git repositories and run directories for the run tests.

The run gate reads git in the repository it is given, and a recorded run reads the corpus checksum
list there, so each test builds its own repository through git itself: an integration branch named
`development` (.spec/p1-harness-core.md, requirement 24), a .gitignore that ignores the corpus data
directory the way the pinned corpus is ignored, and the corpus checksum list at
eval/corpus/SHA256SUMS. Git runs with no global or system configuration, a fixed identity and a
pinned commit date, set in the environment so the code under test runs git the same way, and
neither the user's git settings nor the clock reach a result.
"""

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


@pytest.fixture
def toy_repo(tmp_path, monkeypatch):
    """A clean repository whose HEAD is the tip of `development`, holding one commit with a README,
    a .gitignore that ignores eval/corpus/data/, and the corpus checksum list."""
    global_config = tmp_path / "gitconfig"
    global_config.write_text("", encoding="utf-8")
    for name in GIT_LOCATION_VARIABLES:
        monkeypatch.delenv(name, raising=False)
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
