"""The verdict's field reachability report counts renders over the line apart (.spec/p2-assembly-card.md, Addendum 9
Behaviour 83, with requirement 69; ticket #83's demo: "the share's apart count names them").

Behaviour 83: a field whose render is over the line is left out of the reachability share and counted apart per
workload and policy, as requirement 69 counts renders with no text. Requirement 69: its share is read from the rows of
its serialisation. The verdict reports stage 2a's reachability table per workload and policy, judged on minified, with
a column for the renders over the line beside the one for the renders with no text; when the decision's convergence
cell is budgeted-1k on a serialisation other than minified, it reports that serialisation's own table per workload,
read from stage 2a's fields table: the pointers whose render has text and is sendable, how many of them are visible,
the renders over the line and the renders with no text, the last two counted apart from each other and from the
pointers.

The tables are found by their header, not by the section that holds them: the per-policy table's is workload, policy,
pointers, visible, visible share, over the line, no text; the convergence cell's is workload, pointers, visible, over
the line, no text. A table cell is the text of a markdown table cell, lower-cased, so a count is written as its digits.

The inputs are the verdict stub's (tests/p2_assembly/verdict_stub.py, build_inputs), which gives stage 2a's
reachability rows 0 renders over the line unless a case gives them per (workload, policy), and an empty fields table
unless a case gives its rows.
- Per-policy case: W-BIG inline-stub has 3 renders over the line and none with no text, W-GURU inline-stub has 5 and
  none with no text, W-GURU deref-control has 2 beside the stub's 13 renders with no text.
- Convergence case: budgeted-1k + unquoted wins the policy and serialisation factors on request validity on DeepSeek and
  Gemma (budgeted-1k + minified and inline-stub + unquoted each gain 10 tasks), so it is the convergence cell. Its
  fields rows, W-BIG: 3 rendered and visible, 1 rendered and not visible, 2 over the line, 1 over the node cap, so 4
  pointers, 3 visible, 2 over the line, 1 with no text; W-GURU: 1 rendered and visible, 1 rendered and not visible,
  3 over the line, so 2 pointers, 1 visible, 3 over the line, none with no text. Rows of the same fields under other
  policies and serialisations, over the line and not, are present and are not the cell's.
"""

from decision_stub import BUDGETED, DEEPSEEK, GEMMA, REQUEST_VALIDITY, UNQUOTED
from verdict_stub import STAGE_POLICIES, WORKLOADS, read_table_cells

from p2_assembly.plan_2b import Cell
from p2_assembly.stage_2a_tables import FieldRow

OVER = "over the line"
POLICY_HEADER = ["workload", "policy", "pointers", "visible", "visible share", "over the line", "no text"]
CELL_HEADER = ["workload", "pointers", "visible", "over the line", "no text"]

OVER_THE_LINE_COUNTS = {("w-big", "inline-stub"): 3, ("w-guru", "inline-stub"): 5, ("w-guru", "deref-control"): 2}
# (workload, policy): (pointers, visible, renders with no text) as the verdict stub gives stage 2a's reachability table.
STUB_FIGURES = {
    ("w-guru", "budgeted-1k"): (48, 39, 0),
    ("w-guru", "pointers"): (48, 12, 0),
    ("w-guru", "deref-control"): (35, 35, 13),
    ("w-big", "pointers"): (16, 4, 0),
}
JUDGED = {"w-big": 16, "w-guru": 48}

BUDGETED_UNQUOTED = Cell("budgeted-1k", "unquoted")
BOTH_FACTORS_BETTER = {
    (DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (0, 10),
    (GEMMA, REQUEST_VALIDITY, BUDGETED): (0, 10),
    (DEEPSEEK, REQUEST_VALIDITY, UNQUOTED): (0, 10),
    (GEMMA, REQUEST_VALIDITY, UNQUOTED): (0, 10),
}


def field_row(workload, number, policy, serialisation, render, visibility):
    """One gold field pointer's row of the fields table, the pointer named by its number."""
    return FieldRow(
        workload,
        f"{workload}-doc.json",
        f"q-field-{number}",
        f"/pointer/{number}",
        policy,
        serialisation,
        render,
        visibility,
    )


def cell_rows(workload, first, rows):
    """The budgeted-1k + unquoted rows of one workload, numbered from first, one per (render, visibility) given."""
    return [
        field_row(workload, first + offset, "budgeted-1k", "unquoted", render, visibility)
        for offset, (render, visibility) in enumerate(rows)
    ]


VISIBLE = ("rendered", "visible")
HIDDEN = ("rendered", "not-visible")
LINE = (OVER, OVER)
NO_TEXT = ("over the node cap", "not-visible")

CONVERGENCE_FIELDS = [
    *cell_rows("w-big", 0, [VISIBLE, VISIBLE, VISIBLE, HIDDEN, LINE, LINE, NO_TEXT]),
    *cell_rows("w-guru", 10, [VISIBLE, HIDDEN, LINE, LINE, LINE]),
    # The same fields under another serialisation or policy are not the convergence cell's.
    field_row("w-big", 20, "budgeted-1k", "minified", OVER, OVER),
    field_row("w-big", 21, "budgeted-1k", "minified", "rendered", "visible"),
    field_row("w-big", 22, "inline-stub", "unquoted", OVER, OVER),
    field_row("w-big", 23, "pointers", "unquoted", "rendered", "visible"),
    field_row("w-guru", 24, "budgeted-1k", "yaml", OVER, OVER),
    field_row("w-guru", 25, "inline-stub", "unquoted", "rendered", "visible"),
]


def read_table_under(verdict, header):
    """The rows of the markdown table whose header cells are `header`, as lists of cells; empty when the verdict has no
    such table."""
    rows = read_table_cells(verdict)
    if header not in rows:
        return []
    found = []
    for cells in rows[rows.index(header) + 1 :]:
        if len(cells) != len(header) or cells[0] == "workload":
            break
        found.append(cells)
    return found


def test_verdict_counts_each_policys_renders_over_the_line_apart_from_those_with_no_text(render_case):
    verdict = render_case(over_the_line=OVER_THE_LINE_COUNTS)
    rows = read_table_under(verdict, POLICY_HEADER)
    assert {(cells[0], cells[1]): (cells[5], cells[6]) for cells in rows} == {
        (workload, policy): (
            str(OVER_THE_LINE_COUNTS.get((workload, policy), 0)),
            str(STUB_FIGURES.get((workload, policy), (0, 0, 0))[2]),
        )
        for workload in WORKLOADS
        for policy in STAGE_POLICIES
    }


def test_verdict_leaves_each_policys_renders_over_the_line_out_of_pointers_and_visible(render_case):
    verdict = render_case(over_the_line=OVER_THE_LINE_COUNTS)
    rows = read_table_under(verdict, POLICY_HEADER)
    assert {(cells[0], cells[1]): (cells[2], cells[3]) for cells in rows} == {
        (workload, policy): (str(pointers), str(visible))
        for workload in WORKLOADS
        for policy in STAGE_POLICIES
        for pointers, visible, _ in [STUB_FIGURES.get((workload, policy), (JUDGED[workload], JUDGED[workload], 0))]
    }


def test_verdict_counts_the_convergence_cells_renders_over_the_line_apart_per_workload(render_case):
    verdict = render_case(BOTH_FACTORS_BETTER, convergence=BUDGETED_UNQUOTED, fields=CONVERGENCE_FIELDS)
    rows = read_table_under(verdict, CELL_HEADER)
    assert {cells[0]: cells[3] for cells in rows} == {"w-big": "2", "w-guru": "3"}


def test_verdict_leaves_the_convergence_cells_renders_over_the_line_out_of_pointers_and_visible(render_case):
    verdict = render_case(BOTH_FACTORS_BETTER, convergence=BUDGETED_UNQUOTED, fields=CONVERGENCE_FIELDS)
    rows = read_table_under(verdict, CELL_HEADER)
    assert {cells[0]: (cells[1], cells[2]) for cells in rows} == {"w-big": ("4", "3"), "w-guru": ("2", "1")}


def test_verdict_counts_the_convergence_cells_renders_with_no_text_apart_from_those_over_the_line(render_case):
    verdict = render_case(BOTH_FACTORS_BETTER, convergence=BUDGETED_UNQUOTED, fields=CONVERGENCE_FIELDS)
    rows = read_table_under(verdict, CELL_HEADER)
    assert {cells[0]: cells[4] for cells in rows} == {"w-big": "1", "w-guru": "0"}
