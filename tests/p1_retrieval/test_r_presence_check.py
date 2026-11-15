"""The R presence check: find_missing_r names whichever of Rscript, lme4 and emmeans is
absent, and is empty when the analysis can run (.spec/p1-retrieval-build.md, failure 22).

A machine without one of them is made the only ways a black box can: Rscript by a PATH holding no
Rscript, an R package by pointing R at a library that holds every installed package but that one
(the r_library_without fixture, tests/p1_retrieval/conftest.py). Rscript itself is real throughout; the
bundle declares it installed on this machine."""

import pytest

from p1_retrieval.analysis import find_missing_r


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
