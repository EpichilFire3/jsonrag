"""build_once builds a value once per session: serially a plain call, under xdist one build shared by every worker."""

import os
import subprocess
import sys
from pathlib import Path

from build_once import build_once

TESTS = Path(__file__).parent


def test_it_returns_what_build_returns(tmp_path_factory):
    assert build_once(tmp_path_factory, "returns-key", lambda: {"a": 1}) == {"a": 1}


def test_serially_it_calls_build(tmp_path_factory):
    if "PYTEST_XDIST_WORKER" in os.environ:
        return  # under xdist the same call is the once-per-session path, covered below
    calls = []
    build_once(tmp_path_factory, "serial-key", lambda: calls.append(1))
    assert calls == [1]


def test_under_two_workers_the_value_is_built_once(tmp_path):
    log = tmp_path / "build.log"
    env = {**os.environ, "BUILD_LOG": str(log), "PYTHONPATH": str(TESTS)}
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-n", "2", "-p", "no:cacheprovider", "-q", str(TESTS / "build_once_probe.py")],
        check=False,
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "8 passed" in run.stdout
    assert log.read_text().splitlines() == ["built"]
