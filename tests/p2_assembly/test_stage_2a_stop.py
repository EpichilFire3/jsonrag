"""The two rules by which stage 2a stops the run (.spec/p2-assembly-card.md, Failure 32, Addendum 6 requirements 65 and
66; ticket #75 criteria 3, 4, 6 and 7).

Requirement 32: a pretty, minified or unquoted render that fails round-trip under any policy stage 2a renders stops the
run, in any combination, because that failure means a harness bug. Stage 2a applies plan_2b.required_failures to an
operation's rows when it is measured: it names "<operation id> <policy> <serialisation>" for each failing pretty,
minified or unquoted row, in input order. A candidate's row (ts-like, yaml, flat-paths) is recorded and is no such
failure, and a render over the node cap or a library failure has no text and is not a round-trip failure. The plan
plays no part in this rule.

Requirement 66: once its W-GURU tables are written, stage 2a names the sixth cell from the rows of the 2b task
operations by requirement 11's rule and compares it with the frozen plan's, only when every task operation of the plan
has rows. check_sixth returns the comparison as a SixthCheck: the rows' name, the plan's, the outcome ("same",
"differs" or "not checked") and how many of the plan's task operations have rows; its stop reports both names when they
differ and is empty otherwise. A candidate's row outside the cells 2b sends stops nothing.

The stage's own stop over a hand document is in tests/p2_assembly/test_stage_2a_round_trip_stop.py. Every case here is
hand-built through the shared operation_row_grid (tests/p2_assembly/conftest.py): yaml is the cheapest candidate
unless the case says otherwise. The committed plan record, experiments/phase_2/P2-assembly/plan_2b.json, names yaml.
"""

from pathlib import Path

import pytest

from p2_assembly.operation_rows import SixthCheck, check_sixth
from p2_assembly.plan_2b import PlanNames, read_plan_names, required_failures

DOCUMENT = "w-guru-orders.json"
OTHER_DOCUMENT = "w-guru-billing.json"
LIST_ORDERS = "listOrders"
DELETE_ORDER = "deleteOrder"
LIST_INVOICES = "listInvoices"
ORDERS_GET = "w-guru-orders.json#/paths/~1orders/get"
INVOICES_GET = "w-guru-billing.json#/paths/~1invoices/get"
TASK_OPERATIONS = frozenset({(DOCUMENT, LIST_ORDERS), (DOCUMENT, DELETE_ORDER)})
YAML_PLAN = PlanNames(sixth="yaml", operations=TASK_OPERATIONS)
COMMITTED_PLAN = Path(__file__).resolve().parents[2] / "experiments" / "phase_2" / "P2-assembly" / "plan_2b.json"

YAML_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}
TS_LIKE_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 350, "yaml": 382, "flat-paths": 617}

FAILS = {"is_round_trip": False}
OVER_CAP = {"tokens": None, "is_round_trip": None, "flag": "over the node cap"}
NO_CANDIDATE_PASSES = {
    ("inline-stub", "ts-like"): FAILS,
    ("inline-stub", "yaml"): FAILS,
    ("inline-stub", "flat-paths"): FAILS,
}

CANDIDATE_ROWS_OUTSIDE_THE_2B_CELLS = [
    pytest.param("pointers", "ts-like", FAILS, id="pointers-ts-like-fails"),
    pytest.param("pointers", "yaml", FAILS, id="pointers-yaml-fails"),
    pytest.param("pointers", "flat-paths", OVER_CAP, id="pointers-flat-paths-over-the-cap"),
    pytest.param("budgeted-1k", "ts-like", OVER_CAP, id="budgeted-1k-ts-like-over-the-cap"),
    pytest.param("budgeted-1k", "yaml", FAILS, id="budgeted-1k-yaml-fails"),
    pytest.param("budgeted-1k", "flat-paths", FAILS, id="budgeted-1k-flat-paths-fails"),
    pytest.param("inline-stub", "flat-paths", FAILS, id="inline-stub-flat-paths-fails"),
    pytest.param("inline-stub", "ts-like", OVER_CAP, id="inline-stub-ts-like-over-the-cap"),
]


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
def test_required_failures_names_a_required_row_that_fails_round_trip_under_a_2b_policy(
    policy, serialisation, operation_row_grid
):
    rows = operation_row_grid.checked_rows(ORDERS_GET, {(policy, serialisation): (500, False)})
    assert required_failures(rows) == [f"{ORDERS_GET} {policy} {serialisation}"]


@pytest.mark.parametrize(
    ("policy", "serialisation"),
    [
        pytest.param("deref-control", "pretty", id="deref-control-pretty"),
        pytest.param("deref-control", "unquoted", id="deref-control-unquoted"),
        pytest.param("budgeted-4k", "minified", id="budgeted-4k-minified"),
        pytest.param("budgeted-16k", "unquoted", id="budgeted-16k-unquoted"),
    ],
)
def test_required_failures_names_a_required_row_that_fails_round_trip_under_a_policy_outside_the_grid(
    policy, serialisation, operation_row_grid
):
    rows = [*operation_row_grid.checked_rows(ORDERS_GET), (ORDERS_GET, policy, serialisation, 700, False)]
    assert required_failures(rows) == [f"{ORDERS_GET} {policy} {serialisation}"]


def test_required_failures_names_every_failure_in_combination_across_operations(operation_row_grid):
    rows = [
        *operation_row_grid.checked_rows(
            ORDERS_GET, {("inline-stub", "minified"): (400, False), ("budgeted-1k", "unquoted"): (380, False)}
        ),
        *operation_row_grid.checked_rows(INVOICES_GET, {("pointers", "pretty"): (900, False)}),
    ]
    assert required_failures(rows) == [
        f"{ORDERS_GET} inline-stub minified",
        f"{ORDERS_GET} budgeted-1k unquoted",
        f"{INVOICES_GET} pointers pretty",
    ]


@pytest.mark.parametrize(
    ("policy", "serialisation", "change"),
    [
        pytest.param("pointers", "ts-like", (301, False), id="pointers-ts-like-fails"),
        pytest.param("budgeted-1k", "yaml", (801, False), id="budgeted-1k-yaml-fails"),
        pytest.param("inline-stub", "flat-paths", (617, False), id="inline-stub-flat-paths-fails"),
        pytest.param("inline-stub", "yaml", (None, None), id="inline-stub-yaml-over-the-cap"),
    ],
)
def test_required_failures_does_not_name_a_candidate_row(policy, serialisation, change, operation_row_grid):
    rows = operation_row_grid.checked_rows(ORDERS_GET, {(policy, serialisation): change})
    assert required_failures(rows) == []


@pytest.mark.parametrize(
    ("policy", "serialisation"),
    [
        pytest.param("inline-stub", "pretty", id="inline-stub-pretty"),
        pytest.param("pointers", "minified", id="pointers-minified"),
        pytest.param("budgeted-1k", "unquoted", id="budgeted-1k-unquoted"),
        pytest.param("deref-control", "minified", id="deref-control-minified"),
    ],
)
def test_required_failures_does_not_name_a_required_row_with_no_text(policy, serialisation, operation_row_grid):
    # Over the node cap and a library failure alike carry no tokens and no round-trip result.
    rows = [
        *operation_row_grid.checked_rows(ORDERS_GET, {(policy, serialisation): (None, None)}),
        (ORDERS_GET, policy, serialisation, None, None),
    ]
    assert required_failures(rows) == []


@pytest.mark.parametrize(("policy", "serialisation", "change"), CANDIDATE_ROWS_OUTSIDE_THE_2B_CELLS)
def test_check_sixth_keeps_the_plans_name_when_a_candidate_row_outside_the_2b_cells_fails_or_is_over_the_cap(
    policy, serialisation, change, operation_row_grid
):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, {(policy, serialisation): change})
    assert check_sixth(rows, YAML_PLAN).stop == ""


def test_check_sixth_records_the_same_name_when_rows_and_plan_both_name_yaml(operation_row_grid):
    assert check_sixth(operation_row_grid.task_rows(YAML_CHEAPEST), YAML_PLAN) == SixthCheck(
        rows_sixth="yaml", plan_sixth="yaml", outcome="same", measured=2, expected=2
    )


def test_check_sixth_records_both_names_when_rows_name_ts_like_and_plan_names_yaml(operation_row_grid):
    assert check_sixth(operation_row_grid.task_rows(TS_LIKE_CHEAPEST), YAML_PLAN) == SixthCheck(
        rows_sixth="ts-like", plan_sixth="yaml", outcome="differs", measured=2, expected=2
    )


def test_check_sixth_stop_reports_both_names_when_they_differ(operation_row_grid):
    stop = check_sixth(operation_row_grid.task_rows(TS_LIKE_CHEAPEST), YAML_PLAN).stop
    assert ("ts-like" in stop, "yaml" in stop) == (True, True)


def test_check_sixth_stop_is_empty_when_the_names_are_the_same(operation_row_grid):
    assert check_sixth(operation_row_grid.task_rows(YAML_CHEAPEST), YAML_PLAN).stop == ""


def test_check_sixth_names_the_sixth_from_task_operation_rows_only(operation_row_grid):
    # On listInvoices, not a task operation, ts-like is the cheapest; over the task operations yaml is.
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, others=((DOCUMENT, LIST_INVOICES, TS_LIKE_CHEAPEST, None),))
    assert check_sixth(rows, YAML_PLAN).outcome == "same"


def test_check_sixth_stops_when_rows_name_no_cell_and_the_plan_names_yaml(operation_row_grid):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, NO_CANDIDATE_PASSES)
    assert "yaml" in check_sixth(rows, YAML_PLAN).stop


def test_check_sixth_does_not_compare_when_a_task_operation_of_the_plan_has_no_rows(operation_row_grid):
    # The plan has a third task operation the rows do not hold; the rows would name ts-like against the plan's yaml.
    plan = PlanNames(sixth="yaml", operations=TASK_OPERATIONS | {(OTHER_DOCUMENT, LIST_INVOICES)})
    check = check_sixth(operation_row_grid.task_rows(TS_LIKE_CHEAPEST), plan)
    assert (check.rows_sixth, check.outcome, check.measured, check.expected, check.stop) == (
        None,
        "not checked",
        2,
        3,
        "",
    )


def test_check_sixth_does_not_compare_when_no_row_is_a_task_operation(operation_row_grid):
    tokens = operation_row_grid.every_policy(TS_LIKE_CHEAPEST)
    rows = [
        *operation_row_grid.operation_rows(OTHER_DOCUMENT, LIST_INVOICES, tokens),
        *operation_row_grid.operation_rows(OTHER_DOCUMENT, LIST_ORDERS, tokens),
    ]
    check = check_sixth(rows, YAML_PLAN)
    assert (check.outcome, check.measured, check.expected, check.stop) == ("not checked", 0, 2, "")


def test_committed_plan_names_yaml_as_the_sixth_cell():
    assert read_plan_names(COMMITTED_PLAN).sixth == "yaml"
