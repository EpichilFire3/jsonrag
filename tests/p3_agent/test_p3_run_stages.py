"""The P3 run end to end and the slots and limits it runs under (.epf3/spec/p3-agent-card.md, Behaviour 23, 27, 35 to
39, Failure 46, Addendum 4; ticket #105 criteria 1 and 4 to 8).

The run goes preflight, the run-start checks, stage 3a, the screen (its first slice included), the screen decision,
converge, the converge decision and the verdict. The screen runs the seven cells on every screen task on DeepSeek and
gpt-oss-20b, and its rows, the first slice's included, are screen rows; converge runs the lead as the anchor, the lead
minified, the runner-up when carried, and the anchor repeated on 50 w-guru and 50 w-big converge tasks under its own
cache tag, on all three models. No stage follows converge (Addendum 4). Every paid call is logged in the run's cost log
with its model and provider; the balance is read before the run and after billing settles, and both are in the
manifest when the verdict is written. A stage's wall-clock limit is its projected seconds x 1.25, and a projection at
most the remaining cap passes. Each slot step (first slice, screen, converge) writes its results when it ends: the
first slice's 7 x 2 x 10 = 140 rows at USD 0.98 under no wall-clock limit, converge's 900 rows at USD 6.3. The two
decisions leave their choices in the run directory under SCREEN_DECISION and CONVERGE_DECISION (Bundle, round 4); the
lead and runner-up are p3_agent.decision.decide_screen's over the screen rows.

The complete run is built once for the module and only read: 12 screen tasks (6 w-guru, 6 w-big) and 100
converge tasks (50 each), every task one model call at USD 0.007 whose plan succeeds, so no cell is behind
another and none is carried as the runner-up. Its counts, from the spec's cells, models and arms: 7 x 2 x 12 =
168 screen calls, (100 anchor, 100 minified and 100 repeat) x 3 = 900 converge calls, 1068 in all, 384 on each
screen model and 300 on Gemma, USD 7.476 under the 8.00 cap, so a balance of 100.0 before and 92.524 after. The
slot and gate tests build a run and do not start it; the slot tests' converge set is 104 tasks (52 each), so
the repeat's 100 are a draw.
"""

from collections import Counter
from itertools import product
from types import SimpleNamespace

import pytest
from p3_run_fixtures import (
    BIG,
    CONVERGED,
    DEEPSEEK,
    GEMMA,
    GPT_OSS,
    GURU,
    LEAD,
    PINNED,
    RUNNER_UP,
    SCREENED,
    SEVEN_CELLS,
    TASK_COST,
    RunClock,
    build_harness,
    build_pieces,
    build_run,
    build_task_sets,
    flat,
    new_observed,
    read_cost_rows,
    read_progress,
    read_rows,
    step_results,
)

from jsonrag.stage_limits import RunPaused
from p3_agent.decision import decide_screen
from p3_agent.run import CONVERGE_DECISION, SCREEN_DECISION

CONVERGE_ARMS = ("anchor", "minified", "repeat")
# (serialisation, is_repeat) of the anchor, the minified cell and the repeat, each of them the lead.
LEAD_ARMS = (("unquoted", False), ("minified", False), ("unquoted", True))
STEPS_BEFORE_THE_VERDICT = {
    "preflight",
    "stage 3a",
    "first slice",
    "screen",
    "screen decision",
    "converge",
    "converge decision",
}


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    """Phase 0's harness over the kennels corpus, and the plan it grades a success."""
    return build_harness(tmp_path_factory.mktemp("run-corpus"))


@pytest.fixture(scope="module")
def complete_run(tmp_path_factory, kennels_index, harness, refuse_connections):
    """The module's one complete run, with no connection off the process allowed while it runs."""
    directory = tmp_path_factory.mktemp("run")
    observed = new_observed()
    task_sets = build_task_sets()
    pieces = build_pieces(directory, kennels_index, harness, task_sets, observed, charge=flat(TASK_COST))
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        outcome = build_run(directory, pieces, RunClock(), task_sets).run()
    return SimpleNamespace(outcome=outcome, directory=directory, observed=observed)


@pytest.fixture(scope="module")
def rule_screen(complete_run):
    """The screen decision p3_agent.decision gives over the complete run's recorded screen rows."""
    return decide_screen([row for row in read_rows(complete_run.directory) if row.stage == "screen"])


@pytest.fixture
def reopened(complete_run, kennels_index, harness):
    """A new P3Run over the complete run's directory, as a second process would build it, not started."""
    directory = complete_run.directory
    task_sets = build_task_sets()
    pieces = build_pieces(directory, kennels_index, harness, task_sets, new_observed(), charge=flat(TASK_COST))
    return build_run(directory, pieces, RunClock(), task_sets)


@pytest.fixture
def unstarted_run(tmp_path, kennels_index, harness):
    """A run built over 12 screen and 104 converge tasks, not started, under the default cap."""
    task_sets = build_task_sets(converge_per_workload=52)
    pieces = build_pieces(tmp_path, kennels_index, harness, task_sets, new_observed(), charge=flat(TASK_COST))
    return build_run(tmp_path, pieces, RunClock(), task_sets)


def arm_slots(slots, name):
    """The slots of the arm named name."""
    return [slot for slot in slots if slot.arm.name == name]


def test_complete_run_ends_complete(complete_run):
    assert complete_run.outcome.state == "complete"


def test_run_goes_through_preflight_stage_3a_screen_and_converge_in_order(complete_run):
    assert complete_run.observed.events == [
        ("preflight", 0),
        ("corpus", 0),
        ("drift", 0),
        ("stage 3a", 0),
        ("converge", 168),
        ("verdict", 1068),
    ]


def test_screen_runs_every_cell_on_every_screen_task_on_both_screen_models(complete_run):
    rows = [row for row in read_rows(complete_run.directory) if row.stage == "screen"]
    pairs = Counter((row.agent.cell, row.agent.model) for row in rows)
    assert pairs == dict.fromkeys(product(SEVEN_CELLS, SCREENED), 12)


def test_screen_decision_reads_every_screen_row_the_first_slice_included(reopened):
    assert {contrast.tasks for contrast in reopened.read_screen_decision().contrasts} == {12}


def test_converge_runs_anchor_minified_and_repeat_on_all_three_models(complete_run, rule_screen):
    rows = [row for row in read_rows(complete_run.directory) if row.stage == "converge"]
    arms = Counter((row.agent.cell, row.serialisation, row.is_repeat, row.agent.model) for row in rows)
    lead = rule_screen.lead
    expected = {(lead, form, is_repeat, model): 100 for form, is_repeat in LEAD_ARMS for model in CONVERGED}
    assert arms == expected


def test_complete_run_pays_one_call_per_slot_the_repeat_included(complete_run):
    assert len(read_cost_rows(complete_run.directory)) == 1068


def test_complete_run_logs_every_paid_call_with_its_model_and_pinned_provider(complete_run):
    logged = Counter((row["model"], row["provider"]) for row in read_cost_rows(complete_run.directory))
    expected = {
        (DEEPSEEK, PINNED[DEEPSEEK]): 384,
        (GPT_OSS, PINNED[GPT_OSS]): 384,
        (GEMMA, PINNED[GEMMA]): 300,
    }
    assert logged == expected


def test_complete_run_adds_no_stage_after_converge(complete_run):
    assert {row.stage for row in read_rows(complete_run.directory)} == {"screen", "converge"}


def test_complete_run_records_every_stage_finished(complete_run):
    assert STEPS_BEFORE_THE_VERDICT - set(read_progress(complete_run.directory).finished) == set()


def test_verdict_writer_sees_the_balance_before_the_run_and_after_billing_settles(complete_run):
    assert complete_run.observed.verdict_balances[0] == pytest.approx((100.0, 92.524))


@pytest.mark.parametrize(
    "step",
    [
        pytest.param("first slice", id="first-slice"),
        pytest.param("screen", id="screen"),
        pytest.param("converge", id="converge"),
    ],
)
def test_complete_run_leaves_the_results_of_each_slot_step(complete_run, step):
    assert step in step_results(complete_run.directory)


def test_screen_decision_leaves_its_choice_in_the_run_directory(complete_run, rule_screen, reopened):
    kept = reopened.read_screen_decision()
    on_disk = (complete_run.directory / SCREEN_DECISION).is_file()
    assert (on_disk, kept.lead, kept.runner_up) == (True, rule_screen.lead, rule_screen.runner_up)


def test_converge_decision_leaves_its_choice_in_the_run_directory(complete_run):
    assert (complete_run.directory / CONVERGE_DECISION).is_file()


def test_first_slice_and_screen_results_and_the_screen_decision_are_on_disk_before_converge(complete_run):
    on_disk = complete_run.observed.on_disk["converge"]
    assert ({"first slice", "screen"} - on_disk.steps, SCREEN_DECISION in on_disk.files) == (set(), True)


def test_converge_results_and_the_converge_decision_are_on_disk_before_the_verdict(complete_run):
    on_disk = complete_run.observed.on_disk["verdict"]
    assert ({"converge"} - on_disk.steps, CONVERGE_DECISION in on_disk.files) == (set(), True)


def test_first_slice_results_count_its_140_rows(complete_run):
    assert step_results(complete_run.directory)["first slice"].rows == 140


def test_first_slice_results_hold_its_logged_cost(complete_run):
    assert step_results(complete_run.directory)["first slice"].cost_usd == pytest.approx(0.98)


def test_first_slice_results_record_no_wall_clock_limit(complete_run):
    assert step_results(complete_run.directory)["first slice"].limit_seconds is None


def test_converge_results_count_its_900_rows(complete_run):
    assert step_results(complete_run.directory)["converge"].rows == 900


def test_converge_results_hold_its_logged_cost(complete_run):
    assert step_results(complete_run.directory)["converge"].cost_usd == pytest.approx(6.3)


def test_repeat_runs_on_50_w_guru_and_50_w_big_converge_tasks_per_model(unstarted_run):
    slots = unstarted_run.converge_slots(LEAD, None)
    drawn = {(slot.model, slot.task["id"], slot.task["workload"]) for slot in arm_slots(slots, "repeat")}
    counts = Counter((model, workload) for model, _, workload in drawn)
    assert counts == dict.fromkeys(product(CONVERGED, (GURU, BIG)), 50)


def test_repeat_has_one_slot_per_drawn_task_and_model(unstarted_run):
    slots = unstarted_run.converge_slots(LEAD, None)
    assert len(arm_slots(slots, "repeat")) == 300


def test_repeat_is_cached_under_its_own_tag_never_the_anchor_s(unstarted_run):
    slots = unstarted_run.converge_slots(LEAD, None)
    tags = {slot.arm.tag for slot in [*arm_slots(slots, "anchor"), *arm_slots(slots, "repeat")]}
    assert len(tags) == 2


def test_repeat_runs_the_anchor_s_configuration(unstarted_run):
    slots = unstarted_run.converge_slots(LEAD, None)
    anchor = {(slot.arm.cell, slot.arm.serialisation) for slot in arm_slots(slots, "anchor")}
    repeat = {(slot.arm.cell, slot.arm.serialisation) for slot in arm_slots(slots, "repeat")}
    assert (repeat, len(anchor)) == (anchor, 1)


def test_anchor_runs_every_converge_task_on_all_three_models(unstarted_run):
    slots = unstarted_run.converge_slots(LEAD, None)
    anchor = {(slot.arm.cell, slot.model, slot.task["id"]) for slot in arm_slots(slots, "anchor")}
    assert Counter((cell, model) for cell, model, _ in anchor) == dict.fromkeys(product((LEAD,), CONVERGED), 104)


def test_minified_cell_runs_the_lead_minified(unstarted_run):
    slots = unstarted_run.converge_slots(LEAD, None)
    minified = {(slot.arm.cell, slot.arm.serialisation) for slot in arm_slots(slots, "minified")}
    assert minified == {(LEAD, "minified")}


def test_carried_runner_up_runs_every_converge_task_on_all_three_models(unstarted_run):
    slots = unstarted_run.converge_slots(LEAD, RUNNER_UP)
    runner_up = {(slot.arm.cell, slot.model, slot.task["id"]) for slot in arm_slots(slots, "runner-up")}
    counts = Counter((cell, model) for cell, model, _ in runner_up)
    assert counts == dict.fromkeys(product((RUNNER_UP,), CONVERGED), 104)


def test_converge_without_a_runner_up_runs_no_runner_up_arm(unstarted_run):
    slots = unstarted_run.converge_slots(LEAD, None)
    assert {slot.arm.name for slot in slots} == set(CONVERGE_ARMS)


def test_stage_limit_is_its_projected_seconds_times_1_25(unstarted_run):
    assert unstarted_run.gate(1.0, 400.0).limit_seconds == pytest.approx(500.0)


def test_gate_passes_a_projection_equal_to_the_remaining_cap(unstarted_run):
    assert unstarted_run.gate(8.0, 400.0).limit_seconds == pytest.approx(500.0)


def test_gate_pauses_a_projection_over_the_remaining_cap(unstarted_run):
    with pytest.raises(RunPaused) as paused:
        unstarted_run.gate(8.0078125, 400.0)
    assert paused.value.reason == "projection over cap"
