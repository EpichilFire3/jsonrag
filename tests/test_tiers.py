"""The real-data tier (.epf3/spec/test-suite-debloat.md, requirements 1, 2, 4 and 20), run in-process by pytest's own
plugin tester over a sample module holding one test of each combination of the tier's marker and another marker.

A `realdata` test that a run selects is reported deselected and never executes, whichever way it was selected; the sample's
real-data tests fail when they run, so a test that ran shows as a failure, not as a missing pass."""

import pytest

pytest_plugins = ["pytester"]

SAMPLE = """
import pytest

@pytest.mark.realdata
def test_realdata():
    raise AssertionError("a real-data test ran")

@pytest.mark.realdata
@pytest.mark.other
def test_realdata_and_other():
    raise AssertionError("a real-data test of another marker ran")

@pytest.mark.other
def test_other():
    pass

def test_hand_input():
    pass
"""
REALDATA_ONLY = """
import pytest

@pytest.mark.realdata
def test_other_realdata():
    raise AssertionError("a real-data test ran")
"""


@pytest.fixture(name="sample")
def build_sample(pytester):
    pytester.makeconftest(
        """
        pytest_plugins = ["tiers"]

        def pytest_configure(config):
            config.addinivalue_line("markers", "other: a marker that names no tier")
        """
    )
    pytester.makepyfile(test_sample=SAMPLE, test_other=REALDATA_ONLY)
    return pytester


@pytest.mark.parametrize(
    "selection",
    [
        pytest.param(["test_sample.py::test_realdata"], id="node-id"),
        pytest.param(["test_sample.py::test_realdata_and_other"], id="node-id-of-a-test-with-another-marker-too"),
        pytest.param(["test_other.py"], id="file"),
        pytest.param(["-m", "realdata"], id="marker-expression"),
        pytest.param(["test_other.py", "test_sample.py::test_realdata"], id="several-files-as-the-radius-selects"),
    ],
)
def test_a_realdata_test_a_run_selects_is_deselected_without_the_flag(sample, selection):
    result = sample.runpytest_inprocess(*selection)
    assert (result.parseoutcomes().get("deselected", 0) > 0, "failed" in result.parseoutcomes()) == (True, False)


def test_the_flag_with_the_realdata_marker_runs_the_realdata_tier_alone(sample):
    result = sample.runpytest_inprocess("--realdata", "-m", "realdata")
    result.assert_outcomes(failed=3, deselected=2)


def test_the_flag_alone_runs_every_test_the_run_selects_and_the_realdata_tier(sample):
    result = sample.runpytest_inprocess("--realdata")
    result.assert_outcomes(failed=3, passed=2)


def test_the_flag_with_another_marker_expression_lifts_only_the_deselection(sample):
    result = sample.runpytest_inprocess("--realdata", "-m", "other")
    result.assert_outcomes(failed=1, passed=1, deselected=3)


def test_no_flag_runs_the_tests_outside_the_realdata_tier_only(sample):
    result = sample.runpytest_inprocess()
    result.assert_outcomes(passed=2, deselected=3)


def test_a_test_marked_realdata_and_another_marker_is_deselected_without_the_flag_whatever_the_expression(sample):
    result = sample.runpytest_inprocess("-m", "other")
    result.assert_outcomes(passed=1, deselected=4)
