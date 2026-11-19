"""The wall-clock budget and the stall rule held around a stage (.spec/p2-assembly-card.md, Failure and edge behaviour
40; Addendum 1, requirement 46; Addendum 4, requirement 56: the budget is the stage's ceiling, with no fixed default;
ticket #58 criteria 5 and 6).

When a stage outlasts what remains of the wall-clock budget, the run stops and records which stage was running. A
run with no progress for 10 minutes counts as stalled and stops itself, whether the stage is making calls or doing
local work. StageLimits is held around a stage; the stage reports progress, and a stop raises StageStopped carrying
the reason ("budget" or "stalled") and the stage. A stage inside one long step reports nothing, so a watchdog stops
it; the long step here is a bounded pure-Python loop, which the watchdog's interrupt reaches.

The clock is the test's own: it reads whatever the test last set, so no test waits for time to pass. Where both
limits matter the tests use a 3,600-second budget, a ceiling of their own choosing, and the 600-second stall time. A test of the budget
alone sets the stall time above the budget, so only the budget can stop it. Elapsed time exactly at a limit is not
tested: "outlasts" and "for 10 minutes" do not say whether equality stops.
"""

import pytest

from p2_assembly.stage_limits import StageLimits, StageStopped

STAGE_2A_BUDGET = 3600.0
STALL = 600.0
# Long enough that only the watchdog ends it early: an unbroken step of pure-Python work.
LONG_STEP = 100_000_000
# The watchdog checks this often in the long-step tests; elsewhere it checks rarely, so the progress call decides.
WATCHDOG_POLL = 0.01
PROGRESS_POLL = 0.5


class SetClock:
    """A clock that reads the time the test last set, in seconds."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def take_a_long_step():
    """One long step of local work that reports no progress."""
    total = 0
    for step in range(LONG_STEP):
        total += step
    return total


def hold_a_stage(limits, clock, reports):
    """Hold the limits around a stage that reports each (time, stage) in turn, the clock set to that time."""
    with limits:
        for now, stage in reports:
            clock.now = now
            limits.progress(stage)


def hold_a_long_step(limits, clock, now):
    """Hold the limits around a stage that reports progress once at 0 seconds, then takes a long step at `now`."""
    with limits:
        limits.progress("render")
        clock.now = now
        take_a_long_step()


def test_stage_limits_default_to_the_stall_time():
    assert StageLimits(budget_seconds=480.0).stall_seconds == 600


def test_stage_limits_have_no_default_budget():
    # Addendum 4, requirement 56: the fixed 60 minutes is gone; a stage's budget is its ceiling, always given.
    with pytest.raises(TypeError):
        StageLimits()


def test_stage_limits_stop_a_stage_that_outlasts_the_budget():
    clock = SetClock()
    limits = StageLimits(budget_seconds=STAGE_2A_BUDGET, stall_seconds=7200.0, clock=clock, poll_seconds=PROGRESS_POLL)
    with pytest.raises(StageStopped) as stopped:
        hold_a_stage(limits, clock, [(0.0, "tokens"), (3660.0, "tokens")])
    assert (stopped.value.reason, stopped.value.stage) == ("budget", "tokens")


def test_stage_limits_let_a_stage_within_the_budget_finish():
    clock = SetClock()
    with StageLimits(
        budget_seconds=STAGE_2A_BUDGET, stall_seconds=7200.0, clock=clock, poll_seconds=PROGRESS_POLL
    ) as limits:
        limits.progress("tokens")
        clock.now = 3540.0
        limits.progress("tokens")
    assert limits.reason is None


def test_stage_limits_stop_a_stage_with_no_progress_for_the_stall_time():
    clock = SetClock()
    limits = StageLimits(budget_seconds=STAGE_2A_BUDGET, stall_seconds=STALL, clock=clock, poll_seconds=PROGRESS_POLL)
    with pytest.raises(StageStopped) as stopped:
        hold_a_stage(limits, clock, [(0.0, "tokens"), (601.0, "tokens")])
    assert (stopped.value.reason, stopped.value.stage) == ("stalled", "tokens")


def test_stage_limits_let_a_stage_with_progress_within_the_stall_time_finish():
    clock = SetClock()
    with StageLimits(
        budget_seconds=STAGE_2A_BUDGET, stall_seconds=STALL, clock=clock, poll_seconds=PROGRESS_POLL
    ) as limits:
        limits.progress("tokens")
        clock.now = 599.0
        limits.progress("tokens")
    assert limits.reason is None


def test_progress_restarts_the_stall_time():
    # Each gap is 500 seconds, under the stall time, though 1,500 seconds pass in all.
    clock = SetClock()
    with StageLimits(
        budget_seconds=STAGE_2A_BUDGET, stall_seconds=STALL, clock=clock, poll_seconds=PROGRESS_POLL
    ) as limits:
        limits.progress("tokens")
        clock.now = 500.0
        limits.progress("tokens")
        clock.now = 1000.0
        limits.progress("tokens")
        clock.now = 1500.0
        limits.progress("tokens")
    assert limits.reason is None


def test_stopped_stage_is_the_stage_last_reported():
    clock = SetClock()
    limits = StageLimits(budget_seconds=STAGE_2A_BUDGET, stall_seconds=STALL, clock=clock, poll_seconds=PROGRESS_POLL)
    with pytest.raises(StageStopped) as stopped:
        hold_a_stage(limits, clock, [(0.0, "render"), (100.0, "count"), (701.0, "count")])
    assert (stopped.value.reason, stopped.value.stage) == ("stalled", "count")


@pytest.mark.parametrize(
    ("budget_seconds", "stall_seconds", "now", "reason"),
    [
        pytest.param(STAGE_2A_BUDGET, 7200.0, 3660.0, "budget", id="budget-runs-out-mid-step"),
        pytest.param(STAGE_2A_BUDGET, STALL, 601.0, "stalled", id="no-progress-mid-step"),
    ],
)
def test_stage_limits_stop_a_long_local_step(budget_seconds, stall_seconds, now, reason):
    clock = SetClock()
    limits = StageLimits(
        budget_seconds=budget_seconds, stall_seconds=stall_seconds, clock=clock, poll_seconds=WATCHDOG_POLL
    )
    with pytest.raises(StageStopped) as stopped:
        hold_a_long_step(limits, clock, now)
    assert (stopped.value.reason, stopped.value.stage) == (reason, "render")
