"""When stage 2a stops the run after its W-GURU tables (.spec/p2-assembly-card.md, Failure 32, Addendum 6
requirements 65 and 66; ticket #75 criteria 3, 4, 6 and 7).

A pretty, minified or unquoted row that fails round-trip under any of the three 2b policies stops the run, in any
combination, because that failure means a harness bug (requirement 32). A candidate's row (ts-like, yaml, flat-paths)
outside the cells 2b sends is recorded and stops nothing; a render over the node cap counts as over the cap, not as a
round-trip failure. Once its W-GURU tables are written, stage 2a names the sixth cell from the rows of the 2b task
operations by requirement 11's rule; when that name differs from the frozen plan's, the run stops and reports both
names. Without a plan, or with no row of a task operation (a scratch run on other documents), only the round-trip
rule applies. find_stop returns why the run stops, or "" when it continues; the spec gives no wording for the
round-trip stop, so only that it stops is asserted.

Every case is hand-built from OperationRow values: each operation has a row under each 2b policy for each
serialisation, round-tripping at the counts given (yaml the cheapest candidate unless the case says otherwise), unless
the case alters a row. The committed plan record, experiments/phase_2/P2-assembly/plan_2b.json, names yaml.
"""

from pathlib import Path

import pytest

from p2_assembly.operation_rows import OperationRow, PlanNames, find_stop, read_plan_names

DOCUMENT = "w-guru-orders.json"
OTHER_DOCUMENT = "w-guru-billing.json"
LIST_ORDERS = "listOrders"
DELETE_ORDER = "deleteOrder"
LIST_INVOICES = "listInvoices"
TASK_OPERATIONS = frozenset({(DOCUMENT, LIST_ORDERS), (DOCUMENT, DELETE_ORDER)})
YAML_PLAN = PlanNames(sixth="yaml", operations=TASK_OPERATIONS)
POLICIES = ("inline-stub", "pointers", "budgeted-1k")
SIX = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")
COMMITTED_PLAN = Path(__file__).resolve().parents[2] / "experiments" / "phase_2" / "P2-assembly" / "plan_2b.json"

YAML_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}
TS_LIKE_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 350, "yaml": 382, "flat-paths": 617}

FAILS = {"is_round_trip": False}
OVER_CAP = {"tokens": None, "is_round_trip": None, "flag": "over the node cap"}


def operation_rows(document, operation, tokens, changes=None):
    """The 18 rows of one operation: every serialisation under the three 2b policies, round-tripping with the count
    in tokens and no flag, with each (policy, serialisation) row in changes altered by the fields given."""
    changes = changes or {}
    return [
        OperationRow(document, operation, policy, serialisation, tokens[serialisation], True, None)._replace(
            **changes.get((policy, serialisation), {})
        )
        for policy in POLICIES
        for serialisation in SIX
    ]


def task_rows(tokens, changes=None):
    """The rows of the two task operations at the same counts, with changes made to deleteOrder's rows."""
    return [
        *operation_rows(DOCUMENT, LIST_ORDERS, tokens),
        *operation_rows(DOCUMENT, DELETE_ORDER, tokens, changes),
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
def test_find_stop_stops_when_a_required_row_fails_round_trip(policy, serialisation):
    rows = task_rows(YAML_CHEAPEST, {(policy, serialisation): FAILS})
    assert find_stop(rows, None) != ""


def test_find_stop_stops_on_required_failures_in_combination():
    rows = [
        *operation_rows(DOCUMENT, LIST_ORDERS, YAML_CHEAPEST, {("pointers", "pretty"): FAILS}),
        *operation_rows(
            DOCUMENT,
            DELETE_ORDER,
            YAML_CHEAPEST,
            {("budgeted-1k", "unquoted"): FAILS, ("inline-stub", "minified"): FAILS},
        ),
    ]
    assert find_stop(rows, None) != ""


def test_find_stop_stops_on_a_required_failure_when_rows_and_plan_name_the_same_cell():
    rows = task_rows(YAML_CHEAPEST, {("inline-stub", "unquoted"): FAILS})
    assert find_stop(rows, YAML_PLAN) != ""


def test_find_stop_stops_on_a_required_failure_of_an_operation_outside_the_task_operations():
    rows = [
        *task_rows(YAML_CHEAPEST),
        *operation_rows(OTHER_DOCUMENT, LIST_INVOICES, YAML_CHEAPEST, {("pointers", "minified"): FAILS}),
    ]
    assert find_stop(rows, YAML_PLAN) != ""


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
    policy, serialisation, change
):
    rows = task_rows(YAML_CHEAPEST, {(policy, serialisation): change})
    assert find_stop(rows, YAML_PLAN) == ""


@pytest.mark.parametrize(
    ("policy", "serialisation"),
    [
        pytest.param("inline-stub", "pretty", id="inline-stub-pretty"),
        pytest.param("pointers", "minified", id="pointers-minified"),
        pytest.param("budgeted-1k", "unquoted", id="budgeted-1k-unquoted"),
    ],
)
def test_find_stop_does_not_stop_on_a_required_row_over_the_cap(policy, serialisation):
    rows = task_rows(YAML_CHEAPEST, {(policy, serialisation): OVER_CAP})
    assert find_stop(rows, YAML_PLAN) == ""


def test_find_stop_continues_when_rows_and_plan_both_name_yaml():
    assert find_stop(task_rows(YAML_CHEAPEST), YAML_PLAN) == ""


def test_find_stop_stops_reporting_both_names_when_rows_name_ts_like_and_plan_names_yaml():
    stop = find_stop(task_rows(TS_LIKE_CHEAPEST), YAML_PLAN)
    assert ("ts-like" in stop, "yaml" in stop) == (True, True)


def test_find_stop_names_the_sixth_from_task_operation_rows_only():
    # On listInvoices, not a task operation, ts-like is the cheapest; over the task operations yaml is.
    rows = [*task_rows(YAML_CHEAPEST), *operation_rows(DOCUMENT, LIST_INVOICES, TS_LIKE_CHEAPEST)]
    assert find_stop(rows, YAML_PLAN) == ""


def test_find_stop_stops_when_rows_name_no_cell_and_the_plan_names_yaml():
    rows = task_rows(
        YAML_CHEAPEST,
        {("inline-stub", "ts-like"): FAILS, ("inline-stub", "yaml"): FAILS, ("inline-stub", "flat-paths"): FAILS},
    )
    assert "yaml" in find_stop(rows, YAML_PLAN)


def test_find_stop_checks_only_round_trip_without_a_plan():
    assert find_stop(task_rows(TS_LIKE_CHEAPEST), None) == ""


def test_find_stop_checks_only_round_trip_when_no_row_is_a_task_operation():
    rows = [
        *operation_rows(OTHER_DOCUMENT, LIST_INVOICES, TS_LIKE_CHEAPEST),
        *operation_rows(OTHER_DOCUMENT, LIST_ORDERS, TS_LIKE_CHEAPEST),
    ]
    assert find_stop(rows, YAML_PLAN) == ""


def test_committed_plan_names_yaml_as_the_sixth_cell():
    assert read_plan_names(COMMITTED_PLAN).sixth == "yaml"
