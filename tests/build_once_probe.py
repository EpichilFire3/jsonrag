"""The session fixture the build_once test runs under two xdist workers (not collected by default: no test_ prefix)."""

import os

import pytest
from build_once import build_once


def build():
    with open(os.environ["BUILD_LOG"], "a") as log:
        log.write("built\n")
    return {"numbers": [1, 2, 3]}


@pytest.fixture(scope="session")
def value(tmp_path_factory):
    return build_once(tmp_path_factory, "probe", build)


@pytest.mark.parametrize("n", range(8))
def test_value(value, n):
    assert value == {"numbers": [1, 2, 3]}
