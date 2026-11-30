"""The 3-large drift check and its sample (.epf3/spec/p3-agent-card.md, requirements 41 and 46; Addendum 1,
requirement 70; Addendum 7, requirement 80; ticket #99 criterion 6).

The drift check re-embeds 50 cached 3-large texts drawn by seed across workloads and passes when the median cosine to
the cached vectors is at least 0.9999, every cosine is at least 0.999 and the dimension is unchanged (Addendum 7: the
API itself answers one text with cosines down to 0.99936, by batch and by call). A failed drift check pauses the run
with the reason "drift", and the pause reports which texts moved.

Every vector is a literal. A cached row is a unit axis; a re-embedded row is the same axis turned by a hand-chosen
angle, written as (cosine, sine), so its cosine to the cached row is the cosine literal. One text alone is judged
against the floor with three held texts beside it, so the median stays 1: 0.9995 and 0.9991 pass, 0.9989 is under the
floor, and 0.998 (sine 0.063214, the shared `moved_drift` arrangement in conftest.py) is well under it. The median is
judged on three texts all turned to 0.9995, each over the floor, the median under 0.9999. Cosines of exactly 0.999 or
0.9999 are not tested: they are not exact in float32. The sample is drawn by seed only from texts that have a cached
3-large vector, fewer than 50 such texts
fails the check naming the shortfall (49 against 50 is the boundary), and nothing is dropped silently: a sampled text
with no cached vector fails the drift check rather than passing on the rest. The sample's workloads are three lists of 30 texts named by workload, so where each drawn text came from
is read off its name.
"""

import pytest

from jsonrag.run_start import RunStartFailed, check_drift, draw_drift_texts
from jsonrag.stage_limits import RunPaused

HELD = "GET /owners"
MOVED = "GET /pets/{petId}"
CACHED = {HELD: [1.0, 0.0, 0.0], MOVED: [0.0, 1.0, 0.0]}

WORKLOADS = {
    "w-guru": [f"w-guru text {index}" for index in range(30)],
    "w-big": [f"w-big text {index}" for index in range(30)],
    "w-soc": [f"w-soc text {index}" for index in range(30)],
}


def workload_of(text):
    """The workload a sample text came from, read off its name."""
    return text.split(" ")[0]


THREE_HELD = {"GET /a": [1.0, 0.0, 0.0], "GET /b": [1.0, 0.0, 0.0], "GET /c": [1.0, 0.0, 0.0]}


def turned(cosine):
    """The cached row [0, 1, 0] turned to `cosine`."""
    return [(1.0 - cosine**2) ** 0.5, cosine, 0.0]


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


@pytest.mark.parametrize("cosine", [0.9995, 0.9991])
def test_drift_check_passes_one_text_over_the_floor_when_the_median_holds(drift_arrangement, cosine):
    arranged = drift_arrangement({**THREE_HELD, MOVED: [0.0, 1.0, 0.0]}, {**THREE_HELD, MOVED: turned(cosine)})
    assert check_drift(arranged.embedder, arranged.cache, arranged.texts, "document") is None


def test_drift_check_pauses_on_one_text_under_the_floor_when_the_median_holds(drift_arrangement):
    arranged = drift_arrangement({**THREE_HELD, MOVED: [0.0, 1.0, 0.0]}, {**THREE_HELD, MOVED: turned(0.9989)})
    with pytest.raises(RunPaused) as paused:
        check_drift(arranged.embedder, arranged.cache, arranged.texts, "document")
    assert (paused.value.reason, MOVED in str(paused.value), "GET /a" in str(paused.value)) == ("drift", True, False)


def test_drift_check_pauses_when_the_median_is_under_0_9999_and_every_text_is_over_the_floor(drift_arrangement):
    cached = {"GET /x": [1.0, 0.0, 0.0], "GET /y": [0.0, 1.0, 0.0], "GET /z": [0.0, 0.0, 1.0]}
    sine = (1.0 - 0.9995**2) ** 0.5
    now = {"GET /x": [0.9995, sine, 0.0], "GET /y": [0.0, 0.9995, sine], "GET /z": [sine, 0.0, 0.9995]}
    arranged = drift_arrangement(cached, now)
    with pytest.raises(RunPaused) as paused:
        check_drift(arranged.embedder, arranged.cache, arranged.texts, "document")
    assert (paused.value.reason, "median" in str(paused.value)) == ("drift", True)


def test_drift_check_pauses_with_reason_drift_when_one_cosine_is_0_998(moved_drift):
    with pytest.raises(RunPaused) as paused:
        moved_drift.check()
    assert (paused.value.reason, paused.value.stage) == ("drift", "drift check")


def test_drift_check_pauses_with_reason_drift_when_the_dimension_changed(drift_arrangement):
    arranged = drift_arrangement(CACHED, {HELD: [1.0, 0.0, 0.0, 0.0], MOVED: [0.0, 1.0, 0.0, 0.0]})
    with pytest.raises(RunPaused) as paused:
        check_drift(arranged.embedder, arranged.cache, arranged.texts, "document")
    assert (paused.value.reason, paused.value.stage) == ("drift", "drift check")


def test_drift_pause_names_the_text_that_moved(moved_drift):
    with pytest.raises(RunPaused) as paused:
        moved_drift.check()
    assert moved_drift.moved in str(paused.value)


def test_drift_pause_leaves_out_the_text_that_held(moved_drift):
    with pytest.raises(RunPaused) as paused:
        moved_drift.check()
    assert moved_drift.held not in str(paused.value)


def test_drift_sample_holds_50_distinct_texts_by_default():
    drawn = draw_drift_texts(WORKLOADS, seed=7)
    assert (len(drawn), len(set(drawn))) == (50, 50)


def test_drift_sample_takes_every_workload_in_turn():
    drawn = draw_drift_texts(WORKLOADS, seed=7)
    assert sorted({workload_of(text) for text in drawn}) == ["w-big", "w-guru", "w-soc"]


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


def cached_texts(count):
    """`count` of the workloads' texts as the cached ones, taken in turn across the three workloads."""
    return {
        text
        for position, texts in enumerate(WORKLOADS.values())
        for index, text in enumerate(texts)
        if index * 3 + position < count
    }


def test_drift_sample_draws_only_texts_that_have_a_cached_vector():
    cached = cached_texts(60)
    drawn = draw_drift_texts(WORKLOADS, seed=7, is_cached=cached.__contains__)
    assert (len(drawn), sorted(set(drawn) - cached)) == (50, [])


def test_drift_sample_of_exactly_50_cached_texts_draws_all_of_them():
    cached = cached_texts(50)
    drawn = draw_drift_texts(WORKLOADS, seed=7, is_cached=cached.__contains__)
    assert set(drawn) == cached


def test_drift_sample_fails_with_49_cached_texts():
    cached = cached_texts(49)
    with pytest.raises(RunStartFailed):
        draw_drift_texts(WORKLOADS, seed=7, is_cached=cached.__contains__)


def test_drift_sample_failure_names_the_shortfall():
    # 37 cached texts of the 50 needed: the shortfall is 13, and the message names it (13) or the count found (37).
    cached = cached_texts(37)
    with pytest.raises(RunStartFailed, match="13|37"):
        draw_drift_texts(WORKLOADS, seed=7, is_cached=cached.__contains__)


def test_drift_check_fails_for_a_sampled_text_with_no_cached_vector(drift_arrangement):
    arranged = drift_arrangement({HELD: [1.0, 0.0, 0.0]}, {HELD: [1.0, 0.0, 0.0], MOVED: [0.0, 1.0, 0.0]})
    with pytest.raises(RunStartFailed):
        check_drift(arranged.embedder, arranged.cache, [HELD, MOVED], "document")
