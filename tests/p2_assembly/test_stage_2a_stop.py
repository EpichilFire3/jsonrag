"""When stage 2a stops the run (.spec/p2-assembly-card.md, Failure 32, Addendum 6 requirements 65 and 66; ticket #75
criteria 3, 4, 6 and 7).

A pretty, minified or unquoted row that fails round-trip under any policy stage 2a renders stops the run, in any
combination, because that failure means a harness bug (requirement 32); the stop names the failing operation, policy
and serialisation. A candidate's row (ts-like, yaml, flat-paths) outside the cells 2b sends is recorded and stops
nothing; a render over the node cap or a library failure has no text and is not a round-trip failure. Once its W-GURU
tables are written, stage 2a names the sixth cell from the rows of the 2b task operations by requirement 11's rule and
compares it with the frozen plan's, only when every task operation of the plan has rows; when the names differ the run
stops and reports both. Without a plan only the round-trip rule applies. find_stop returns why the run stops, or ""
when it continues; check_sixth returns the comparison as a SixthCheck (the rows' name, the plan's, the outcome "same",
"differs" or "not checked", and how many of the plan's task operations have rows).

Every case is hand-built from OperationRow values through the shared operation_row_grid (tests/p2_assembly/
conftest.py): yaml is the cheapest candidate unless the case says otherwise. The committed plan record,
experiments/phase_2/P2-assembly/plan_2b.json, names yaml.
"""

from pathlib import Path

import pytest

from p2_assembly.operation_rows import OperationRow, SixthCheck, check_sixth, find_stop
from p2_assembly.plan_2b import PlanNames, read_plan_names

DOCUMENT = "w-guru-orders.json"
OTHER_DOCUMENT = "w-guru-billing.json"
LIST_ORDERS = "listOrders"
DELETE_ORDER = "deleteOrder"
LIST_INVOICES = "listInvoices"
TASK_OPERATIONS = frozenset({(DOCUMENT, LIST_ORDERS), (DOCUMENT, DELETE_ORDER)})
YAML_PLAN = PlanNames(sixth="yaml", operations=TASK_OPERATIONS)
COMMITTED_PLAN = Path(__file__).resolve().parents[2] / "experiments" / "phase_2" / "P2-assembly" / "plan_2b.json"

YAML_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}
TS_LIKE_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 350, "yaml": 382, "flat-paths": 617}

FAILS = {"is_round_trip": False}
OVER_CAP = {"tokens": None, "is_round_trip": None, "flag": "over the node cap"}
LIBRARY_FAILURE = {"tokens": None, "is_round_trip": None, "flag": "library failure"}
NO_CANDIDATE_PASSES = {
    ("inline-stub", "ts-like"): FAILS,
    ("inline-stub", "yaml"): FAILS,
    ("inline-stub", "flat-paths"): FAILS,
}


@pytest.mark.parametrize(
    ("policy", "serialisation"),
    [
        pytest.param("inline-stub", "pretty", id="inline-stub-pretty"),
        pytest.param("inline-stub", "minified", id="inline-stub-minified"),
        pytest.param("inline-stub", "unquoted", id="inline-stub-unquoted"),
        pytest.param("pointers", "pretty", id="pointers-pretty"),
        pytest.param("pointers", "minified", id="pointers-minified"),
        pytest.param("pointers", "unquoted", id="pointers-unquoted"),
        pytest.param("budgeted-1k", "pretty", id="budgeted-1k-pretty"),
        pytest.param("budgeted-1k", "minified", id="budgeted-1k-minified"),
        pytest.param("budgeted-1k", "unquoted", id="budgeted-1k-unquoted"),
    ],
)
def test_find_stop_stops_when_a_required_row_fails_round_trip(policy, serialisation, operation_row_grid):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, {(policy, serialisation): FAILS})
    assert find_stop(rows, None) != ""


def test_find_stop_stops_on_required_failures_in_combination(operation_row_grid):
    rows = operation_row_grid.task_rows(
        YAML_CHEAPEST,
        {("budgeted-1k", "unquoted"): FAILS, ("inline-stub", "minified"): FAILS},
        ((DOCUMENT, LIST_INVOICES, YAML_CHEAPEST, {("pointers", "pretty"): FAILS}),),
    )
    assert find_stop(rows, None) != ""


def test_find_stop_stops_on_a_required_failure_when_rows_and_plan_name_the_same_cell(operation_row_grid):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, {("inline-stub", "unquoted"): FAILS})
    assert find_stop(rows, YAML_PLAN) != ""


def test_find_stop_stops_on_a_required_failure_of_an_operation_outside_the_task_operations(operation_row_grid):
    rows = operation_row_grid.task_rows(
        YAML_CHEAPEST, others=((OTHER_DOCUMENT, LIST_INVOICES, YAML_CHEAPEST, {("pointers", "minified"): FAILS}),)
    )
    assert find_stop(rows, YAML_PLAN) != ""


@pytest.mark.parametrize(
    ("policy", "serialisation"),
    [
        pytest.param("deref-control", "pretty", id="deref-control-pretty"),
        pytest.param("budgeted-4k", "minified", id="budgeted-4k-minified"),
        pytest.param("budgeted-16k", "unquoted", id="budgeted-16k-unquoted"),
    ],
)
def test_find_stop_stops_naming_a_required_failure_under_a_policy_outside_the_grid(
    policy, serialisation, operation_row_grid
):
    failing = OperationRow(OTHER_DOCUMENT, LIST_INVOICES, policy, serialisation, 700, False, None)
    stop = find_stop([*operation_row_grid.task_rows(YAML_CHEAPEST), failing], None)
    assert (LIST_INVOICES in stop, policy in stop, serialisation in stop) == (True, True, True)


@pytest.mark.parametrize(
    ("policy", "serialisation", "change"),
    [
        pytest.param("pointers", "ts-like", FAILS, id="pointers-ts-like-fails"),
        pytest.param("pointers", "yaml", FAILS, id="pointers-yaml-fails"),
        pytest.param("pointers", "flat-paths", OVER_CAP, id="pointers-flat-paths-over-the-cap"),
        pytest.param("budgeted-1k", "ts-like", OVER_CAP, id="budgeted-1k-ts-like-over-the-cap"),
        pytest.param("budgeted-1k", "yaml", FAILS, id="budgeted-1k-yaml-fails"),
        pytest.param("budgeted-1k", "flat-paths", FAILS, id="budgeted-1k-flat-paths-fails"),
        pytest.param("inline-stub", "flat-paths", FAILS, id="inline-stub-flat-paths-fails"),
        pytest.param("inline-stub", "ts-like", OVER_CAP, id="inline-stub-ts-like-over-the-cap"),
    ],
)
def test_find_stop_continues_when_a_candidate_row_outside_the_2b_cells_fails_or_is_over_the_cap(
    policy, serialisation, change, operation_row_grid
):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, {(policy, serialisation): change})
    assert find_stop(rows, YAML_PLAN) == ""


@pytest.mark.parametrize(
    ("policy", "serialisation", "change"),
    [
        pytest.param("inline-stub", "pretty", OVER_CAP, id="inline-stub-pretty-over-the-cap"),
        pytest.param("pointers", "minified", OVER_CAP, id="pointers-minified-over-the-cap"),
        pytest.param("budgeted-1k", "unquoted", OVER_CAP, id="budgeted-1k-unquoted-over-the-cap"),
        pytest.param("inline-stub", "minified", LIBRARY_FAILURE, id="inline-stub-minified-library-failure"),
        pytest.param("pointers", "pretty", LIBRARY_FAILURE, id="pointers-pretty-library-failure"),
        pytest.param("budgeted-1k", "minified", LIBRARY_FAILURE, id="budgeted-1k-minified-library-failure"),
    ],
)
def test_find_stop_does_not_stop_on_a_required_row_with_no_text(policy, serialisation, change, operation_row_grid):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, {(policy, serialisation): change})
    assert find_stop(rows, YAML_PLAN) == ""


def test_find_stop_continues_when_rows_and_plan_both_name_yaml(operation_row_grid):
    assert find_stop(operation_row_grid.task_rows(YAML_CHEAPEST), YAML_PLAN) == ""


def test_find_stop_stops_reporting_both_names_when_rows_name_ts_like_and_plan_names_yaml(operation_row_grid):
    stop = find_stop(operation_row_grid.task_rows(TS_LIKE_CHEAPEST), YAML_PLAN)
    assert ("ts-like" in stop, "yaml" in stop) == (True, True)


def test_find_stop_names_the_sixth_from_task_operation_rows_only(operation_row_grid):
    # On listInvoices, not a task operation, ts-like is the cheapest; over the task operations yaml is.
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, others=((DOCUMENT, LIST_INVOICES, TS_LIKE_CHEAPEST, None),))
    assert find_stop(rows, YAML_PLAN) == ""


def test_find_stop_stops_when_rows_name_no_cell_and_the_plan_names_yaml(operation_row_grid):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, NO_CANDIDATE_PASSES)
    assert "yaml" in find_stop(rows, YAML_PLAN)


def test_find_stop_checks_only_round_trip_without_a_plan(operation_row_grid):
    assert find_stop(operation_row_grid.task_rows(TS_LIKE_CHEAPEST), None) == ""


def test_find_stop_checks_only_round_trip_when_no_row_is_a_task_operation(operation_row_grid):
    rows = [
        *operation_row_grid.operation_rows(
            OTHER_DOCUMENT, LIST_INVOICES, operation_row_grid.every_policy(TS_LIKE_CHEAPEST)
        ),
        *operation_row_grid.operation_rows(
            OTHER_DOCUMENT, LIST_ORDERS, operation_row_grid.every_policy(TS_LIKE_CHEAPEST)
        ),
    ]
    assert find_stop(rows, YAML_PLAN) == ""


def test_check_sixth_records_the_same_name_when_rows_and_plan_both_name_yaml(operation_row_grid):
    assert check_sixth(operation_row_grid.task_rows(YAML_CHEAPEST), YAML_PLAN) == SixthCheck(
        rows="yaml", plan="yaml", outcome="same", measured=2, expected=2
    )


def test_check_sixth_records_both_names_when_they_differ(operation_row_grid):
    assert check_sixth(operation_row_grid.task_rows(TS_LIKE_CHEAPEST), YAML_PLAN) == SixthCheck(
        rows="ts-like", plan="yaml", outcome="differs", measured=2, expected=2
    )


def test_check_sixth_stop_reports_both_names_when_they_differ(operation_row_grid):
    stop = check_sixth(operation_row_grid.task_rows(TS_LIKE_CHEAPEST), YAML_PLAN).stop
    assert ("ts-like" in stop, "yaml" in stop) == (True, True)


def test_check_sixth_stop_is_empty_when_the_names_are_the_same(operation_row_grid):
    assert check_sixth(operation_row_grid.task_rows(YAML_CHEAPEST), YAML_PLAN).stop == ""


def test_check_sixth_does_not_compare_when_a_task_operation_of_the_plan_has_no_rows(operation_row_grid):
    # The plan has a third task operation the rows do not hold; the rows would name ts-like against the plan's yaml.
    plan = PlanNames(sixth="yaml", operations=TASK_OPERATIONS | {(OTHER_DOCUMENT, LIST_INVOICES)})
    check = check_sixth(operation_row_grid.task_rows(TS_LIKE_CHEAPEST), plan)
    assert (check.rows, check.outcome, check.measured, check.expected, check.stop) == (None, "not checked", 2, 3, "")


def test_committed_plan_names_yaml_as_the_sixth_cell():
    assert read_plan_names(COMMITTED_PLAN).sixth == "yaml"
