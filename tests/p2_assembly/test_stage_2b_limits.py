"""Stage 2b's wall-clock ceiling and the stall rule (.spec/p2-assembly-card.md, Failure 40, Addendum 1 requirements 45
and 46, Addendum 5 requirement 64; ticket criteria: a stage that outlasts its budget stops and records which stage was
running, and a stage with no progress for 10 minutes counts as stalled and stops itself).

Requirement 64: stage 2b's ceiling is measured. A seeded sample of 10% of the tasks, rounded up, runs first with every call
those tasks make in the six-cell set on every model; the ceiling is 120% of the extrapolated stage, rounded up to the
whole minute, so it is at least 1 minute, and requirement 40 applies to it. The two-task plan's sample is one task, so
every request after the sampled task's calls on the three models belongs to the six-cell stage; the first request sure
to belong to it is one past three times the call count of the task with the most calls (count_six_cell_start). The stall
rule applies to every stage while it runs, the sample included (requirement 46). Requirement 45: the run keeps the rows it
wrote; the sampled task's 7 rows on each of three models are written before the six-cell stage starts.

The clock is the test's own: it reads 0 seconds until the stub has received a given number of chat requests and a fixed
later time from then on, so a test moves time by what the stage has sent, not by waiting, and reads the same time
however often the stage or its watchdog reads it. A budget test sets the stall time far above the jump, so only the
ceiling can stop it; a stall test jumps 45 seconds with a 30-second stall time, under the least ceiling of 1 minute, so
only the stall rule can stop it.

Requirement 71: the start and the end of any attempt count as progress, so a stall can show at an attempt's end. A stop
held there wins over the way the call itself then exits: a status that fails it at once (requirement 53), all 8
attempts used (requirement 39), or a reply that brings the logged cost to the USD 3.00 cap. Those cases jump the clock
once the stub has received gpt-oss-20b's first request, which is in the sample: its attempt starts at 0 seconds and ends
45 seconds later, past the 30-second stall time.

The plan is the two-task plan (build_stage_inputs), run by run_stage against the provider stub on 127.0.0.1;
refuse_off_loopback refuses any other connection.
"""

from collections import Counter

import pytest
from gate_stub import GPT_OSS, REPLY_PROVIDER
from stage_stub import NOT_FOUND_BODY, TRANSIENT_BODY

from p2_assembly.stage_2b import CEILING_STAGE, SIX_CELL_STAGE, list_calls, read_rows

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

# The cap of run_stage's cost log: a reply billed this much reaches it.
SPEND_CAP = 3.0
MODELS = 3
# Far past any ceiling a loopback sample can extrapolate, and far under the budget tests' stall time.
LATE = 10_000_000.0
NO_STALL = 1_000_000_000_000.0
STALL = 30.0
STALL_JUMP = 45.0
# The sampled task's 7 rows on each of the three models.
SAMPLED_ROWS = 21


class JumpingClock:
    """Reads 0 seconds until the stub has received `after` chat requests, then `late` seconds."""

    def __init__(self, stub, after: int, late: float) -> None:
        self.stub = stub
        self.after = after
        self.late = late

    def __call__(self) -> float:
        return self.late if len(self.stub.read_chat_requests()) >= self.after else 0.0


class JumpAtModelClock:
    """Reads 0 seconds until the stub has received a chat request for `model`, then `late` seconds."""

    def __init__(self, stub, model: str, late: float) -> None:
        self.stub = stub
        self.model = model
        self.late = late

    def __call__(self) -> float:
        return self.late if any(body["model"] == self.model for body in self.stub.read_chat_requests()) else 0.0


def refuse_at_once(stub):
    """gpt-oss-20b answers 404, a status that fails the call at once."""
    stub.refuse_model(GPT_OSS, 404, NOT_FOUND_BODY)


def refuse_every_attempt(stub):
    """gpt-oss-20b answers 503 to every attempt, so the call uses all 8."""
    stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)


def bill_the_spend_cap(stub):
    """gpt-oss-20b answers with a reply billed the whole spend cap."""
    stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], cost=SPEND_CAP)


CALL_EXITS = [
    pytest.param(refuse_at_once, id="provider-error-404"),
    pytest.param(refuse_every_attempt, id="retries-exhausted-503"),
    pytest.param(bill_the_spend_cap, id="spend-cap-reached"),
]


def count_six_cell_start(inputs):
    """The number of the first request sure to belong to the six-cell stage: one past every request the task with the
    most calls makes on the three models."""
    calls = Counter(call.task for call in list_calls(inputs.plan, inputs.inventory))
    return MODELS * max(calls.values()) + 1


def test_stage_2b_stops_when_it_outlasts_its_ceiling(run_stage, openrouter_stub, build_stage_inputs):
    clock = JumpingClock(openrouter_stub, count_six_cell_start(build_stage_inputs(0)), LATE)
    status = run_stage(clock=clock, stall_seconds=NO_STALL)
    assert (status.state, status.stage, "stall" in status.reason.lower()) == ("stopped", SIX_CELL_STAGE, False)


def test_stage_2b_stopped_by_its_ceiling_keeps_the_sampled_rows(
    run_stage, openrouter_stub, build_stage_inputs, tmp_path
):
    clock = JumpingClock(openrouter_stub, count_six_cell_start(build_stage_inputs(0)), LATE)
    run_stage(clock=clock, stall_seconds=NO_STALL)
    rows = read_rows(tmp_path / "run")
    assert max(Counter(row.task for row in rows).values()) == SAMPLED_ROWS


def test_stage_2b_stops_itself_when_stalled_in_the_six_cell_stage(run_stage, openrouter_stub, build_stage_inputs):
    clock = JumpingClock(openrouter_stub, count_six_cell_start(build_stage_inputs(0)), STALL_JUMP)
    status = run_stage(clock=clock, stall_seconds=STALL)
    assert (status.state, status.stage, "stall" in status.reason.lower()) == ("stopped", SIX_CELL_STAGE, True)


def test_stage_2b_stops_itself_when_stalled_in_the_sample(run_stage, openrouter_stub):
    # The second request: the sampled task makes at least two calls on each of three models.
    clock = JumpingClock(openrouter_stub, 2, STALL_JUMP)
    status = run_stage(clock=clock, stall_seconds=STALL)
    assert (status.state, status.stage, "stall" in status.reason.lower()) == ("stopped", CEILING_STAGE, True)


@pytest.mark.parametrize("call_exit", CALL_EXITS)
def test_stall_held_at_an_attempt_end_wins_over_the_call_exit(call_exit, run_stage, openrouter_stub):
    call_exit(openrouter_stub)
    clock = JumpAtModelClock(openrouter_stub, GPT_OSS, STALL_JUMP)
    status = run_stage(clock=clock, stall_seconds=STALL)
    assert (status.state, status.stage, "stall" in status.reason.lower()) == ("stopped", CEILING_STAGE, True)
