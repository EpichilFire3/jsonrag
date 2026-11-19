"""A stage 2a run's per-operation rows and its stop against the frozen plan, over the pinned corpus
(.spec/p2-assembly-card.md, requirement 11, Failure 32, Addendum 4 requirement 57, Addendum 6 requirement 66,
Verification: rerunning the decision rule on the recorded tables reproduces the outcome; ticket #75 criteria 1, 2, 3,
4, 6 and 9).

Stage 2a writes one row per W-GURU gold operation, per 2b policy (inline-stub, pointers, budgeted-1k) and per
serialisation, read from the renders it already makes. Once its W-GURU tables are written it names the sixth cell from
the rows of the 2b task operations; when that name differs from the plan's, the run stops before list cost and stage
2b, so before any W-BIG operation is measured, and reports both names. The tables and rows measured so far are kept.

The corpus is read-only data, read for real through the shared corpus_root fixture; the run counts tokens under the
real model tokenizers, so it needs the network or a populated Hugging Face cache. The small W-GURU document,
sheetlabs.com__vedic-society__1.2__swagger.yaml, has one gold operation, and every one of its renders has text. The
plans given here name that operation as their task operation; its id is read from a run without a plan, because the
bundle does not carry it, and the plans name the sixth cell that run's rows name, or another candidate. The planned
runs are given kubernetes_swagger.json, a W-BIG document, as well; their clock stands at 0 seconds until a W-BIG step
is seen and then moves 3,660 seconds at every reading, past a 3,600-second budget, so a run that went on into W-BIG
stops within its first W-BIG renders instead of measuring a large document whole. Each run is made once for the module.
"""

import pytest

from p2_assembly.operation_rows import PlanNames, name_sixth
from p2_assembly.stage_2a import run_stage_2a
from p2_assembly.stage_limits import StageLimits

SMALL_W_GURU = "sheetlabs.com__vedic-society__1.2__swagger.yaml"
W_BIG_DOCUMENT = "kubernetes_swagger.json"
ROW_POLICIES = ["budgeted-1k", "inline-stub", "pointers"]
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
GRID = [(policy, serialisation) for policy in ROW_POLICIES for serialisation in SIX]
CANDIDATES = ("ts-like", "yaml", "flat-paths")
TABLES = [
    "stage_2a_cells",
    "stage_2a_excluded",
    "stage_2a_fields",
    "stage_2a_reachability",
    "stage_2a_shares",
    "stage_2a_status",
]
RARE_POLL = 3600.0


class LateAfterWBigClock:
    """A clock that notes the step its limits hold at every reading, in the order first seen, and reads 0 seconds
    until a W-BIG step has been seen; from then on it moves `late` seconds at every reading. `limits` is set once the
    limits it serves are built."""

    def __init__(self, late: float) -> None:
        self.now = 0.0
        self.late = late
        self.limits: StageLimits | None = None
        self.steps: list[str] = []

    def __call__(self) -> float:
        held = self.limits.stage if self.limits is not None else ""
        self.steps += [held] if held and held not in self.steps else []
        self.now += self.late if any(step.startswith("2a w-big/") for step in self.steps) else 0.0
        return self.now


def run_documents(corpus_root, documents, plan):
    """Stage 2a over the documents under the plan given, with a clock that ends any W-BIG work at once; the result
    and the steps its limits held, in the order first seen."""
    clock = LateAfterWBigClock(3660.0)
    limits = StageLimits(budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=clock, poll_seconds=RARE_POLL)
    clock.limits = limits
    reported = []
    result = run_stage_2a(documents=documents, limits=limits, report=reported.append, root=corpus_root, plan=plan)
    return result, clock.steps


def w_big_steps(steps):
    """The steps of W-BIG work among those held."""
    return [step for step in steps if step.startswith("2a w-big/")]


@pytest.fixture(scope="module")
def unplanned_run(corpus_root):
    """The small W-GURU document measured to the end with no plan."""
    result, _ = run_documents(corpus_root, [SMALL_W_GURU], None)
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
def matched_run(corpus_root, small_operations, rows_sixth):
    """The W-BIG and small W-GURU documents under a plan naming the sixth cell the rows name."""
    return run_documents(corpus_root, [W_BIG_DOCUMENT, SMALL_W_GURU], PlanNames(rows_sixth, small_operations))


@pytest.fixture(scope="module")
def mismatched_run(corpus_root, small_operations, other_sixth):
    """The W-BIG and small W-GURU documents under a plan naming another candidate than the rows name."""
    return run_documents(corpus_root, [W_BIG_DOCUMENT, SMALL_W_GURU], PlanNames(other_sixth, small_operations))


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
