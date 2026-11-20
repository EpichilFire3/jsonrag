"""Stage 2a's per-operation rows file read back (.spec/p2-assembly-card.md, Addendum 6 requirement 66; Behaviour 25 to
27's rule rerun from the recorded tables, ticket criterion 10; decision D14, tested as the code's documented contract).

Stage 2a writes one row per W-GURU gold operation, per 2b policy (inline-stub, pointers, budgeted-1k) and per
serialisation: the operation, the policy, the serialisation, its o200k_base tokens, whether it round-trips, and whether
it was over the node cap or a library failure. The file, operation_rows.OPERATION_ROWS, is written with
tsv.format_tsv(OperationRow._fields, rows), and read_operation_rows reads it back as typed rows: the rows written, a
count as an integer, a missing count, round-trip or flag as None, a round-trip as a boolean. A file that is missing,
whose header is not the row's fields, with a line that does not read, or with a row whose policy is not one of the
three 2b policies (operation_rows.ROW_POLICIES) raises OperationRowsError, whose message names the path.

Rows are compared as sets: the reader's order is not specified.
"""

import pytest

from p2_assembly.operation_rows import OPERATION_ROWS, OperationRow, OperationRowsError, read_operation_rows
from p2_assembly.tsv import format_tsv

ORDERS = "w-guru-orders.json"
MIXED_ROWS = [
    OperationRow(ORDERS, "listOrders", "inline-stub", "pretty", 900, True, None),
    OperationRow(ORDERS, "listOrders", "pointers", "yaml", 262, False, None),
    OperationRow(ORDERS, "deleteOrder", "budgeted-1k", "flat-paths", None, None, "over the node cap"),
    OperationRow(ORDERS, "deleteOrder", "inline-stub", "ts-like", None, None, "library failure"),
]
# One well-formed row, written as stage 2a writes its rows.
ONE_ROW = format_tsv(OperationRow._fields, MIXED_ROWS[:1])
# A header of three of the row's seven fields, and its one line.
SHORT_HEADER_TABLE = "document\toperation\ttokens\nw-guru-orders.json\tlistOrders\t900\n"
# Lines appended after one well-formed row: a count that is a word; a line of three fields; a row of budgeted-4k, a
# policy stage 2b does not send (requirement 66's rows are per 2b policy).
WORD_COUNT_LINE = "w-guru-orders.json\tdeleteOrder\tpointers\tminified\ttwelve\tTrue\t\n"
SHORT_LINE = "w-guru-orders.json\tdeleteOrder\tpointers\n"
OTHER_POLICY_LINE = "w-guru-orders.json\tdeleteOrder\tbudgeted-4k\tminified\t400\tTrue\t\n"

ROUND_TRIPS = [
    pytest.param(lambda grid: MIXED_ROWS, id="counts-round-trips-and-flags"),
    pytest.param(
        lambda grid: grid.task_rows(
            {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}
        ),
        id="every-cell-of-two-task-operations",
    ),
]

# Malformed files, each written to the path given; one of them is no file at all.
MALFORMED = [
    pytest.param(lambda path: None, id="missing-file"),
    pytest.param(lambda path: path.write_text(SHORT_HEADER_TABLE, encoding="utf-8"), id="header-not-the-row-fields"),
    pytest.param(lambda path: path.write_text(ONE_ROW + WORD_COUNT_LINE, encoding="utf-8"), id="tokens-not-an-integer"),
    pytest.param(lambda path: path.write_text(ONE_ROW + SHORT_LINE, encoding="utf-8"), id="line-with-too-few-fields"),
    pytest.param(
        lambda path: path.write_text(ONE_ROW + OTHER_POLICY_LINE, encoding="utf-8"), id="policy-not-a-2b-policy"
    ),
]


@pytest.mark.parametrize("build_rows", ROUND_TRIPS)
def test_operation_rows_read_back_as_written(build_rows, operation_row_grid, tmp_path):
    rows = build_rows(operation_row_grid)
    path = tmp_path / OPERATION_ROWS
    path.write_text(format_tsv(OperationRow._fields, rows), encoding="utf-8")
    assert set(read_operation_rows(path)) == set(rows)


def test_empty_operation_rows_file_reads_back_as_no_rows(tmp_path):
    path = tmp_path / OPERATION_ROWS
    path.write_text(format_tsv(OperationRow._fields, []), encoding="utf-8")
    assert read_operation_rows(path) == []


@pytest.mark.parametrize("write", MALFORMED)
def test_malformed_operation_rows_file_raises_naming_its_path(write, tmp_path):
    path = tmp_path / OPERATION_ROWS
    write(path)
    with pytest.raises(OperationRowsError) as error:
        read_operation_rows(path)
    assert str(path) in str(error.value)
