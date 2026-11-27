"""The 3-large drift check and its sample (.epf3/spec/p3-agent-card.md, requirements 41 and 46; Addendum 1,
requirement 70; ticket #99 criterion 6).

The drift check re-embeds 50 cached 3-large texts drawn by seed across workloads and passes when every cosine to its
cached vector is at least 0.9999 and the dimension is unchanged. A failed drift check pauses the run with the reason
"drift", and the pause reports which texts moved.

Every vector is a literal. A cached row is a unit axis; a re-embedded row is the same axis turned by a hand-chosen
angle, written as (cosine, sine), so its cosine to the cached row is the cosine literal: 0.9998 (sine 0.019999) is
under the threshold, 0.99995 (sine 0.0099999) is over it. A cosine of exactly 0.9999 is not tested: it is not exact
in float32. The sample's workloads are three lists of 30 texts named by workload, so where each drawn text came from
is read off its name.
"""

import pytest

from jsonrag.run_start import check_drift, draw_drift_texts
from jsonrag.stage_limits import RunPaused

HELD = "GET /owners"
MOVED = "GET /pets/{petId}"
CACHED = {HELD: [1.0, 0.0, 0.0], MOVED: [0.0, 1.0, 0.0]}
MOVED_BY_0_9998 = {HELD: [1.0, 0.0, 0.0], MOVED: [0.019999, 0.9998, 0.0]}

WORKLOADS = {
    "w-guru": [f"w-guru text {index}" for index in range(30)],
    "w-big": [f"w-big text {index}" for index in range(30)],
    "w-soc": [f"w-soc text {index}" for index in range(30)],
}


def workload_of(text):
    """The workload a sample text came from, read off its name."""
    return text.split(" ")[0]


@pytest.mark.parametrize(
    "now",
    [
        pytest.param({HELD: [1.0, 0.0, 0.0], MOVED: [0.0, 1.0, 0.0]}, id="unchanged"),
        pytest.param({HELD: [1.0, 0.0, 0.0], MOVED: [0.0099999, 0.99995, 0.0]}, id="one-cosine-0.99995"),
    ],
)
def test_drift_check_passes_when_every_cosine_is_at_least_0_9999(drift_arrangement, now):
    arranged = drift_arrangement(CACHED, now)
    assert check_drift(arranged.embedder, arranged.cache, arranged.texts, "document") is None


@pytest.mark.parametrize(
    "now",
    [
        pytest.param(MOVED_BY_0_9998, id="one-cosine-0.9998"),
        pytest.param({HELD: [1.0, 0.0, 0.0, 0.0], MOVED: [0.0, 1.0, 0.0, 0.0]}, id="dimension-changed"),
    ],
)
def test_drift_check_pauses_with_reason_drift(drift_arrangement, now):
    arranged = drift_arrangement(CACHED, now)
    with pytest.raises(RunPaused) as paused:
        check_drift(arranged.embedder, arranged.cache, arranged.texts, "document")
    assert (paused.value.reason, paused.value.stage) == ("drift", "drift check")


def test_drift_pause_names_the_text_that_moved(drift_arrangement):
    arranged = drift_arrangement(CACHED, MOVED_BY_0_9998)
    with pytest.raises(RunPaused) as paused:
        check_drift(arranged.embedder, arranged.cache, arranged.texts, "document")
    assert MOVED in str(paused.value)


def test_drift_pause_leaves_out_the_text_that_held(drift_arrangement):
    arranged = drift_arrangement(CACHED, MOVED_BY_0_9998)
    with pytest.raises(RunPaused) as paused:
        check_drift(arranged.embedder, arranged.cache, arranged.texts, "document")
    assert HELD not in str(paused.value)


def test_drift_sample_holds_50_distinct_texts_by_default():
    drawn = draw_drift_texts(WORKLOADS, seed=7)
    assert (len(drawn), len(set(drawn))) == (50, 50)


def test_drift_sample_takes_every_workload_in_turn():
    drawn = draw_drift_texts(WORKLOADS, seed=7, count=3)
    assert sorted(workload_of(text) for text in drawn) == ["w-big", "w-guru", "w-soc"]


def test_drift_sample_spreads_50_texts_evenly_across_three_workloads():
    drawn = draw_drift_texts(WORKLOADS, seed=7)
    counts = sorted([workload_of(text) for text in drawn].count(workload) for workload in WORKLOADS)
    assert counts == [16, 17, 17]


def test_drift_sample_drawn_twice_with_one_seed_is_the_same():
    # Drawn by seed: the invariant needs two draws.
    assert draw_drift_texts(WORKLOADS, seed=7) == draw_drift_texts(WORKLOADS, seed=7)


def test_drift_sample_draws_only_the_texts_given():
    drawn = draw_drift_texts(WORKLOADS, seed=7)
    given = {text for texts in WORKLOADS.values() for text in texts}
    assert sorted(set(drawn) - given) == []
