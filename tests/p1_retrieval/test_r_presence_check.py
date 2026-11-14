"""The R presence check: find_missing_r names whichever of Rscript, lme4 and emmeans is
absent, and is empty when the analysis can run (.spec/p1-retrieval-build.md, failure 22).

A machine without one of them is made the only ways a black box can: Rscript by a PATH holding no
Rscript, an R package by pointing R at a library that holds every installed package but that one.
Rscript itself is real throughout; the bundle declares it installed on this machine."""

import shutil
import subprocess
from pathlib import Path

import pytest

from p1_retrieval.analysis import find_missing_r

# R code printing, one per line, the package libraries R searches besides its base library.
LIBRARIES_BESIDE_THE_BASE = 'cat(setdiff(normalizePath(.libPaths()), normalizePath(.Library)), sep = "\\n")'

# The environment variables naming R's start-up files. Each is pointed at an empty file so that no
# user or site start-up file can put the real libraries back on R's search path.
R_START_UP_FILES = ("R_ENVIRON", "R_ENVIRON_USER", "R_PROFILE", "R_PROFILE_USER")


@pytest.fixture
def r_library_without(tmp_path, monkeypatch):
    """Make R see every installed package except the ones named, with Rscript still on the path."""
    listed = subprocess.run(
        [shutil.which("Rscript"), "-e", LIBRARIES_BESIDE_THE_BASE],
        capture_output=True,
        text=True,
        check=True,
    )
    libraries = [Path(line) for line in listed.stdout.splitlines()]
    installed = {package.name: package for library in reversed(libraries) for package in library.iterdir()}
    empty_file = tmp_path / "empty"
    empty_file.write_text("")

    def without(*hidden):
        library = tmp_path / "library"
        library.mkdir()
        kept = {name: package for name, package in installed.items() if name not in hidden}
        for name, package in kept.items():
            (library / name).symlink_to(package)
        monkeypatch.setenv("R_LIBS_USER", str(library))
        monkeypatch.setenv("R_LIBS_SITE", str(library))
        monkeypatch.delenv("R_LIBS", raising=False)
        for variable in R_START_UP_FILES:
            monkeypatch.setenv(variable, str(empty_file))

    return without


def test_presence_check_names_nothing_when_rscript_lme4_and_emmeans_are_installed():
    assert find_missing_r() == []


def test_presence_check_names_rscript_when_no_rscript_is_on_the_path(tmp_path, monkeypatch):
    empty_bin = tmp_path / "bin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))
    assert "Rscript" in find_missing_r()


@pytest.mark.parametrize(
    ("hidden", "expected"),
    [
        pytest.param((), [], id="all-installed"),
        pytest.param(("lme4",), ["lme4"], id="lme4-absent"),
        pytest.param(("emmeans",), ["emmeans"], id="emmeans-absent"),
        pytest.param(("lme4", "emmeans"), ["emmeans", "lme4"], id="lme4-and-emmeans-absent"),
    ],
)
def test_presence_check_names_each_r_package_that_is_not_installed(hidden, expected, r_library_without):
    r_library_without(*hidden)
    assert sorted(find_missing_r()) == expected
