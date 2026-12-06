"""Writes the final comparison's written results from the rows the sweep and the slice stored: the full report, its
accuracy-against-tokens scatter, the README headline (a grouped bar chart and the table beneath it, each linking to the
report) and the experiment's summary page beside the earlier experiments' pages.

    uv run python -m jsonrag_eval.report_write RECORDS CHOICES SWEEP_ROWS SLICE_ROWS OUTPUT \\
        [--bonus-rows F] [--out-of-the-box F] [--changes F] [--readme README.md] [--summary-dir docs/experiments]

SWEEP_ROWS and SLICE_ROWS are the held-out runs' `rows.jsonl`; a tuning row is refused, since a figure of the final
comparison rests on the held-out set only. OUTPUT receives `report.md`, `scatter.svg` and `headline.svg`. `--readme` puts the
headline between the markers of its block (appending the block when the file has none); `--summary-dir` receives
`final-comparison.md` and its row in that directory's index. The README chart and the summary page are drawn from the
report's own figures, so each equals the report's.

Run it only at the attended run, over the recorded rows (spec Addendum 1, Behaviour 2).
"""

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import TypeAdapter

from jsonrag.contracts import Frozen
from jsonrag_eval.question_sets import KINDS, UNSEEN, QuestionRecords
from jsonrag_eval.report_charts import (
    ARM_LABELS,
    bar_chart,
    pct,
    scatter,
)
from jsonrag_eval.report_pages import (
    LossCounts,
    add_index_row,
    apply_block,
    headline_header,
    headline_rows,
    readme_block,
    relative,
    summary_page,
    table,
)
from jsonrag_eval.report_tables import (
    NO_FIT,
    Headline,
    agreements,
    disagreements,
    headline,
    judge_rate,
    kind_cells,
    losses,
    mean_over_models,
    retrieval_losses,
    scatter_points,
    structure_rows,
    tally,
    token_costs,
    tokens_per_answer,
)
from jsonrag_eval.slice_arms import ARMS
from jsonrag_eval.slice_run import FORMATS, read_stored
from jsonrag_eval.slice_run import Row as SliceRow
from jsonrag_eval.sweep import Row as SweepRow
from jsonrag_eval.sweep_choice import CHOICE_BUDGET, Choices, tabulate, write_table
from jsonrag_eval.sweep_run import read_records, read_rows
from jsonrag_eval.unseen_formats import OutOfTheBox

REPORT = "report.md"
HEADLINE_SVG = "headline.svg"
SCATTER_SVG = "scatter.svg"
SUMMARY = "final-comparison.md"


class Change(Frozen):
    """One change made to the arms, measures or questions after the first data arrived."""

    when: str
    change: str
    reason: str


def _outcome_rows(rows: Sequence[SliceRow], keys: Callable[[SliceRow], tuple]) -> list[list[object]]:
    """One line per key: the questions, each outcome segment, the script right rate, the judge's, and the whole-document
    arm's rate over the questions that fit."""
    groups: dict[tuple, list[SliceRow]] = {}
    for row in rows:
        groups.setdefault(keys(row), []).append(row)
    lines = []
    for key, found in sorted(groups.items(), key=lambda item: _order(item[0])):
        counts = tally(found)
        fits = pct(counts.rate_over_fit) if "whole-document" in key else "-"
        lines.append([*key, *counts, counts.total, pct(counts.rate), pct(judge_rate(found)), fits])
    return lines


def _order(key: tuple) -> tuple:
    return tuple(
        FORMATS.index(part)
        if part in FORMATS
        else KINDS.index(part)
        if part in KINDS
        else ARMS.index(part)
        if part in ARMS
        else 0
        for part in key
    ) + tuple(str(part) for part in key)


OUTCOME_HEADER = [
    "right",
    "wrong",
    "ran out of window",
    NO_FIT,
    "not built",
    "questions",
    "right rate",
    "judge right rate",
    "right rate over questions that fit",
]


def _headline_section(rows: Sequence[SliceRow], result: Headline) -> list[str]:
    matters = len({row.question for row in structure_rows(rows)})
    lines = [
        "## Headline",
        "",
        (
            f"The cases where structure matters: every question on a document too large for the whole-document window, or of the "
            f"deep-fact, counting-and-listing or absent-or-null kind ({matters} questions). Each figure is the script grade, "
            "averaged over the two answering models, for full jsonrag (the context-plus-tools arm), the best standard pipeline "
            "and the jq agent; tokens per answer are the prompt and reply tokens of the answering calls."
        ),
        "",
    ]
    if result.bars:
        lines += table(headline_header(), headline_rows(result))
        lines += [f"![Right-answer rate where structure matters]({HEADLINE_SVG})", ""]
    lines += ["### Left off the README chart", ""]
    lines += (
        [f"- {each.format}: {each.reason}" for each in result.left_off] + [""]
        if result.left_off
        else ["Every format with rows is on the chart: full jsonrag beat both other arms on each.", ""]
    )
    return lines


def _tables_section(rows: Sequence[SliceRow], sweep_rows: Sequence[SweepRow], choices: Choices) -> list[str]:
    lines = ["## Full tables", "", "### End to end, by format, question kind, arm and model", ""]
    lines += table(
        ["format", "kind", "arm", "model", *OUTCOME_HEADER],
        _outcome_rows(rows, lambda r: (r.format, r.kind, r.arm, r.model)),
    )
    lines += ["### Retrieval sweep, by format, rung and setting (every-field score and fraction)", ""]
    lines += [write_table(tabulate(sweep_rows, choices))]
    lines += ["### Retrieval sweep, by format, question kind, rung and setting (every-field score and fraction)", ""]
    lines += table(
        ["format", "kind", "rung", "chunker", "size", "ranking", "budget", "k", "questions", "every field", "fraction"],
        [
            [
                c.format,
                c.kind,
                c.rung,
                c.chunker or "-",
                c.size or "-",
                c.ranking,
                c.budget,
                c.k or "-",
                c.questions,
                f"{c.every_field:.3f}",
                f"{c.fraction:.3f}",
            ]
            for c in kind_cells(sweep_rows)
        ],
    )
    return lines


def _loss_sections(rows: Sequence[SliceRow], sweep_rows: Sequence[SweepRow], records: QuestionRecords) -> list[str]:
    lines = [
        "## Where we lose",
        "",
        "### End to end",
        "",
        (
            "Every format by question kind by model where a standard pipeline, the jq agent or the whole document matched or beat "
            "full jsonrag (context plus tools) under the script grade, with the judge grade beside it. The whole-document arm is "
            "compared over the questions that fit its window."
        ),
        "",
    ]
    found = losses(rows)
    lines += (
        table(
            [
                "format",
                "kind",
                "model",
                "rival",
                "questions",
                "full jsonrag",
                "rival",
                "rival over",
                "judge: full jsonrag",
                "judge: rival",
            ],
            [
                [
                    l.format,
                    l.kind,
                    l.model,
                    ARM_LABELS[l.rival],
                    l.questions,
                    pct(l.jsonrag),
                    pct(l.rival_rate),
                    l.of,
                    pct(l.judge_jsonrag),
                    pct(l.judge_rival),
                ]
                for l in found
            ],
        )
        if found
        else ["No rival matched or beat full jsonrag in any cell.", ""]
    )
    lines += [
        "### Retrieval sweep",
        "",
        (
            "Every format (W-GURU, W-SOC and W-REST apart within OpenAPI small) by question kind, budget and ranking where any "
            "standard pipeline setting (chunker, size, top-k) or any recipe pipeline setting matched or beat full jsonrag on the "
            "every-field score, full jsonrag read under the same ranking and budget. Each line names the best rival setting."
        ),
        "",
    ]
    cells = retrieval_losses(sweep_rows, records)
    lines += (
        table(
            [
                "group",
                "kind",
                "budget",
                "ranking",
                "rival rung",
                "chunker",
                "size",
                "k",
                "questions",
                "full jsonrag",
                "rival",
            ],
            [
                [
                    c.group,
                    c.kind,
                    c.budget,
                    c.ranking,
                    c.rung,
                    c.chunker or "-",
                    c.size or "-",
                    c.k or "-",
                    c.questions,
                    pct(c.jsonrag),
                    pct(c.rival_rate),
                ]
                for c in cells
            ],
        )
        if cells
        else ["Neither matched nor beat full jsonrag in any cell.", ""]
    )
    return lines


def _points_section(rows: Sequence[SliceRow]) -> list[str]:
    points = scatter_points(rows)
    lines = ["## Accuracy against tokens", "", f"![Right-answer rate against tokens per answer]({SCATTER_SVG})", ""]
    return lines + table(
        ["format", "arm", "right rate", "tokens per answer"],
        [[p.format, ARM_LABELS[p.arm], pct(p.rate), f"{p.tokens:.0f}"] for p in points],
    )


def _cost_section(rows: Sequence[SliceRow], records: QuestionRecords) -> list[str]:
    costs = token_costs(rows, records)
    lines = [
        "## Cost of pasting a document that does not fit",
        "",
        f"Tokens one question costs when its document is pasted whole, counted with no call, for each document that {NO_FIT}.",
        "",
    ]
    return lines + (
        table(
            ["document", "questions", "tokens per question"],
            [[c.document, c.questions, f"{c.tokens:,}"] for c in costs],
        )
        if costs
        else ["No document was too large for the window.", ""]
    )


def _bonus_section(bonus: Sequence[SliceRow] | None) -> list[str]:
    lines = ["## Stripe bonus", "", "Set apart: not part of any headline or table above."]
    if not bonus:
        return lines + ["", "The bonus run has no rows.", ""]
    counts = tally(bonus)
    return (
        lines
        + [""]
        + table(
            [*OUTCOME_HEADER, "tokens per answer"],
            [
                [
                    *counts,
                    counts.total,
                    pct(counts.rate),
                    pct(judge_rate(bonus)),
                    pct(counts.rate_over_fit),
                    f"{tokens_per_answer(bonus):.0f}",
                ]
            ],
        )
    )


def _unseen_section(
    rows: Sequence[SliceRow], sweep_rows: Sequence[SweepRow], choices: Choices, results: Sequence[OutOfTheBox]
) -> list[str]:
    cells = tabulate(sweep_rows, choices)
    lines = [
        "## Out of the box",
        "",
        "GeoJSON and Azure ARM templates, mapped by the derive command with no hand edit, tuned on nothing.",
        "",
    ]
    for fmt in UNSEEN:
        lines += [f"### {fmt}", ""]
        outcome = next((r for r in results if r.format == fmt), None)
        if outcome is None:
            lines += ["No derive-and-build result was given.", ""]
        elif outcome.is_success:
            lines += [f"Derive and build: built on {len(outcome.documents)} documents.", ""]
        else:
            lines += [f"Derive and build: failed at {outcome.stage}: {outcome.message}", ""]
        found = [r for r in rows if r.format == fmt]
        lines += table(
            ["arm", "model rates averaged", "tokens per answer", "questions"],
            [
                [
                    ARM_LABELS[arm],
                    pct(mean_over_models(each)),
                    f"{tokens_per_answer(each):.0f}",
                    len({r.question for r in each}),
                ]
                for arm in ARMS
                if (each := [r for r in found if r.arm == arm])
            ],
        )
        notes = sorted({r.note for r in found if r.note})
        lines += [f"- not built: {note}" for note in notes] + ([""] if notes else [])
        shown = [
            c
            for c in cells
            if c.format == fmt
            and c.budget == CHOICE_BUDGET
            and (c.is_chosen or (c.rung != "standard" and c.ranking == "hybrid"))
        ]
        lines += ["Retrieval at the end-to-end budget:", ""] + [write_table(shown)]
    return lines


def _agreement_section(rows: Sequence[SliceRow]) -> list[str]:
    lines = ["## Script grade against judge grade", ""]
    lines += table(
        ["format", "replies graded", "agreed", "agreement rate"],
        [[a.format, a.graded, a.agreed, pct(a.agreed / a.graded)] for a in agreements(rows)],
    )
    lines += ["### Every reply the two grades differ on", ""]
    found = disagreements(rows)
    return lines + (
        table(
            ["format", "question", "arm", "model", "script grade", "judge grade", "reply"],
            [
                [
                    r.format,
                    r.question,
                    ARM_LABELS[r.arm],
                    r.model,
                    r.script_grade,
                    r.judge_grade,
                    " ".join((r.reply or "").split()),
                ]
                for r in found
            ],
        )
        if found
        else ["The two grades agree on every reply.", ""]
    )


def _changes_section(changes: Sequence[Change]) -> list[str]:
    lines = ["## Changes after the first data arrived", ""]
    return lines + (
        table(["when", "change", "reason"], [[c.when, c.change, c.reason] for c in changes])
        if changes
        else ["None recorded.", ""]
    )


def require_held_out(rows: Sequence[SliceRow | SweepRow]) -> None:
    for row in rows:
        if row.split != "held_out":
            raise ValueError(f"row of {row.question} is a {row.split} row: the report reads the held-out run only")


def write_report(
    records: QuestionRecords,
    choices: Choices,
    sweep_rows: Sequence[SweepRow],
    rows: Sequence[SliceRow],
    bonus: Sequence[SliceRow] | None = None,
    results: Sequence[OutOfTheBox] = (),
    changes: Sequence[Change] = (),
) -> str:
    """The full report, as markdown. ValueError for a tuning row, which no figure of it may rest on."""
    require_held_out(sweep_rows)
    require_held_out(rows)
    sections = [
        ["# The final comparison: jsonrag against standard retrieval", ""],
        _headline_section(rows, headline(rows)),
        _tables_section(rows, sweep_rows, choices),
        _loss_sections(rows, sweep_rows, records),
        _points_section(rows),
        _cost_section(rows, records),
        _bonus_section(bonus),
        _unseen_section(rows, sweep_rows, choices, results),
        _agreement_section(rows),
        _changes_section(changes),
    ]
    return "\n".join(line for section in sections for line in section)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.report_write")
    parser.add_argument("records", type=Path)
    parser.add_argument("choices", type=Path)
    parser.add_argument("sweep_rows", type=Path, help="the held-out retrieval sweep's rows.jsonl")
    parser.add_argument("slice_rows", type=Path, help="the held-out end-to-end slice's rows.jsonl")
    parser.add_argument("output", type=Path, help="the directory that receives the report and its figures")
    parser.add_argument("--bonus-rows", type=Path, help="the Stripe bonus run's rows.jsonl")
    parser.add_argument("--out-of-the-box", type=Path, help="the unseen_formats setup's JSON")
    parser.add_argument("--changes", type=Path, help="a JSON list of {when, change, reason}")
    parser.add_argument("--readme", type=Path, help="the README that receives the headline block")
    parser.add_argument("--summary-dir", type=Path, help="the experiments directory that receives the summary page")
    arguments = parser.parse_args(argv)
    records = read_records(arguments.records)
    choices = Choices.model_validate_json(arguments.choices.read_text(encoding="utf-8"))
    sweep_rows, rows = read_rows(arguments.sweep_rows), read_stored(arguments.slice_rows)
    bonus = read_stored(arguments.bonus_rows) if arguments.bonus_rows else None
    results = (
        TypeAdapter(tuple[OutOfTheBox, ...]).validate_json(arguments.out_of_the_box.read_text(encoding="utf-8"))
        if arguments.out_of_the_box
        else ()
    )
    changes = (
        TypeAdapter(tuple[Change, ...]).validate_json(arguments.changes.read_text(encoding="utf-8"))
        if arguments.changes
        else ()
    )
    report = write_report(records, choices, sweep_rows, rows, bonus, results, changes)
    result = headline(rows)
    arguments.output.mkdir(parents=True, exist_ok=True)
    report_path = arguments.output / REPORT
    report_path.write_text(report, encoding="utf-8")
    (arguments.output / SCATTER_SVG).write_text(scatter(scatter_points(rows)), encoding="utf-8")
    if result.bars:
        (arguments.output / HEADLINE_SVG).write_text(bar_chart(result), encoding="utf-8")
    if arguments.readme:
        start = arguments.readme.parent
        block = readme_block(result, relative(report_path, start), relative(arguments.output / HEADLINE_SVG, start))
        arguments.readme.write_text(apply_block(arguments.readme.read_text(encoding="utf-8"), block), encoding="utf-8")
    if arguments.summary_dir:
        graded = agreements(rows)
        total = sum(a.graded for a in graded)
        page = summary_page(
            result,
            relative(report_path, arguments.summary_dir),
            LossCounts(end_to_end=len(losses(rows)), retrieval=len(retrieval_losses(sweep_rows, records))),
            sum(a.agreed for a in graded) / total if total else None,
        )
        (arguments.summary_dir / SUMMARY).write_text(page, encoding="utf-8")
        index = arguments.summary_dir / "README.md"
        index.write_text(add_index_row(index.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"wrote {report_path}")


if __name__ == "__main__":
    main()
