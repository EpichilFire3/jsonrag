"""The three suite checks of tests/suite_checks.py (.epf3/spec/test-suite-debloat.md, requirements 15 to 17, 21 and 22),
run in-process by pytest's own plugin tester: each check fails a deliberately bad test, naming its docs/MISTAKES.md
entry, and passes a good one.

The CPU limit is lowered for these runs and a test burns a fraction of a second, so no test here costs real CPU."""

import pytest

pytest_plugins = ["pytester"]

BURN = """
import time

def burn(seconds):
    end = time.process_time() + seconds
    while time.process_time() < end:
        pass
"""


@pytest.fixture(autouse=True)
def plugins(pytester):
    pytester.makeconftest('pytest_plugins = ["tiers", "suite_checks"]')


@pytest.fixture
def low_cpu_limit(pytester):
    """Lowers the limit for the inner run only: the outer test burns CPU inside its own call phase, and the real limit
    is back by the time that phase ends."""
    pytester.makeconftest(
        """
        import suite_checks
        pytest_plugins = ["tiers", "suite_checks"]

        def pytest_configure(config):
            original = suite_checks.CPU_LIMIT_SECONDS
            suite_checks.CPU_LIMIT_SECONDS = 0.15
            config.add_cleanup(lambda: setattr(suite_checks, "CPU_LIMIT_SECONDS", original))
        """
    )


def test_the_corpus_guard_fails_an_unmarked_test_that_requests_the_corpus_and_passes_a_marked_one(pytester):
    pytester.makeconftest(
        """
        import pytest
        pytest_plugins = ["tiers", "suite_checks"]

        @pytest.fixture
        def corpus_root():
            return "the real corpus"

        @pytest.fixture
        def corpus_documents(corpus_root):
            return [corpus_root]
        """
    )
    pytester.makepyfile(
        """
        import pytest

        def test_unmarked_through_a_fixture_that_reads_the_corpus(corpus_documents):
            pass

        @pytest.mark.realdata
        def test_marked(corpus_root):
            pass

        def test_hand_input():
            pass
        """
    )
    result = pytester.runpytest_inprocess("--realdata")
    result.assert_outcomes(passed=2, errors=1)
    result.stdout.fnmatch_lines(["*real-data-in-gate: *test_unmarked_through_a_fixture_that_reads_the_corpus*"])


def count_cases(count, marker=""):
    return f"import pytest\n{marker}\n@pytest.mark.parametrize('n', range({count}))\ndef test_many(n):\n    pass\n"


def assert_over_budget(result, count, budget):
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    error = result.stderr.str()
    assert (f"test_many: {count} cases, budget {budget}" in error, "cartesian-params" in error) == (True, True)


def test_the_case_budget_fails_collection_of_a_function_over_16_cases_from_stacked_parametrize_decorators(pytester):
    pytester.makepyfile(
        "import pytest\n"
        "@pytest.mark.parametrize('a', range(3))\n@pytest.mark.parametrize('b', range(6))\n"
        "def test_many(a, b):\n    pass\n"
    )
    assert_over_budget(pytester.runpytest_inprocess(), 18, 16)


def test_the_case_budget_fails_collection_of_a_function_over_16_cases_from_a_parametrized_fixture(pytester):
    pytester.makepyfile(
        "import pytest\n"
        "@pytest.fixture(params=range(17))\ndef each(request):\n    return request.param\n"
        "def test_many(each):\n    pass\n"
    )
    assert_over_budget(pytester.runpytest_inprocess(), 17, 16)


def test_the_case_budget_passes_a_function_at_16_cases(pytester):
    pytester.makepyfile(count_cases(16))
    pytester.runpytest_inprocess().assert_outcomes(passed=16)


def test_a_marker_naming_two_spec_items_gives_a_budget_of_18(pytester):
    marker = "@pytest.mark.spec_combinations('Behaviour 6', 'Behaviour 8')"
    pytester.makepyfile(count_cases(18, marker))
    pytester.runpytest_inprocess().assert_outcomes(passed=18)
    pytester.makepyfile(count_cases(19, marker))
    assert_over_budget(pytester.runpytest_inprocess(), 19, 18)


@pytest.mark.parametrize("marker", ["@pytest.mark.spec_combinations()", "@pytest.mark.spec_combinations('  ')"])
def test_a_marker_naming_no_spec_item_counts_as_absent(pytester, marker):
    pytester.makepyfile(count_cases(17, marker))
    assert_over_budget(pytester.runpytest_inprocess(), 17, 16)


def test_the_cpu_limit_fails_a_setup_phase_over_the_limit_and_passes_one_under_it(pytester, low_cpu_limit):
    pytester.makepyfile(
        BURN
        + """
import pytest

@pytest.fixture
def heavy():
    burn(0.3)

def test_heavy_setup(heavy):
    pass

def test_light():
    pass
"""
    )
    result = pytester.runpytest_inprocess()
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*heavy-setup: the setup phase of *test_heavy_setup* used * CPU seconds*"])


def test_the_cpu_limit_counts_child_processes_in_a_call_phase_and_leaves_teardown_unmeasured(pytester, low_cpu_limit):
    pytester.makepyfile(
        BURN
        + f"""
import subprocess, sys
import pytest

@pytest.fixture
def heavy_teardown():
    yield
    burn(0.3)

def test_child_process_burns():
    subprocess.run([sys.executable, "-c", {BURN!r} + "burn(0.3)"], check=True)

def test_teardown_is_not_measured(heavy_teardown):
    pass
"""
    )
    result = pytester.runpytest_inprocess()
    result.assert_outcomes(passed=1, failed=1)
    result.stdout.fnmatch_lines(["*heavy-setup: the call phase of *test_child_process_burns* used * CPU seconds*"])


def test_the_cpu_limit_fails_every_test_outside_the_tier_that_requests_a_heavy_shared_fixture(pytester, low_cpu_limit):
    pytester.makepyfile(
        BURN
        + """
import pytest

@pytest.fixture(scope="module")
def heavy_build():
    burn(0.3)

@pytest.mark.realdata
def test_exempt_test_builds_it(heavy_build):
    pass

def test_a_later_test_shares_the_build(heavy_build):
    pass
"""
    )
    result = pytester.runpytest_inprocess("--realdata")
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*heavy-setup: the shared fixture heavy_build (module scope) used * CPU seconds*"])


def test_the_cpu_limit_counts_a_shared_build_that_another_worker_did(pytester, low_cpu_limit, monkeypatch):
    # Under xdist a build_once fixture is built on one worker and only loaded on the others: the second run stands for
    # such a worker, finding the value another run built, through the cache both runs share.
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    pytester.mkdir("shared")
    pytester.makepyfile(
        BURN
        + """
import pytest
from build_once import build_once

@pytest.fixture(scope="session")
def heavy_build(tmp_path_factory):
    return build_once(tmp_path_factory, "heavy", lambda: burn(0.3))

@pytest.mark.realdata
def test_exempt_test_builds_it(heavy_build):
    pass

def test_unmarked_test_loads_it(heavy_build):
    pass
"""
    )
    basetemp = f"--basetemp={pytester.path / 'shared' / 'base'}"
    pytester.runpytest_inprocess(basetemp, "--realdata", "-m", "realdata").assert_outcomes(passed=1)
    result = pytester.runpytest_inprocess(basetemp)
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*heavy-setup: the shared fixture heavy_build (session scope) used * CPU seconds*"])
