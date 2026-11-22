"""The recorded run waits for billing to settle before it reads its closing balance (.spec/p2-assembly-card.md, Technical
constraints: "the OpenRouter balance is read before the run and after billing has settled"; ticket #79 criterion 6).

After the last paid call the driver reads no balance before 10 minutes have passed; then it reads the balance (a free
GET /credits) every 2 minutes until two reads agree, for at most 60 minutes, and records the closing balance, when it was
read and whether it settled. With no paid call there is nothing to wait for: one read.

recorded_run.wait_for_settlement takes the balance read, the time of the last paid call (epoch seconds, None for none),
the clock and the sleep as parameters. The clock and the sleep are the external boundary here: SettleClock is a clock that
moves only when slept on, so nothing waits, and CreditReads answers the balances a test scripts, noting the clock at each
read. A read past READ_LIMIT fails the test, so a wait that never ends cannot hang it.

"At most 60 minutes" does not say where the hour starts (at the last paid call, at the first read, or when the wait
begins). The test of a balance that never settles therefore asserts the bound every reading satisfies: reads every 2
minutes from minute 10, the last one no earlier than minute 58 and no later than minute 70 after the last paid call.

recorded_run.read_last_paid_at gives the time the wait counts from: when the cost log's last row was written, in epoch
seconds. It reads the timestamp column of the last data row (local time, `%Y-%m-%dT%H:%M:%S`, whole seconds, no zone),
so the test of a log with rows writes the log by hand with two rows at known times and runs with the local time zone
pinned to UTC: 2026-11-09T12:00:00 UTC is LAST_PAID_AT.
"""

import time
from itertools import count, pairwise

import pytest
from gate_stub import DEEPSEEK, REPLY_PROVIDER

from jsonrag_eval.spend import CostLog
from p2_assembly.recorded_run import read_last_paid_at, wait_for_settlement

LAST_PAID_AT = 1_794_225_600.0
READ_LIMIT = 100

# Seconds after the last paid call at which the wait begins.
WAIT_STARTS = [
    pytest.param(0.0, id="at-the-last-paid-call"),
    pytest.param(30.0, id="half-a-minute-after"),
    pytest.param(599.0, id="one-second-before-10-minutes"),
]

# Balances read in order, how many reads the wait makes, and the closing balance: it ends once two reads agree.
AGREEING_READS = [
    pytest.param((7.5, 7.5), 2, 7.5, id="first-two-reads-agree"),
    pytest.param((7.5, 7.25, 7.25), 3, 7.25, id="second-and-third-agree"),
    pytest.param((7.5, 7.25, 7.0, 7.0), 4, 7.0, id="third-and-fourth-agree"),
]


class ReadLimitReached(Exception):
    """The wait read the balance more than READ_LIMIT times."""


class SettleClock:
    """Epoch seconds that move only when slept on."""

    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class CreditReads:
    """The balance read: answers the balances given, in order, and notes the clock at every read."""

    def __init__(self, clock: SettleClock, balances) -> None:
        self.clock = clock
        self.balances = iter(balances)
        self.times: list[float] = []

    def __call__(self) -> float:
        if len(self.times) >= READ_LIMIT:
            raise ReadLimitReached(f"more than {READ_LIMIT} balance reads")
        self.times.append(self.clock())
        return next(self.balances)


def never_agreeing():
    """Balances that fall by USD 0.0625 at every read, so no two reads agree (each one exact in binary)."""
    return (10.0 - 0.0625 * step for step in count())


def settle(balances, last_paid_at=LAST_PAID_AT, starts_after=30.0):
    """Wait for settlement with the clock starting `starts_after` seconds after the last paid call; the settlement and
    the times the balance was read."""
    clock = SettleClock(LAST_PAID_AT + starts_after)
    reads = CreditReads(clock, balances)
    settlement = wait_for_settlement(reads, last_paid_at, clock=clock, sleep=clock.sleep)
    return settlement, reads.times


@pytest.mark.parametrize("starts_after", WAIT_STARTS)
def test_settlement_reads_no_balance_before_10_minutes_after_the_last_paid_call(starts_after):
    _, times = settle((7.5, 7.25, 7.25), starts_after=starts_after)
    assert times[0] >= LAST_PAID_AT + 600.0


def test_settlement_reads_the_balance_every_2_minutes_after_the_first_read():
    _, times = settle((7.5, 7.25, 7.25))
    gaps = [later - earlier for earlier, later in pairwise(times)]
    assert gaps == pytest.approx([120.0, 120.0])


@pytest.mark.parametrize(("balances", "reads", "balance"), AGREEING_READS)
def test_settlement_stops_reading_once_two_reads_agree(balances, reads, balance):
    _, times = settle(balances)
    assert len(times) == reads


@pytest.mark.parametrize(("balances", "reads", "balance"), AGREEING_READS)
def test_settled_closing_balance_is_the_balance_two_reads_agreed_on(balances, reads, balance):
    settlement, _ = settle(balances)
    assert (settlement.balance, settlement.has_settled) == (pytest.approx(balance), True)


def test_balance_that_never_settles_is_recorded_as_not_settled():
    settlement, _ = settle(never_agreeing())
    assert settlement.has_settled is False


def test_balance_that_never_settles_is_read_for_about_60_minutes_and_no_longer():
    _, times = settle(never_agreeing())
    last = times[-1] - LAST_PAID_AT
    assert (last >= 3480.0, last <= 4200.0) == (True, True)


def test_balance_that_never_settles_is_still_read_every_2_minutes():
    _, times = settle(never_agreeing())
    gaps = [later - earlier for earlier, later in pairwise(times)]
    assert gaps == pytest.approx([120.0] * (len(times) - 1))


def test_run_with_no_paid_call_reads_the_balance_once():
    settlement, times = settle((9.5, 9.25, 9.0), last_paid_at=None)
    assert (len(times), settlement.balance) == (1, pytest.approx(9.5))


def test_cost_log_with_no_row_has_no_last_paid_call(tmp_path):
    path = tmp_path / "costs.tsv"
    CostLog(path, hard_cap=3.0)
    assert read_last_paid_at(path) is None


@pytest.fixture(name="local_time_in_utc")
def local_time_in_utc_fixture(monkeypatch):
    """The process's local time zone pinned to UTC for one test, and the previous zone restored after it."""
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def test_cost_log_with_a_row_was_last_paid_when_the_row_was_written(tmp_path, local_time_in_utc):
    path = tmp_path / "costs.tsv"
    provider = REPLY_PROVIDER[DEEPSEEK]
    path.write_text(
        "timestamp\tcost_usd\testimated\tmodel\tprovider\n"
        f"2026-11-09T11:50:00\t0.12500000\t0\t{DEEPSEEK}\t{provider}\n"
        f"2026-11-09T12:00:00\t0.25000000\t0\t{DEEPSEEK}\t{provider}\n",
        encoding="utf-8",
    )
    assert read_last_paid_at(path) == LAST_PAID_AT
