"""Pausable stage limits (.epf3/spec/p3-agent-card.md, requirements 37 and 46; ticket #99 criteria 1 and 2).

Each LLM stage's wall-clock limit is its projection x 1.25; the first slice, before any projection exists, runs under
the stall rule only; a stall is 10 minutes without progress. Every stop condition is a pause: a stage over its limit,
or a stall, raises RunPaused carrying the reason ("wall clock" or "stall") and the stage.

The limit here is wall_clock_limit of an 800-second projection, so 1,000 seconds by the card's factor: 1,001 seconds
pauses and 999 does not. Progress is reported every 500 seconds where only the limit should decide, under the
600-second stall time. Elapsed time exactly at a limit is not tested: "exceeds" and "10 minutes pass" do not say
whether equality pauses. A stage inside one long step reports nothing, so the watchdog pauses it; the long step is a
bounded pure-Python loop, which the watchdog's interrupt reaches.
"""

import pytest

from jsonrag.stage_limits import RunPaused, StageLimits, wall_clock_limit

PROJECTION = 800.0
# Long enough that only the watchdog ends it early: an unbroken step of pure-Python work.
LONG_STEP = 100_000_000
# The watchdog checks this often in the long-step tests; elsewhere it checks rarely, so the progress call decides.
WATCHDOG_POLL = 0.01
PROGRESS_POLL = 0.5


def hold_a_stage(limits, clock, reports):
    """Hold the limits around a stage that reports each (time, stage) in turn, the clock set to that time."""
    with limits:
        for now, stage in reports:
            clock.now = now
            limits.progress(stage)


def take_a_long_step():
    """One long step of local work that reports no progress."""
    total = 0
    for step in range(LONG_STEP):
        total += step
    return total


def hold_a_stage_through_a_long_step(limits, clock, reports, now):
    """Hold the limits around a stage that reports at each time in turn, then sets the clock to now and takes a long step."""
    with limits:
        for report in reports:
            clock.now = report
            limits.progress("stage 3a")
        clock.now = now
        take_a_long_step()


def test_stage_over_its_wall_clock_limit_pauses_with_reason_wall_clock_and_the_stage(clock):
    limits = StageLimits(limit_seconds=wall_clock_limit(PROJECTION), clock=clock, poll_seconds=PROGRESS_POLL)
    with pytest.raises(RunPaused) as paused:
        hold_a_stage(limits, clock, [(0.0, "stage 3a"), (500.0, "stage 3a"), (1001.0, "stage 3a")])
    assert (paused.value.reason, paused.value.stage) == ("wall clock", "stage 3a")


def test_stage_within_its_wall_clock_limit_finishes_without_a_pause(clock):
    limits = StageLimits(limit_seconds=wall_clock_limit(PROJECTION), clock=clock, poll_seconds=PROGRESS_POLL)
    hold_a_stage(limits, clock, [(0.0, "stage 3a"), (500.0, "stage 3a"), (999.0, "stage 3a")])
    assert limits.reason is None


def test_stage_with_no_progress_for_10_minutes_pauses_with_reason_stall(clock):
    limits = StageLimits(clock=clock, poll_seconds=PROGRESS_POLL)
    with pytest.raises(RunPaused) as paused:
        hold_a_stage(limits, clock, [(0.0, "stage 3a"), (601.0, "stage 3a")])
    assert (paused.value.reason, paused.value.stage) == ("stall", "stage 3a")


def test_stage_with_progress_within_10_minutes_finishes_without_a_pause(clock):
    limits = StageLimits(clock=clock, poll_seconds=PROGRESS_POLL)
    hold_a_stage(limits, clock, [(0.0, "stage 3a"), (599.0, "stage 3a")])
    assert limits.reason is None


def test_progress_restarts_the_stall_time(clock):
    # Each gap is 500 seconds, under the stall time, though 1,500 seconds pass in all.
    limits = StageLimits(clock=clock, poll_seconds=PROGRESS_POLL)
    hold_a_stage(limits, clock, [(0.0, "stage 3a"), (500.0, "stage 3a"), (1000.0, "stage 3a"), (1500.0, "stage 3a")])
    assert limits.reason is None


def test_paused_stage_is_the_stage_last_reported(clock):
    limits = StageLimits(clock=clock, poll_seconds=PROGRESS_POLL)
    with pytest.raises(RunPaused) as paused:
        hold_a_stage(limits, clock, [(0.0, "stage 3a"), (100.0, "stage 3b"), (701.0, "stage 3b")])
    assert (paused.value.reason, paused.value.stage) == ("stall", "stage 3b")


def test_first_slice_without_a_limit_runs_under_the_stall_rule_only(clock):
    # No limit is given: 5,000 seconds pass with progress every 500, and only a stall could pause it.
    limits = StageLimits(clock=clock, poll_seconds=PROGRESS_POLL)
    reports = [(float(now), "first slice") for now in range(0, 5001, 500)]
    hold_a_stage(limits, clock, reports)
    assert limits.reason is None


@pytest.mark.parametrize(
    ("limit_seconds", "reports", "now", "reason"),
    [
        pytest.param(1000.0, [0.0, 500.0], 1001.0, "wall clock", id="wall-clock-mid-step"),
        pytest.param(float("inf"), [0.0], 601.0, "stall", id="stall-mid-step"),
    ],
)
def test_stage_inside_a_long_step_pauses(clock, limit_seconds, reports, now, reason):
    limits = StageLimits(limit_seconds=limit_seconds, clock=clock, poll_seconds=WATCHDOG_POLL)
    with pytest.raises(RunPaused) as paused:
        hold_a_stage_through_a_long_step(limits, clock, reports, now)
    assert (paused.value.reason, paused.value.stage) == (reason, "stage 3a")
