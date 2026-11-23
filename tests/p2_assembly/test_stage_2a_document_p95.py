"""Stage 2a's per-document p95 table read back (.spec/p2-assembly-card.md, Addendum 1 requirement 44: the Stripe
hypothesis is a 2a measurement; Addendum 8 requirement 77: measured on pretty, with library failures counted apart).

Stage 2a writes stage_2a_tables.DOCUMENT_P95, one row per W-BIG document and policy (deref-control and inline-stub, on
pretty): the document, the policy, the operations measured, the library failures, the renders over the node cap and
the o200k_base p95, median and maximum (None when no render of the document had text) and the shares of operations
sendable and over the line (Addendum 9 requirement 84). Its tables are written with
tsv.format_tsv(header, rows), which writes None as "None". read_document_p95 reads the file back into DocumentP95 rows,
and raises DocumentP95Error, naming the path, on a file that is missing, whose header lacks a field or with a line that
does not validate. The row order is not specified, so rows compare as sets.
"""

import pytest

from p2_assembly.stage_2a_tables import DOCUMENT_P95, DocumentP95, DocumentP95Error, read_document_p95
from p2_assembly.tsv import format_tsv

COLUMNS = list(DocumentP95._fields)
ROWS = [
    DocumentP95("stripe_spec3.json", "deref-control", 580, 7, 0, 16001.0, 4200.0, 52000.0, 0.75, 0.125),
    DocumentP95("stripe_spec3.json", "inline-stub", 587, 0, 0, 9137.0, 3100.0, 21000.0, 0.875, 0.125),
    DocumentP95("github_api.github.com.json", "deref-control", 898, 0, 2, 41250.0, 8800.0, 90000.0, 0.5, 0.25),
]
# A document every deref-control render of which failed in the library: no render has text, so no token statistic, and
# no operation is sendable or over the line.
NO_TEXT_ROW = DocumentP95("w-big-api-00.json", "deref-control", 3, 3, 0, None, None, None, 0.0, 0.0)
RECORDS = [
    ["stripe_spec3.json", "deref-control", "580", "7", "0", "16001", "4200", "52000", "0.75", "0.125"],
    ["stripe_spec3.json", "inline-stub", "587", "0", "0", "9137", "3100", "21000", "0.875", "0.125"],
    ["github_api.github.com.json", "deref-control", "898", "0", "2", "41250", "8800", "90000", "0.5", "0.25"],
]
# A line of nine of the ten fields, appended after a well-formed table.
SHORT_LINE = "stripe_spec3.json\tderef-control\t580\t7\t0\t16001\t4200\t52000\t0.75\n"


def write_table(path, columns, records, appended=""):
    """A table file at path as stage 2a writes one (tsv.format_tsv), with the text appended after it."""
    path.write_text(format_tsv(columns, records) + appended, encoding="utf-8")
    return path


def without_column(name):
    """The header and records with the column name left out."""
    keep = [index for index, column in enumerate(COLUMNS) if column != name]
    return [COLUMNS[index] for index in keep], [[record[index] for index in keep] for record in RECORDS]


WORD_P95_RECORDS = [*RECORDS[:2], [*RECORDS[2][:5], "many", *RECORDS[2][6:]]]
WORD_OPERATIONS_RECORDS = [["stripe_spec3.json", "deref-control", "several", *RECORDS[0][3:]]]

MALFORMED = [
    pytest.param(lambda path: None, id="missing-file"),
    pytest.param(lambda path: write_table(path, COLUMNS, WORD_P95_RECORDS), id="p95-not-a-number"),
    pytest.param(lambda path: write_table(path, COLUMNS, WORD_OPERATIONS_RECORDS), id="operations-not-a-number"),
    pytest.param(lambda path: write_table(path, *without_column("p95_o200k_base")), id="no-p95-column"),
    pytest.param(lambda path: write_table(path, *without_column("library_failures")), id="no-library-failures-column"),
    pytest.param(lambda path: write_table(path, COLUMNS, RECORDS[:1], SHORT_LINE), id="record-one-field-short"),
]


def test_document_p95_table_reads_back_each_row(tmp_path):
    rows = read_document_p95(write_table(tmp_path / DOCUMENT_P95, COLUMNS, ROWS))
    assert set(rows) == {
        DocumentP95("github_api.github.com.json", "deref-control", 898, 0, 2, 41250.0, 8800.0, 90000.0, 0.5, 0.25),
        DocumentP95("stripe_spec3.json", "deref-control", 580, 7, 0, 16001.0, 4200.0, 52000.0, 0.75, 0.125),
        DocumentP95("stripe_spec3.json", "inline-stub", 587, 0, 0, 9137.0, 3100.0, 21000.0, 0.875, 0.125),
    }


def test_document_p95_row_with_no_p95_reads_back_as_none(tmp_path):
    rows = read_document_p95(write_table(tmp_path / DOCUMENT_P95, COLUMNS, [NO_TEXT_ROW]))
    assert list(rows) == [DocumentP95("w-big-api-00.json", "deref-control", 3, 3, 0, None, None, None, 0.0, 0.0)]


def test_document_p95_table_with_a_header_alone_reads_back_no_rows(tmp_path):
    rows = read_document_p95(write_table(tmp_path / DOCUMENT_P95, COLUMNS, []))
    assert list(rows) == []


@pytest.mark.parametrize("write", MALFORMED)
def test_malformed_document_p95_table_raises_naming_its_path(write, tmp_path):
    path = tmp_path / DOCUMENT_P95
    write(path)
    with pytest.raises(DocumentP95Error) as error:
        read_document_p95(path)
    assert str(path) in str(error.value)
