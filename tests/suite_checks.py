"""The checks that keep the trimmed suite from regrowing (.epf3/spec/test-suite-debloat.md, requirements 15 to 18, 21
and 22), loaded as a plugin by tests/conftest.py. Each failure message names the docs/MISTAKES.md entry it encodes.

Corpus guard (`real-data-in-gate`): a test that requests a fixture loading the real corpus and is not marked `realdata`
fails at setup. `item.fixturenames` is the whole closure, so a fixture that requests `corpus_root` is caught too.
"""

import pytest

CORPUS_FIXTURES = frozenset({"corpus_root"})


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
