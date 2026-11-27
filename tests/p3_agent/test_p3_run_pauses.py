"""Every stop of the P3 run is a pause that keeps every row, and a resume redoes nothing and pays nothing twice
(.epf3/spec/p3-agent-card.md, Behaviour 34 to 37, Failure 46 and 47; ticket #105 criteria 2, 3, 4, 5 and 9).

The first slice is 10 tasks per cell per model, 5 w-guru and 5 w-big; when it ends the run continues only when the
projected spend is at most the remaining cap (USD 8.00 less what is logged), and before converge it re-projects with
the runner-up when carried. Logged spend reaching USD 8.00 pauses the run at the cap. A run paused at the cap or on a
projection resumes only under a raised cap. A stage over its projection x 1.25 pauses on the wall clock; the first
slice has no projection and pauses only on a stall, 10 minutes without progress. A provider down and a failed drift
check pause too. A resumed run passes over every row present and every finished stage, and its response cache answers
what was already sent.

Each test builds its own run in its own directory over 12 screen tasks (6 w-guru, 6 w-big) and 100 converge tasks, every
task one model call (p3_run_fixtures.py); a resume is a new run over the same directory, as a second process would
build it. The literals come from the spec's counts: the first slice is 7 cells x 2 models x 10 = 140 calls, the screen
168, converge 900, a run 1068.
- At USD 0.05 a call the slice spends 7.0, leaving 1.0, against a projection of (28 + 900) x 0.05 = 46.4; under a cap
  of 60 the whole run (53.4) fits.
- At USD 0.007 a call, converge without the runner-up is projected at 6.3 against 6.824 left, with it 8.4.
- When whole-spec calls cost USD 1.0 and every other call 2^-20, the slice's 8th whole-spec call (of 20) brings the
  log to USD 8.00; the call that reaches the cap returns and the next one stops (ledger ruling 4). Under a cap of 30
  the run pays its 24 whole-spec calls and 1044 others once each.
- The pinned provider is down at the 150th call, in the screen past its first slice, after 149 rows.
"""

from collections import Counter
from itertools import product
from types import SimpleNamespace

import pytest
from p3_run_fixtures import (
    BIG,
    GURU,
    OVER_CAP_TASK_COST,
    SCREENED,
    SEVEN_CELLS,
    SMALL_COST,
    TASK_COST,
    WITH_RUNNER_UP,
    RunClock,
    build_pieces,
    build_run,
    build_task_sets,
    flat,
    moving_clock,
    new_observed,
    provider_down_at,
    read_cost_rows,
    read_rows,
    read_state,
    whole_spec_dear,
)

from jsonrag.run_start import RunStartFailed
from jsonrag.stage_limits import RunPaused

pytestmark = pytest.mark.usefixtures("no_hosted_endpoint")


def run_once(directory, index, charge, clock=None, **choices):
    """Run a new P3Run in directory under the default cap, its model charging by charge."""
    observed = new_observed()
    run_clock = clock if clock is not None else RunClock()
    pieces = build_pieces(directory, index, observed, charge=charge, **choices)
    outcome = build_run(directory, pieces, run_clock, build_task_sets()).run()
    return SimpleNamespace(directory=directory, outcome=outcome, observed=observed)


def resume(paused, index, charge, **cap):
    """Run a new P3Run over the paused run's directory, noting into the same record."""
    pieces = build_pieces(paused.directory, index, paused.observed, charge=charge)
    return build_run(paused.directory, pieces, RunClock(), build_task_sets(), **cap).run()


def fail_on_drift():
    """A drift check that fails, as the drift check's pause."""
    raise RunPaused("drift", "drift check")


@pytest.fixture
def projection_paused(tmp_path, kennels_index):
    """A run paused when its first slice, at USD 0.05 a call, projected 46.4 against the 1.0 left."""
    return run_once(tmp_path, kennels_index, flat(OVER_CAP_TASK_COST))


@pytest.fixture
def runner_up_paused(tmp_path, kennels_index):
    """A run at USD 0.007 a call carrying hybrid as the runner-up into converge."""
    return run_once(tmp_path, kennels_index, flat(TASK_COST), screen_choice=WITH_RUNNER_UP)


@pytest.fixture
def cap_paused(tmp_path, kennels_index):
    """A run whose logged spend reached USD 8.00 on the first slice's 8th whole-spec call."""
    return run_once(tmp_path, kennels_index, whole_spec_dear())


@pytest.fixture
def provider_paused(tmp_path, kennels_index):
    """A run whose pinned provider was down at its 150th call, in the screen."""
    return run_once(tmp_path, kennels_index, provider_down_at(150))


@pytest.fixture
def drift_paused(tmp_path, kennels_index):
    """A run whose drift check failed at the run start."""
    return run_once(tmp_path, kennels_index, flat(TASK_COST), check_drift=fail_on_drift)


def test_first_slice_projection_over_the_remaining_cap_pauses_the_run(projection_paused):
    outcome = projection_paused.outcome
    assert (outcome.status, outcome.reason) == ("paused", "projection over cap")


def test_projection_pause_sends_no_call_past_the_first_slice(projection_paused):
    assert len(read_cost_rows(projection_paused.directory)) == 140


def test_first_slice_runs_5_w_guru_and_5_w_big_tasks_per_cell_and_model(projection_paused):
    workloads = {task.id: task.workload for task in build_task_sets().screen}
    rows = read_rows(projection_paused.directory)
    assert Counter((row.row.cell, row.row.model, workloads[row.row.task]) for row in rows) == dict.fromkeys(
        product(SEVEN_CELLS, SCREENED, (GURU, BIG)), 5
    )


def test_projection_pause_resumed_under_the_same_cap_is_refused(projection_paused, kennels_index):
    with pytest.raises(RunStartFailed):
        resume(projection_paused, kennels_index, flat(OVER_CAP_TASK_COST))


def test_projection_pause_resumed_under_a_raised_cap_completes(projection_paused, kennels_index):
    outcome = resume(projection_paused, kennels_index, flat(OVER_CAP_TASK_COST), cap=60.0)
    assert outcome.status == "complete"


def test_runner_up_cost_tips_the_converge_projection_over_the_cap(runner_up_paused):
    outcome = runner_up_paused.outcome
    assert (outcome.status, outcome.reason) == ("paused", "projection over cap")


def test_converge_projection_pause_sends_no_converge_call(runner_up_paused):
    assert len(read_cost_rows(runner_up_paused.directory)) == 168


def test_logged_spend_reaching_the_cap_pauses_the_run_at_the_cap(cap_paused):
    outcome = cap_paused.outcome
    assert (outcome.status, outcome.stage, outcome.reason) == ("paused", "first slice", "cap")


def test_cap_pause_keeps_a_row_for_every_paid_call(cap_paused):
    rows = read_rows(cap_paused.directory)
    whole_spec_rows = [row.row.cell for row in rows].count("whole-spec")
    assert (len(rows), whole_spec_rows) == (len(read_cost_rows(cap_paused.directory)), 8)


def test_cap_pause_resumed_under_the_same_cap_is_refused(cap_paused, kennels_index):
    with pytest.raises(RunStartFailed):
        resume(cap_paused, kennels_index, whole_spec_dear())


def test_cap_pause_resumed_under_a_raised_cap_completes(cap_paused, kennels_index):
    outcome = resume(cap_paused, kennels_index, whole_spec_dear(), cap=30.0)
    assert outcome.status == "complete"


def test_cap_pause_resumed_under_a_raised_cap_pays_no_call_twice(cap_paused, kennels_index):
    resume(cap_paused, kennels_index, whole_spec_dear(), cap=30.0)
    logged = sum(float(row["cost_usd"]) for row in read_cost_rows(cap_paused.directory))
    assert logged == pytest.approx(24.0 + 1044 * SMALL_COST)


def test_first_slice_runs_past_any_wall_clock_under_the_stall_time(tmp_path, kennels_index):
    clock = RunClock()
    run_once(tmp_path, kennels_index, moving_clock(clock, 599.0, from_call=1), clock=clock)
    assert "first slice" in read_state(tmp_path).finished


def test_first_slice_without_progress_for_over_10_minutes_pauses_on_a_stall(tmp_path, kennels_index):
    clock = RunClock()
    outcome = run_once(tmp_path, kennels_index, moving_clock(clock, 601.0, from_call=1), clock=clock).outcome
    assert (outcome.status, outcome.stage, outcome.reason) == ("paused", "first slice", "stall")


def test_screen_over_its_wall_clock_limit_pauses_the_run(tmp_path, kennels_index):
    clock = RunClock()
    outcome = run_once(tmp_path, kennels_index, moving_clock(clock, 599.0, from_call=141), clock=clock).outcome
    assert (outcome.status, outcome.stage, outcome.reason) == ("paused", "screen", "wall clock")


def test_failed_drift_check_pauses_the_run(drift_paused):
    outcome = drift_paused.outcome
    assert (outcome.status, outcome.reason) == ("paused", "drift")


def test_failed_drift_check_pauses_before_any_paid_call(drift_paused):
    assert read_cost_rows(drift_paused.directory) == []


def test_provider_down_mid_screen_pauses_the_run_in_the_screen(provider_paused):
    outcome = provider_paused.outcome
    assert (outcome.status, outcome.stage, outcome.reason) == ("paused", "screen", "provider")


def test_provider_pause_keeps_every_row_appended_before_it(provider_paused):
    assert len(read_rows(provider_paused.directory)) == 149


def test_run_resumed_after_a_pause_mid_screen_completes(provider_paused, kennels_index):
    outcome = resume(provider_paused, kennels_index, flat(TASK_COST))
    assert outcome.status == "complete"


def test_resumed_run_redoes_no_finished_slot(provider_paused, kennels_index):
    resume(provider_paused, kennels_index, flat(TASK_COST))
    keys = [(row.stage, row.arm, row.row.model, row.row.task) for row in read_rows(provider_paused.directory)]
    assert (len(keys), len(set(keys))) == (1068, 1068)


def test_resumed_run_pays_no_call_twice(provider_paused, kennels_index):
    resume(provider_paused, kennels_index, flat(TASK_COST))
    assert len(read_cost_rows(provider_paused.directory)) == 1068


def test_resumed_run_does_not_redo_stage_3a(provider_paused, kennels_index):
    resume(provider_paused, kennels_index, flat(TASK_COST))
    assert [what for what, _ in provider_paused.observed.events].count("stage 3a") == 1
