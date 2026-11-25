"""The sixth-cell rule and requirement 32's stop, for the 2b plan and for stage 2a alike: how the 2b cell list is
decided from stage 2a's measurements (.spec/p2-assembly-card.md, Behaviour 11 and 16, Failure 32, Addendum 6
requirements 65 and 66; tickets #62 criteria 1, 2 and 3 and #75 criteria 3 to 7).

Stage 2b runs six cells against the anchor, inline-stub + minified: the anchor itself, pointers + minified,
budgeted-1k + minified, inline-stub + pretty, inline-stub + unquoted, and inline-stub + the serialisation stage 2a
names. That sixth serialisation is the cheapest of ts-like, yaml and flat-paths by p95 o200k_base tokens over the 2b
task operations, among those that pass round-trip. A serialisation that fails round-trip cannot be the sixth cell. If
none of the three passes, 2b runs five cells and the Holm family has four contrasts; with a sixth cell the family is
every cell but the anchor, five contrasts. If pretty, minified or unquoted fails round-trip, the run stops, because
that failure means a harness bug.

The seam, bottom up: cheapest_candidate is requirement 11's rule; decide_cells applies it to two maps and names the
cells; check_rows is the plan's round-trip bookkeeping over rows of (operation id, policy, serialisation, tokens,
round-trip), reading only the cells 2b sends (pretty, minified and unquoted under inline-stub, minified under pointers
and budgeted-1k, the candidates under inline-stub); required_failures names "<operation id> <policy> <serialisation>"
for each failing pretty, minified or unquoted row under any policy, in input order, and a row with no text is no
failure; name_sixth and check_sixth are stage 2a's reading of the rows by the plan's own rule (requirement 66): the
sixth cell from the rows of the 2b task operations, compared with the frozen plan's only when every task operation of
the plan has rows. Naming never raises: a pretty, minified or unquoted failure is the stop's to report. The
measurements of check_rows are the literals the check_renders tests hold for the same renders
(tests/p2_assembly/test_plan_2b_render_checks.py).

decide_cells takes the measurements as two maps and renders nothing, so its cases are hand-built: `round_trip`
says whether each serialisation round-tripped on every task operation, and a serialisation absent from it counts as
failing; `p95_tokens` gives each serialisation's p95, and only candidates that round-tripped are read from it.
"""

import pytest
from pairing import paired

from p2_assembly.operation_rows import SixthCheck, check_sixth, name_sixth
from p2_assembly.plan_2b import (
    Cell,
    HarnessBugError,
    PlanNames,
    check_rows,
    decide_cells,
    required_failures,
)

FIVE_CELLS = [
    Cell("inline-stub", "minified"),
    Cell("pointers", "minified"),
    Cell("budgeted-1k", "minified"),
    Cell("inline-stub", "pretty"),
    Cell("inline-stub", "unquoted"),
]
ANCHOR = Cell("inline-stub", "minified")

ALL_PASS = {
    "pretty": True,
    "minified": True,
    "unquoted": True,
    "ts-like": True,
    "yaml": True,
    "flat-paths": True,
}
REQUIRED_PASS_CANDIDATES_FAIL = {
    "pretty": True,
    "minified": True,
    "unquoted": True,
    "ts-like": False,
    "yaml": False,
    "flat-paths": False,
}
CANDIDATE_P95 = {"ts-like": 410.0, "yaml": 455.0, "flat-paths": 530.0}


@pytest.mark.parametrize(
    ("p95_tokens", "sixth"),
    [
        pytest.param({"ts-like": 410.0, "yaml": 455.0, "flat-paths": 530.0}, "ts-like", id="ts-like-cheapest"),
        pytest.param({"ts-like": 455.0, "yaml": 410.0, "flat-paths": 530.0}, "yaml", id="yaml-cheapest"),
        pytest.param({"ts-like": 530.0, "yaml": 455.0, "flat-paths": 410.0}, "flat-paths", id="flat-paths-cheapest"),
        pytest.param({"ts-like": 512.5, "yaml": 512.4, "flat-paths": 980.0}, "yaml", id="yaml-cheaper-by-a-tenth"),
    ],
)
def test_decision_names_the_cheapest_candidate_as_the_sixth_cell(p95_tokens, sixth):
    decision = decide_cells(ALL_PASS, p95_tokens)
    assert (sorted(decision.cells), decision.sixth, decision.holm_contrasts) == (
        sorted([*FIVE_CELLS, Cell("inline-stub", sixth)]),
        sixth,
        5,
    )


@pytest.mark.parametrize(
    ("round_trip", "p95_tokens", "sixth"),
    [
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "ts-like": False, "yaml": True, "flat-paths": True},
            {"ts-like": 300.0, "yaml": 450.0, "flat-paths": 400.0},
            "flat-paths",
            id="cheapest-fails-next-cheapest-wins",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "ts-like": False, "yaml": True, "flat-paths": False},
            {"ts-like": 300.0, "yaml": 450.0, "flat-paths": 400.0},
            "yaml",
            id="two-cheapest-fail-dearest-wins",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "ts-like": True, "yaml": False, "flat-paths": False},
            {"ts-like": 600.0, "yaml": 200.0, "flat-paths": 300.0},
            "ts-like",
            id="only-the-dearest-passes",
        ),
    ],
)
def test_decision_skips_a_candidate_that_fails_round_trip(round_trip, p95_tokens, sixth):
    assert decide_cells(round_trip, p95_tokens).sixth == sixth


def test_decision_treats_a_candidate_missing_from_round_trip_as_failing():
    round_trip = {"pretty": True, "minified": True, "unquoted": True, "ts-like": True, "flat-paths": True}
    p95_tokens = {"ts-like": 500.0, "yaml": 200.0, "flat-paths": 450.0}
    assert decide_cells(round_trip, p95_tokens).sixth == "flat-paths"


@pytest.mark.parametrize(
    ("round_trip", "p95_tokens", "sixth"),
    [
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "ts-like": False, "yaml": True, "flat-paths": True},
            {"yaml": 450.0, "flat-paths": 400.0},
            "flat-paths",
            id="failed-candidate-has-no-p95",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "yaml": True},
            {"yaml": 450.0},
            "yaml",
            id="unmeasured-candidates-have-no-p95",
        ),
        pytest.param(ALL_PASS, {"ts-like": 455.0, "flat-paths": 617.0}, "ts-like", id="passed-candidate-has-no-p95"),
    ],
)
def test_decision_reads_no_p95_for_a_candidate_that_failed_or_has_none(round_trip, p95_tokens, sixth):
    assert decide_cells(round_trip, p95_tokens).sixth == sixth


@pytest.mark.parametrize(
    "p95_tokens",
    [
        pytest.param({"pretty": 120.0, **CANDIDATE_P95}, id="pretty-cheapest"),
        pytest.param({"minified": 120.0, **CANDIDATE_P95}, id="minified-cheapest"),
        pytest.param({"unquoted": 120.0, **CANDIDATE_P95}, id="unquoted-cheapest"),
    ],
)
def test_decision_never_names_a_required_serialisation_as_the_sixth(p95_tokens):
    assert decide_cells(ALL_PASS, p95_tokens).sixth == "ts-like"


@pytest.mark.parametrize(
    "round_trip",
    [
        pytest.param(ALL_PASS, id="with-a-sixth"),
        pytest.param(REQUIRED_PASS_CANDIDATES_FAIL, id="without-a-sixth"),
    ],
)
def test_decision_puts_the_anchor_first(round_trip):
    assert decide_cells(round_trip, CANDIDATE_P95).cells[0] == ANCHOR


@pytest.mark.parametrize(
    ("round_trip", "p95_tokens"),
    [
        pytest.param(REQUIRED_PASS_CANDIDATES_FAIL, CANDIDATE_P95, id="all-three-fail"),
        pytest.param({"pretty": True, "minified": True, "unquoted": True}, {}, id="none-of-the-three-measured"),
        pytest.param(REQUIRED_PASS_CANDIDATES_FAIL, {}, id="all-three-fail-with-no-p95"),
    ],
)
def test_decision_without_a_passing_candidate_has_five_cells_and_four_contrasts(round_trip, p95_tokens):
    decision = decide_cells(round_trip, p95_tokens)
    assert (sorted(decision.cells), decision.sixth, decision.holm_contrasts) == (sorted(FIVE_CELLS), None, 4)


@pytest.mark.parametrize(
    "round_trip",
    [
        pytest.param(
            {"pretty": False, "minified": True, "unquoted": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="pretty-fails",
        ),
        pytest.param(
            {"pretty": True, "minified": False, "unquoted": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="minified-fails",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": False, "ts-like": True, "yaml": True, "flat-paths": True},
            id="unquoted-fails",
        ),
    ],
)
def test_decision_stops_with_a_harness_bug_when_a_required_serialisation_fails(round_trip):
    with pytest.raises(HarnessBugError):
        decide_cells(round_trip, CANDIDATE_P95)


@pytest.mark.parametrize(
    "round_trip",
    [
        pytest.param(
            {"minified": True, "unquoted": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="pretty-missing",
        ),
        pytest.param(
            {"pretty": True, "unquoted": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="minified-missing",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="unquoted-missing",
        ),
    ],
)
def test_decision_stops_with_a_harness_bug_when_a_required_serialisation_is_missing(round_trip):
    with pytest.raises(HarnessBugError):
        decide_cells(round_trip, CANDIDATE_P95)


@pytest.mark.parametrize(
    ("round_trip", "p95_tokens"),
    [
        pytest.param(
            {"pretty": True, "minified": False, "unquoted": True, "ts-like": False, "yaml": False, "flat-paths": False},
            CANDIDATE_P95,
            id="no-candidate-passes-and-minified-fails",
        ),
        pytest.param({}, {}, id="nothing-measured"),
    ],
)
def test_decision_stops_with_a_harness_bug_before_choosing_cells(round_trip, p95_tokens):
    with pytest.raises(HarnessBugError):
        decide_cells(round_trip, p95_tokens)


# Rows: the plan's check_rows and required_failures, then stage 2a's name_sixth and check_sixth, all through the
# shared operation_row_grid (tests/p2_assembly/conftest.py). Task operations share the same counts, so a candidate's
# p95 is the one count it has whatever percentile rule is used, except in the p95 case, whose counts put the 95th
# position inside a run of equal values (90 at 300, 9 at 1000, 1 at 5000 over 100 operations): every quantile
# definition gives 1000 while the median is 300 and the mean 410. yaml is the cheapest candidate unless a case says
# otherwise.

DOCUMENT = "w-guru-orders.json"
OTHER_DOCUMENT = "w-guru-billing.json"
LIST_ORDERS = "listOrders"
DELETE_ORDER = "deleteOrder"
LIST_INVOICES = "listInvoices"
ORDERS_GET = "w-guru-orders.json#/paths/~1orders/get"
ORDER_DELETE = "w-guru-orders.json#/paths/~1orders~1{id}/delete"
INVOICES_GET = "w-guru-billing.json#/paths/~1invoices/get"
POLICIES = ("inline-stub", "pointers", "budgeted-1k")
SIX = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")
TASK_OPERATIONS = frozenset({(DOCUMENT, LIST_ORDERS), (DOCUMENT, DELETE_ORDER)})
YAML_PLAN = PlanNames(sixth="yaml", operations=TASK_OPERATIONS)

P95 = {"ts-like": 455.0, "yaml": 382.0, "flat-paths": 617.0}
YAML_CHEAPEST = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}
TS_LIKE_CHEAPEST = {**YAML_CHEAPEST, "ts-like": 350}

FAILS = {"is_round_trip": False}
OVER_CAP = {"tokens": None, "is_round_trip": None, "flag": "over the node cap"}
LIBRARY_FAILURE = {"tokens": None, "is_round_trip": None, "flag": "library failure"}
CHEAP = {"tokens": 100}
NO_CANDIDATE_PASSES = {
    ("inline-stub", "ts-like"): FAILS,
    ("inline-stub", "yaml"): FAILS,
    ("inline-stub", "flat-paths"): FAILS,
}

SPREAD_OPERATIONS = [f"getOrder{index:03d}" for index in range(100)]
SPREAD_TS_LIKE = [300] * 90 + [1000] * 9 + [5000]


def on_every_cell(change):
    """The same change to every (policy, serialisation) row of an operation."""
    return {(policy, serialisation): change for policy in POLICIES for serialisation in SIX}


def test_check_rows_records_a_failing_candidate_and_keeps_its_p95_tokens(operation_row_grid):
    checks, _ = check_rows(operation_row_grid.checked_rows(ORDERS_GET, {("inline-stub", "yaml"): (382, False)}))
    assert (checks.round_trip, checks.p95_tokens) == ({**dict.fromkeys(SIX, True), "yaml": False}, pytest.approx(P95))


def test_check_rows_returns_a_checked_required_failure_without_raising(operation_row_grid):
    _, failures = check_rows(
        [
            *operation_row_grid.checked_rows(ORDERS_GET, {("inline-stub", "pretty"): (900, False)}),
            *operation_row_grid.checked_rows(ORDER_DELETE, {("budgeted-1k", "minified"): (400, False)}),
        ]
    )
    assert failures == [f"{ORDERS_GET} inline-stub pretty", f"{ORDER_DELETE} budgeted-1k minified"]


def test_check_rows_reads_no_failure_outside_the_cells_2b_sends(operation_row_grid):
    _, failures = check_rows(operation_row_grid.checked_rows(ORDERS_GET, {("pointers", "pretty"): (900, False)}))
    assert failures == []


def test_check_rows_names_a_checked_row_over_the_cap_by_policy_and_operation(operation_row_grid):
    checks, _ = check_rows(operation_row_grid.checked_rows(ORDERS_GET, {("pointers", "minified"): (None, None)}))
    assert checks.over_cap == [f"pointers {ORDERS_GET}"]


@pytest.mark.parametrize(
    ("policy", "serialisation", "named"),
    paired(
        ["inline-stub", "pointers", "budgeted-1k", "deref-control", "budgeted-4k", "budgeted-16k"],
        ["pretty", "minified", "unquoted"],
        [
            "w-guru-orders.json#/paths/~1orders/get inline-stub pretty",
            "w-guru-orders.json#/paths/~1orders/get pointers minified",
            "w-guru-orders.json#/paths/~1orders/get budgeted-1k unquoted",
            "w-guru-orders.json#/paths/~1orders/get deref-control pretty",
            "w-guru-orders.json#/paths/~1orders/get budgeted-4k minified",
            "w-guru-orders.json#/paths/~1orders/get budgeted-16k unquoted",
        ],
    ),
)
def test_required_failures_names_a_required_row_that_fails_round_trip_under_any_policy(
    policy, serialisation, named, operation_row_grid
):
    rows = [*operation_row_grid.checked_rows(ORDERS_GET), (ORDERS_GET, policy, serialisation, 700, False)]
    assert required_failures(rows) == [named]


def test_required_failures_names_every_failure_in_combination_across_operations_in_input_order(operation_row_grid):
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
    paired(
        ["pointers", "budgeted-1k", "inline-stub"],
        ["ts-like", "yaml", "flat-paths"],
        [(301, False), (None, None)],
    ),
)
def test_required_failures_does_not_name_a_candidate_row(policy, serialisation, change, operation_row_grid):
    rows = operation_row_grid.checked_rows(ORDERS_GET, {(policy, serialisation): change})
    assert required_failures(rows) == []


@pytest.mark.parametrize(
    ("policy", "serialisation"),
    paired(["inline-stub", "pointers", "deref-control"], ["pretty", "minified", "unquoted"]),
)
def test_required_failures_does_not_name_a_required_row_with_no_text(policy, serialisation, operation_row_grid):
    # Over the node cap and a library failure alike carry no tokens and no round-trip result.
    rows = [
        *operation_row_grid.checked_rows(ORDERS_GET, {(policy, serialisation): (None, None)}),
        (ORDERS_GET, policy, serialisation, None, None),
    ]
    assert required_failures(rows) == []


def test_name_sixth_passes_over_the_cheapest_candidate_when_it_fails_round_trip_on_a_task_operation(
    operation_row_grid,
):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, {("inline-stub", "yaml"): FAILS})
    assert name_sixth(rows, operation_row_grid.task_operations) == "ts-like"


def test_name_sixth_names_the_cheapest_of_the_candidates_that_round_tripped(operation_row_grid):
    rows = operation_row_grid.task_rows(
        {**YAML_CHEAPEST, "flat-paths": 300}, {("inline-stub", "yaml"): FAILS, ("inline-stub", "ts-like"): FAILS}
    )
    assert name_sixth(rows, operation_row_grid.task_operations) == "flat-paths"


def test_name_sixth_names_no_cell_when_no_candidate_round_trips(operation_row_grid):
    rows = operation_row_grid.task_rows(YAML_CHEAPEST, NO_CANDIDATE_PASSES)
    assert name_sixth(rows, operation_row_grid.task_operations) is None


def test_name_sixth_ranks_candidates_by_p95_not_by_median_or_mean(operation_row_grid):
    # ts-like: median 300 and mean 410, both under yaml's 450, but p95 1000, over yaml's 450 and flat-paths' 617.
    rows = [
        row
        for operation, ts_like in zip(SPREAD_OPERATIONS, SPREAD_TS_LIKE, strict=True)
        for row in operation_row_grid.operation_rows(
            DOCUMENT,
            operation,
            operation_row_grid.every_policy({**YAML_CHEAPEST, "ts-like": ts_like, "yaml": 450}),
        )
    ]
    operations = frozenset((DOCUMENT, operation) for operation in SPREAD_OPERATIONS)
    assert name_sixth(rows, operations) == "yaml"


@pytest.mark.parametrize(
    ("changes", "others"),
    [
        pytest.param({("pointers", "yaml"): FAILS}, (), id="yaml-fails-under-pointers"),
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


@pytest.mark.parametrize(
    ("policy", "serialisation", "change"),
    paired(["pointers", "budgeted-1k", "inline-stub"], ["ts-like", "yaml", "flat-paths"], [FAILS, OVER_CAP]),
)
def test_check_sixth_keeps_the_plans_name_when_a_candidate_row_fails_or_is_over_the_cap(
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
