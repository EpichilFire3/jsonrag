"""What the verdict tests share (.spec/p2-assembly-card.md, Behaviour 28 to 30a, Addendum requirements 44, 48, 55, 56, 58,
59, 67, 69, 70 and 77).

The verdict plan is decision_stub's hand plan over the six cells (the anchor, pointers + minified, budgeted-1k + minified,
inline-stub + pretty, inline-stub + unquoted and inline-stub + yaml, the sixth), with depths laid out by index so a
cell's losses, which start at index 40 of each group, land where a case needs them:
- llm-style request tasks: 163 at request-side depth 1 (indices 0 to 162), 82 at depth 2, 36 at depth 3 and 19 at
  depth 5, so 55 at 3 or more.
- factual tasks: 40 at reference depth 0 (indices 0 to 39), 24 at depth 4 (40 to 63), 43 at depth 2 (64 to 106), 52 at
  depth 0 (107 to 158) and 41 at depth 1 (159 to 199): 92 at depth 0, 41 at depth 1, 67 at 2 or more, 108 at 1 or more.
  A factual loss at index 40 to 63 is at depth 4, so it counts at "2 or more" only when 4 is folded into 2.
Its render hashes give every task a distinct text per cell, except that pointers + minified sends the anchor's text on
the llm-style request tasks from index 171 on (129 tasks), so the two cells' texts differ on 171 llm-style tasks. Its
candidate p95 counts are inline-stub's counts of the case's tokens.

VERDICT_TOKENS are stage 2a's counts per task operation (operation_row_grid.build_operation_rows): pointers + minified
(270) is the lowest-cost policy cell and the anchor (400) the lowest-cost serialisation cell, with yaml (410) and
unquoted (420) more than 2 percent above it, so with no clearly better cell the default is pointers + minified, a tested
cell cheaper than the anchor. Pretty costs 900 and yaml, the cheapest of the three candidates under every policy, 410.

Stage 2a's tables are a stage_2a_tables.Stage2aTables of typed rows, each row holding the columns the verdict reads
(write_stage_2a_tables writes them as stage 2a's files, each with tsv.format_tsv(Row._fields, rows)). Their figures:
- cells: the o200k_base p95 at the case's tokens, 700 for a policy outside them; coverage 0 under pointers, 1
  elsewhere, except budgeted-1k + minified: 0.6420 on W-GURU and 0.5710 on W-BIG.
- excluded: 17 deref-control library failures, all on W-BIG, each its own operation, 7 of them on stripe_spec3.json;
  4 deref-control and 2 inline-stub renders over the node cap, on W-GURU.
- reachability, judged on minified: W-GURU budgeted-1k 0.8125 (39 of 48), pointers 0.2500 (12 of 48), deref-control
  35 of 35 with 13 renders with no text; W-BIG 16 pointers, all visible except under pointers (4 of 16). No render is
  over the line unless a case gives the counts per (workload, policy).
- shares: the x- share 0.1370 on W-BIG and 0.2180 on W-GURU.
- fields: no rows unless a case gives them (the verdict reads them only for a budgeted-1k convergence cell on another
  serialisation).
- sixth_cell: the plan and the rows both name yaml, over all 524 task operations.
The ceiling record holds an estimate of 3,650 seconds and a ceiling of 73 minutes (120 percent of 60.8 minutes,
rounded up), having timed every step stage 2a runs.

Stage 2a's per-document p95 rows (Inputs.documents) are given only when a case names them: build_documents gives
deref-control and inline-stub on pretty for stripe_spec3.json and github_api.github.com.json. Stripe's deref-control
p95 is the case's, over 580 operations with the same 7 library failures the excluded table holds; its inline-stub p95
is 9,137. GitHub's deref-control p95, 41,250, is above 16,000 in every case, so only Stripe's decides hypothesis 1.

The text readers find what the verdict states, not where: flatten_text joins its words on single spaces, is_near finds
two patterns within a span of each other, read_numbers reads its numbers (a number inside a name such as gpt-oss-20b or
budgeted-1k is not one; 16,001 is one number), has_number finds a number within a tolerance, has_rate finds a rate
given in percent as a percentage or a fraction, read_section gives the text under one of the verdict's headings (the
one section reader: "## " unless a level is given), read_table_cells gives the cells of its markdown table rows, and
find_judgements reads the judgement words on the items of the "## Pre-registered hypotheses" section that name a
hypothesis. An item is a heading, a list item, a table row or a paragraph.
"""

import hashlib
import re

from decision_stub import (
    ANCHOR,
    BUDGETED,
    POINTERS,
    PRETTY,
    SERIALISATIONS,
    SIXTH,
    UNQUOTED,
    build_graded_rows,
    build_plan,
    build_status,
)

from p2_assembly.ceiling import LIST_COST_STEP, LIST_INDEX_STEP, CeilingRecord
from p2_assembly.decision import decide
from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.stage_2a_tables import (
    CELLS,
    EXCLUDED,
    FIELDS,
    REACHABILITY,
    SHARES,
    SIXTH_CELL,
    CellRow,
    DocumentP95,
    Excluded,
    FieldRow,
    ReachabilityRow,
    ShareRow,
    SixthCellRow,
    Stage2aTables,
)
from p2_assembly.stage_2b import CONVERGENCE_STAGE, SIX_CELL_STAGE
from p2_assembly.stage_limits import STAGE_2A_MAXIMUM_MINUTES
from p2_assembly.tsv import format_tsv
from p2_assembly.verdict import Inputs

VERDICT_CELLS = (ANCHOR, POINTERS, BUDGETED, PRETTY, UNQUOTED, SIXTH)
REQUEST_DEPTHS = [1] * 163 + [2] * 82 + [3] * 36 + [5] * 19
FACTUAL_DEPTHS = [0] * 40 + [4] * 24 + [2] * 43 + [0] * 52 + [1] * 41
SHARED_TEXT_FROM = 171
CANDIDATES = ("ts-like", "yaml", "flat-paths")

VERDICT_TOKENS = {
    "inline-stub": {"pretty": 900, "minified": 400, "unquoted": 420, "ts-like": 455, "yaml": 410, "flat-paths": 617},
    "pointers": {"pretty": 610, "minified": 270, "unquoted": 280, "ts-like": 301, "yaml": 275, "flat-paths": 433},
    "budgeted-1k": {"pretty": 990, "minified": 812, "unquoted": 830, "ts-like": 845, "yaml": 820, "flat-paths": 950},
}

WORKLOADS = ("w-big", "w-guru")
STAGE_POLICIES = ("deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k")
OTHER_POLICY_TOKENS = 700
COVERAGE = {("w-guru", "budgeted-1k", "minified"): 0.642, ("w-big", "budgeted-1k", "minified"): 0.571}
EXCLUDED_IN_CELLS = {("w-big", "deref-control"): 17, ("w-guru", "deref-control"): 4, ("w-guru", "inline-stub"): 2}
LIBRARY_ERROR = "PointerToNowhere: '/components/schemas/Item~1Variant' does not exist in the document"
# (workload, policy): (pointers judged, visible, renders with no text)
REACHABILITY_FIGURES = {
    ("w-guru", "budgeted-1k"): (48, 39, 0),
    ("w-guru", "pointers"): (48, 12, 0),
    ("w-guru", "deref-control"): (35, 35, 13),
    ("w-big", "pointers"): (16, 4, 0),
}
# workload: (operations, x- share, share of operations where both inlining rules give identical text, x- share renders
# over the node cap)
SHARE_FIGURES = {"w-big": (212, 0.137, 0.915, 0), "w-guru": (96, 0.218, 0.802, 2)}
STRIPE = "stripe_spec3.json"
GITHUB = "github_api.github.com.json"
STRIPE_LIBRARY_FAILURES = 7
OTHER_LIBRARY_FAILURES = 10
STRIPE_INLINE_STUB_P95 = 9137
# (document, policy): (operations, library failures, renders over the node cap, p95), Stripe's deref-control p95 aside.
DOCUMENT_ROWS = {
    (STRIPE, "inline-stub"): (587, 0, 0, STRIPE_INLINE_STUB_P95),
    (GITHUB, "deref-control"): (900, 0, 0, 41250),
    (GITHUB, "inline-stub"): (900, 0, 0, 12480),
}
TASK_OPERATIONS = 524

CEILING_STEPS = ("tables", "field-reachability", LIST_INDEX_STEP, LIST_COST_STEP)
CEILING = CeilingRecord(
    estimate_seconds=3650.0,
    ceiling_minutes=73,
    steps=CEILING_STEPS,
    sample={step: {"w-guru-kennel.yaml": ["POST /llm/000"]} for step in CEILING_STEPS},
    commit="9c1e5d7a3b2f4e6d8c0a1b3d5f7e9a2c4b6d8f0e",
    maximum_minutes=STAGE_2A_MAXIMUM_MINUTES,
    step_seconds=dict(zip(CEILING_STEPS, (1000.0, 1000.0, 650.0, 1000.0), strict=True)),
)

HYPOTHESES = "Pre-registered hypotheses"
JUDGEMENTS = ("supported", "unresolved")
ITEM_START = re.compile(r"\s*(#|[-*|]|\d+[.)])")


def hash_renders(plan):
    """Each task's render hash per cell of the plan, {task id: {cell label: sha256}}: distinct per cell, except
    pointers + minified, which sends the anchor's text on the llm-style tasks from SHARED_TEXT_FROM on."""
    llm = [task for task in plan.request_tasks if task.style == "llm"]
    shared = {derive_task_id(task) for task in llm[SHARED_TEXT_FROM:]}
    hashes = {}
    for task in [*plan.request_tasks, *plan.factual_tasks]:
        task_id = derive_task_id(task)
        hashes[task_id] = {
            cell.label: hashlib.sha256(
                f"{task_id} {(ANCHOR if cell == POINTERS and task_id in shared else cell).label}".encode()
            ).hexdigest()
            for cell in plan.cells
        }
    return hashes


def build_verdict_plan(tokens):
    """The verdict plan, its candidate p95 counts inline-stub's counts in tokens."""
    shape = {
        "request_depths": REQUEST_DEPTHS,
        "factual_depths": FACTUAL_DEPTHS,
        "p95_tokens": {name: float(tokens["inline-stub"][name]) for name in CANDIDATES},
    }
    unhashed = build_plan(VERDICT_CELLS, "yaml", **shape)
    return build_plan(VERDICT_CELLS, "yaml", render_hashes=hash_renders(unhashed), **shape)


VERDICT_PLAN = build_verdict_plan(VERDICT_TOKENS)


def build_cell_rows(tokens):
    """Stage 2a's cells table at the counts given, every policy and serialisation on both workloads."""
    return [
        CellRow(
            workload=workload,
            policy=policy,
            serialisation=serialisation,
            operations=40,
            excluded=EXCLUDED_IN_CELLS.get((workload, policy), 0),
            p95_o200k_base=float(tokens.get(policy, {}).get(serialisation, OTHER_POLICY_TOKENS)),
            coverage_mean=COVERAGE.get((workload, policy, serialisation), 0.0 if policy == "pointers" else 1.0),
            coverage_operations=40,
        )
        for workload in WORKLOADS
        for policy in STAGE_POLICIES
        for serialisation in SERIALISATIONS
    ]


def build_excluded_rows():
    """Stage 2a's excluded table: 17 deref-control library failures on W-BIG (7 on Stripe, one per operation, and one
    on each of 10 other documents), and 4 deref-control and 2 inline-stub renders over the node cap on W-GURU."""
    failures = [
        ("w-big", STRIPE, index, "deref-control", "library failure", LIBRARY_ERROR)
        for index in range(STRIPE_LIBRARY_FAILURES)
    ] + [
        ("w-big", f"w-big-api-{index:02d}.json", 0, "deref-control", "library failure", LIBRARY_ERROR)
        for index in range(OTHER_LIBRARY_FAILURES)
    ]
    over_cap = [
        ("w-guru", f"w-guru-fan-{index}.json", 0, policy, "over the node cap", "")
        for index, policy in enumerate(["deref-control"] * 4 + ["inline-stub"] * 2)
    ]
    return [
        Excluded(
            workload=workload,
            document=document,
            operation=f"{document}#/paths/~1items~1{index}/get",
            policy=policy,
            reason=reason,
            error=error,
        )
        for workload, document, index, policy, reason, error in [*failures, *over_cap]
    ]


def build_reachability_rows(over_the_line=None):
    """Stage 2a's reachability table: one row per workload and policy, judged on minified, with the renders over the
    line that over_the_line gives for a (workload, policy), none for the rest."""
    over_the_line = over_the_line or {}
    counts = [
        (workload, policy, *REACHABILITY_FIGURES.get((workload, policy), (judged, judged, 0)))
        for workload, judged in (("w-big", 16), ("w-guru", 48))
        for policy in STAGE_POLICIES
    ]
    return [
        ReachabilityRow(
            workload=workload,
            policy=policy,
            pointers=pointers,
            visible=visible,
            visible_share=visible / pointers,
            no_text=no_text,
            over_the_line=over_the_line.get((workload, policy), 0),
        )
        for workload, policy, pointers, visible, no_text in counts
    ]


def build_tables(tokens, over_the_line=None, fields=()):
    """Stage 2a's six tables as typed rows, the cells table at the counts given, the reachability table's renders over
    the line per (workload, policy) as over_the_line gives them and the fields table holding the rows given."""
    return Stage2aTables(
        cells=build_cell_rows(tokens),
        shares=[
            ShareRow(
                workload=workload,
                operations=operations,
                extension_share_over_cap=over_cap,
                extension_token_share=share,
                once_per_operation_equals_cycles_only_share=identical,
            )
            for workload, (operations, share, identical, over_cap) in SHARE_FIGURES.items()
        ],
        excluded=build_excluded_rows(),
        fields=list(fields),
        reachability=build_reachability_rows(over_the_line),
        sixth_cell=[
            SixthCellRow(
                rows_sixth="yaml",
                plan_sixth="yaml",
                check="same",
                task_operations_measured=TASK_OPERATIONS,
                task_operations_in_plan=TASK_OPERATIONS,
                stop="",
            )
        ],
    )


# Each table's file and typed row, by its field of Stage2aTables.
TABLE_FILES = {
    "cells": (CELLS, CellRow),
    "shares": (SHARES, ShareRow),
    "excluded": (EXCLUDED, Excluded),
    "fields": (FIELDS, FieldRow),
    "reachability": (REACHABILITY, ReachabilityRow),
    "sixth_cell": (SIXTH_CELL, SixthCellRow),
}


def write_stage_2a_tables(directory, tables):
    """Stage 2a's six tables written into directory as stage 2a writes them: each table to its file, with
    tsv.format_tsv(Row._fields, rows)."""
    for name, (file_name, row) in TABLE_FILES.items():
        (directory / file_name).write_text(format_tsv(row._fields, getattr(tables, name)), encoding="utf-8")
    return directory


def build_documents(stripe_deref_control_p95, leave_out=()):
    """Stage 2a's per-document p95 rows on pretty: deref-control and inline-stub for Stripe and GitHub, Stripe's
    deref-control p95 the one given, with the (document, policy) rows in leave_out left out."""
    counts = {(STRIPE, "deref-control"): (580, STRIPE_LIBRARY_FAILURES, 0, stripe_deref_control_p95), **DOCUMENT_ROWS}
    return [
        DocumentP95(
            document=document,
            policy=policy,
            operations=operations,
            library_failures=library_failures,
            over_cap=over_cap,
            p95_o200k_base=float(p95),
            median_o200k_base=float(p95) / 2,
            max_o200k_base=float(p95) * 2,
            sendable_share=0.75,
            over_the_line_share=0.125,
        )
        for (document, policy), (operations, library_failures, over_cap, p95) in counts.items()
        if (document, policy) not in leave_out
    ]


def build_inputs(
    kinds,
    rows_of,
    effects,
    plan=VERDICT_PLAN,
    tokens=VERDICT_TOKENS,
    changes=None,
    repeats=False,
    identical=(),
    documents=None,
    state="complete",
    reason="",
    convergence=None,
    over_the_line=None,
    fields=(),
):
    """The verdict's inputs for a six-cell run over the plan in the state given: graded rows with the effects given
    (and an A/A repeat per anchor row with repeats), then, when a convergence cell is given, its rows on every task and
    model with a status at the convergence stage; stage 2a's rows of the task operations at tokens with changes made
    (rows_of is operation_row_grid.build_operation_rows), the Decision decide makes of them, stage 2a's tables at
    tokens (their reachability rows holding the renders over the line per (workload, policy) that over_the_line gives,
    their fields table the FieldRows given), the ceiling record, the identical-text task ids given and the per-document
    p95 rows given."""
    graded = build_graded_rows(plan, kinds, plan.cells, effects, repeats)
    graded += build_graded_rows(plan, kinds, [convergence], {}) if convergence is not None else []
    measured = rows_of(plan, tokens, changes)
    stage = CONVERGENCE_STAGE if convergence is not None else SIX_CELL_STAGE
    status = build_status(state, stage, reason, plan)
    return Inputs(
        plan=plan,
        status=status,
        graded=graded,
        decision=decide(graded, plan, measured, status),
        operation_rows=measured,
        tables=build_tables(tokens, over_the_line, fields),
        ceiling=CEILING,
        identical_text=frozenset(identical),
        documents=documents,
    )


def flatten_text(verdict):
    """The verdict's words joined by single spaces, so a statement wrapped over lines reads as one."""
    return " ".join(verdict.split())


def is_near(verdict, first, second, span):
    """Whether the patterns first and second occur within span characters of each other, in either order, in the
    flattened verdict, ignoring case."""
    pattern = rf"(?:{first}).{{0,{span}}}(?:{second})|(?:{second}).{{0,{span}}}(?:{first})"
    return re.search(pattern, flatten_text(verdict), re.IGNORECASE) is not None


def match_count(count):
    """A pattern for the whole number count, not part of a decimal or a name."""
    return rf"(?<![\w.]){count}(?!\w|\.\d)"


def read_numbers(text):
    """The numbers in text, as floats; a number that is part of a name (gpt-oss-20b, budgeted-1k, p95) is not one, and
    a number written with thousands separators (16,001) is one number."""
    found = re.findall(r"(?<![\w.,])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\w|\.\d|,\d)", text)
    return [float(number.replace(",", "")) for number in found]


def has_number(text, value, tolerance):
    """Whether text holds a number within tolerance of value."""
    return any(abs(number - value) <= tolerance for number in read_numbers(text))


def has_rate(text, percent):
    """Whether text holds the rate given in percent, written as a percentage (within 0.06 points) or as a fraction
    (within 0.0006)."""
    return has_number(text, percent, 0.06) or has_number(text, percent / 100, 0.0006)


def read_section(text, heading, level=2):
    """The text under the "<level #s> <heading>" line, up to the next heading of the same or a higher level; empty when
    the text has no such heading. The one section reader: a subsection is read from its section's text."""
    lines = text.splitlines()
    marker = f"{'#' * level} {heading}".lower()
    starts = [index for index, line in enumerate(lines) if line.strip().lower() == marker]
    if not starts:
        return ""
    end = next(
        (index for index in range(starts[0] + 1, len(lines)) if re.match(rf"#{{1,{level}}} ", lines[index])),
        len(lines),
    )
    return "\n".join(lines[starts[0] + 1 : end])


def read_table_cells(text):
    """The cells of each markdown table row in text (a line starting with "|"), stripped and lower-cased; the
    separator rows are left out."""
    rows = [line.strip().strip("|").split("|") for line in text.splitlines() if line.strip().startswith("|")]
    cells = [[cell.strip().lower() for cell in row] for row in rows]
    return [row for row in cells if not all(re.fullmatch(r":?-+:?", cell) for cell in row)]


def read_items(lines):
    """The lines grouped into items: a heading, a list item or a table row starts one, a blank line ends one, and any
    other line continues the item before it."""
    items = []
    current = []
    for line in lines:
        if not line.strip() or ITEM_START.match(line):
            items += [" ".join(current)] if current else []
            current = [line.strip()] if line.strip() else []
        else:
            current.append(line.strip())
    return items + ([" ".join(current)] if current else [])


def read_hypothesis_items(verdict):
    """The items of the verdict's "## Pre-registered hypotheses" section."""
    return read_items(read_section(verdict, HYPOTHESES).splitlines())


def join_hypothesis_items(verdict, include):
    """The hypotheses section's items that match include, ignoring case, joined by single spaces."""
    return " ".join(item for item in read_hypothesis_items(verdict) if re.search(include, item, re.IGNORECASE))


def find_judgements(verdict, include, exclude=None, words=JUDGEMENTS):
    """The judgement words found on the hypotheses section's items that match include and not exclude, ignoring
    case."""
    return {
        word
        for item in read_hypothesis_items(verdict)
        if re.search(include, item, re.IGNORECASE) and not (exclude and re.search(exclude, item, re.IGNORECASE))
        for word in re.findall(rf"\b(?:{'|'.join(words)})\b", item.lower())
    }
