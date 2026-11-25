"""build_once builds a value once per session: serially a plain call, under xdist one build shared by every worker."""

import os
import threading
from types import SimpleNamespace

from build_once import build_once


def test_it_returns_what_build_returns(tmp_path_factory):
    assert build_once(tmp_path_factory, "returns-key", lambda: {"a": 1}) == {"a": 1}


def test_serially_it_calls_build(tmp_path_factory):
    if "PYTEST_XDIST_WORKER" in os.environ:
        return  # under xdist the same call is the once-per-session path, covered below
    calls = []
    build_once(tmp_path_factory, "serial-key", lambda: calls.append(1))
    assert calls == [1]


def test_under_two_workers_the_value_is_built_once(tmp_path, monkeypatch):
    # Two workers under xdist share the parent of their own basetemps; two threads with their own file locks
    # contend for the same lock file as two worker processes do.
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    calls = []
    both_ready = threading.Barrier(2)
    results = []
    second_is_calling = threading.Event()

    def build():
        calls.append(1)
        # Hold the build open until the second worker is about to call build_once, so it contends for the lock.
        second_is_calling.wait(timeout=30)
        return {"numbers": [1, 2, 3]}

    def worker(name):
        both_ready.wait()
        factory = SimpleNamespace(getbasetemp=lambda: tmp_path / name)
        if name == "popen-gw1":
            second_is_calling.set()
        results.append(build_once(factory, "probe", build))

    threads = [threading.Thread(target=worker, args=(name,)) for name in ("popen-gw0", "popen-gw1")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert (len(calls), results) == (1, [{"numbers": [1, 2, 3]}] * 2)
