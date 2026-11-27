"""The P3 run end to end and the slots and limits it runs under (.epf3/spec/p3-agent-card.md, Behaviour 23, 27, 35 to
39, Failure 46, Addendum 4; ticket #105 criteria 1 and 4 to 8).

The run goes preflight, the run-start checks, stage 3a, the screen (its first slice included), the screen decision,
converge, the converge decision and the verdict. The screen runs the seven cells on every screen task on DeepSeek and
gpt-oss-20b; converge runs the lead as the anchor, the lead minified, the runner-up when carried, and the anchor
repeated on 50 w-guru and 50 w-big converge tasks under its own cache tag, on all three models. No stage follows
converge (Addendum 4). Every paid call goes to the run's cost log; the balance is read before the run and after
billing settles, and both are in the state when the verdict is written. A stage's wall-clock limit is its projected
seconds x 1.25, and a projection at most the remaining cap passes. Each slot stage (first slice, screen, converge)
writes its results when it ends, to stages/<stage name, spaces as underscores>.json: the first slice's 7 x 2 x 10 =
140 rows at USD 0.98 under no wall-clock limit, converge's 900 rows at USD 6.3, each on disk before the decision that
reads its rows. The two decisions leave their choices in the run directory under SCREEN_CHOICE and CONVERGE_CHOICE
(Bundle, round 3).

The complete run is built once for the module and only read: 12 screen tasks (6 w-guru, 6 w-big) and 100 converge
tasks (50 each), every task one model call at USD 0.007, a lead of implicit with no runner-up, and a second
configuration for small models carried. Its counts, from the spec's cells, models and arms: 7 x 2 x 12 = 168 screen
calls, (100 anchor + 100 minified + 100 repeat) x 3 = 900 converge calls, 1068 in all, USD 7.476 under the 8.00 cap,
so a balance of 100.0 before and 92.524 after. The slot and gate tests build a run and do not start it; the slot tests'
converge set is 104 tasks (52 each), so the repeat's 100 are a draw.
"""

from collections import Counter
from itertools import product
from types import SimpleNamespace

import pytest
from p3_run_fixtures import (
    BIG,
    CONVERGED,
    GURU,
    LEAD,
    NO_RUNNER_UP,
    RUNNER_UP,
    SCREENED,
    SEVEN_CELLS,
    TASK_COST,
    WITH_RUNNER_UP,
    WITH_SMALL_MODELS,
    RunClock,
    build_pieces,
    build_run,
    build_task_sets,
    flat,
    new_observed,
    read_cost_rows,
    read_rows,
    read_stage_result,
    read_state,
)

from jsonrag.stage_limits import RunPaused
from p3_agent.run import CONVERGE_CHOICE, SCREEN_CHOICE, ConvergeChoice, ScreenChoice

CONVERGE_ARMS = ("anchor", "minified", "repeat")
STAGES_BEFORE_THE_VERDICT = {
    "preflight",
    "stage 3a",
    "first slice",
    "screen",
    "screen decision",
    "converge",
    "converge decision",
}


@pytest.fixture(scope="module")
def complete_run(tmp_path_factory, kennels_index, refuse_connections):
    """The module's one complete run, with no connection off the process allowed while it runs."""
    directory = tmp_path_factory.mktemp("run")
    observed = new_observed()
    clock = RunClock()
    pieces = build_pieces(
        directory, kennels_index, observed, charge=flat(TASK_COST), converge_choice=WITH_SMALL_MODELS
    )
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        outcome = build_run(directory, pieces, clock, build_task_sets()).run()
    return SimpleNamespace(outcome=outcome, directory=directory, observed=observed)


@pytest.fixture
def unstarted_run(tmp_path, kennels_index):
    """A run built over 12 screen and 104 converge tasks, not started, under the default cap."""
    pieces = build_pieces(tmp_path, kennels_index, new_observed(), charge=flat(TASK_COST))
    return build_run(tmp_path, pieces, RunClock(), build_task_sets(converge_per_workload=52))


def arm_slots(slots, label):
    """The slots of the arm labelled label."""
    return [slot for slot in slots if slot.arm.label == label]


def test_complete_run_ends_complete(complete_run):
    assert complete_run.outcome.status == "complete"


def test_run_goes_through_preflight_stage_3a_screen_and_converge_in_order(complete_run):
    assert complete_run.observed.events == [
        ("preflight", 0),
        ("corpus", 0),
        ("drift", 0),
        ("stage 3a", 0),
        ("screen decision", 168),
        ("converge decision", 1068),
        ("verdict", 1068),
    ]


def test_screen_runs_every_cell_on_every_screen_task_on_both_screen_models(complete_run):
    rows = [row for row in read_rows(complete_run.directory) if row.stage in ("first slice", "screen")]
    pairs = Counter((row.row.cell, row.row.model) for row in rows)
    assert pairs == dict.fromkeys(product(SEVEN_CELLS, SCREENED), 12)


def test_screen_decision_reads_every_screen_row_the_first_slice_included(complete_run):
    assert complete_run.observed.screen_rows == [168]


def test_converge_runs_anchor_minified_and_repeat_on_all_three_models(complete_run):
    rows = [row for row in read_rows(complete_run.directory) if row.stage == "converge"]
    pairs = Counter((row.arm, row.row.model) for row in rows)
    assert pairs == dict.fromkeys(product(CONVERGE_ARMS, CONVERGED), 100)


def test_converge_decision_reads_every_converge_row(complete_run):
    assert complete_run.observed.converge_rows == [900]


def test_complete_run_pays_one_call_per_slot_the_repeat_included(complete_run):
    assert len(read_cost_rows(complete_run.directory)) == 1068


def test_run_carrying_a_small_model_configuration_adds_no_stage_after_converge(complete_run):
    stages = {row.stage for row in read_rows(complete_run.directory)}
    assert stages - {"first slice", "screen", "converge"} == set()


def test_complete_run_records_every_stage_finished(complete_run):
    assert STAGES_BEFORE_THE_VERDICT - set(read_state(complete_run.directory).finished) == set()


def test_verdict_writer_sees_the_balance_before_the_run_and_after_billing_settles(complete_run):
    assert complete_run.observed.verdict_balances[0] == pytest.approx((100.0, 92.524))


def test_complete_run_records_that_billing_settled(complete_run):
    assert read_state(complete_run.directory).has_settled is True


@pytest.mark.parametrize(
    "stage",
    [
        pytest.param("first slice", id="first-slice"),
        pytest.param("screen", id="screen"),
        pytest.param("converge", id="converge"),
    ],
)
def test_complete_run_leaves_each_stage_s_results_file_naming_its_stage(complete_run, stage):
    assert read_stage_result(complete_run.directory, stage).stage == stage


def test_screen_decision_leaves_its_choice_in_the_run_directory(complete_run):
    text = (complete_run.directory / SCREEN_CHOICE).read_text(encoding="utf-8")
    assert ScreenChoice.model_validate_json(text) == NO_RUNNER_UP


def test_converge_decision_leaves_its_choice_in_the_run_directory(complete_run):
    text = (complete_run.directory / CONVERGE_CHOICE).read_text(encoding="utf-8")
    assert ConvergeChoice.model_validate_json(text) == WITH_SMALL_MODELS


def test_first_slice_and_screen_results_are_written_before_the_screen_decision(complete_run):
    on_disk = dict(complete_run.observed.stage_files)["screen decision"]
    assert {"first_slice.json", "screen.json"} - on_disk == set()


def test_converge_results_are_written_before_the_converge_decision(complete_run):
    on_disk = dict(complete_run.observed.stage_files)["converge decision"]
    assert {"converge.json"} - on_disk == set()


def test_first_slice_results_count_its_140_rows(complete_run):
    assert read_stage_result(complete_run.directory, "first slice").rows == 140


def test_first_slice_results_hold_its_logged_cost(complete_run):
    assert read_stage_result(complete_run.directory, "first slice").cost_usd == pytest.approx(0.98)


def test_first_slice_results_record_no_wall_clock_limit(complete_run):
    assert read_stage_result(complete_run.directory, "first slice").limit_seconds is None


def test_converge_results_count_its_900_rows(complete_run):
    assert read_stage_result(complete_run.directory, "converge").rows == 900


def test_converge_results_hold_its_logged_cost(complete_run):
    assert read_stage_result(complete_run.directory, "converge").cost_usd == pytest.approx(6.3)


def test_repeat_runs_on_50_w_guru_and_50_w_big_converge_tasks_per_model(unstarted_run):
    slots = unstarted_run.converge_slots(NO_RUNNER_UP)
    drawn = {(slot.model, slot.task.id, slot.task.workload) for slot in arm_slots(slots, "repeat")}
    assert Counter((model, workload) for model, _, workload in drawn) == dict.fromkeys(
        product(CONVERGED, (GURU, BIG)), 50
    )


def test_repeat_has_one_slot_per_drawn_task_and_model(unstarted_run):
    slots = unstarted_run.converge_slots(NO_RUNNER_UP)
    assert len(arm_slots(slots, "repeat")) == 300


def test_repeat_is_cached_under_its_own_tag_never_the_anchor_s(unstarted_run):
    slots = unstarted_run.converge_slots(NO_RUNNER_UP)
    tags = {slot.arm.tag for slot in [*arm_slots(slots, "anchor"), *arm_slots(slots, "repeat")]}
    assert len(tags) == 2


def test_repeat_runs_the_anchor_s_configuration(unstarted_run):
    slots = unstarted_run.converge_slots(NO_RUNNER_UP)
    anchor = {(slot.arm.cell, slot.arm.serialisation) for slot in arm_slots(slots, "anchor")}
    repeat = {(slot.arm.cell, slot.arm.serialisation) for slot in arm_slots(slots, "repeat")}
    assert (repeat, len(anchor)) == (anchor, 1)


def test_anchor_runs_every_converge_task_on_all_three_models(unstarted_run):
    slots = unstarted_run.converge_slots(NO_RUNNER_UP)
    anchor = {(slot.arm.cell, slot.model, slot.task.id) for slot in arm_slots(slots, "anchor")}
    assert Counter((cell, model) for cell, model, _ in anchor) == dict.fromkeys(product((LEAD,), CONVERGED), 104)


def test_minified_cell_runs_the_lead_minified(unstarted_run):
    slots = unstarted_run.converge_slots(NO_RUNNER_UP)
    minified = {(slot.arm.cell, slot.arm.serialisation) for slot in arm_slots(slots, "minified")}
    assert minified == {(LEAD, "minified")}


def test_carried_runner_up_runs_every_converge_task_on_all_three_models(unstarted_run):
    slots = unstarted_run.converge_slots(WITH_RUNNER_UP)
    runner_up = {(slot.arm.cell, slot.model, slot.task.id) for slot in arm_slots(slots, "runner-up")}
    assert Counter((cell, model) for cell, model, _ in runner_up) == dict.fromkeys(
        product((RUNNER_UP,), CONVERGED), 104
    )


def test_converge_without_a_runner_up_runs_no_runner_up_arm(unstarted_run):
    slots = unstarted_run.converge_slots(NO_RUNNER_UP)
    assert {slot.arm.label for slot in slots} == set(CONVERGE_ARMS)


def test_stage_limit_is_its_projected_seconds_times_1_25(unstarted_run):
    assert unstarted_run.gate(1.0, 400.0).limit_seconds == pytest.approx(500.0)


def test_gate_passes_a_projection_equal_to_the_remaining_cap(unstarted_run):
    assert unstarted_run.gate(8.0, 400.0).limit_seconds == pytest.approx(500.0)


def test_gate_pauses_a_projection_over_the_remaining_cap(unstarted_run):
    with pytest.raises(RunPaused) as paused:
        unstarted_run.gate(8.0078125, 400.0)
    assert paused.value.reason == "projection over cap"
