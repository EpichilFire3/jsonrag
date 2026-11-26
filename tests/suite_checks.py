"""The three checks that keep the trimmed suite from regrowing (.epf3/spec/test-suite-debloat.md, requirements 15 to 18,
21 and 22), loaded as a plugin by tests/conftest.py. Each failure message names the docs/MISTAKES.md entry it encodes.

Corpus guard (`real-data-in-gate`): a test that requests a fixture loading the real corpus and is not marked `realdata`
fails at setup. `item.fixturenames` is the whole closure, so a fixture that requests `corpus_root` is caught too.

Case budget (`cartesian-params`): at collection a test function with more than 16 cases fails the run, however the
cases arose. `@pytest.mark.spec_combinations("<spec item>", ...)` on the function raises its budget by one per named
item; it never exempts the function, and a marker naming nothing counts as absent.

CPU limit (`heavy-setup`): a setup or call phase of a test outside the `realdata` and `p1` tiers fails past 30 CPU
seconds, the process and its finished child processes together; teardown is not measured. A module- or
session-scoped fixture's build is measured on its own, and every non-exempt test that requests it fails, whichever
test triggered the build, so the result does not depend on run order or on how xdist splits the tests. The limit is off
while the run measures coverage (pytest-cov active): tracing multiplies CPU time, so it would measure the tracer.
"""

import contextlib

import pytest
from build_once import BUILD_CPU_SECONDS, measure_cpu_seconds

CORPUS_FIXTURES = frozenset({"corpus_root"})
CASE_BUDGET = 16
CPU_LIMIT_SECONDS = 30.0
BUDGET_MARKER = "spec_combinations"

CASES = pytest.StashKey[dict]()
BUILD_COSTS = pytest.StashKey[dict]()
OPEN_BUILDS = pytest.StashKey[list]()


def pytest_configure(config):
    config.addinivalue_line(
        "markers", f"{BUDGET_MARKER}(*spec_items): raises the function's 16-case budget by one per spec item named"
    )


def is_exempt_from_cpu_limit(item):
    is_measuring_coverage = item.config.pluginmanager.get_plugin("_cov") is not None
    return (
        is_measuring_coverage
        or item.get_closest_marker("realdata") is not None
        or item.get_closest_marker("p1") is not None
    )


def fail_if_corpus_unmarked(item):
    requested = CORPUS_FIXTURES.intersection(item.fixturenames)
    if requested and item.get_closest_marker("realdata") is None:
        pytest.fail(
            f"real-data-in-gate: {item.nodeid} requests {', '.join(sorted(requested))}, which loads the real corpus, "
            "and is not marked realdata. Check the code on a hand fixture, or mark the test realdata "
            "(docs/MISTAKES.md, real-data-in-gate).",
            pytrace=False,
        )


def fail_heavy_shared_build(item):
    if is_exempt_from_cpu_limit(item):
        return
    costs = item.config.stash.get(BUILD_COSTS, {})
    for name, definitions in item._fixtureinfo.name2fixturedefs.items():
        used = costs.get(definitions[-1], 0.0)
        if used > CPU_LIMIT_SECONDS:
            pytest.fail(
                f"heavy-setup: the shared fixture {name} ({definitions[-1].scope} scope) used {used:.1f} CPU seconds "
                f"to build, over the {CPU_LIMIT_SECONDS:g} second limit, and {item.nodeid} requests it. Build a "
                "smaller one, or move the tests that need it to the realdata or p1 tier "
                "(docs/MISTAKES.md, heavy-setup).",
                pytrace=False,
            )


@contextlib.contextmanager
def limit_cpu(item, phase):
    start = measure_cpu_seconds()
    yield
    used = measure_cpu_seconds() - start
    if used > CPU_LIMIT_SECONDS and not is_exempt_from_cpu_limit(item):
        pytest.fail(
            f"heavy-setup: the {phase} phase of {item.nodeid} used {used:.1f} CPU seconds, over the "
            f"{CPU_LIMIT_SECONDS:g} second limit. Build a smaller fixture or share the build, or move the test to "
            "the realdata or p1 tier (docs/MISTAKES.md, heavy-setup).",
            pytrace=False,
        )


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item):
    fail_if_corpus_unmarked(item)
    with limit_cpu(item, "setup"):
        result = yield
        fail_heavy_shared_build(item)
    return result


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    with limit_cpu(item, "call"):
        return (yield)


@pytest.hookimpl(wrapper=True)
def pytest_fixture_setup(fixturedef, request):
    """Records what a shared fixture's build cost by itself: fixtures built inside its own setup are taken out."""
    if fixturedef.scope == "function":
        return (yield)
    stash = request.config.stash
    open_builds = stash.setdefault(OPEN_BUILDS, [])
    open_builds.append(0.0)
    builds_seen = len(BUILD_CPU_SECONDS)
    start = measure_cpu_seconds()
    try:
        return (yield)
    finally:
        total = measure_cpu_seconds() - start
        # build_once under xdist loads a value another worker built: the cost it recorded beside the value is the
        # build's, whichever worker ran it.
        recorded = max(BUILD_CPU_SECONDS[builds_seen:], default=0.0)
        stash.setdefault(BUILD_COSTS, {})[fixturedef] = max(total - open_builds.pop(), recorded)
        if open_builds:
            open_builds[-1] += total


def list_named_spec_items(item):
    return [
        arg
        for marker in item.own_markers
        if marker.name == BUDGET_MARKER
        for arg in marker.args
        if isinstance(arg, str) and arg.strip()
    ]


def pytest_itemcollected(item):
    """Counts before any selection (-k, -m, the realdata deselection), so a selection cannot hide an over-budget
    function.

    A realdata function is not counted: its cases are the corpus's documents, one each, not a table anyone wrote."""
    if item.get_closest_marker("realdata") is not None:
        return
    function = item.nodeid.partition("[")[0]
    cases = item.config.stash.setdefault(CASES, {})
    count, _budget = cases.get(function, (0, 0))
    cases[function] = (count + 1, CASE_BUDGET + len(list_named_spec_items(item)))


def pytest_collection_modifyitems(config):
    over = [(name, count, budget) for name, (count, budget) in config.stash.get(CASES, {}).items() if count > budget]
    if over:
        lines = [f"  {name}: {count} cases, budget {budget}" for name, count, budget in over]
        raise pytest.UsageError(
            "cartesian-params: test functions over their case budget. Write one case per equivalence partition and "
            f"its boundaries, or name each added combination's spec item in @pytest.mark.{BUDGET_MARKER}(...) "
            "(docs/MISTAKES.md, cartesian-params):\n" + "\n".join(lines)
        )
