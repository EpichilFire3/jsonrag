"""The p95 tokens requirement 24's tie-break reads, from stage 2a's rows (.spec/p2-assembly-card.md, requirement 24,
Addendum 6 requirements 65 and 66; ticket #75 criterion 8).

Requirement 24's tie-break reads each cell's p95 o200k_base tokens over the 2b task operations from stage 2a's rows,
for any cell (a policy and a serialisation), the convergence cell's included, and not from the all-operations
aggregate. A row with no count (over the node cap) joins no statistic; a cell with no count over those operations has
no p95. A render that fails round-trip keeps its count.

Every case is hand-built from OperationRow values through the shared operation_row_grid (tests/p2_assembly/
conftest.py). The two task operations carry the counts of the tables below per policy; rows of other operations,
including one with a task operation's id in another document, carry 9,000 in every cell, so a reader that took them
would show it. In the percentile case the counts put the 95th position inside a run of equal values (90 at 300, 9 at
1000, 1 at 5000 over 100 operations), so every quantile definition gives 1000, while the median is 300, the mean 410
and the maximum 5000.
"""

import pytest

from p2_assembly.operation_rows import p95_tokens
from p2_assembly.plan_2b import Cell

DOCUMENT = "w-guru-orders.json"
OTHER_DOCUMENT = "w-guru-billing.json"
LIST_ORDERS = "listOrders"
DELETE_ORDER = "deleteOrder"
LIST_INVOICES = "listInvoices"
SIX = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")

TASK_TOKENS = {
    "inline-stub": {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617},
    "pointers": {"pretty": 610, "minified": 270, "unquoted": 255, "ts-like": 301, "yaml": 262, "flat-paths": 433},
    "budgeted-1k": {"pretty": 990, "minified": 812, "unquoted": 790, "ts-like": 845, "yaml": 801, "flat-paths": 950},
}
NINE_THOUSAND = {serialisation: 9000 for serialisation in SIX}

FAILS = {"is_round_trip": False}
OVER_CAP = {"tokens": None, "is_round_trip": None, "flag": "over the node cap"}

SPREAD_OPERATIONS = [f"getOrder{index:03d}" for index in range(100)]
SPREAD_COUNTS = [300] * 90 + [1000] * 9 + [5000]


@pytest.fixture
def recorded_rows(operation_row_grid):
    """Build the rows of the two task operations, with changes made to both, and of two other operations at 9,000."""

    def build(changes=None):
        other = operation_row_grid.every_policy(NINE_THOUSAND)
        return [
            *operation_row_grid.operation_rows(DOCUMENT, LIST_ORDERS, TASK_TOKENS, changes),
            *operation_row_grid.operation_rows(DOCUMENT, DELETE_ORDER, TASK_TOKENS, changes),
            *operation_row_grid.operation_rows(DOCUMENT, LIST_INVOICES, other),
            *operation_row_grid.operation_rows(OTHER_DOCUMENT, LIST_ORDERS, other),
        ]

    return build


@pytest.mark.parametrize(
    ("cell", "tokens"),
    [
        pytest.param(Cell("inline-stub", "yaml"), 382.0, id="inline-stub-yaml-a-2b-cell"),
        pytest.param(Cell("pointers", "minified"), 270.0, id="pointers-minified-a-2b-cell"),
        pytest.param(Cell("inline-stub", "ts-like"), 455.0, id="inline-stub-ts-like-a-candidate"),
        pytest.param(Cell("pointers", "yaml"), 262.0, id="pointers-yaml-not-a-2b-cell"),
        pytest.param(Cell("budgeted-1k", "flat-paths"), 950.0, id="budgeted-1k-flat-paths-not-a-2b-cell"),
        pytest.param(Cell("budgeted-1k", "pretty"), 990.0, id="budgeted-1k-pretty-not-a-2b-cell"),
    ],
)
def test_p95_tokens_reads_the_cell_over_the_task_operations(cell, tokens, recorded_rows, operation_row_grid):
    assert p95_tokens(recorded_rows(), cell, operation_row_grid.task_operations) == pytest.approx(tokens)


def test_p95_tokens_is_the_95th_percentile_over_the_task_operations(operation_row_grid):
    rows = [
        row
        for operation, count in zip(SPREAD_OPERATIONS, SPREAD_COUNTS, strict=True)
        for row in operation_row_grid.operation_rows(
            DOCUMENT, operation, {**TASK_TOKENS, "pointers": {**NINE_THOUSAND, "unquoted": count}}
        )
    ]
    operations = frozenset((DOCUMENT, operation) for operation in SPREAD_OPERATIONS)
    assert p95_tokens(rows, Cell("pointers", "unquoted"), operations) == pytest.approx(1000.0)


def test_p95_tokens_leaves_out_a_task_operation_row_over_the_cap(operation_row_grid):
    rows = [
        *operation_row_grid.operation_rows(DOCUMENT, LIST_ORDERS, TASK_TOKENS, {("inline-stub", "yaml"): OVER_CAP}),
        *operation_row_grid.operation_rows(DOCUMENT, DELETE_ORDER, TASK_TOKENS),
    ]
    assert p95_tokens(rows, Cell("inline-stub", "yaml"), operation_row_grid.task_operations) == pytest.approx(382.0)


def test_p95_tokens_is_none_when_every_task_operation_row_of_the_cell_is_over_the_cap(
    recorded_rows, operation_row_grid
):
    rows = recorded_rows({("pointers", "ts-like"): OVER_CAP})
    assert p95_tokens(rows, Cell("pointers", "ts-like"), operation_row_grid.task_operations) is None


def test_p95_tokens_is_none_for_operations_with_no_rows(recorded_rows):
    operations = frozenset({("w-guru-absent.json", "getNothing")})
    assert p95_tokens(recorded_rows(), Cell("inline-stub", "minified"), operations) is None


def test_p95_tokens_counts_a_task_operation_row_that_fails_round_trip(recorded_rows, operation_row_grid):
    rows = recorded_rows({("inline-stub", "flat-paths"): FAILS})
    cell = Cell("inline-stub", "flat-paths")
    assert p95_tokens(rows, cell, operation_row_grid.task_operations) == pytest.approx(617.0)
