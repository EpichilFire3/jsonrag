"""The real-data and phase 1 tiers (.epf3/spec/test-suite-debloat.md, requirements 1, 2, 4 and 20), run in-process by
pytest's own plugin tester over a sample module holding one test of each tier combination.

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
@pytest.mark.p1
def test_realdata_and_p1():
    raise AssertionError("a real-data p1 test ran")

@pytest.mark.p1
def test_p1():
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
    pytester.makeconftest('pytest_plugins = ["tiers"]')
    pytester.makepyfile(test_sample=SAMPLE, test_other=REALDATA_ONLY)
    return pytester


@pytest.mark.parametrize(
    "selection",
    [
        pytest.param(["test_sample.py::test_realdata"], id="node-id"),
        pytest.param(["test_sample.py::test_realdata_and_p1"], id="node-id-of-a-realdata-p1-test"),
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
    result = sample.runpytest_inprocess("--realdata", "-m", "p1")
    result.assert_outcomes(failed=1, passed=1, deselected=3)


def test_no_flag_runs_the_hand_input_and_p1_tests_only(sample):
    result = sample.runpytest_inprocess()
    result.assert_outcomes(passed=2, deselected=3)


def test_a_test_marked_realdata_and_p1_is_deselected_without_the_flag_whatever_the_expression(sample):
    result = sample.runpytest_inprocess("-m", "p1")
    result.assert_outcomes(passed=1, deselected=4)


def test_every_test_under_p1_retrieval_carries_the_p1_marker(request):
    unmarked = [
        item.nodeid
        for item in request.session.items
        if "p1_retrieval" in item.path.parts and item.get_closest_marker("p1") is None
    ]
    assert unmarked == []
