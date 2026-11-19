"""How the 2b plan checks the renders of the task operations before it is frozen (.spec/p2-assembly-card.md,
Addendum 6 requirement 65, Failure 32; ticket #62 criterion 3).

Before any LLM call the plan checks round-trip for every serialisation 2b sends under the policy of each 2b cell it
is sent in: pretty, minified and unquoted under inline-stub, minified under pointers and under budgeted-1k, and the
candidates (ts-like, yaml, flat-paths) under inline-stub. A render over the node cap counts as over the cap, not as a
round-trip failure, and the plan names it as "<policy> <operation id>", once each, in first-seen order. When pretty,
minified or unquoted fails round-trip in any of these cells, no plan is frozen: the error names each failing render
as "<operation id> <policy> <serialisation>", in input order, joined by "; ", after the text "failed round-trip, so
no plan is frozen: ". A candidate that fails is not eligible for the sixth cell, and the plan keeps its p95 tokens
and its result. Any other (policy, serialisation) pair is not read.

check_renders is that bookkeeping over renders given as plain values, so every case here is hand-built from Render
data: each operation is rendered under the three 2b policies, every render round-tripping unless the case puts
another in its place. A render over the cap carries no text, no round-trip result and no token count. With one
operation, or with equal token counts, a candidate's p95 is the one count it has, whatever percentile rule is used.
"""

import re

import pytest

from p2_assembly.operation import Render
from p2_assembly.plan_2b import HarnessBugError, check_renders

ORDERS_GET = "w-guru-orders.json#/paths/~1orders/get"
ORDER_DELETE = "w-guru-orders.json#/paths/~1orders~1{id}/delete"
POLICIES = ("inline-stub", "pointers", "budgeted-1k")
STOP = "failed round-trip, so no plan is frozen: "

TOKENS = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}
ALL_PASSING = {
    serialisation: Render(text="{}", is_round_trip=True, tokens=tokens) for serialisation, tokens in TOKENS.items()
}
ALL_ROUND_TRIP = {
    "pretty": True,
    "minified": True,
    "unquoted": True,
    "ts-like": True,
    "yaml": True,
    "flat-paths": True,
}
OVER_CAP = Render(text="", is_round_trip=None, tokens=None, is_over_cap=True)


def failed(serialisation):
    """A render of the serialisation that did not round-trip, with its token count."""
    return Render(text="{}", is_round_trip=False, tokens=TOKENS[serialisation])


def operation_renders(operation, changes=None):
    """The (operation id, policy, renders) of one operation under the three 2b policies, every render round-tripping,
    with each (policy, serialisation) render in changes put in its place."""
    changes = changes or {}
    return [(operation, policy, policy_renders(policy, changes)) for policy in POLICIES]


def policy_renders(policy, changes):
    """Every serialisation's render under one policy: round-tripping, unless changes holds another for it."""
    replaced = {serialisation: render for (at, serialisation), render in changes.items() if at == policy}
    return {**ALL_PASSING, **replaced}


@pytest.mark.parametrize(
    ("policy", "serialisation", "message"),
    [
        pytest.param("inline-stub", "pretty", f"{STOP}{ORDERS_GET} inline-stub pretty", id="inline-stub-pretty"),
        pytest.param("inline-stub", "minified", f"{STOP}{ORDERS_GET} inline-stub minified", id="inline-stub-minified"),
        pytest.param("inline-stub", "unquoted", f"{STOP}{ORDERS_GET} inline-stub unquoted", id="inline-stub-unquoted"),
        pytest.param("pointers", "minified", f"{STOP}{ORDERS_GET} pointers minified", id="pointers-minified"),
        pytest.param("budgeted-1k", "minified", f"{STOP}{ORDERS_GET} budgeted-1k minified", id="budgeted-1k-minified"),
    ],
)
def test_check_renders_stops_with_a_harness_bug_naming_the_failing_render(policy, serialisation, message):
    renders = operation_renders(ORDERS_GET, {(policy, serialisation): failed(serialisation)})
    with pytest.raises(HarnessBugError, match=f"^{re.escape(message)}$"):
        check_renders(renders)


def test_check_renders_names_every_failing_required_render_in_input_order():
    renders = [
        *operation_renders(
            ORDERS_GET,
            {("inline-stub", "unquoted"): failed("unquoted"), ("budgeted-1k", "minified"): failed("minified")},
        ),
        *operation_renders(
            ORDER_DELETE,
            {("inline-stub", "yaml"): failed("yaml"), ("pointers", "minified"): failed("minified")},
        ),
    ]
    message = (
        f"{STOP}{ORDERS_GET} inline-stub unquoted; {ORDERS_GET} budgeted-1k minified; {ORDER_DELETE} pointers minified"
    )
    with pytest.raises(HarnessBugError, match=f"^{re.escape(message)}$"):
        check_renders(renders)


def test_check_renders_records_a_failing_candidate_as_not_round_tripping():
    checks = check_renders(operation_renders(ORDERS_GET, {("inline-stub", "yaml"): failed("yaml")}))
    assert checks.round_trip == {**ALL_ROUND_TRIP, "yaml": False}


def test_check_renders_keeps_the_p95_tokens_of_a_failing_candidate():
    checks = check_renders(operation_renders(ORDERS_GET, {("inline-stub", "yaml"): failed("yaml")}))
    assert checks.p95_tokens == pytest.approx({"ts-like": 455.0, "yaml": 382.0, "flat-paths": 617.0})


def test_check_renders_reads_candidate_p95_from_inline_stub_renders_only():
    renders = operation_renders(
        ORDERS_GET,
        {
            ("pointers", "ts-like"): Render(text="{}", is_round_trip=True, tokens=9000),
            ("pointers", "yaml"): Render(text="{}", is_round_trip=True, tokens=9000),
            ("budgeted-1k", "flat-paths"): Render(text="{}", is_round_trip=True, tokens=9000),
        },
    )
    assert check_renders(renders).p95_tokens == pytest.approx({"ts-like": 455.0, "yaml": 382.0, "flat-paths": 617.0})


@pytest.mark.parametrize(
    "renders",
    [
        pytest.param(operation_renders(ORDERS_GET, {("pointers", "yaml"): failed("yaml")}), id="pointers-yaml"),
        pytest.param(operation_renders(ORDERS_GET, {("pointers", "pretty"): failed("pretty")}), id="pointers-pretty"),
        pytest.param(
            operation_renders(ORDERS_GET, {("budgeted-1k", "unquoted"): failed("unquoted")}),
            id="budgeted-1k-unquoted",
        ),
        pytest.param(
            operation_renders(ORDERS_GET, {("budgeted-1k", "ts-like"): failed("ts-like")}),
            id="budgeted-1k-ts-like",
        ),
        pytest.param(
            [
                *operation_renders(ORDERS_GET),
                (ORDERS_GET, "deref-control", {**ALL_PASSING, "pretty": failed("pretty")}),
            ],
            id="deref-control-pretty",
        ),
    ],
)
def test_check_renders_ignores_a_failing_render_outside_the_checked_cells(renders):
    assert check_renders(renders).round_trip == ALL_ROUND_TRIP


def test_check_renders_does_not_count_a_required_render_over_the_cap_as_a_failure():
    renders = [
        *operation_renders(ORDERS_GET, {("inline-stub", "pretty"): OVER_CAP, ("pointers", "minified"): OVER_CAP}),
        *operation_renders(ORDER_DELETE),
    ]
    assert check_renders(renders).round_trip == ALL_ROUND_TRIP


@pytest.mark.parametrize(
    ("changes", "over_cap"),
    [
        pytest.param({("pointers", "minified"): OVER_CAP}, [f"pointers {ORDERS_GET}"], id="pointers-minified"),
        pytest.param({("inline-stub", "pretty"): OVER_CAP}, [f"inline-stub {ORDERS_GET}"], id="inline-stub-pretty"),
        pytest.param({("budgeted-1k", "minified"): OVER_CAP}, [f"budgeted-1k {ORDERS_GET}"], id="budgeted-1k-minified"),
        pytest.param({("pointers", "yaml"): OVER_CAP}, [], id="unchecked-pointers-yaml-not-named"),
    ],
)
def test_check_renders_names_a_checked_render_over_the_cap_by_policy_and_operation(changes, over_cap):
    assert check_renders(operation_renders(ORDERS_GET, changes)).over_cap == over_cap


def test_check_renders_names_each_policy_and_operation_over_the_cap_once_in_first_seen_order():
    renders = [
        *operation_renders(ORDERS_GET, {("inline-stub", "pretty"): OVER_CAP, ("inline-stub", "minified"): OVER_CAP}),
        *operation_renders(ORDER_DELETE, {("inline-stub", "yaml"): OVER_CAP, ("pointers", "minified"): OVER_CAP}),
    ]
    assert check_renders(renders).over_cap == [
        f"inline-stub {ORDERS_GET}",
        f"inline-stub {ORDER_DELETE}",
        f"pointers {ORDER_DELETE}",
    ]


def test_check_renders_gives_no_measurement_for_a_candidate_whose_every_render_is_over_the_cap():
    checks = check_renders(operation_renders(ORDERS_GET, {("inline-stub", "ts-like"): OVER_CAP}))
    assert ("ts-like" in checks.round_trip, "ts-like" in checks.p95_tokens) == (False, False)
