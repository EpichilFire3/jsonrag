"""Stage 2b's measured ceiling against its maximum (.spec/p2-assembly-card.md, Addendum 9 Behaviour 81 for stage 2b and
Failure 87, Addendum 9's Stage 2b data flow; Addendum 1 requirement 45 and Addendum 5 requirement 64, which they name).

Behaviour 81: stage 2b's measured ceiling has a maximum of 240 minutes. Once its sample (requirement 64) has set the
ceiling, a ceiling above the maximum pauses the run, which reads paused with the projection, the ceiling and the
maximum, and the sample's replies stay in the response cache; otherwise the stage continues. Failure 87: a resumed run
paused this way checks the same maximum again and pauses again. Requirement 45: a resumed run sends no call already in
the response cache. Requirement 64: the ceiling is 120% of the projection, rounded up to the whole minute, each sampled
call's duration is recorded as it is sent, and a resumed run uses the ceiling it recorded.

The ticket's numbers, hand-derived: 210 minutes is 12,600 seconds, at 120% 15,120 seconds, a ceiling of 252 minutes,
above the maximum; 180 minutes is 10,800 seconds, at 120% 12,960 seconds, 216 minutes, under it. At the bound: 200
minutes is 12,000 seconds, at 120% 14,400 seconds, exactly the 240-minute maximum, which a ceiling must exceed to pause;
12,000.5 seconds is 14,400.6 seconds at 120%, 240.01 minutes, rounded up to 241. Durations are binary-exact, so each
mean is exact.

A run is steered by the durations its calls report: a sampled call's duration is the one its client's call record
(Completion.duration_seconds) carries as it is sent, so the run goes through an endpoint whose client factory hands out
the pinned clients the real factory makes, each reply reporting `step` seconds as its call's duration. The stage clock
stays at 0 seconds, so neither the ceiling's time nor the stall rule can end a run. At 14,400 seconds a call the
projection is at least 240 minutes (one call at least) and the ceiling at least 288 minutes (17,280 seconds), above the
maximum whatever the plan's call count, so only the maximum can end the run. At 60 seconds a call, the 240-minute
ceiling needs a 200-minute projection, 200 calls; the two-task plan (7 rows per task and model, 3 models, and the
convergence cell's few) sends far fewer, so its ceiling stays under the maximum and only the stage's end can end it.

The resumed runs with stated numbers are a run first paused over its maximum at 14,400 seconds a call, its recorded
status written back with the ceiling and projection given and no time elapsed (the convention of
test_recorded_run_rehearsal.py, read_status(...).model_copy written as JSON to run_status.json), then rerun through the
stub's own durations with the clock at 0 seconds, so neither the ceiling's time nor the stall rule can end it.

The plan is the two-task plan (build_stage_inputs), run by run_stage against the provider stub on 127.0.0.1;
refuse_off_loopback refuses any other connection.
"""

from types import SimpleNamespace

import pytest
from stage_stub import STATUS_FILE

from p2_assembly.stage_2b import extrapolate, read_status, run_stage_2b

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

# Behaviour 81: stage 2b's maximum.
MAXIMUM_MINUTES = 240
# Seconds each sent call reports: a projection of at least 240 minutes, so a ceiling of at least 288 minutes.
OVER_STEP = 14_400.0
LEAST_CEILING_OVER = 288
# Seconds each sent call reports in a run whose ceiling stays under the maximum.
UNDER_STEP = 60.0


class SteppedClient:
    """A pinned client whose every call record reports `step` seconds as the call's duration."""

    def __init__(self, client, step: float) -> None:
        self.client = client
        self.step = step

    def call(self, messages, tag=""):
        return self.client.call(messages, tag=tag).model_copy(update={"duration_seconds": self.step})

    def complete(self, messages):
        return self.client.complete(messages).model_copy(update={"duration_seconds": self.step})

    def __getattr__(self, name):
        return getattr(self.client, name)


class SteppedFactory:
    """The endpoint's client factory, whose pinned clients each report `step` seconds per call."""

    def __init__(self, factory, step: float) -> None:
        self.factory = factory
        self.step = step

    def pinned_llm(self, **settings):
        return SteppedClient(self.factory.pinned_llm(**settings), self.step)

    def __getattr__(self, name):
        return getattr(self.factory, name)


def run_stepped(step):
    """A run for run_stage: stage 2b over the endpoint given, its factory's pinned clients reporting `step` seconds."""

    def run(endpoint, stage, directory, cost_log, clock, stall_seconds):
        return run_stage_2b(
            endpoint._replace(factory=SteppedFactory(endpoint.factory, step)),
            stage.plan,
            stage.inventory,
            directory,
            cost_log,
            clock=clock,
            stall_seconds=stall_seconds,
            report=lambda _line: None,
        )

    return run


PROJECTIONS = [
    pytest.param([6.0], 2100, 252, id="210-minutes-gives-252"),
    pytest.param([6.0], 1800, 216, id="180-minutes-gives-216"),
    pytest.param([6.0], 2000, 240, id="200-minutes-gives-the-240-minute-maximum"),
    pytest.param([0.5], 24001, 241, id="half-a-second-over-200-minutes-gives-241"),
]


@pytest.mark.parametrize(("durations", "calls", "minutes"), PROJECTIONS)
def test_stage_2b_ceiling_against_its_maximum_is_120_percent_rounded_up(durations, calls, minutes):
    assert extrapolate(durations, calls)[1] == minutes


@pytest.fixture
def run_over_maximum(run_stage):
    """Run the stage with every call reporting OVER_STEP seconds and the clock at 0, so its sample sets a ceiling above
    the maximum."""

    def run_over_maximum():
        return run_stage(run=run_stepped(OVER_STEP))

    return run_over_maximum


@pytest.fixture
def resumed_over_maximum(run_over_maximum, openrouter_stub):
    """A run paused over its maximum, then rerun as it is: the requests sent before the rerun and the rerun's status."""
    run_over_maximum()
    sent = len(openrouter_stub.read_chat_requests())
    return SimpleNamespace(sent=sent, status=run_over_maximum())


@pytest.fixture
def resume_with_recorded(run_over_maximum, run_stage, tmp_path):
    """A run paused over its maximum, its status written back with the projection and ceiling given and no time
    elapsed, then rerun with the clock at 0 seconds: the rerun's status."""

    def resume_with_recorded(estimate_seconds, ceiling_minutes):
        run_over_maximum()
        directory = tmp_path / "run"
        recorded = read_status(directory).model_copy(
            update={"estimate_seconds": estimate_seconds, "ceiling_minutes": ceiling_minutes, "elapsed_seconds": 0.0}
        )
        (directory / STATUS_FILE).write_text(recorded.model_dump_json(), encoding="utf-8")
        return run_stage()

    return resume_with_recorded


def test_stage_2b_pauses_when_its_sample_sets_a_ceiling_above_the_maximum(run_over_maximum):
    assert run_over_maximum().state == "paused"


def test_stage_2b_paused_over_its_maximum_records_the_ceiling_it_measured(run_over_maximum):
    assert run_over_maximum().ceiling_minutes >= LEAST_CEILING_OVER


def test_stage_2b_continues_when_its_sample_sets_a_ceiling_under_the_maximum(run_stage):
    status = run_stage(run=run_stepped(UNDER_STEP))
    assert status.state == "complete"


def test_resumed_run_paused_over_its_maximum_pauses_again(resumed_over_maximum):
    assert resumed_over_maximum.status.state == "paused"


def test_resumed_run_paused_over_its_maximum_sends_no_call(resumed_over_maximum, openrouter_stub):
    assert len(openrouter_stub.read_chat_requests()) == resumed_over_maximum.sent


RECORDED_CEILINGS = [
    pytest.param(12_600.0, 252, "paused", id="210-minute-projection-252-ceiling-pauses"),
    pytest.param(12_000.5, 241, "paused", id="241-minute-ceiling-pauses"),
    pytest.param(12_000.0, 240, "complete", id="ceiling-at-the-240-minute-maximum-continues"),
    pytest.param(10_800.0, 216, "complete", id="180-minute-projection-216-ceiling-continues"),
]


@pytest.mark.parametrize(("estimate_seconds", "ceiling_minutes", "state"), RECORDED_CEILINGS)
def test_resumed_run_checks_its_recorded_ceiling_against_the_maximum(
    estimate_seconds, ceiling_minutes, state, resume_with_recorded
):
    assert resume_with_recorded(estimate_seconds, ceiling_minutes).state == state


def test_resumed_run_paused_over_its_maximum_names_the_projection_the_ceiling_and_the_maximum(resume_with_recorded):
    reason = resume_with_recorded(12_600.0, 252).reason
    assert ("210" in reason, "252" in reason, str(MAXIMUM_MINUTES) in reason) == (True, True, True)
