"""A stage 2a run's per-operation rows and its stop against the frozen plan, over the pinned corpus
(.spec/p2-assembly-card.md, requirement 11, Failure 32, Addendum 4 requirement 57, Addendum 6 requirement 66,
Verification: rerunning the decision rule on the recorded tables reproduces the outcome; ticket #75 criteria 1, 2, 3,
4, 6 and 9).

Stage 2a writes one row per W-GURU gold operation, per 2b policy (inline-stub, pointers, budgeted-1k) and per
serialisation, read from the renders it already makes. Once its W-GURU tables are written it names the sixth cell from
the rows of the 2b task operations and compares it with the plan's, only when every task operation of the plan was
measured; the result's sixth-cell record holds the rows' name, the plan's, the outcome ("same", "differs" or "not
checked") and how many of the plan's task operations were measured. When the names differ, the run stops before list
cost and stage 2b, so before any W-BIG operation is measured, and reports both names. The tables and rows measured so
far are kept. A run over the whole corpus needs the plan.

The corpus is hand-written under a temporary root by the shared stage 2a machinery (hand_stage_2a): W-GURU holds the clean
pets document, whose one gold operation has text in every render, and W-BIG holds a second copy, named as W-BIG's. The
run counts tokens under the shared fixed model counter and embeds with the shared hash embedder, so it loads no model. The plans
given here name the pets operation as their task operation; its id is read from a run without a plan, and the plans name
the sixth cell that run's rows name, or another candidate. The planned runs that may go on are given the W-BIG document
as well, behind the shared LateAfterWBigClock, so a run that went on into W-BIG stops within its first W-BIG renders. The
whole-corpus run's clock is past its budget at every reading, so a run that did not refuse would stop at once. Each run is
made once for the module. The one W-GURU query names a gold field pointer, so the progress lines of both steps show.
"""

import json

import pytest

from p2_assembly import stage_2a
from p2_assembly.operation_rows import SixthCheck, name_sixth
from p2_assembly.plan_2b import PlanNames
from p2_assembly.stage_2a import run_stage_2a
from p2_assembly.stage_limits import StageLimits

SMALL_W_GURU = "guru-pets.json"
W_BIG_DOCUMENT = "big-pets.json"
GOLD_FIELD = "/paths/~1pets/get/responses/200/description"
ABSENT_TASK_OPERATION = ("w-guru-absent.yaml", "getNothing")
ROW_POLICIES = ["budgeted-1k", "inline-stub", "pointers"]
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
GRID = [(policy, serialisation) for policy in ROW_POLICIES for serialisation in SIX]
CANDIDATES = ("ts-like", "yaml", "flat-paths")
TABLES = [
    "stage_2a_cells",
    "stage_2a_document_p95",
    "stage_2a_excluded",
    "stage_2a_fields",
    "stage_2a_list_cost",
    "stage_2a_reachability",
    "stage_2a_shares",
    "stage_2a_status",
]
RARE_POLL = 3600.0


class AlwaysLateClock:
    """A clock that moves 3,660 seconds at every reading."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 3660.0
        return self.now


def w_big_steps(steps):
    """The steps of W-BIG work among those held."""
    return [step for step in steps if step.startswith("2a w-big/")]


@pytest.fixture(scope="module")
def hand_corpus(tmp_path_factory, hand_stage_2a, pets_document):
    """The hand corpus: the pets document in W-GURU, whose one query names a gold field, and in W-BIG."""
    root = hand_stage_2a.build_corpus(
        tmp_path_factory.mktemp("operation-rows-corpus"),
        [(SMALL_W_GURU, pets_document, "GET", "/pets", "list the pets")],
        [(W_BIG_DOCUMENT, pets_document, "GET", "/pets", "list the pets")],
    )
    queries = root / "w-guru" / "queries.jsonl"
    rows = [
        {**json.loads(line), "gold_pointer": GOLD_FIELD} for line in queries.read_text(encoding="utf-8").splitlines()
    ]
    hand_stage_2a.write_rows(queries, rows)
    return root


@pytest.fixture(scope="module")
def run_documents(hand_corpus, late_after_w_big_clock):
    """Run stage 2a over the documents under the plan given, with a clock that ends any W-BIG work at once; the result
    and the steps its limits held, in the order first seen."""

    def run(documents, plan):
        clock = late_after_w_big_clock(3660.0)
        limits = StageLimits(budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=clock, poll_seconds=RARE_POLL)
        clock.limits = limits
        reported = []
        result = run_stage_2a(documents=documents, limits=limits, report=reported.append, root=hand_corpus, plan=plan)
        return result, clock.steps

    return run


@pytest.fixture(scope="module")
def unplanned_run(run_documents):
    """The small W-GURU document measured to the end with no plan."""
    result, _ = run_documents([SMALL_W_GURU], None)
    return result


@pytest.fixture(scope="module")
def small_operations(unplanned_run):
    """The small document's gold operation as (document, id), the task operations of the plans given here."""
    return frozenset((row.document, row.operation) for row in unplanned_run.operation_rows)


@pytest.fixture(scope="module")
def rows_sixth(unplanned_run, small_operations):
    """The sixth cell the unplanned run's rows name over the small document's operation."""
    return name_sixth(unplanned_run.operation_rows, small_operations)


@pytest.fixture(scope="module")
def other_sixth(rows_sixth):
    """The first candidate that is not the one the rows name."""
    return next(candidate for candidate in CANDIDATES if candidate != rows_sixth)


@pytest.fixture(scope="module")
def matched_run(run_documents, small_operations, rows_sixth):
    """The W-BIG and small W-GURU documents under a plan naming the sixth cell the rows name."""
    return run_documents([W_BIG_DOCUMENT, SMALL_W_GURU], PlanNames(rows_sixth, small_operations))


@pytest.fixture(scope="module")
def mismatched_run(run_documents, small_operations, other_sixth):
    """The W-BIG and small W-GURU documents under a plan naming another candidate than the rows name."""
    return run_documents([W_BIG_DOCUMENT, SMALL_W_GURU], PlanNames(other_sixth, small_operations))


@pytest.fixture(scope="module")
def partly_measured_run(run_documents, small_operations, other_sixth):
    """The small W-GURU document under a plan naming another candidate and a second task operation, in a document
    the run is not given."""
    result, _ = run_documents([SMALL_W_GURU], PlanNames(other_sixth, small_operations | {ABSENT_TASK_OPERATION}))
    return result


def test_stage_2a_writes_one_row_per_policy_and_serialisation_of_the_gold_operation(unplanned_run):
    assert sorted((row.document, row.policy, row.serialisation) for row in unplanned_run.operation_rows) == [
        (SMALL_W_GURU, policy, serialisation) for policy, serialisation in GRID
    ]


def test_rows_of_the_small_document_name_its_one_gold_operation(unplanned_run):
    assert len({row.operation for row in unplanned_run.operation_rows}) == 1


def test_rows_of_renders_with_text_carry_a_count_a_round_trip_result_and_no_flag(unplanned_run):
    assert {
        (type(row.tokens) is int and row.tokens > 0, type(row.is_round_trip) is bool, row.flag)
        for row in unplanned_run.operation_rows
    } == {(True, True, None)}


def test_row_tokens_are_the_o200k_base_counts_the_cells_table_holds(unplanned_run, read_table):
    # One gold operation: each W-GURU cell's o200k_base maximum is that operation's count in the cell.
    _, records = read_table(unplanned_run.tables["stage_2a_cells"])
    assert {(row.policy, row.serialisation): float(row.tokens) for row in unplanned_run.operation_rows} == {
        (record["policy"], record["serialisation"]): float(record["max_o200k_base"])
        for record in records
        if record["workload"] == "w-guru" and record["policy"] in ROW_POLICIES
    }


def test_run_without_a_plan_whose_required_rows_round_trip_does_not_stop(unplanned_run):
    assert unplanned_run.stop == ""


def test_run_whose_rows_name_the_plans_sixth_continues_into_w_big(matched_run):
    result, steps = matched_run
    assert (result.stop, len(w_big_steps(steps)) > 0) == ("", True)


def test_run_whose_rows_name_the_plans_sixth_records_the_same_sixth_cell(matched_run, rows_sixth):
    result, _ = matched_run
    assert result.sixth == SixthCheck(
        rows_sixth=rows_sixth, plan_sixth=rows_sixth, outcome="same", measured=1, expected=1
    )


def test_run_stopped_by_the_plan_records_both_sixth_cells_as_differing(mismatched_run, rows_sixth, other_sixth):
    result, _ = mismatched_run
    assert result.sixth == SixthCheck(
        rows_sixth=rows_sixth, plan_sixth=other_sixth, outcome="differs", measured=1, expected=1
    )


def test_run_stopped_by_the_plan_reports_the_rows_name_and_the_plans_name(mismatched_run, rows_sixth, other_sixth):
    result, _ = mismatched_run
    assert (rows_sixth in result.stop, other_sixth in result.stop) == (True, True)


def test_run_stopped_by_the_plan_measures_no_w_big_operation(mismatched_run):
    _, steps = mismatched_run
    assert w_big_steps(steps) == []


def test_run_stopped_by_the_plan_keeps_every_w_guru_row(mismatched_run):
    result, _ = mismatched_run
    assert sorted((row.document, row.policy, row.serialisation) for row in result.operation_rows) == [
        (SMALL_W_GURU, policy, serialisation) for policy, serialisation in GRID
    ]


def test_run_stopped_by_the_plan_writes_every_stage_2a_table(mismatched_run):
    result, _ = mismatched_run
    assert sorted(result.tables) == TABLES


def test_rerun_of_the_sixth_cell_rule_on_the_recorded_rows_reproduces_the_name_the_stop_reports(
    mismatched_run, small_operations, other_sixth
):
    result, _ = mismatched_run
    rerun = name_sixth(result.operation_rows, small_operations)
    assert (rerun != other_sixth, rerun in result.stop) == (True, True)


def test_run_that_did_not_measure_every_task_operation_of_the_plan_records_the_sixth_cell_not_checked(
    partly_measured_run,
):
    sixth = partly_measured_run.sixth
    assert (sixth.outcome, sixth.measured, sixth.expected) == ("not checked", 1, 2)


def test_run_that_did_not_measure_every_task_operation_of_the_plan_does_not_stop(partly_measured_run):
    assert partly_measured_run.stop == ""


def test_whole_corpus_run_without_a_plan_is_refused(tmp_path):
    limits = StageLimits(
        budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=AlwaysLateClock(), poll_seconds=RARE_POLL
    )
    reported = []
    with pytest.raises(ValueError, match=r"(?i)plan"):
        run_stage_2a(documents=None, limits=limits, report=reported.append, root=tmp_path, plan=None)


def test_a_progress_line_names_the_operations_measured_and_the_gold_fields_judged_every_so_many(
    hand_corpus, monkeypatch
):
    monkeypatch.setattr(stage_2a, "PROGRESS_EVERY", 1)
    limits = StageLimits(
        budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=lambda: 0.0, poll_seconds=RARE_POLL
    )
    reported = []
    run_stage_2a(documents=[SMALL_W_GURU], limits=limits, report=reported.append, root=hand_corpus)
    assert [line for line in reported if line.startswith("2a 1 ")] == [
        "2a 1 operations measured",
        "2a 1 gold fields judged",
    ]
