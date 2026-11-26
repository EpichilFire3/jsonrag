"""Stage 2b's measured wall-clock ceiling (.spec/p2-assembly-card.md, Addendum 5 requirement 64).

The stage's time is extrapolated from the mean duration per call, pooled over every sampled call and model, times every
call stage 2b may send; the ceiling is 120% of it, rounded up to the whole minute. stage_2b.extrapolate returns both, the
seconds and the ceiling in minutes. The spec's own case: a sample that extrapolates stage 2b to 100 minutes gives a
ceiling of 120 minutes. Around it, 5,999 seconds is 7,198.8 seconds at 120%, 119.98 minutes, rounded up to 120; 6,001
seconds is 7,201.2 seconds, 120.02 minutes, rounded up to 121; and a half-minute stage is 36 seconds at 120%, rounded up
to 1 minute. The 300-minute maximum's edge: 15,000 seconds gives 300 and half a second more gives 301.
Durations are binary-exact, so each mean is exact.
"""

import pytest

from p2_assembly.stage_2b import extrapolate

EXTRAPOLATIONS = [
    pytest.param([3.0], 2000, 6000.0, 120, id="100-minutes-gives-120"),
    pytest.param([2.0, 4.0], 2000, 6000.0, 120, id="mean-pooled-over-every-sampled-call"),
    pytest.param([1.0], 5999, 5999.0, 120, id="just-under-100-minutes-rounds-up-to-120"),
    pytest.param([1.0], 6001, 6001.0, 121, id="just-over-100-minutes-rounds-up-to-121"),
    pytest.param([0.5, 1.5, 1.0], 30, 30.0, 1, id="half-a-minute-rounds-up-to-1"),
    pytest.param([6.0], 2500, 15000.0, 300, id="250-minutes-gives-the-300-minute-stage-2b-maximum"),
    pytest.param([0.5], 30001, 15000.5, 301, id="half-a-second-over-250-minutes-gives-301"),
]


@pytest.mark.parametrize(("durations", "calls", "seconds", "minutes"), EXTRAPOLATIONS)
def test_stage_time_is_the_mean_duration_per_call_times_the_calls(durations, calls, seconds, minutes):
    assert extrapolate(durations, calls)[0] == pytest.approx(seconds)


@pytest.mark.parametrize(("durations", "calls", "seconds", "minutes"), EXTRAPOLATIONS)
def test_ceiling_is_120_percent_of_the_stage_rounded_up_to_the_minute(durations, calls, seconds, minutes):
    assert extrapolate(durations, calls)[1] == minutes
