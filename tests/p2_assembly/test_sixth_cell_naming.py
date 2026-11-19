"""How stage 2a names the sixth 2b cell from its rows (.spec/p2-assembly-card.md, requirement 11, Failure 32,
Addendum 6 requirements 65 and 66; ticket #75 criterion 5).

The sixth cell is the cheapest of ts-like, yaml and flat-paths by p95 o200k_base tokens over the 2b task operations,
among those that pass round-trip; the rows read are the inline-stub rows of the task operations, by the rule the plan
applies. A serialisation that fails round-trip cannot be the sixth; when none of the three passes there is no sixth
cell. A render over the node cap counts as over the cap, not as a round-trip failure; a candidate with no task render
that carries a result is not measured and is not eligible. Naming never raises: when no candidate can be named,
whatever the rows hold, there is no sixth cell, and a pretty, minified or unquoted failure is the stop's to report,
not the naming's.

Every case is hand-built from OperationRow values through the shared operation_row_grid (tests/p2_assembly/
conftest.py). Task operations share the same counts, so a candidate's p95 is the one count it has whatever
percentile rule is used, except in the p95 case, whose counts put the 95th position inside a run of equal values (90
at 300, 9 at 1000, 1 at 5000 over 100 operations), so every quantile definition gives 1000 while the median is 300 and
the mean 410.
"""

import pytest

from p2_assembly.operation_rows import name_sixth

DOCUMENT = "w-guru-orders.json"
OTHER_DOCUMENT = "w-guru-billing.json"
LIST_ORDERS = "listOrders"
DELETE_ORDER = "deleteOrder"
LIST_INVOICES = "listInvoices"
POLICIES = ("inline-stub", "pointers", "budgeted-1k")
SIX = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")

YAML_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}
TS_LIKE_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 350, "yaml": 382, "flat-paths": 617}
FLAT_PATHS_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 300}

FAILS = {"is_round_trip": False}
OVER_CAP = {"tokens": None, "is_round_trip": None, "flag": "over the node cap"}
LIBRARY_FAILURE = {"tokens": None, "is_round_trip": None, "flag": "library failure"}
CHEAP = {"tokens": 100}

SPREAD_OPERATIONS = [f"getOrder{index:03d}" for index in range(100)]
SPREAD_TS_LIKE = [300] * 90 + [1000] * 9 + [5000]


def on_every_cell(change):
    """The same change to every (policy, serialisation) row of an operation."""
    return {(policy, serialisation): change for policy in POLICIES for serialisation in SIX}


@pytest.mark.parametrize(
    ("tokens", "sixth"),
    [
        pytest.param(YAML_CHEAPEST, "yaml", id="yaml"),
        pytest.param(TS_LIKE_CHEAPEST, "ts-like", id="ts-like"),
        pytest.param(FLAT_PATHS_CHEAPEST, "flat-paths", id="flat-paths"),
    ],
)
def test_name_sixth_names_the_cheapest_candidate_by_p95_tokens(tokens, sixth, operation_row_grid):
    rows = operation_row_grid.task_rows(tokens)
    assert name_sixth(rows, operation_row_grid.task_operations) == sixth


def test_name_sixth_passes_over_the_cheapest_candidate_when_it_fails_round_trip_on_a_task_operation(
    operation_row_grid,
):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, {("inline-stub", "yaml"): FAILS})
    assert name_sixth(rows, operation_row_grid.task_operations) == "ts-like"


def test_name_sixth_names_no_cell_when_no_candidate_round_trips(operation_row_grid):
    rows = operation_row_grid.task_rows(
        YAML_CHEAPEST,
        {("inline-stub", "ts-like"): FAILS, ("inline-stub", "yaml"): FAILS, ("inline-stub", "flat-paths"): FAILS},
    )
    assert name_sixth(rows, operation_row_grid.task_operations) is None


def test_name_sixth_ranks_candidates_by_p95_not_by_median_or_mean(operation_row_grid):
    # ts-like: median 300 and mean 410, both under yaml's 450, but p95 1000, over yaml's 450 and flat-paths' 617.
    rows = [
        row
        for operation, ts_like in zip(SPREAD_OPERATIONS, SPREAD_TS_LIKE, strict=True)
        for row in operation_row_grid.operation_rows(
            DOCUMENT,
            operation,
            operation_row_grid.every_policy(
                {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": ts_like, "yaml": 450, "flat-paths": 617}
            ),
        )
    ]
    operations = frozenset((DOCUMENT, operation) for operation in SPREAD_OPERATIONS)
    assert name_sixth(rows, operations) == "yaml"


@pytest.mark.parametrize(
    ("changes", "others"),
    [
        pytest.param({("pointers", "yaml"): FAILS}, (), id="yaml-fails-under-pointers"),
        pytest.param({("budgeted-1k", "yaml"): FAILS}, (), id="yaml-fails-under-budgeted-1k"),
        pytest.param({("pointers", "ts-like"): CHEAP}, (), id="ts-like-cheaper-under-pointers"),
        pytest.param({("budgeted-1k", "flat-paths"): CHEAP}, (), id="flat-paths-cheaper-under-budgeted-1k"),
        pytest.param(
            {},
            ((DOCUMENT, LIST_INVOICES, YAML_CHEAPEST, {("inline-stub", "ts-like"): CHEAP}),),
            id="ts-like-cheaper-on-another-operation",
        ),
        pytest.param(
            {},
            ((OTHER_DOCUMENT, LIST_ORDERS, YAML_CHEAPEST, {("inline-stub", "yaml"): FAILS}),),
            id="yaml-fails-on-the-same-id-in-another-document",
        ),
    ],
)
def test_name_sixth_reads_only_inline_stub_rows_of_the_task_operations(changes, others, operation_row_grid):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, changes, others)
    assert name_sixth(rows, operation_row_grid.task_operations) == "yaml"


def test_name_sixth_does_not_count_a_render_over_the_cap_as_a_round_trip_failure(operation_row_grid):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, {("inline-stub", "yaml"): OVER_CAP})
    assert name_sixth(rows, operation_row_grid.task_operations) == "yaml"


def test_name_sixth_does_not_name_a_candidate_whose_every_task_render_is_over_the_cap(operation_row_grid):
    tokens = operation_row_grid.every_policy(YAML_CHEAPEST)
    rows = [
        *operation_row_grid.operation_rows(DOCUMENT, LIST_ORDERS, tokens, {("inline-stub", "yaml"): OVER_CAP}),
        *operation_row_grid.operation_rows(DOCUMENT, DELETE_ORDER, tokens, {("inline-stub", "yaml"): OVER_CAP}),
    ]
    assert name_sixth(rows, operation_row_grid.task_operations) == "ts-like"


@pytest.mark.parametrize(
    "change",
    [pytest.param(OVER_CAP, id="over-the-node-cap"), pytest.param(LIBRARY_FAILURE, id="library-failure")],
)
def test_name_sixth_names_no_cell_without_raising_when_no_task_render_has_text(change, operation_row_grid):
    tokens = operation_row_grid.every_policy(YAML_CHEAPEST)
    rows = [
        *operation_row_grid.operation_rows(DOCUMENT, LIST_ORDERS, tokens, on_every_cell(change)),
        *operation_row_grid.operation_rows(DOCUMENT, DELETE_ORDER, tokens, on_every_cell(change)),
    ]
    assert name_sixth(rows, operation_row_grid.task_operations) is None


@pytest.mark.parametrize(
    ("policy", "serialisation"),
    [
        pytest.param("inline-stub", "pretty", id="inline-stub-pretty"),
        pytest.param("pointers", "minified", id="pointers-minified"),
        pytest.param("budgeted-1k", "unquoted", id="budgeted-1k-unquoted"),
    ],
)
def test_name_sixth_still_names_a_cell_when_a_required_serialisation_fails_round_trip(
    policy, serialisation, operation_row_grid
):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, {(policy, serialisation): FAILS})
    assert name_sixth(rows, operation_row_grid.task_operations) == "yaml"


def test_name_sixth_names_no_cell_from_no_rows(operation_row_grid):
    assert name_sixth([], operation_row_grid.task_operations) is None
