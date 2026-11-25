"""The checks that keep the trimmed suite from regrowing (.epf3/spec/test-suite-debloat.md, requirements 15 to 18, 21
and 22), loaded as a plugin by tests/conftest.py. Each failure message names the docs/MISTAKES.md entry it encodes.

Corpus guard (`real-data-in-gate`): a test that requests a fixture loading the real corpus and is not marked `realdata`
fails at setup. `item.fixturenames` is the whole closure, so a fixture that requests `corpus_root` is caught too.

Case budget (`cartesian-params`): at collection a test function with more than 16 cases fails the run, however the
cases arose. `@pytest.mark.spec_combinations("<spec item>", ...)` on the function raises its budget by one per named
item; it never exempts the function, and a marker naming nothing counts as absent.
"""

import pytest

CORPUS_FIXTURES = frozenset({"corpus_root"})
CASE_BUDGET = 16
BUDGET_MARKER = "spec_combinations"

CASES = pytest.StashKey[dict]()


def pytest_configure(config):
    config.addinivalue_line(
        "markers", f"{BUDGET_MARKER}(*spec_items): raises the function's 16-case budget by one per spec item named"
    )


def fail_if_corpus_unmarked(item):
    requested = CORPUS_FIXTURES.intersection(getattr(item, "fixturenames", ()))
    if requested and item.get_closest_marker("realdata") is None:
        pytest.fail(
            f"real-data-in-gate: {item.nodeid} requests {', '.join(sorted(requested))}, which loads the real corpus, "
            "and is not marked realdata. Check the code on a hand fixture, or mark the test realdata "
            "(docs/MISTAKES.md, real-data-in-gate).",
            pytrace=False,
        )


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    fail_if_corpus_unmarked(item)


def named_spec_items(item):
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
    cases[function] = (count + 1, CASE_BUDGET + len(named_spec_items(item)))


def pytest_collection_modifyitems(config):
    over = [(name, count, budget) for name, (count, budget) in config.stash.get(CASES, {}).items() if count > budget]
    if over:
        lines = [f"  {name}: {count} cases, budget {budget}" for name, count, budget in over]
        raise pytest.UsageError(
            "cartesian-params: test functions over their case budget. Write one case per equivalence partition and "
            f"its boundaries, or name each added combination's spec item in @pytest.mark.{BUDGET_MARKER}(...) "
            "(docs/MISTAKES.md, cartesian-params):\n" + "\n".join(lines)
        )
