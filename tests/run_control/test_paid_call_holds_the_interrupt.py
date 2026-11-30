"""A pause never lands inside a paid call (.epf3/spec/p3-agent-card.md, requirement 47; ticket #105 criterion 9, "no call
is paid twice").

A stage limit or a stall reached while a paid request is in flight must not interrupt it before its reply is cached: the
interrupt waits, and the pause lands after the call, so a resume answers the request from the response cache and sends
nothing a second time. `paid_call` is what a client holds from the moment a paid request is sent until its reply is
cached.

The stage's clock reads 0 until the test trips it, and then reads the time that is past the stage's limit (1,001 seconds
against a limit of 1,000) or past the stall time (601 seconds, with no limit). The watchdog is given a short poll. The
test trips the clock inside the paid call and then works, bounded, until the watchdog has read the tripped clock twice,
so its interrupt is due while the call is still held, without a sleep. The reply is then cached (noted in `cached`); a
pause that landed inside the call would have stopped the work before that note. After the call the stage takes one long
step, which only a watchdog's interrupt ends early, so the pause is observed whether the stage ends the call quietly or
not. The long step is the bounded pure-Python loop of the other stage-limit tests.
"""

import pytest

from jsonrag.stage_limits import RunPaused, StageLimits, paid_call

STAGE = "screen"
WATCHDOG_POLL = 0.01
READS_AFTER_TRIP = 2
# The bound of the wait for the watchdog; about a second of pure-Python work at the very most.
WAIT_ITERATIONS = 20_000_000


class TrippableClock:
    """A clock reading 0 until `trip` is called with the time it then reads; it counts the reads made after the trip."""

    def __init__(self):
        self.tripped_at = None
        self.reads_after_trip = 0

    def trip(self, now):
        self.tripped_at = now

    def __call__(self):
        if self.tripped_at is None:
            return 0.0
        self.reads_after_trip += 1
        return self.tripped_at


def work_until_the_watchdog_has_polled(clock):
    """Bounded pure-Python work that ends as soon as the watchdog has read the tripped clock twice."""
    for _ in range(WAIT_ITERATIONS):
        if clock.reads_after_trip >= READS_AFTER_TRIP:
            return


def take_a_long_step():
    """One long step of local work that reports no progress: only a watchdog's interrupt ends it early."""
    total = 0
    for number in range(300_000_000):
        total += number
    return total


@pytest.mark.parametrize(
    ("limit_seconds", "tripped_at", "reason"),
    [
        pytest.param(1000.0, 1001.0, "wall clock", id="wall-clock-in-flight"),
        pytest.param(float("inf"), 601.0, "stall", id="stall-in-flight"),
    ],
)
def test_a_pause_due_inside_a_paid_call_lands_after_the_reply_is_cached(limit_seconds, tripped_at, reason):
    clock = TrippableClock()
    limits = StageLimits(limit_seconds=limit_seconds, clock=clock, poll_seconds=WATCHDOG_POLL)
    cached = []
    with pytest.raises(RunPaused) as paused, limits:
        limits.progress(STAGE)
        with paid_call():
            clock.trip(tripped_at)
            work_until_the_watchdog_has_polled(clock)
            cached.append("reply")
        take_a_long_step()
    assert (cached, paused.value.reason, paused.value.stage) == (["reply"], reason, STAGE)
