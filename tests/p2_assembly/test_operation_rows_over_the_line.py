"""Stage 2a's per-operation row of a render over the line (.spec/p2-assembly-card.md, Addendum 9 Behaviour 79 and
Failure 85, on requirement 66's rows; ticket #82 criteria 1 and 2).

A render over the line has its row record its o200k_base tokens and that it is over the line; its round-trip fidelity
is not applicable. A serialisation requirement 80's bound left unwritten is over the line with no token count. Over the
line is not over the cap: an over-cap render has no text and no size (its row is
tests/p2_assembly/test_operation_rows.py's). An unquoted render written because its minified count is between 131,072
and 131,072 / 0.75 is sendable or over the line by its own count, so its row says which by its own count.

make_rows turns one operation's renders under one policy into its rows; every case is hand-built from Render data, as
tests/p2_assembly/test_operation_rows.py builds them. Every other serialisation's render is a small sendable one that
round-trips.
"""

import pytest

from p2_assembly.operation import Render
from p2_assembly.operation_rows import OperationRow, make_rows

DOCUMENT = "w-guru-orders.json"
OPERATION = "listOrders"
POLICY = "inline-stub"
SIX = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")
SENDABLE = {
    "pretty": Render(text="{}", is_round_trip=True, tokens=900),
    "minified": Render(text="{}", is_round_trip=True, tokens=400),
    "unquoted": Render(text="{}", is_round_trip=True, tokens=380),
    "ts-like": Render(text="{}", is_round_trip=True, tokens=455),
    "yaml": Render(text="{}", is_round_trip=True, tokens=382),
    "flat-paths": Render(text="{}", is_round_trip=True, tokens=617),
}


def renders_with(changes):
    """The (serialisation, render) pairs of one operation under inline-stub: every render small and round-tripping,
    with each serialisation's render in changes put in its place."""
    return [(serialisation, changes.get(serialisation, SENDABLE[serialisation])) for serialisation in SIX]


@pytest.mark.parametrize(
    ("serialisation", "render", "row"),
    [
        pytest.param(
            "minified",
            Render(text="{}", is_round_trip=None, tokens=221_300, is_over_the_line=True),
            OperationRow(DOCUMENT, OPERATION, POLICY, "minified", 221_300, None, "over the line"),
            id="counted-minified-keeps-its-count",
        ),
        pytest.param(
            "pretty",
            Render(text="{}", is_round_trip=None, tokens=221_500, is_over_the_line=True),
            OperationRow(DOCUMENT, OPERATION, POLICY, "pretty", 221_500, None, "over the line"),
            id="counted-pretty-keeps-its-count",
        ),
        pytest.param(
            "yaml",
            Render(text="", is_round_trip=None, tokens=None, is_over_the_line=True),
            OperationRow(DOCUMENT, OPERATION, POLICY, "yaml", None, None, "over the line"),
            id="unwritten-yaml-over-the-line-with-no-count",
        ),
        pytest.param(
            "unquoted",
            Render(text="{}", is_round_trip=None, tokens=150_000, is_over_the_line=True),
            OperationRow(DOCUMENT, OPERATION, POLICY, "unquoted", 150_000, None, "over the line"),
            id="counted-unquoted-over-the-line-by-its-own-count",
        ),
        pytest.param(
            "unquoted",
            Render(text="{}", is_round_trip=True, tokens=124_000),
            OperationRow(DOCUMENT, OPERATION, POLICY, "unquoted", 124_000, True, None),
            id="sendable-unquoted-by-its-own-count",
        ),
    ],
)
def test_make_rows_records_a_render_over_the_line_by_its_count_and_its_flag(serialisation, render, row):
    rows = make_rows(DOCUMENT, OPERATION, POLICY, renders_with({serialisation: render}))
    assert [written for written in rows if written.serialisation == serialisation] == [row]
