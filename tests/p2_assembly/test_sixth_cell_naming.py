"""How stage 2a names the sixth 2b cell from its rows (.spec/p2-assembly-card.md, requirement 11, Failure 32,
Addendum 6 requirements 65 and 66; ticket #75 criterion 5).

The sixth cell is the cheapest of ts-like, yaml and flat-paths by p95 o200k_base tokens over the 2b task operations,
among those that pass round-trip; the rows read are the inline-stub rows of the task operations, by the rule the plan
applies. A serialisation that fails round-trip cannot be the sixth; when none of the three passes there is no sixth
cell. A render over the node cap counts as over the cap, not as a round-trip failure; a candidate with no task render
that carries a result is not measured and is not eligible.

Every case is hand-built from OperationRow values: each operation has a row under each of the three 2b policies for
each serialisation, round-tripping with the counts given, unless the case alters a row. Task operations share the same
counts, so a candidate's p95 is the one count it has whatever percentile rule is used, except in the p95 case, whose
counts put the 95th position inside a run of equal values (90 at 300, 9 at 1000, 1 at 5000 over 100 operations), so
every quantile definition gives 1000 while the median is 300 and the mean 410.
"""

import pytest

from p2_assembly.operation_rows import OperationRow, name_sixth

DOCUMENT = "w-guru-orders.json"
OTHER_DOCUMENT = "w-guru-billing.json"
LIST_ORDERS = "listOrders"
DELETE_ORDER = "deleteOrder"
LIST_INVOICES = "listInvoices"
TASK_OPERATIONS = frozenset({(DOCUMENT, LIST_ORDERS), (DOCUMENT, DELETE_ORDER)})
POLICIES = ("inline-stub", "pointers", "budgeted-1k")
SIX = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")

YAML_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}
TS_LIKE_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 350, "yaml": 382, "flat-paths": 617}
FLAT_PATHS_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 300}

FAILS = {"is_round_trip": False}
OVER_CAP = {"tokens": None, "is_round_trip": None, "flag": "over the node cap"}
CHEAP = {"tokens": 100}

SPREAD_OPERATIONS = [f"getOrder{index:03d}" for index in range(100)]
SPREAD_TS_LIKE = [300] * 90 + [1000] * 9 + [5000]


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
    ("tokens", "sixth"),
    [
        pytest.param(YAML_CHEAPEST, "yaml", id="yaml"),
        pytest.param(TS_LIKE_CHEAPEST, "ts-like", id="ts-like"),
        pytest.param(FLAT_PATHS_CHEAPEST, "flat-paths", id="flat-paths"),
    ],
)
def test_name_sixth_names_the_cheapest_candidate_by_p95_tokens(tokens, sixth):
    assert name_sixth(task_rows(tokens), TASK_OPERATIONS) == sixth


def test_name_sixth_passes_over_the_cheapest_candidate_when_it_fails_round_trip_on_a_task_operation():
    rows = task_rows(YAML_CHEAPEST, {("inline-stub", "yaml"): FAILS})
    assert name_sixth(rows, TASK_OPERATIONS) == "ts-like"


def test_name_sixth_names_no_cell_when_no_candidate_round_trips():
    rows = task_rows(
        YAML_CHEAPEST,
        {("inline-stub", "ts-like"): FAILS, ("inline-stub", "yaml"): FAILS, ("inline-stub", "flat-paths"): FAILS},
    )
    assert name_sixth(rows, TASK_OPERATIONS) is None


def test_name_sixth_ranks_candidates_by_p95_not_by_median_or_mean():
    # ts-like: median 300 and mean 410, both under yaml's 450, but p95 1000, over yaml's 450 and flat-paths' 617.
    rows = [
        row
        for operation, ts_like in zip(SPREAD_OPERATIONS, SPREAD_TS_LIKE, strict=True)
        for row in operation_rows(
            DOCUMENT,
            operation,
            {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": ts_like, "yaml": 450, "flat-paths": 617},
        )
    ]
    operations = frozenset((DOCUMENT, operation) for operation in SPREAD_OPERATIONS)
    assert name_sixth(rows, operations) == "yaml"


@pytest.mark.parametrize(
    "rows",
    [
        pytest.param(task_rows(YAML_CHEAPEST, {("pointers", "yaml"): FAILS}), id="yaml-fails-under-pointers"),
        pytest.param(task_rows(YAML_CHEAPEST, {("budgeted-1k", "yaml"): FAILS}), id="yaml-fails-under-budgeted-1k"),
        pytest.param(task_rows(YAML_CHEAPEST, {("pointers", "ts-like"): CHEAP}), id="ts-like-cheaper-under-pointers"),
        pytest.param(
            task_rows(YAML_CHEAPEST, {("budgeted-1k", "flat-paths"): CHEAP}),
            id="flat-paths-cheaper-under-budgeted-1k",
        ),
        pytest.param(
            [
                *task_rows(YAML_CHEAPEST),
                *operation_rows(DOCUMENT, LIST_INVOICES, YAML_CHEAPEST, {("inline-stub", "ts-like"): CHEAP}),
            ],
            id="ts-like-cheaper-on-another-operation",
        ),
        pytest.param(
            [
                *task_rows(YAML_CHEAPEST),
                *operation_rows(OTHER_DOCUMENT, LIST_ORDERS, YAML_CHEAPEST, {("inline-stub", "yaml"): FAILS}),
            ],
            id="yaml-fails-on-the-same-id-in-another-document",
        ),
    ],
)
def test_name_sixth_reads_only_inline_stub_rows_of_the_task_operations(rows):
    assert name_sixth(rows, TASK_OPERATIONS) == "yaml"


def test_name_sixth_does_not_count_a_render_over_the_cap_as_a_round_trip_failure():
    rows = task_rows(YAML_CHEAPEST, {("inline-stub", "yaml"): OVER_CAP})
    assert name_sixth(rows, TASK_OPERATIONS) == "yaml"


def test_name_sixth_does_not_name_a_candidate_whose_every_task_render_is_over_the_cap():
    rows = [
        *operation_rows(DOCUMENT, LIST_ORDERS, YAML_CHEAPEST, {("inline-stub", "yaml"): OVER_CAP}),
        *operation_rows(DOCUMENT, DELETE_ORDER, YAML_CHEAPEST, {("inline-stub", "yaml"): OVER_CAP}),
    ]
    assert name_sixth(rows, TASK_OPERATIONS) == "ts-like"


def test_name_sixth_names_no_cell_from_no_rows():
    assert name_sixth([], TASK_OPERATIONS) is None
