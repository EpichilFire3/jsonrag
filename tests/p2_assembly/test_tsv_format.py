"""The one TSV formatter stage 2a's tables are written with (.spec/p2-assembly-card.md, technical constraint: each
stage writes its results when it ends; ticket #63, the list cost table).

A stage 2a table is tab-separated text, a header row first, one record per line and a trailing newline: the shape
tests/p2_assembly/conftest.py's read_table reads, which every table test reads tables through. format_tsv's output
read back by read_table gives the header and the records given, an empty field as an empty string and an integer as
its digits.
"""

from p2_assembly.tsv import format_tsv

HEADER = ["workload", "configuration", "k", "mean"]


def test_formatted_table_reads_back_as_its_header_and_rows(read_table):
    text = format_tsv(
        HEADER,
        [
            ["w-guru", "operation.terse.long.hybrid.off", 5, "5120"],
            ["w-big", "operation.multi-view.none.dense.off", 20, ""],
        ],
    )
    assert read_table(text) == (
        HEADER,
        [
            {"workload": "w-guru", "configuration": "operation.terse.long.hybrid.off", "k": "5", "mean": "5120"},
            {"workload": "w-big", "configuration": "operation.multi-view.none.dense.off", "k": "20", "mean": ""},
        ],
    )


def test_formatted_table_of_no_rows_reads_back_as_its_header_alone(read_table):
    assert read_table(format_tsv(HEADER, [])) == (HEADER, [])


def test_formatted_table_ends_its_last_row_with_a_newline():
    assert format_tsv(HEADER, [["w-guru", "operation.terse.long.hybrid.off", 10, "4096"]]).endswith("4096\n")
