"""Stage 2a's six tables read back for the verdict (.spec/p2-assembly-card.md, Behaviour 28 to 30a and Addendum
requirements 55, 58, 59, 67 and 69, which the verdict reports from these tables; technical constraint: each stage
writes its results when it ends).

Stage 2a writes each of its tables to its file in its output directory (stage_2a_tables.CELLS, SHARES, EXCLUDED,
FIELDS, REACHABILITY and SIXTH_CELL) with tsv.format_tsv(header, rows), which writes None as "None".
read_stage_2a_tables(directory) reads the six back as a Stage2aTables of typed rows, each row holding the columns the
verdict reads: a file may carry more columns than its row reads, and a missing number reads as None where the row's
field allows it. Stage2aTablesError, naming the path, for the first table that is missing or whose header lacks one of
its row's fields (an empty file has no header, so it lacks them all).

The tables written are the verdict stub's (tests/p2_assembly/verdict_stub.py, build_tables) with two field rows added,
written by write_stage_2a_tables, each with format_tsv(Row._fields, rows). Rows compare as sets: the reader's order is
not specified.

The formatter every table is written with is held here too: format_tsv's output read back by conftest's read_table gives
the header and the records given, an empty field as an empty string and an integer as its digits.
"""

import pytest
from verdict_stub import VERDICT_TOKENS, build_tables, write_stage_2a_tables

from p2_assembly.stage_2a_tables import (
    CELLS,
    EXCLUDED,
    FIELDS,
    REACHABILITY,
    SHARES,
    SIXTH_CELL,
    CellRow,
    Excluded,
    FieldRow,
    ReachabilityRow,
    ShareRow,
    SixthCellRow,
    Stage2aTables,
    Stage2aTablesError,
    read_stage_2a_tables,
)
from p2_assembly.tsv import format_tsv

KENNEL = "w-guru-kennel.yaml"
NAME_POINTER = "/paths/~1dogs/get/responses/200/content/application~1json/schema/properties/name"
FIELD_ROWS = [
    FieldRow("w-guru", KENNEL, "guru-56-02", NAME_POINTER, "budgeted-1k", "unquoted", "rendered", "visible"),
    FieldRow(
        "w-guru", KENNEL, "guru-56-02", NAME_POINTER, "deref-control", "minified", "library failure", "not-visible"
    ),
]
WRITTEN = build_tables(VERDICT_TOKENS)._replace(fields=FIELD_ROWS)

# Every render of the cell over the node cap, no gold field judged, no x- member measured, and a sixth-cell record of a
# run given no plan: each missing number reads as None; a table of no rows reads as none.
NO_FIGURES = Stage2aTables(
    cells=[CellRow("w-guru", "deref-control", "pretty", 3, 3, None, None, 0)],
    shares=[ShareRow("w-guru", 0, 0, None, None)],
    excluded=[],
    fields=[],
    reachability=[ReachabilityRow("w-big", "deref-control", 0, 0, None, 0, 0)],
    sixth_cell=[SixthCellRow(None, None, None, None, None, "")],
)

TABLES = [
    pytest.param("cells", id="cells"),
    pytest.param("shares", id="shares"),
    pytest.param("excluded", id="excluded"),
    pytest.param("fields", id="fields"),
    pytest.param("reachability", id="reachability"),
    pytest.param("sixth_cell", id="sixth-cell"),
]

NONE_READS = [
    pytest.param("cells", [CellRow("w-guru", "deref-control", "pretty", 3, 3, None, None, 0)], id="cells-no-p95"),
    pytest.param("shares", [ShareRow("w-guru", 0, 0, None, None)], id="shares-no-share"),
    pytest.param("excluded", [], id="excluded-no-rows"),
    pytest.param("fields", [], id="fields-no-rows"),
    pytest.param(
        "reachability", [ReachabilityRow("w-big", "deref-control", 0, 0, None, 0, 0)], id="reachability-no-share"
    ),
    pytest.param("sixth_cell", [SixthCellRow(None, None, None, None, None, "")], id="sixth-cell-not-named"),
]

# (table field, its file, its row type, the column left out of its header)
MISSING_COLUMNS = [
    pytest.param("cells", CELLS, CellRow, "p95_o200k_base", id="cells-without-p95"),
    pytest.param("shares", SHARES, ShareRow, "extension_token_share", id="shares-without-extension-share"),
    pytest.param("excluded", EXCLUDED, Excluded, "reason", id="excluded-without-reason"),
    pytest.param("fields", FIELDS, FieldRow, "visibility", id="fields-without-visibility"),
    pytest.param("reachability", REACHABILITY, ReachabilityRow, "no_text", id="reachability-without-no-text"),
    pytest.param("sixth_cell", SIXTH_CELL, SixthCellRow, "check", id="sixth-cell-without-check"),
]

# (the file, what is done to it): removed, or emptied so it has no header.
BROKEN_FILES = [
    pytest.param(SHARES, lambda path: path.unlink(), id="no-shares-file"),
    pytest.param(FIELDS, lambda path: path.unlink(), id="no-fields-file"),
    pytest.param(SIXTH_CELL, lambda path: path.unlink(), id="no-sixth-cell-file"),
    pytest.param(REACHABILITY, lambda path: path.write_text("", encoding="utf-8"), id="empty-reachability-file"),
]


def write_without_column(directory, name, file_name, row, column):
    """The table's file rewritten with the column left out of its header and of every line."""
    keep = [index for index, field in enumerate(row._fields) if field != column]
    header = [row._fields[index] for index in keep]
    lines = [[values[index] for index in keep] for values in getattr(WRITTEN, name)]
    (directory / file_name).write_text(format_tsv(header, lines), encoding="utf-8")


@pytest.mark.parametrize("name", TABLES)
def test_stage_2a_table_reads_back_as_written(name, tmp_path):
    tables = read_stage_2a_tables(write_stage_2a_tables(tmp_path, WRITTEN))
    assert set(getattr(tables, name)) == set(getattr(WRITTEN, name))


@pytest.mark.parametrize(("name", "rows"), NONE_READS)
def test_stage_2a_table_missing_figures_read_back_as_none(name, rows, tmp_path):
    tables = read_stage_2a_tables(write_stage_2a_tables(tmp_path, NO_FIGURES))
    assert list(getattr(tables, name)) == rows


def test_cells_table_with_more_columns_than_its_row_reads_back_its_rows(tmp_path):
    write_stage_2a_tables(tmp_path, WRITTEN)
    header = [*CellRow._fields, "median_o200k_base"]
    (tmp_path / CELLS).write_text(
        format_tsv(header, [[*row, row.p95_o200k_base] for row in WRITTEN.cells]), encoding="utf-8"
    )
    tables = read_stage_2a_tables(tmp_path)
    assert set(tables.cells) == set(WRITTEN.cells)


@pytest.mark.parametrize(("name", "file_name", "row", "column"), MISSING_COLUMNS)
def test_stage_2a_table_without_a_column_raises_naming_its_file(name, file_name, row, column, tmp_path):
    write_stage_2a_tables(tmp_path, WRITTEN)
    write_without_column(tmp_path, name, file_name, row, column)
    with pytest.raises(Stage2aTablesError) as error:
        read_stage_2a_tables(tmp_path)
    assert str(tmp_path / file_name) in str(error.value)


@pytest.mark.parametrize(("file_name", "spoil"), BROKEN_FILES)
def test_stage_2a_tables_with_a_file_missing_or_empty_raise_naming_it(file_name, spoil, tmp_path):
    write_stage_2a_tables(tmp_path, WRITTEN)
    spoil(tmp_path / file_name)
    with pytest.raises(Stage2aTablesError) as error:
        read_stage_2a_tables(tmp_path)
    assert str(tmp_path / file_name) in str(error.value)


TSV_HEADER = ["workload", "configuration", "k", "mean"]


def test_formatted_table_reads_back_as_its_header_and_rows(read_table):
    text = format_tsv(
        TSV_HEADER,
        [
            ["w-guru", "operation.terse.long.hybrid.off", 5, "5120"],
            ["w-big", "operation.multi-view.none.dense.off", 20, ""],
        ],
    )
    assert read_table(text) == (
        TSV_HEADER,
        [
            {"workload": "w-guru", "configuration": "operation.terse.long.hybrid.off", "k": "5", "mean": "5120"},
            {"workload": "w-big", "configuration": "operation.multi-view.none.dense.off", "k": "20", "mean": ""},
        ],
    )


def test_formatted_table_of_no_rows_reads_back_as_its_header_alone(read_table):
    assert read_table(format_tsv(TSV_HEADER, [])) == (TSV_HEADER, [])


def test_formatted_table_ends_its_last_row_with_a_newline():
    assert format_tsv(TSV_HEADER, [["w-guru", "operation.terse.long.hybrid.off", 10, "4096"]]).endswith("4096\n")
