"""The 2b cells list cost renders under (.spec/p2-assembly-card.md, Behaviour 10: list cost is reported "under each 2b
cell's render"; Behaviour 11 and 16 for the cells; ticket #63 criterion 1).

Stage 2b's cells are the five fixed ones, inline-stub + minified, pointers + minified, budgeted-1k + minified,
inline-stub + pretty and inline-stub + unquoted, and a sixth, inline-stub + the serialisation the frozen plan names
from ts-like, yaml and flat-paths. When none of the three passes round-trip, 2b runs the five cells alone. A scratch
run with no plan renders under each of the three candidates beside the five, which prices the same policies
(list_cost.choose_cells's contract). The spec states no order for the cells, so they are compared sorted; a cell
listed twice shows as a duplicate in the sorted list.

The plans here name one task operation, listOrders of w-guru-orders.json; choose_cells reads only the plan's sixth.
"""

import pytest

from p2_assembly.list_cost import choose_cells
from p2_assembly.plan_2b import Cell, PlanNames

FIVE_CELLS = [
    Cell("inline-stub", "minified"),
    Cell("pointers", "minified"),
    Cell("budgeted-1k", "minified"),
    Cell("inline-stub", "pretty"),
    Cell("inline-stub", "unquoted"),
]
TASK_OPERATIONS = frozenset({("w-guru-orders.json", "listOrders")})


@pytest.mark.parametrize(
    "sixth",
    [
        pytest.param("ts-like", id="plan-names-ts-like"),
        pytest.param("yaml", id="plan-names-yaml"),
        pytest.param("flat-paths", id="plan-names-flat-paths"),
    ],
)
def test_list_cost_cells_are_the_five_fixed_2b_cells_and_the_plans_sixth(sixth):
    assert sorted(choose_cells(PlanNames(sixth, TASK_OPERATIONS))) == sorted([*FIVE_CELLS, Cell("inline-stub", sixth)])


def test_list_cost_cells_are_the_five_fixed_2b_cells_when_the_plan_names_no_sixth():
    # Behaviour 11: when none of ts-like, yaml and flat-paths passes round-trip, 2b runs five cells.
    assert sorted(choose_cells(PlanNames(None, TASK_OPERATIONS))) == sorted(FIVE_CELLS)


def test_list_cost_cells_without_a_plan_are_the_five_fixed_2b_cells_and_every_candidate():
    assert sorted(choose_cells(None)) == sorted(
        [
            *FIVE_CELLS,
            Cell("inline-stub", "ts-like"),
            Cell("inline-stub", "yaml"),
            Cell("inline-stub", "flat-paths"),
        ]
    )
