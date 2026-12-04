"""The real-data test tier, loaded as a plugin by tests/conftest.py.

`realdata` marks a test that reads the real corpus or loads the real embedding model. It is deselected in every run unless the run passes `--realdata`,
whichever way the run selected it (a node id, a file, a marker expression or the radius selection) and whatever other
marker it carries. `--realdata -m realdata` then runs that tier alone; any other marker expression, or none, selects as it
would without the flag, so a bare `--realdata` adds the tier to a run. A default `-m` expression was rejected for this:
any command that passes its own expression overrides it, and the radius selection would still select by import.
"""


def pytest_addoption(parser):
    parser.addoption(
        "--realdata",
        action="store_true",
        default=False,
        help="Run the tests marked realdata too; they are deselected otherwise, whatever else selected them.",
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "realdata: the real-data tier; runs only with --realdata")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--realdata"):
        return
    deselected = [item for item in items if item.get_closest_marker("realdata")]
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = [item for item in items if item not in deselected]
