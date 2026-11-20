"""Stage 2a's per-document p95 table read back (.spec/p2-assembly-card.md, Addendum 1 requirement 44: the Stripe
hypothesis is a 2a measurement; Addendum 8 requirement 77: measured on pretty, with library failures counted apart).

Stage 2a writes stage_2a_document_p95.tsv, one row per W-BIG document and policy (deref-control and inline-stub, on
pretty): the document, the policy, the operations measured, the library failures, the renders over the node cap and
the o200k_base p95. Its tables are tab-separated text with a header row first, one record per line and a trailing
newline (tests/p2_assembly/conftest.py, read_table). read_document_p95 reads the file back into DocumentP95 rows, and
raises DocumentP95Error on a file it cannot read as that table. The row order is not specified, so rows compare
sorted.
"""

import pytest

from p2_assembly.stage_2a import DocumentP95Error, read_document_p95

COLUMNS = ["document", "policy", "operations", "library_failures", "over_cap", "p95_o200k_base"]
RECORDS = [
    ["stripe_spec3.json", "deref-control", "580", "7", "0", "16001"],
    ["stripe_spec3.json", "inline-stub", "587", "0", "0", "9137"],
    ["github_api.github.com.json", "deref-control", "898", "0", "2", "41250"],
]


def write_table(path, columns, records):
    """A table file at path: the header, then one tab-separated line per record, with a trailing newline."""
    path.write_text("".join("\t".join(fields) + "\n" for fields in [columns, *records]), encoding="utf-8")
    return path


def without_column(name):
    """The header and records with the column name left out."""
    keep = [index for index, column in enumerate(COLUMNS) if column != name]
    return [COLUMNS[index] for index in keep], [[record[index] for index in keep] for record in RECORDS]


MALFORMED = [
    pytest.param(COLUMNS, [*RECORDS[:2], [*RECORDS[2][:5], "many"]], id="p95-not-a-number"),
    pytest.param(
        COLUMNS,
        [["stripe_spec3.json", "deref-control", "several", "7", "0", "16001"]],
        id="operations-not-a-number",
    ),
    pytest.param(*without_column("p95_o200k_base"), id="no-p95-column"),
    pytest.param(*without_column("library_failures"), id="no-library-failures-column"),
    pytest.param(COLUMNS, [RECORDS[0][:5]], id="record-one-field-short"),
]


def test_document_p95_table_reads_back_each_row(tmp_path):
    rows = read_document_p95(write_table(tmp_path / "stage_2a_document_p95.tsv", COLUMNS, RECORDS))
    assert sorted(
        (row.document, row.policy, row.operations, row.library_failures, row.over_cap, row.p95_o200k_base)
        for row in rows
    ) == [
        ("github_api.github.com.json", "deref-control", 898, 0, 2, 41250),
        ("stripe_spec3.json", "deref-control", 580, 7, 0, 16001),
        ("stripe_spec3.json", "inline-stub", 587, 0, 0, 9137),
    ]


def test_document_p95_table_with_a_header_alone_reads_back_no_rows(tmp_path):
    rows = read_document_p95(write_table(tmp_path / "stage_2a_document_p95.tsv", COLUMNS, []))
    assert list(rows) == []


@pytest.mark.parametrize(("columns", "records"), MALFORMED)
def test_malformed_document_p95_table_raises_document_p95_error(columns, records, tmp_path):
    path = write_table(tmp_path / "stage_2a_document_p95.tsv", columns, records)
    with pytest.raises(DocumentP95Error):
        read_document_p95(path)
