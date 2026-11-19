"""One rule names the sixth cell and finds requirement 32's failures, for the 2b plan and for stage 2a alike
(.spec/p2-assembly-card.md, requirement 11, Failure 32, Addendum 6 requirements 65 and 66, Verification: rerunning
the decision rule on the recorded tables reproduces the outcome).

Requirement 11: the sixth cell is the cheapest of ts-like, yaml and flat-paths by p95 tokens among those that
round-tripped; a candidate not measured is left out, and with none there is no sixth cell. cheapest_candidate is that
rule and decide_cells names its sixth cell by it, so both give the same name on the same measurements: each is held
here to the same literal.

check_rows is the plan's round-trip bookkeeping over rows of (operation id, policy, serialisation, tokens,
round-trip): it reads only the cells 2b sends (pretty, minified and unquoted under inline-stub, minified under
pointers and budgeted-1k, the candidates under inline-stub), and returns the measurements and the failures among them
without raising. The measurements here are the literals the check_renders tests hold for the same renders
(tests/p2_assembly/test_plan_2b_render_checks.py), so the plan and stage 2a read the rows one way.

required_failures names "<operation id> <policy> <serialisation>" for each row where pretty, minified or unquoted
failed round-trip, under any policy, in input order; a row with no text is not a failure.
"""

import pytest

from p2_assembly.plan_2b import cheapest_candidate, check_rows, decide_cells, required_failures

ORDERS_GET = "w-guru-orders.json#/paths/~1orders/get"
ORDER_DELETE = "w-guru-orders.json#/paths/~1orders~1{id}/delete"
POLICIES = ("inline-stub", "pointers", "budgeted-1k")
TOKENS = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}
P95 = {"ts-like": 455.0, "yaml": 382.0, "flat-paths": 617.0}
ALL_ROUND_TRIP = {
    "pretty": True,
    "minified": True,
    "unquoted": True,
    "ts-like": True,
    "yaml": True,
    "flat-paths": True,
}
NO_ROUND_TRIP_YAML = {"pretty": True, "minified": True, "unquoted": True, "ts-like": True, "flat-paths": True}


def checked_rows(operation, changes=None):
    """The rows of one operation under the three 2b policies, every serialisation round-tripping at TOKENS, with each
    (policy, serialisation) row in changes given as its (tokens, round-trip) instead."""
    changes = changes or {}
    return [
        (operation, policy, serialisation, *changes.get((policy, serialisation), (tokens, True)))
        for policy in POLICIES
        for serialisation, tokens in TOKENS.items()
    ]


DECISIONS = [
    pytest.param(ALL_ROUND_TRIP, P95, "yaml", id="all-round-trip-yaml-cheapest"),
    pytest.param({**ALL_ROUND_TRIP, "yaml": False}, P95, "ts-like", id="yaml-fails"),
    pytest.param(
        {**ALL_ROUND_TRIP, "ts-like": False, "yaml": False, "flat-paths": False}, P95, None, id="no-candidate-passes"
    ),
    pytest.param(NO_ROUND_TRIP_YAML, P95, "ts-like", id="yaml-not-measured"),
    pytest.param(ALL_ROUND_TRIP, {**P95, "flat-paths": 300.0}, "flat-paths", id="flat-paths-cheapest"),
]


@pytest.mark.parametrize(("round_trip", "p95_tokens", "sixth"), DECISIONS)
def test_cheapest_candidate_names_the_cheapest_candidate_that_round_tripped(round_trip, p95_tokens, sixth):
    assert cheapest_candidate(round_trip, p95_tokens) == sixth


@pytest.mark.parametrize(("round_trip", "p95_tokens", "sixth"), DECISIONS)
def test_decide_cells_names_the_sixth_cell_the_rule_names(round_trip, p95_tokens, sixth):
    assert decide_cells(round_trip, p95_tokens).sixth == sixth


def test_cheapest_candidate_leaves_out_a_candidate_with_no_p95_tokens():
    assert cheapest_candidate(ALL_ROUND_TRIP, {"ts-like": 455.0, "flat-paths": 617.0}) == "ts-like"


def test_check_rows_records_a_failing_candidate_as_the_plan_does():
    checks, _ = check_rows(checked_rows(ORDERS_GET, {("inline-stub", "yaml"): (382, False)}))
    assert checks.round_trip == {**ALL_ROUND_TRIP, "yaml": False}


def test_check_rows_keeps_the_p95_tokens_of_a_failing_candidate_as_the_plan_does():
    checks, _ = check_rows(checked_rows(ORDERS_GET, {("inline-stub", "yaml"): (382, False)}))
    assert checks.p95_tokens == pytest.approx(P95)


def test_check_rows_returns_a_checked_required_failure_without_raising():
    _, failures = check_rows(
        [
            *checked_rows(ORDERS_GET, {("inline-stub", "pretty"): (900, False)}),
            *checked_rows(ORDER_DELETE, {("budgeted-1k", "minified"): (400, False)}),
        ]
    )
    assert failures == [f"{ORDERS_GET} inline-stub pretty", f"{ORDER_DELETE} budgeted-1k minified"]


def test_check_rows_reads_no_failure_outside_the_cells_2b_sends():
    _, failures = check_rows(checked_rows(ORDERS_GET, {("pointers", "pretty"): (900, False)}))
    assert failures == []


def test_check_rows_names_a_checked_row_over_the_cap_by_policy_and_operation():
    checks, _ = check_rows(checked_rows(ORDERS_GET, {("pointers", "minified"): (None, None)}))
    assert checks.over_cap == [f"pointers {ORDERS_GET}"]


def test_required_failures_names_each_failing_required_row_under_any_policy_in_input_order():
    rows = [
        (ORDERS_GET, "deref-control", "pretty", 900, False),
        (ORDERS_GET, "inline-stub", "yaml", 382, False),
        (ORDER_DELETE, "budgeted-16k", "unquoted", 380, False),
        (ORDER_DELETE, "pointers", "minified", 400, True),
        (ORDERS_GET, "budgeted-4k", "minified", 400, False),
    ]
    assert required_failures(rows) == [
        f"{ORDERS_GET} deref-control pretty",
        f"{ORDER_DELETE} budgeted-16k unquoted",
        f"{ORDERS_GET} budgeted-4k minified",
    ]


def test_required_failures_does_not_count_a_row_with_no_text():
    rows = [
        (ORDERS_GET, "inline-stub", "pretty", None, None),
        (ORDERS_GET, "deref-control", "minified", None, None),
    ]
    assert required_failures(rows) == []
