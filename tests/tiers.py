"""The two test tiers outside the merge gate's wide run, loaded as a plugin by tests/conftest.py.

`realdata` marks a test that reads the real corpus or loads the real embedding model. It is deselected in every run unless the run passes `--realdata`,
whichever way the run selected it (a node id, a file, a marker expression or the radius selection) and whatever other
marker it carries. `--realdata -m realdata` then runs that tier alone; any other marker expression, or none, selects as it
would without the flag, so a bare `--realdata` adds the tier to a run. A default `-m` expression was rejected for this:
any command that passes its own expression overrides it, and the radius selection would still select by import.

`p1` marks the finished phase 1 experiment's tests, which are every test under tests/p1_retrieval. The wide run excludes
them with `-m "not p1"`; the full suite and a radius selection include them, because neither filters by marker.

The collection hook runs first, so the `p1` marker exists before pytest's own `-m` selection reads it.
"""

from pathlib import Path

import pytest

P1_DIRECTORY = Path(__file__).parent / "p1_retrieval"


def pytest_addoption(parser):
    parser.addoption(
        "--realdata",
        action="store_true",
        default=False,
        help="Run the tests marked realdata too; they are deselected otherwise, whatever else selected them.",
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "realdata: the real-data tier; runs only with --realdata")
    config.addinivalue_line("markers", "p1: the finished phase 1 experiment's tests; the wide run excludes them")


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    for item in items:
        if P1_DIRECTORY in item.path.parents:
            item.add_marker(pytest.mark.p1)
    if config.getoption("--realdata"):
        return
    deselected = [item for item in items if item.get_closest_marker("realdata")]
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = [item for item in items if item not in deselected]
