"""Stage 2a's per-operation rows, written from the renders it already makes (.spec/p2-assembly-card.md, Addendum 6
requirement 66; ticket #75 criteria 1, 2 and 7).

Stage 2a writes one row per W-GURU gold operation, per 2b policy (inline-stub, pointers, budgeted-1k) and per
serialisation: the operation, the policy, the serialisation, its o200k_base tokens, whether it round-trips, and
whether it was over the node cap or a library failure. The rows are read from the renders, so they add no renders:
every token count here is the one the render carries, which a recount of the render's text "{}" would not give. A
candidate's row that fails round-trip or is over the cap is recorded like any other.

make_rows turns one operation's renders under one policy into its rows; every case is hand-built from Render data.
A render over the cap or a library failure carries no text, no round-trip result and no token count.
"""

from operator import attrgetter

import pytest

from p2_assembly.operation import Render
from p2_assembly.operation_rows import OperationRow, make_rows

DOCUMENT = "w-guru-orders.json"
OPERATION = "listOrders"
SIX = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")
PASSING = {
    "pretty": Render(text="{}", is_round_trip=True, tokens=900),
    "minified": Render(text="{}", is_round_trip=True, tokens=400),
    "unquoted": Render(text="{}", is_round_trip=True, tokens=380),
    "ts-like": Render(text="{}", is_round_trip=True, tokens=455),
    "yaml": Render(text="{}", is_round_trip=True, tokens=382),
    "flat-paths": Render(text="{}", is_round_trip=True, tokens=617),
}
OVER_CAP = Render(text="", is_round_trip=None, tokens=None, is_over_cap=True)
LIBRARY_FAILURE = Render(
    text="", is_round_trip=None, tokens=None, library_failure="dereference_refs could not resolve a $ref"
)


def renders_with(changes):
    """The (serialisation, render) pairs of one operation under one policy: every render round-tripping, with each
    serialisation's render in changes put in its place."""
    return [(serialisation, changes.get(serialisation, PASSING[serialisation])) for serialisation in SIX]


@pytest.mark.parametrize("policy", ["inline-stub", "pointers", "budgeted-1k"])
def test_make_rows_writes_one_row_per_serialisation_with_the_renders_tokens_and_round_trip(policy):
    rows = make_rows(DOCUMENT, OPERATION, policy, renders_with({}))
    assert sorted(rows, key=attrgetter("serialisation")) == [
        OperationRow(DOCUMENT, OPERATION, policy, "flat-paths", 617, True, None),
        OperationRow(DOCUMENT, OPERATION, policy, "minified", 400, True, None),
        OperationRow(DOCUMENT, OPERATION, policy, "pretty", 900, True, None),
        OperationRow(DOCUMENT, OPERATION, policy, "ts-like", 455, True, None),
        OperationRow(DOCUMENT, OPERATION, policy, "unquoted", 380, True, None),
        OperationRow(DOCUMENT, OPERATION, policy, "yaml", 382, True, None),
    ]


@pytest.mark.parametrize(
    ("policy", "serialisation", "render", "row"),
    [
        pytest.param(
            "pointers",
            "yaml",
            Render(text="{}", is_round_trip=False, tokens=382),
            OperationRow(DOCUMENT, OPERATION, "pointers", "yaml", 382, False, None),
            id="candidate-failing-round-trip-recorded-with-its-tokens",
        ),
        pytest.param(
            "budgeted-1k",
            "minified",
            Render(text="{}", is_round_trip=False, tokens=400),
            OperationRow(DOCUMENT, OPERATION, "budgeted-1k", "minified", 400, False, None),
            id="required-failing-round-trip-recorded-with-its-tokens",
        ),
        pytest.param(
            "inline-stub",
            "ts-like",
            OVER_CAP,
            OperationRow(DOCUMENT, OPERATION, "inline-stub", "ts-like", None, None, "over the node cap"),
            id="over-the-node-cap",
        ),
        pytest.param(
            "inline-stub",
            "pretty",
            LIBRARY_FAILURE,
            OperationRow(DOCUMENT, OPERATION, "inline-stub", "pretty", None, None, "library failure"),
            id="library-failure",
        ),
    ],
)
def test_make_rows_records_the_render_outcome_of_each_serialisation(policy, serialisation, render, row):
    rows = make_rows(DOCUMENT, OPERATION, policy, renders_with({serialisation: render}))
    assert [written for written in rows if written.serialisation == serialisation] == [row]
