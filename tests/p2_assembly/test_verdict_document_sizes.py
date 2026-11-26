"""The verdict's per-document size table, the evidence on hypothesis 1 (.spec/p2-assembly-card.md, Behaviour 30a,
Addendum 9 Behaviour 84; ticket #84's demo: "The verdict's per-document table shows Stripe inline-stub over the line
with its size.").

Behaviour 84: the per-document size report gives, for each W-BIG document under deref-control and inline-stub, the
operation count, the sendable and over-the-line shares, the over-cap and library-failure counts, and the median, p95 and
maximum pretty o200k_base tokens. Behaviour 30a: the verdict reports the evidence on each pre-registered hypothesis, so
the table sits in the "## Pre-registered hypotheses" section, after hypothesis 1's line. A render is over the line above
131,072 o200k_base tokens (requirement 79).

The table is found by its header, not by its place: document, policy, operations, sendable, over the line, over cap,
library failures, median, p95, max. A table cell is the text of a markdown table cell, lower-cased; a document or policy
cell is read with any code backticks stripped. A count cell holds the count alone; a token cell holds its count, with or
without thousands separators; a share cell holds its share as a fraction or a percentage.

The inputs are the verdict stub's (tests/p2_assembly/verdict_stub.py, build_inputs through render_case), with stage 2a's
per-document rows given here. Every value differs from the others of its row where a column swap could hide, and each
row's shares and counts add up: sendable + over the line + (over cap + library failures) / operations = 1. The library
failures agree with the stub's excluded table (7 deref-control failures on Stripe, none on GitHub).
- stripe_spec3.json deref-control: 400 operations, 7 library failures, 13 over the cap, sendable 0.15, over the line
  0.80; median 398,336, p95 1,204,224, max 1,750,016.
- stripe_spec3.json inline-stub: 400 operations, none failed or over the cap, sendable 0.25, over the line 0.75; median
  221,264 (the measured sample's minified median the spec names), p95 515,072, max 742,400.
- github_api.github.com.json deref-control: 900 operations, no library failure, 9 over the cap, sendable 0.95, over the
  line 0.04; median 9,216, p95 41,250, max 160,128.
- github_api.github.com.json inline-stub: 900 operations, none failed or over the cap, sendable 0.99, over the line
  0.01; median 4,608, p95 12,480, max 139,264.
"""

import pytest
from verdict_stub import GITHUB, HYPOTHESES, STRIPE, has_number, has_rate, read_numbers, read_section, read_table_cells

from p2_assembly.stage_2a_tables import DocumentP95

SIZE_HEADER = [
    "document",
    "policy",
    "operations",
    "sendable",
    "over the line",
    "over cap",
    "library failures",
    "median",
    "p95",
    "max",
]
COLUMN = {name: index for index, name in enumerate(SIZE_HEADER)}
# (document, policy): (operations, library failures, over cap, median, p95, max, sendable share, over-the-line share)
SIZE_FIGURES = {
    (STRIPE, "deref-control"): (400, 7, 13, 398_336, 1_204_224, 1_750_016, 0.15, 0.80),
    (STRIPE, "inline-stub"): (400, 0, 0, 221_264, 515_072, 742_400, 0.25, 0.75),
    (GITHUB, "deref-control"): (900, 0, 9, 9_216, 41_250, 160_128, 0.95, 0.04),
    (GITHUB, "inline-stub"): (900, 0, 0, 4_608, 12_480, 139_264, 0.99, 0.01),
}
STRIPE_INLINE_STUB = (STRIPE, "inline-stub")


def build_document(key, figures):
    """Stage 2a's per-document row of one (document, policy) at its SIZE_FIGURES."""
    document, policy = key
    operations, library_failures, over_cap, median, p95, maximum, sendable, over_the_line = figures
    return DocumentP95(
        document=document,
        policy=policy,
        operations=operations,
        library_failures=library_failures,
        over_cap=over_cap,
        p95_o200k_base=float(p95),
        median_o200k_base=float(median),
        max_o200k_base=float(maximum),
        sendable_share=sendable,
        over_the_line_share=over_the_line,
    )


SIZE_DOCUMENTS = [build_document(key, figures) for key, figures in SIZE_FIGURES.items()]


def read_table_under(text, header):
    """The rows of the markdown table whose header cells are `header`, as lists of cells; empty when the text has no
    such table."""
    rows = read_table_cells(text)
    if header not in rows:
        return []
    found = []
    for cells in rows[rows.index(header) + 1 :]:
        if len(cells) != len(header) or cells[0] == header[0]:
            break
        found.append(cells)
    return found


def read_size_keys(verdict):
    """The (document, policy) of each size table row, in the verdict's order, backticks stripped."""
    return [(cells[0].strip("`"), cells[1].strip("`")) for cells in read_table_under(verdict, SIZE_HEADER)]


def read_figure_cells(verdict):
    """The size table's cells of each (document, policy) of SIZE_FIGURES; empty cells for one the table lacks."""
    rows = read_table_under(verdict, SIZE_HEADER)
    found = {(cells[0].strip("`"), cells[1].strip("`")): cells for cells in rows}
    return {key: found.get(key, [""] * len(SIZE_HEADER)) for key in SIZE_FIGURES}


@pytest.fixture(scope="module")
def size_verdict(render_case):
    """The verdict of the stub's complete six-cell run, with stage 2a's per-document rows SIZE_DOCUMENTS."""
    return render_case(documents=SIZE_DOCUMENTS)


def test_verdict_size_table_has_one_row_per_document_and_policy(size_verdict):
    assert sorted(read_size_keys(size_verdict)) == sorted(SIZE_FIGURES)


def test_verdict_size_table_shows_each_rows_operation_over_cap_and_library_failure_counts(size_verdict):
    cells_of = read_figure_cells(size_verdict)
    shown = {
        key: [read_numbers(cells_of[key][COLUMN[name]]) for name in ("operations", "over cap", "library failures")]
        for key in SIZE_FIGURES
    }
    expected = {
        key: [[float(operations)], [float(over_cap)], [float(library_failures)]]
        for key, (operations, library_failures, over_cap, *_) in SIZE_FIGURES.items()
    }
    assert shown == expected


def test_verdict_size_table_shows_each_rows_sendable_and_over_the_line_shares(size_verdict):
    cells_of = read_figure_cells(size_verdict)
    shown = {
        key: (
            has_rate(cells_of[key][COLUMN["sendable"]], sendable * 100),
            has_rate(cells_of[key][COLUMN["over the line"]], over_the_line * 100),
        )
        for key, (*_, sendable, over_the_line) in SIZE_FIGURES.items()
    }
    assert shown == dict.fromkeys(SIZE_FIGURES, (True, True))


def test_verdict_size_table_shows_each_rows_median_p95_and_maximum_pretty_tokens(size_verdict):
    cells_of = read_figure_cells(size_verdict)
    shown = {
        key: (
            has_number(cells_of[key][COLUMN["median"]], median, 0.5),
            has_number(cells_of[key][COLUMN["p95"]], p95, 0.5),
            has_number(cells_of[key][COLUMN["max"]], maximum, 0.5),
        )
        for key, (_, _, _, median, p95, maximum, _, _) in SIZE_FIGURES.items()
    }
    assert shown == dict.fromkeys(SIZE_FIGURES, (True, True, True))


def test_verdict_size_table_shows_stripe_inline_stub_over_the_line_with_its_size(size_verdict):
    cells = read_figure_cells(size_verdict)[STRIPE_INLINE_STUB]
    medians = read_numbers(cells[COLUMN["median"]])
    over_the_line = has_rate(cells[COLUMN["over the line"]], 75)
    assert (medians, min(medians, default=0) > 131_072, over_the_line) == ([221_264.0], True, True)


def test_verdict_size_table_is_in_the_hypotheses_section(size_verdict):
    assert SIZE_HEADER in read_table_cells(read_section(size_verdict, HYPOTHESES))
