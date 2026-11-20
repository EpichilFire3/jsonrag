"""The decision rule over a recorded stage 2b run, end to end (.spec/p2-assembly-card.md, Behaviour 20, 24 and 26,
Failure 38, Addendum 1 requirements 43 and 45, Addendum 6 requirements 66 and 67, ticket criterion 10; fix wave D14,
tested as the code's documented contract).

decision.decide_run grades the run's rows, decides and, when the rule names a convergence cell whose rows are absent,
runs it in the same directory (stage_2b.run_convergence), regrades and decides again, returning the final Decision. A
convergence stage a pause left is resumed the same way; a convergence run that pauses or stops gives the no-default
Decision of its status; a second call, the convergence rows present, sends nothing. A convergence cell formed with the
sixth serialisation whose round-trip fails in stage 2a's rows over the 2b task operations does not run, the decision
says why, and requirement 43 chooses the default as when no convergence cell ran: the single-factor winner that ranks
first. decision.decide_from_records reruns the rule from the records alone (the run directory, the frozen plan's file and
stage 2a's per-operation rows file) and gives the same Decision.

The plan is a two-task plan (build_stage_inputs) whose request task is the committed plan's first llm-style one, so
request validity has a task to pair; its six-cell stage is run by run_stage against the provider stub on 127.0.0.1, every
pinned model answered by its pinned provider with "not json", which phase 0's grader and the factual grader both score a
strict miss. Every cell then scores the anchor's scores on every task, model and metric: no contrast has a non-zero
difference, nothing is clearly better or clearly worse, and requirement 24's order comes down to the lowest p95 tokens
over the 2b task operations (differences under 2 percent tie), read from stage 2a's rows. refuse_off_loopback refuses
any other connection.

Stage 2a's rows are built with operation_row_grid, every task operation keyed (task.doc, task.operation) and carrying
the same count per cell, so a cell's p95 is its count. POINTERS_WIN gives the policy cells anchor 600, pointers +
minified 500 and budgeted-1k + minified 700, and the serialisation cells anchor 600, pretty 700, unquoted 500 and the
sixth 700: the policy winner is pointers + minified, the serialisation winner inline-stub + unquoted, and their
combination, pointers + unquoted (450), is the convergence cell; not clearly worse on DeepSeek or Gemma, it becomes the
default. SIXTH_WINS gives inline-stub + the sixth 450 and pointers 500 under every serialisation: the winners are
pointers + minified and inline-stub + the sixth, the convergence cell is pointers + the sixth, and with its round-trip
failing it does not run; inline-stub + the sixth (450) ranks first, pointers + minified (500) being more than 2 percent
above it.
"""

import re

import pytest
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER
from stage_stub import NOT_FOUND_BODY, STALL_SECONDS, TRANSIENT_BODY

from jsonrag_eval.spend import CostLog
from p2_assembly.decision import decide_from_records, decide_run
from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.grading import Grader
from p2_assembly.operation_rows import OPERATION_ROWS, OperationRow
from p2_assembly.plan_2b import Cell
from p2_assembly.stage_2b import read_rows
from p2_assembly.tsv import format_tsv

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

# The USD 3.00 hard cap of logged cost.
HARD_CAP = 3.0
MODELS = (DEEPSEEK, GEMMA, GPT_OSS)
METRICS = ("request validity", "factual accuracy")
SERIALISATIONS = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")
POINTERS_UNQUOTED = Cell("pointers", "unquoted")

POINTERS_WIN = {
    "inline-stub": {**dict.fromkeys(SERIALISATIONS, 700), "minified": 600, "unquoted": 500},
    "pointers": {**dict.fromkeys(SERIALISATIONS, 500), "unquoted": 450},
    "budgeted-1k": dict.fromkeys(SERIALISATIONS, 700),
}


def build_sixth_wins(sixth):
    """SIXTH_WINS for the plan's sixth serialisation: inline-stub + the sixth at 450, pointers at 500 under every
    serialisation, every other count 700, and pointers + the sixth failing round-trip."""
    tokens = {
        "inline-stub": {**dict.fromkeys(SERIALISATIONS, 700), "minified": 600, sixth: 450},
        "pointers": dict.fromkeys(SERIALISATIONS, 500),
        "budgeted-1k": dict.fromkeys(SERIALISATIONS, 700),
    }
    return tokens, {("pointers", sixth): {"is_round_trip": False}}


# Stage 2a's rows for the plan's sixth serialisation, as (tokens, changes).
ARRANGEMENTS = [
    pytest.param(lambda sixth: (POINTERS_WIN, None), id="convergence-cell-ran"),
    pytest.param(build_sixth_wins, id="sixth-failing-round-trip"),
]


@pytest.fixture
def stage_inputs(gate_inputs, build_stage_inputs):
    """The two-task plan of the committed plan's first llm-style request task and its first factual task."""
    index = next(index for index, task in enumerate(gate_inputs.plan.request_tasks) if task.style == "llm")
    return build_stage_inputs(index)


@pytest.fixture
def run_six_cells(run_stage, stage_inputs):
    """Run the six-cell stage of the two-task plan in tmp_path / "run"."""
    return lambda: run_stage(inputs=stage_inputs)


@pytest.fixture
def build_operation_rows(stage_inputs, operation_row_grid):
    """Build stage 2a's rows of every task operation of the two-task plan, (task.doc, task.operation), at the tokens
    given with the changes given made to every one."""

    def build_operation_rows(tokens, changes=None):
        tasks = [*stage_inputs.plan.request_tasks, *stage_inputs.plan.factual_tasks]
        return [
            row
            for task in tasks
            for row in operation_row_grid.operation_rows(task.doc, task.operation, tokens, changes)
        ]

    return build_operation_rows


@pytest.fixture
def decide_stage(tmp_path, openrouter_stub, make_gate_endpoint, phase_0, stage_inputs, build_operation_rows):
    """Run decide_run over the two-task plan's run in tmp_path / "run" with stage 2a's rows at the tokens and changes
    given (POINTERS_WIN unless a test gives others), over a new cost log at tmp_path / "costs.tsv" capped at USD 3.00,
    as a second process would. The clock reads 0 seconds; progress lines are discarded."""

    def decide_stage(tokens=POINTERS_WIN, changes=None):
        log = CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
        return decide_run(
            make_gate_endpoint(openrouter_stub, log),
            stage_inputs.plan,
            stage_inputs.inventory,
            tmp_path / "run",
            log,
            phase_0,
            build_operation_rows(tokens, changes),
            clock=lambda: 0.0,
            stall_seconds=STALL_SECONDS,
            report=lambda _line: None,
        )

    return decide_stage


def test_decide_run_runs_the_named_convergence_cell(run_six_cells, decide_stage, stage_inputs, tmp_path):
    plan = stage_inputs.plan
    tasks = [derive_task_id(task) for task in [*plan.request_tasks, *plan.factual_tasks]]
    run_six_cells()
    decide_stage()
    rows = read_rows(tmp_path / "run")
    written = sorted((row.task, row.model) for row in rows if row.cell == POINTERS_UNQUOTED.label)
    assert written == sorted((task, model) for task in tasks for model in MODELS)


def test_decide_run_names_the_convergence_cell(run_six_cells, decide_stage):
    run_six_cells()
    decision = decide_stage()
    assert decision.convergence == POINTERS_UNQUOTED


def test_decide_run_decides_again_with_the_convergence_contrasts(run_six_cells, decide_stage):
    run_six_cells()
    decision = decide_stage()
    contrasted = sorted((each.model, each.metric) for each in decision.contrasts if each.cell == POINTERS_UNQUOTED)
    assert contrasted == sorted((model, metric) for model in MODELS for metric in METRICS)


def test_decide_run_makes_the_convergence_cell_the_default(run_six_cells, decide_stage):
    run_six_cells()
    decision = decide_stage()
    assert decision.default == POINTERS_UNQUOTED


def test_decide_run_ends_complete(run_six_cells, decide_stage):
    run_six_cells()
    decision = decide_stage()
    assert decision.state == "complete"


def test_second_decide_run_sends_nothing(run_six_cells, decide_stage, openrouter_stub):
    run_six_cells()
    decide_stage()
    sent = len(openrouter_stub.read_chat_requests())
    decide_stage()
    assert len(openrouter_stub.read_chat_requests()) == sent


def test_second_decide_run_gives_the_same_decision(run_six_cells, decide_stage):
    run_six_cells()
    first = decide_stage()
    again = decide_stage()
    assert again == first


def test_decide_run_on_a_paused_six_cell_stage_chooses_no_default(run_six_cells, decide_stage, openrouter_stub):
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    run_six_cells()
    decision = decide_stage()
    assert (decision.state, decision.default) == ("paused", None)


UNFINISHED_CONVERGENCE = [
    pytest.param(503, TRANSIENT_BODY, "paused", id="paused"),
    pytest.param(404, NOT_FOUND_BODY, "stopped", id="stopped"),
]


@pytest.mark.parametrize(("status", "body", "state"), UNFINISHED_CONVERGENCE)
def test_unfinished_convergence_run_chooses_no_default(
    status, body, state, run_six_cells, decide_stage, openrouter_stub
):
    run_six_cells()
    openrouter_stub.refuse_model(GPT_OSS, status, body)
    decision = decide_stage()
    assert (decision.state, decision.default) == (state, None)


def test_decide_run_resumes_a_paused_convergence_stage(run_six_cells, decide_stage, openrouter_stub):
    run_six_cells()
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    decide_stage()
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS])
    decision = decide_stage()
    assert decision.default == POINTERS_UNQUOTED


def test_decide_run_with_a_failing_sixth_sends_no_convergence_call(
    run_six_cells, decide_stage, stage_inputs, openrouter_stub
):
    tokens, changes = build_sixth_wins(stage_inputs.plan.sixth)
    run_six_cells()
    sent = len(openrouter_stub.read_chat_requests())
    decide_stage(tokens, changes)
    assert len(openrouter_stub.read_chat_requests()) == sent


def test_decide_run_with_a_failing_sixth_defaults_to_the_first_ranked_winner(run_six_cells, decide_stage, stage_inputs):
    sixth = stage_inputs.plan.sixth
    tokens, changes = build_sixth_wins(sixth)
    run_six_cells()
    decision = decide_stage(tokens, changes)
    assert decision.default == Cell("inline-stub", sixth)


def test_decide_run_with_a_failing_sixth_says_why(run_six_cells, decide_stage, stage_inputs):
    tokens, changes = build_sixth_wins(stage_inputs.plan.sixth)
    run_six_cells()
    decision = decide_stage(tokens, changes)
    assert re.search(r"round.?trip", decision.convergence_note, re.IGNORECASE) is not None


@pytest.mark.parametrize("arrange", ARRANGEMENTS)
def test_decision_from_records_equals_the_decide_run_decision(
    arrange, run_six_cells, decide_stage, build_operation_rows, stage_inputs, phase_0, tmp_path
):
    tokens, changes = arrange(stage_inputs.plan.sixth)
    run_six_cells()
    decision = decide_stage(tokens, changes)
    rows_path = tmp_path / OPERATION_ROWS
    rows_path.write_text(format_tsv(OperationRow._fields, build_operation_rows(tokens, changes)), encoding="utf-8")
    again = decide_from_records(tmp_path / "run", stage_inputs.path, rows_path, lambda plan: Grader(phase_0, plan))
    assert again == decision
