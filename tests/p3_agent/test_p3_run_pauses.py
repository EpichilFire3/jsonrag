"""Every stop of the P3 run is a pause that keeps every row, and a resume redoes nothing and pays nothing twice
(.epf3/spec/p3-agent-card.md, Behaviour 34 to 37, Failure 46 and 47; ticket #105 criteria 2, 3, 4, 5 and 9).

The first slice is 10 tasks per cell per model, 5 w-guru and 5 w-big; when it ends the run continues only when the
projected spend is at most the remaining cap (USD 8.00 less what is logged), and before converge it re-projects with
the runner-up when carried. Logged spend reaching USD 8.00 pauses the run at the cap. A run paused at the cap or on a
projection resumes only under a raised cap. A stage over its projection x 1.25 pauses on the wall clock; the first
slice has no projection and pauses only on a stall, 10 minutes without progress. A provider down and a failed drift
check pause too. A resumed run passes over every row present and every finished step, and its response cache answers
what was already sent.

Each test builds its own run in its own directory over 12 screen tasks (6 w-guru, 6 w-big) and 100 converge tasks, every
task one model call graded by the real plan grader (p3_run_fixtures.py); a resume is a new run over the same directory,
as a second process would build it. The run returns a decision.RunStatus. The literals come from the spec's counts: the
first slice is 7 cells x 2 models x 10 = 140 calls, the screen 168, converge 900 without a runner-up, a run 1068.
- At USD 0.05 a call the slice spends 7.0, leaving 1.0, against a projection of (28 + 900) x 0.05 = 46.4; under a cap
  of 60 the whole run (53.4) fits.
- At USD 0.007 a call, converge without the runner-up is projected at 6.3 against 6.824 left, with it 8.4. The screen
  carries a runner-up when a cell other than whole-spec leads and the best other cell is one task behind it on DeepSeek
  alone, unresolved against the lead (p3_run_fixtures.card_tools_leads: card+tools leads, implicit and hybrid miss one
  task on DeepSeek, the rest miss all); the test reads the run's screen decision to show one was carried.
- At USD 0.0625 a call the slice's 128th call brings the log to USD 8.00; the call that reaches the cap returns and the
  next one stops (ledger ruling 4), so 128 rows and 128 paid calls. Under a cap of 70 the run pays its 1068 calls once
  each, USD 66.75.
- The pinned provider is down at the 150th call, in the screen past its first slice, after 149 rows.
"""

from collections import Counter
from itertools import product
from types import SimpleNamespace

import pytest
from p3_run_fixtures import (
    BIG,
    CAP_TASK_COST,
    GURU,
    OVER_CAP_TASK_COST,
    SCREENED,
    SEVEN_CELLS,
    TASK_COST,
    RunClock,
    build_harness,
    build_pieces,
    build_run,
    build_task_sets,
    card_tools_leads,
    flat,
    moving_clock,
    new_observed,
    provider_down_at,
    read_cost_rows,
    read_progress,
    read_rows,
)

from jsonrag.run_start import RunStartFailed
from jsonrag.stage_limits import RunPaused

pytestmark = pytest.mark.usefixtures("no_hosted_endpoint")


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    """Phase 0's harness over the kennels corpus, and the plan it grades a success."""
    return build_harness(tmp_path_factory.mktemp("run-corpus"))


def run_once(directory, index, harness, charge, clock=None, **choices):
    """Run a new P3Run in directory under the default cap, its model charging by charge."""
    observed = new_observed()
    run_clock = clock if clock is not None else RunClock()
    task_sets = build_task_sets()
    pieces = build_pieces(directory, index, harness, task_sets, observed, charge=charge, **choices)
    run = build_run(directory, pieces, run_clock, task_sets)
    outcome = run.run()
    return SimpleNamespace(
        directory=directory, index=index, harness=harness, outcome=outcome, observed=observed, run=run
    )


def resume(paused, charge, **cap):
    """Run a new P3Run over the paused run's directory, noting into the same record."""
    task_sets = build_task_sets()
    pieces = build_pieces(paused.directory, paused.index, paused.harness, task_sets, paused.observed, charge=charge)
    return build_run(paused.directory, pieces, RunClock(), task_sets, **cap).run()


def slot_key(row):
    """What tells one run slot from another: its stage, cell, serialisation, whether it is the repeat, model and
    task."""
    return (row.stage, row.agent.cell, row.serialisation, row.is_repeat, row.agent.model, row.agent.task)


def fail_on_drift():
    """A drift check that fails, as the drift check's pause."""
    raise RunPaused("drift", "drift check")


@pytest.fixture
def projection_paused(tmp_path, kennels_index, harness):
    """A run paused when its first slice, at USD 0.05 a call, projected 46.4 against the 1.0 left."""
    return run_once(tmp_path, kennels_index, harness, flat(OVER_CAP_TASK_COST))


@pytest.fixture
def runner_up_paused(tmp_path, kennels_index, harness):
    """A run at USD 0.007 a call whose screen carries a runner-up into converge."""
    return run_once(tmp_path, kennels_index, harness, flat(TASK_COST), reply=card_tools_leads(harness.plan))


@pytest.fixture
def cap_paused(tmp_path, kennels_index, harness):
    """A run whose logged spend reached USD 8.00 on the first slice's 128th call."""
    return run_once(tmp_path, kennels_index, harness, flat(CAP_TASK_COST))


@pytest.fixture
def provider_paused(tmp_path, kennels_index, harness):
    """A run whose pinned provider was down at its 150th call, in the screen."""
    return run_once(tmp_path, kennels_index, harness, provider_down_at(150))


@pytest.fixture
def drift_paused(tmp_path, kennels_index, harness):
    """A run whose drift check failed at the run start."""
    return run_once(tmp_path, kennels_index, harness, flat(TASK_COST), check_drift=fail_on_drift)


def test_first_slice_projection_over_the_remaining_cap_pauses_the_run(projection_paused):
    outcome = projection_paused.outcome
    assert (outcome.state, outcome.reason) == ("paused", "projection over cap")


def test_projection_pause_sends_no_call_past_the_first_slice(projection_paused):
    assert len(read_cost_rows(projection_paused.directory)) == 140


def test_first_slice_runs_5_w_guru_and_5_w_big_tasks_per_cell_and_model(projection_paused):
    rows = read_rows(projection_paused.directory)
    assert Counter((row.agent.cell, row.agent.model, row.workload) for row in rows) == dict.fromkeys(
        product(SEVEN_CELLS, SCREENED, (GURU, BIG)), 5
    )


def test_projection_pause_resumed_under_the_same_cap_is_refused(projection_paused):
    with pytest.raises(RunStartFailed):
        resume(projection_paused, flat(OVER_CAP_TASK_COST))


def test_projection_pause_resumed_under_a_raised_cap_completes(projection_paused):
    outcome = resume(projection_paused, flat(OVER_CAP_TASK_COST), cap=60.0)
    assert outcome.state == "complete"


def test_runner_up_cost_tips_the_converge_projection_over_the_cap(runner_up_paused):
    outcome = runner_up_paused.outcome
    carried = runner_up_paused.run.read_screen_decision().runner_up is not None
    assert (outcome.state, outcome.reason, carried) == ("paused", "projection over cap", True)


def test_converge_projection_pause_sends_no_converge_call(runner_up_paused):
    assert len(read_cost_rows(runner_up_paused.directory)) == 168


def test_logged_spend_reaching_the_cap_pauses_the_run_at_the_cap(cap_paused):
    outcome = cap_paused.outcome
    assert (outcome.state, outcome.stage, outcome.reason) == ("paused", "first slice", "cap")


def test_cap_pause_keeps_a_row_for_every_paid_call(cap_paused):
    rows = read_rows(cap_paused.directory)
    assert (len(rows), len(read_cost_rows(cap_paused.directory))) == (128, 128)


def test_cap_pause_resumed_under_the_same_cap_is_refused(cap_paused):
    with pytest.raises(RunStartFailed):
        resume(cap_paused, flat(CAP_TASK_COST))


def test_cap_pause_resumed_under_a_raised_cap_completes(cap_paused):
    outcome = resume(cap_paused, flat(CAP_TASK_COST), cap=70.0)
    assert outcome.state == "complete"


def test_cap_pause_resumed_under_a_raised_cap_pays_no_call_twice(cap_paused):
    resume(cap_paused, flat(CAP_TASK_COST), cap=70.0)
    costs = read_cost_rows(cap_paused.directory)
    logged = sum(float(row["cost_usd"]) for row in costs)
    assert (len(costs), logged) == (1068, pytest.approx(66.75))


def test_first_slice_runs_past_any_wall_clock_under_the_stall_time(tmp_path, kennels_index, harness):
    clock = RunClock()
    run_once(tmp_path, kennels_index, harness, moving_clock(clock, 599.0, from_call=1), clock=clock)
    assert "first slice" in read_progress(tmp_path).finished


def test_first_slice_without_progress_for_over_10_minutes_pauses_on_a_stall(tmp_path, kennels_index, harness):
    clock = RunClock()
    charge = moving_clock(clock, 601.0, from_call=1)
    outcome = run_once(tmp_path, kennels_index, harness, charge, clock=clock).outcome
    assert (outcome.state, outcome.stage, outcome.reason) == ("paused", "first slice", "stall")


def test_screen_over_its_wall_clock_limit_pauses_the_run(tmp_path, kennels_index, harness):
    clock = RunClock()
    charge = moving_clock(clock, 599.0, from_call=141)
    outcome = run_once(tmp_path, kennels_index, harness, charge, clock=clock).outcome
    assert (outcome.state, outcome.stage, outcome.reason) == ("paused", "screen", "wall clock")


def test_failed_drift_check_pauses_the_run(drift_paused):
    outcome = drift_paused.outcome
    assert (outcome.state, outcome.reason) == ("paused", "drift")


def test_failed_drift_check_pauses_before_any_paid_call(drift_paused):
    assert read_cost_rows(drift_paused.directory) == []


def test_provider_down_mid_screen_pauses_the_run_in_the_screen(provider_paused):
    outcome = provider_paused.outcome
    assert (outcome.state, outcome.stage, outcome.reason) == ("paused", "screen", "provider")


def test_provider_pause_keeps_every_row_appended_before_it(provider_paused):
    assert len(read_rows(provider_paused.directory)) == 149


def test_run_resumed_after_a_pause_mid_screen_completes(provider_paused):
    outcome = resume(provider_paused, flat(TASK_COST))
    assert outcome.state == "complete"


def test_resumed_run_redoes_no_finished_slot(provider_paused):
    resume(provider_paused, flat(TASK_COST))
    keys = [slot_key(row) for row in read_rows(provider_paused.directory)]
    assert (len(keys), len(set(keys))) == (1068, 1068)


def test_resumed_run_pays_no_call_twice(provider_paused):
    resume(provider_paused, flat(TASK_COST))
    assert len(read_cost_rows(provider_paused.directory)) == 1068


def test_resumed_run_does_not_redo_stage_3a(provider_paused):
    resume(provider_paused, flat(TASK_COST))
    assert [what for what, _ in provider_paused.observed.events].count("stage 3a") == 1
