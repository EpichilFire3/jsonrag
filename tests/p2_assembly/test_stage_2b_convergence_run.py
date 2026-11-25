"""The convergence cell's run (.spec/p2-assembly-card.md, Behaviour 20 and 26, Addendum 1 requirement 45, Addendum 5
requirement 64, Addendum 8 requirement 70; implementer ruling D7 and decision D14, tested as the code's documented
contract).

When the two winners are not one tested cell, their combination runs once as the convergence cell, on the same tasks and
models (requirement 20). It runs through stage 2b's loop as a one-cell plan with no A/A repeat, in the six-cell run's own
directory: one row per task and model under the cell's label, appended to measured_rows.jsonl, and a status at
stage_2b.CONVERGENCE_STAGE. It shares the run's one response cache (requirement 70), so a text identical to one the six
cells sent is answered from the cache, with the row still written and from_cache true, and is not sent again. It shares
the run's one ceiling (requirement 64): no new sample is taken, so the recorded ceiling carries over. It refuses with
ConvergenceRefused, before anything is written, unless the six-cell stage is complete; it pauses, stops and resumes as
the six-cell stage does; once it has completed or stopped, a rerun is refused with RunRefused.

The plan is the two-task plan (build_stage_inputs), its six-cell stage run by run_stage, and the convergence cell run by
run_cell through run_stage's own directory, endpoint and cost log, both against the provider stub standing in for
OpenRouter on 127.0.0.1: each pinned model answered by its pinned provider with "not json". refuse_off_loopback refuses
any other connection. The cell is pointers + unquoted, a policy winner's policy with a serialisation winner's
serialisation that no six-cell cell holds; the cache cases also run budgeted-1k + unquoted.

On loopback the six-cell stage's ceiling is 1 minute (tests/p2_assembly/test_stage_2b_run_rows.py). The ceiling cases
give the convergence run a JumpingClock that reads 0 seconds until the convergence cell's first request reaches the stub
and far later from then on: the recorded 1-minute ceiling stops the stage, while a new sample timed by that clock would
extrapolate a ceiling far above a minute.
"""

from collections import Counter

import pytest
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER
from stage_stub import (
    NOT_FOUND_BODY,
    PASSED_GATES,
    STALL_SECONDS,
    TRANSIENT_BODY,
    JumpingClock,
    count_repeated_bodies,
)

from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.plan_2b import Cell
from p2_assembly.stage_2b import (
    CONVERGENCE_STAGE,
    ConvergenceRefused,
    RunRefused,
    list_calls,
    list_convergence_run,
    read_rows,
    read_status,
    run_convergence,
)

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

POINTERS_UNQUOTED = Cell("pointers", "unquoted")
BUDGETED_UNQUOTED = Cell("budgeted-1k", "unquoted")
# Two tasks on three models, one row each.
CONVERGENCE_ROWS = 6
# Far past any ceiling a loopback run records, and a stall time far above it.
LATE = 10_000_000.0
NO_STALL = 1_000_000_000_000.0
# No gate record written: the six-cell run recorded its gates in the directory.
NO_GATES = {}

CACHE_CELLS = [
    pytest.param(POINTERS_UNQUOTED, id="pointers-and-unquoted"),
    pytest.param(BUDGETED_UNQUOTED, id="budgeted-1k-and-unquoted"),
]

# A run directory whose six-cell stage is not complete, as (arrangement, gates the convergence run records): none run,
# the directory holding passed gate records so only the missing six-cell stage can refuse; paused (gpt-oss-20b answers
# 503 to every attempt); stopped (gpt-oss-20b answers 404).
UNFINISHED_SIX_CELL_STAGES = [
    pytest.param(lambda run_stage, stub: None, PASSED_GATES, id="no-six-cell-run"),
    pytest.param(
        lambda run_stage, stub: (stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY), run_stage()),
        NO_GATES,
        id="six-cell-stage-paused",
    ),
    pytest.param(
        lambda run_stage, stub: (stub.refuse_model(GPT_OSS, 404, NOT_FOUND_BODY), run_stage()),
        NO_GATES,
        id="six-cell-stage-stopped",
    ),
]


@pytest.fixture
def run_cell(run_stage):
    """Run the convergence cell given (pointers + unquoted unless a test names another) through run_stage: over the
    two-task plan with request task 0, in tmp_path / "run", over a new cost log, as a second process would, recording
    the gates given (none unless a test names them). The clock reads 0 seconds unless a test gives its own; progress
    lines are discarded."""

    def run_cell(cell=POINTERS_UNQUOTED, clock=lambda: 0.0, stall_seconds=STALL_SECONDS, gates=NO_GATES):
        def run(endpoint, stage, directory, cost_log, run_clock, run_stall_seconds):
            return run_convergence(
                endpoint,
                stage.plan,
                stage.inventory,
                directory,
                cell,
                cost_log,
                clock=run_clock,
                stall_seconds=run_stall_seconds,
                report=lambda _line: None,
            )

        return run_stage(gates=gates, clock=clock, stall_seconds=stall_seconds, run=run)

    return run_cell


@pytest.fixture
def resumed_convergence(run_stage, run_cell, openrouter_stub):
    """Run the six-cell stage to completion, then the convergence cell with gpt-oss-20b answering 503 to every
    attempt, so it pauses; then let gpt-oss-20b answer again and rerun the cell. Returns the resumed run's status."""
    run_stage()
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    run_cell()
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS])
    return run_cell()


@pytest.mark.parametrize(("arrange", "gates"), UNFINISHED_SIX_CELL_STAGES)
def test_convergence_is_refused_until_the_six_cell_stage_is_complete(
    arrange, gates, run_stage, run_cell, openrouter_stub
):
    arrange(run_stage, openrouter_stub)
    sent = len(openrouter_stub.read_chat_requests())
    with pytest.raises(ConvergenceRefused):
        run_cell(gates=gates)
    assert len(openrouter_stub.read_chat_requests()) == sent


def test_refused_convergence_leaves_the_run_record_unchanged(run_stage, run_cell, openrouter_stub, tmp_path):
    # The files directly in the run directory, by name: measured_rows.jsonl, run_status.json and the gate records.
    directory = tmp_path / "run"
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    run_stage()
    written = {path.name: path.read_bytes() for path in directory.iterdir() if path.is_file()}
    with pytest.raises(ConvergenceRefused):
        run_cell()
    assert {path.name: path.read_bytes() for path in directory.iterdir() if path.is_file()} == written


def test_convergence_writes_one_row_per_task_and_model_under_its_label(
    run_stage, run_cell, build_stage_inputs, tmp_path
):
    plan = build_stage_inputs(0).plan
    tasks = [derive_task_id(task) for task in [*plan.request_tasks, *plan.factual_tasks]]
    run_stage()
    run_cell()
    rows = read_rows(tmp_path / "run")
    written = sorted((row.task, row.model, row.is_repeat) for row in rows if row.cell == POINTERS_UNQUOTED.label)
    assert written == sorted((task, model, False) for task in tasks for model in REPLY_PROVIDER)


def test_convergence_appends_its_rows_after_the_six_cell_rows(run_stage, run_cell, tmp_path):
    run_stage()
    before = read_rows(tmp_path / "run")
    run_cell()
    after = read_rows(tmp_path / "run")
    assert (after[: len(before)], len(after)) == (before, len(before) + CONVERGENCE_ROWS)


def test_convergence_ends_complete_at_its_own_stage(run_stage, run_cell):
    run_stage()
    status = run_cell()
    assert (status.state, status.stage) == ("complete", CONVERGENCE_STAGE)


def test_convergence_writes_the_status_it_returns(run_stage, run_cell, tmp_path):
    run_stage()
    status = run_cell()
    assert read_status(tmp_path / "run") == status


@pytest.mark.parametrize("cell", CACHE_CELLS)
def test_convergence_sends_no_text_the_six_cells_sent(cell, run_stage, run_cell, openrouter_stub):
    # Over both stages, per model each body reaches the stub once, except each task's anchor, sent for the anchor and
    # its repeat.
    run_stage()
    run_cell(cell)
    assert count_repeated_bodies(openrouter_stub, REPLY_PROVIDER) == {DEEPSEEK: [2, 2], GEMMA: [2, 2], GPT_OSS: [2, 2]}


@pytest.mark.parametrize("cell", CACHE_CELLS)
def test_convergence_text_identical_to_a_six_cell_text_is_answered_from_the_cache(
    cell, run_stage, run_cell, build_stage_inputs, tmp_path
):
    inputs = build_stage_inputs(0)
    six_cell_calls = list_calls(inputs.plan, inputs.inventory)
    shared = sorted(
        {
            call.task
            for call in list_convergence_run(inputs.plan, inputs.inventory, cell)
            if any((sent.task, sent.messages) == (call.task, call.messages) for sent in six_cell_calls)
        }
    )
    run_stage()
    run_cell(cell)
    rows = read_rows(tmp_path / "run")
    assert sorted((row.task, row.model) for row in rows if row.cell == cell.label and row.from_cache) == sorted(
        (task, model) for task in shared for model in REPLY_PROVIDER
    )


def test_convergence_reuses_the_recorded_ceiling(run_stage, run_cell, openrouter_stub):
    run_stage()
    clock = JumpingClock(openrouter_stub, len(openrouter_stub.read_chat_requests()) + 1, LATE)
    status = run_cell(clock=clock, stall_seconds=NO_STALL)
    assert status.ceiling_minutes == 1


def test_convergence_stops_at_the_recorded_ceiling(run_stage, run_cell, openrouter_stub):
    run_stage()
    clock = JumpingClock(openrouter_stub, len(openrouter_stub.read_chat_requests()) + 1, LATE)
    status = run_cell(clock=clock, stall_seconds=NO_STALL)
    assert (status.state, status.stage) == ("stopped", CONVERGENCE_STAGE)


def test_convergence_pauses_at_its_own_stage(run_stage, run_cell, openrouter_stub):
    run_stage()
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    status = run_cell()
    assert (status.state, status.stage) == ("paused", CONVERGENCE_STAGE)


def test_resumed_convergence_ends_complete(resumed_convergence):
    assert (resumed_convergence.state, resumed_convergence.stage) == ("complete", CONVERGENCE_STAGE)


def test_resumed_convergence_writes_each_row_once(resumed_convergence, tmp_path):
    rows = read_rows(tmp_path / "run")
    written = Counter((row.task, row.model) for row in rows if row.cell == POINTERS_UNQUOTED.label)
    assert sorted(written.values()) == [1] * CONVERGENCE_ROWS


def test_resumed_convergence_sends_no_cached_call_again(resumed_convergence, openrouter_stub):
    assert count_repeated_bodies(openrouter_stub, (DEEPSEEK, GEMMA)) == {DEEPSEEK: [2, 2], GEMMA: [2, 2]}


def test_convergence_rerun_after_completion_is_refused_and_sends_nothing(run_stage, run_cell, openrouter_stub):
    run_stage()
    run_cell()
    sent = len(openrouter_stub.read_chat_requests())
    with pytest.raises(RunRefused) as refused:
        run_cell()
    assert (refused.value.state, len(openrouter_stub.read_chat_requests())) == ("complete", sent)


def test_convergence_rerun_after_a_stop_is_refused(run_stage, run_cell, openrouter_stub):
    run_stage()
    openrouter_stub.refuse_model(GPT_OSS, 404, NOT_FOUND_BODY)
    run_cell()
    sent = len(openrouter_stub.read_chat_requests())
    with pytest.raises(RunRefused) as refused:
        run_cell()
    assert (refused.value.state, len(openrouter_stub.read_chat_requests())) == ("stopped", sent)


@pytest.mark.parametrize(
    "is_six_cell_cell", [pytest.param(True, id="a-six-cell-cell"), pytest.param(False, id="a-cell-the-inventory-lacks")]
)
def test_listing_a_convergence_run_refuses_a_cell_that_is_not_a_convergence_cell(is_six_cell_cell, build_stage_inputs):
    inputs = build_stage_inputs(0)
    cell = inputs.plan.cells[0] if is_six_cell_cell else Cell("pointers", "no-such-form")
    with pytest.raises(ConvergenceRefused, match="not a convergence cell"):
        list_convergence_run(inputs.plan, inputs.inventory, cell)
