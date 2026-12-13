"""Writes run 1's report from its stored rows, and the README headline and summary page only when run 1 wins.

    uv run python -m jsonrag_eval.rerun_report TUNE HELD_OUT_SWEEP RUN OUTPUT --findings LINK \\
        [--card-check F] [--changes F] [--readme README.md] [--summary-dir docs/experiments]

TUNE is `rerun_run tune`'s directory, HELD_OUT_SWEEP the directory `sweep-held-out` wrote, RUN the paid run's directory
(its `held-out`, `dry-run` and `bonus` stages and `check-2.json`). Every figure is given on all questions, on run 0's drawn
questions and on the questions run 0 never drew; a document the product refused to build is its own segment. Run 1 wins
when jsonrag tuned with tools beats standard tuned, by the script grade averaged over the two models, on at least 3 of the
6 formats; only then are the README block and the summary page written, charting exactly those formats. A summary page that
is already there is kept, since it is finished by hand.
"""

import argparse
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from pydantic import TypeAdapter

from jsonrag_eval import report_pages
from jsonrag_eval.query_card_check import QueryCardCheck
from jsonrag_eval.question_sets import KINDS
from jsonrag_eval.report_charts import ARM_LABELS, bar_chart, pct
from jsonrag_eval.report_pages import add_index_row, apply_block, headline_header, headline_rows, relative, table
from jsonrag_eval.report_tables import (
    NO_FIT,
    Bar,
    Headline,
    LeftOff,
    agreements,
    disagreements,
    judge_rate,
    losses,
    mean_over_models,
    scatter_points,
    tally,
    tokens_per_answer,
)
from jsonrag_eval.report_write import Change
from jsonrag_eval.rerun_columns import COLUMNS, JSONRAG_COLUMNS
from jsonrag_eval.rerun_run import Bonus, KeyFix
from jsonrag_eval.rerun_sweep import NEVER_DRAWN, RUN_ZERO, SUBSETS, Check, Recall, Subset
from jsonrag_eval.slice_arms import Arm
from jsonrag_eval.slice_run import FORMATS, Draw, Row, read_stored
from jsonrag_eval.sweep_embedding import ODBL

REPORT = "report.md"
HEADLINE_SVG = "headline.svg"
SUMMARY = "final-comparison.md"
HEADLINE_ARMS: tuple[Arm, ...] = ("jsonrag-tuned-tools", "standard-tuned", "standard-default")
RIVALS: tuple[Arm, ...] = ("standard-tuned", "standard-default", "jq-agent", "whole-document")
WINS_NEEDED = 3
TITLE = "Right-answer rate by format (script grade, mean of two models)"
REFUSED = "refused build"
JQ_NOTE = (
    "The jq agent is a reference point, not a like-for-like rival. It works in a terminal-style setup: a copy of the whole "
    "document sits on the machine, and the model runs jq and grep over it and reads its lines. Many deployed agents, a chat "
    "assistant or an MCP client among them, have neither a shell nor the file. Its figures stay in every table below."
)


def split_three(rows: Sequence[Row], run_zero: set[str]) -> list[tuple[Subset, list[Row]]]:
    """All questions, run 0's drawn ones and the never-drawn ones: the last two partition the first."""
    drawn = [r for r in rows if r.question in run_zero]
    return [
        ("all questions", list(rows)),
        (RUN_ZERO, drawn),
        (NEVER_DRAWN, [r for r in rows if r.question not in run_zero]),
    ]


def headline(rows: Sequence[Row]) -> Headline:
    """The formats where jsonrag tuned with tools beats standard tuned, each with its three bars, and the rest left off."""
    bars: list[Bar] = []
    left_off: list[LeftOff] = []
    for fmt in FORMATS:
        by_arm: dict[Arm, list[Row]] = {a: [r for r in rows if r.format == fmt and r.arm == a] for a in HEADLINE_ARMS}
        if not all(by_arm.values()):
            left_off.append(LeftOff(format=fmt, reason="a headline column has no rows"))
            continue
        rates = {arm: mean_over_models(found) or 0.0 for arm, found in by_arm.items()}
        ours, theirs = rates["jsonrag-tuned-tools"], rates["standard-tuned"]
        if ours <= theirs:
            left_off.append(
                LeftOff(format=fmt, reason=f"jsonrag tuned with tools {ours:.1%} vs standard tuned {theirs:.1%}")
            )
            continue
        bars += [Bar(format=fmt, arm=a, rate=rates[a], tokens=tokens_per_answer(f)) for a, f in by_arm.items()]
    return Headline(bars=tuple(bars), left_off=tuple(left_off))


def is_win(result: Headline) -> bool:
    return len(result.formats) >= WINS_NEEDED


def _order(row: Row) -> tuple:
    return FORMATS.index(row.format), KINDS.index(row.kind), COLUMNS.index(row.arm), row.model


OUTCOME_HEADER = ["right", "wrong", "ran out of window", NO_FIT, REFUSED, "questions", "right rate", "judge right rate"]


Key = Callable[[Row], tuple[str, ...]]


def outcome_table(rows: Sequence[Row], key: Key, names: Sequence[str]) -> list[str]:
    """One line per key, in format, kind and column order: each outcome segment, the script and the judge right rate."""
    groups: dict[tuple[str, ...], list[Row]] = {}
    for row in sorted(rows, key=_order):
        groups.setdefault(key(row), []).append(row)
    body = [
        [*parts, *counts, counts.total, pct(counts.rate), pct(judge_rate(found))]
        for parts, found in groups.items()
        for counts in [tally(found)]
    ]
    return table([*names, *OUTCOME_HEADER], body) if body else ["No rows.", ""]


def _three_way(
    rows: Sequence[Row], run_zero: set[str], build: Callable[[Sequence[Row]], list[str]], depth: str
) -> list[str]:
    """One table or paragraph per subset of questions, `build` run over each: every table of the report is given this way."""
    lines: list[str] = []
    for name, subset in split_three(rows, run_zero):
        lines += [f"{depth} On {name} ({len({r.question for r in subset})} questions)", ""] + build(subset)
    return lines


def _outcomes(key: Key, names: Sequence[str]) -> Callable[[Sequence[Row]], list[str]]:
    return lambda subset: outcome_table(subset, key, names)


def _check_lines(check: Check | None, label: str) -> list[str]:
    if check is None:
        return [f"{label}: no result was given.", ""]
    body = [[f.format, pct(f.jsonrag), pct(f.standard), "yes" if f.holds else "no"] for f in check.figures]
    verdict = "passed" if check.passed else "failed"
    return [f"{label} {verdict} (needs {check.needed} formats).", ""] + table(
        ["format", "jsonrag", "standard tuned", "jsonrag at least standard tuned"], body
    )


def _recall_lines(found: Sequence[Recall], label: str) -> list[str]:
    lines = [f"### {label}", ""]
    for subset in SUBSETS:
        body = [
            [r.format, r.side, r.ranking, r.questions, pct(r.at_5), pct(r.at_10), pct(r.every_field)]
            for r in found
            if r.subset == subset
        ]
        lines += [f"#### On {subset}", ""]
        lines += (
            table(["format", "column", "ranking", "questions", "recall@5", "recall@10", "every field"], body)
            if body
            else ["No rows.", ""]
        )
    return lines


def _headline_lines(subset: Sequence[Row]) -> list[str]:
    result = headline(subset)
    lines = table(headline_header(HEADLINE_ARMS), headline_rows(result, arms=HEADLINE_ARMS)) if result.bars else []
    return lines + [f"- left off: {each.format}: {each.reason}" for each in result.left_off] + [""]


def _refused_lines(subset: Sequence[Row]) -> list[str]:
    refused = [r for r in subset if r.outcome == "not built"]
    if not refused:
        return ["The product built every document.", ""]
    return table(
        ["format", "column", "questions", "reason"],
        [
            [fmt, ARM_LABELS[arm], len(found), "; ".join(sorted({r.note or "" for r in found}))]
            for fmt in FORMATS
            for arm in JSONRAG_COLUMNS
            if (found := [r for r in refused if r.format == fmt and r.arm == arm])
        ],
    )


def _loss_lines(subset: Sequence[Row]) -> list[str]:
    found = losses(subset, "jsonrag-tuned-tools", RIVALS)
    if not found:
        return ["No rival matched or beat jsonrag tuned with tools in any cell.", ""]
    return table(
        ["format", "kind", "model", "rival", "questions", "jsonrag tuned with tools", "rival", "rival over"],
        [
            [l.format, l.kind, l.model, ARM_LABELS[l.rival], l.questions, pct(l.jsonrag), pct(l.rival_rate), l.of]
            for l in found
        ],
    )


def _scatter_lines(subset: Sequence[Row]) -> list[str]:
    return table(
        ["format", "column", "right rate", "tokens per answer"],
        [[p.format, ARM_LABELS[p.arm], pct(p.rate), f"{p.tokens:.0f}"] for p in scatter_points(subset)],
    )


def _agreement_lines(subset: Sequence[Row]) -> list[str]:
    lines = table(
        ["format", "replies graded", "agreed", "agreement rate"],
        [[a.format, a.graded, a.agreed, pct(a.agreed / a.graded)] for a in agreements(subset)],
    )
    return lines + [f"{len(disagreements(subset))} replies have grades that differ.", ""]


def _bonus_lines(rows: Sequence[Row]) -> list[str]:
    counts = tally(rows)
    return table(OUTCOME_HEADER, [[*counts, counts.total, pct(counts.rate), pct(judge_rate(rows))]])


def write_report(
    rows: Sequence[Row],
    sample: Draw,
    findings: str,
    checks: tuple[Check | None, Check | None],
    recalls: tuple[Sequence[Recall], Sequence[Recall]],
    card: QueryCardCheck | None,
    fixes: Sequence[KeyFix],
    changes: Sequence[Change],
    bonus: tuple[Bonus | None, Sequence[Row]],
) -> str:
    run_zero = set(sample.run_zero)
    result = headline(rows)
    lines = [
        "# The final comparison, run 1: jsonrag against standard retrieval",
        "",
        f"A pilot run found the bugs the fixes measured here address; the findings are [here]({findings}).",
        "",
        "## Headline",
        "",
        (
            "Script grade averaged over the two answering models, for each format where jsonrag tuned with tools beats "
            "standard tuned; the README's figures are the all-questions ones."
        ),
        "",
    ]
    lines += _three_way(rows, run_zero, _headline_lines, "###")
    verdict = "wins" if is_win(result) else "does not win"
    lines += [f"Run 1 {verdict}: {len(result.formats)} of {len(FORMATS)} formats (needs {WINS_NEEDED}).", ""]
    lines += ["## Checks", ""] + _check_lines(checks[0], "Check 1 (retrieval every-field at 8,000 tokens)")
    lines += _check_lines(checks[1], "Check 2 (dry run, judge right rate)")
    lines += ["### Query-aware card check", ""]
    lines += (
        [
            (
                f"The block holds the gold count or list on {pct(card.held_share)} of counting and listing questions and "
                f"pushes a gold part out on {pct(card.pushed_share)} of tuning questions: the card "
                f"{'ships' if card.passed else 'is off in every column'}."
            ),
            "",
        ]
        if card
        else ["No card check result was given.", ""]
    )
    lines += ["## What the jq agent is", "", JQ_NOTE, ""]
    lines += ["## Full tables", ""]
    lines += ["### By format, column", ""]
    lines += _three_way(
        rows, run_zero, _outcomes(lambda r: (r.format, ARM_LABELS[r.arm]), ["format", "column"]), "####"
    )
    lines += ["### By format, kind, column, model", ""]
    lines += _three_way(
        rows,
        run_zero,
        _outcomes(lambda r: (r.format, r.kind, ARM_LABELS[r.arm], r.model), ["format", "kind", "column", "model"]),
        "####",
    )
    lines += [f"### Refused builds ({REFUSED}, counted wrong for every jsonrag column)", ""]
    lines += _three_way(rows, run_zero, _refused_lines, "####")
    lines += ["## Rank of the first gold piece", ""]
    lines += _recall_lines(recalls[0], "Tuning set") + _recall_lines(recalls[1], "Held-out set")
    lines += ["## Where jsonrag loses", ""] + _three_way(rows, run_zero, _loss_lines, "###")
    lines += ["## Accuracy against tokens", ""] + _three_way(rows, run_zero, _scatter_lines, "###")
    lines += ["## Script grade against judge grade", ""] + _three_way(rows, run_zero, _agreement_lines, "###")
    lines += [
        "## FHIR",
        "",
        f"{sample.left_out} FHIR patients were left out for documents over 7.5 MB.",
        "",
        ODBL.notice,
        "",
    ]
    summary, bonus_rows = bonus
    lines += ["## Keycloak bonus", "", "Set apart: not part of any headline or table above.", ""]
    if summary is None:
        lines += ["The bonus did not run.", ""]
    else:
        lines += [f"{summary.ran} of {summary.of} keycloak questions ran; it stopped because {summary.stopped}.", ""]
        lines += _three_way(bonus_rows, run_zero, _bonus_lines, "###")
    lines += ["## Changes after the first data arrived", ""]
    entries = [[c.when, c.change, c.reason] for c in changes]
    entries += [["before the first paid call", f"{f.question} {f.action}", f.reason] for f in fixes]
    lines += table(["when", "change", "reason"], entries) if entries else ["None recorded.", ""]
    return "\n".join(lines)


# The README block is the shared one, charting this run's three bars.
readme_block = partial(report_pages.readme_block, arms=HEADLINE_ARMS)


def summary_page(result: Headline, report: str) -> str:
    lines = [
        "# Final comparison: does jsonrag beat a standard pipeline tuned the same way?",
        "",
        f"Record and full report: [`{report}`]({report}).",
        "",
        "## Question",
        "",
        (
            "Does jsonrag, tuned by the same rule as a standard retrieval pipeline, let a model answer more questions about a "
            "JSON document correctly than that pipeline does?"
        ),
        "",
        "## Design",
        "",
        (
            "Six formats, two answering models (DeepSeek V4.1 Flash and gpt-oss-20b) and seven columns: standard default, standard "
            "tuned, jsonrag default, jsonrag tuned, jsonrag tuned with tools, a jq agent and the whole document. Both sides were "
            "tuned on the tuning set by the retrieval every-field score at 8,000 tokens; each reply was graded by a script and by a "
            "judge model."
        ),
        "",
        "## Result",
        "",
    ]
    lines += table(headline_header(HEADLINE_ARMS), headline_rows(result, report, HEADLINE_ARMS))
    return "\n".join(lines)


def _read[T](adapter: TypeAdapter[T], path: Path) -> T | None:
    return adapter.validate_json(path.read_text(encoding="utf-8")) if path.exists() else None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.rerun_report")
    parser.add_argument("tune", type=Path, help="rerun_run tune's directory")
    parser.add_argument("held_out_sweep", type=Path, help="the directory sweep-held-out wrote")
    parser.add_argument("run", type=Path, help="the paid run's directory")
    parser.add_argument("output", type=Path)
    parser.add_argument("--findings", required=True, help="the link to the pilot's findings")
    parser.add_argument("--card-check", type=Path, help="the query-aware card check's JSON")
    parser.add_argument("--changes", type=Path, help="a JSON list of {when, change, reason}")
    parser.add_argument("--readme", type=Path)
    parser.add_argument("--summary-dir", type=Path)
    arguments = parser.parse_args(argv)
    held = arguments.run / "held-out"
    rows = read_stored(held / "rows.jsonl")
    if any(r.split != "held_out" for r in rows):
        raise ValueError("the report reads the held-out run only")
    sample = Draw.model_validate_json((held / "draw.json").read_text(encoding="utf-8"))
    fixes = [
        *(_read(TypeAdapter(list[KeyFix]), arguments.run / "dry-run" / "key-fixes.json") or []),
        *(_read(TypeAdapter(list[KeyFix]), held / "key-fixes.json") or []),
    ]
    recalls = TypeAdapter(list[Recall])
    report = write_report(
        rows,
        sample,
        arguments.findings,
        (
            _read(TypeAdapter(Check), arguments.tune / "check-1.json"),
            _read(TypeAdapter(Check), arguments.run / "check-2.json"),
        ),
        (
            _read(recalls, arguments.tune / "recall.json") or [],
            _read(recalls, arguments.held_out_sweep / "recall.json") or [],
        ),
        _read(TypeAdapter(QueryCardCheck), arguments.card_check) if arguments.card_check else None,
        fixes,
        (_read(TypeAdapter(list[Change]), arguments.changes) or []) if arguments.changes else [],
        (
            _read(TypeAdapter(Bonus), arguments.run / "bonus" / "bonus.json"),
            read_stored(arguments.run / "bonus" / "rows.jsonl"),
        ),
    )
    arguments.output.mkdir(parents=True, exist_ok=True)
    report_path = arguments.output / REPORT
    report_path.write_text(report, encoding="utf-8")
    result = headline(rows)
    if is_win(result):
        chart = arguments.output / HEADLINE_SVG
        chart.write_text(bar_chart(result, HEADLINE_ARMS, TITLE), encoding="utf-8")
        if arguments.readme:
            start = arguments.readme.parent
            block = readme_block(result, relative(report_path, start), relative(chart, start))
            arguments.readme.write_text(
                apply_block(arguments.readme.read_text(encoding="utf-8"), block), encoding="utf-8"
            )
        if arguments.summary_dir:
            page = summary_page(result, relative(report_path, arguments.summary_dir))
            summary = arguments.summary_dir / SUMMARY
            if summary.exists():
                print(f"kept {summary}: it is finished by hand, so compare its table with the report's")
            else:
                summary.write_text(page, encoding="utf-8")
            index = arguments.summary_dir / "README.md"
            index.write_text(add_index_row(index.read_text(encoding="utf-8")), encoding="utf-8")
    print(
        f"wrote {report_path}; run 1 {'wins' if is_win(result) else 'does not win'}: {', '.join(result.formats) or 'none'}"
    )


if __name__ == "__main__":
    main()
