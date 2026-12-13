"""The written pages of the final comparison around the report: the README block, the summary page and its index row."""

import os
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from jsonrag_eval.report_charts import ARM_LABELS, pct, short_tokens
from jsonrag_eval.report_tables import HEADLINE_ARMS, Headline
from jsonrag_eval.slice_arms import Arm

BLOCK_START = "<!-- final-comparison:start -->"
BLOCK_END = "<!-- final-comparison:end -->"


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def table(header: Sequence[str], body: Iterable[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(_cell(v) for v in row) + " |" for row in body] + [""]


def headline_rows(result: Headline, link: str | None = None, arms: Sequence[Arm] = HEADLINE_ARMS) -> list[list[str]]:
    """One row per charted format: the rate and tokens per answer of each headline arm; `link` makes each rate a link."""
    rows = []
    for fmt in result.formats:
        row = [fmt]
        for arm in arms:
            (bar,) = (b for b in result.bars if b.format == fmt and b.arm == arm)
            rate = pct(bar.rate)
            row.append(f"[{rate}]({link})" if link else rate)
            row.append(short_tokens(bar.tokens))
        rows.append(row)
    return rows


def headline_header(arms: Sequence[Arm] = HEADLINE_ARMS) -> list[str]:
    return ["format"] + [f"{ARM_LABELS[arm]} {cell}" for arm in arms for cell in ("right", "tokens per answer")]


# The README's table sits in a page, so its headings are short; the report's own table keeps the long ones.
README_LABELS: dict[Arm, str] = {
    "jsonrag-tuned-tools": "jsonrag + tools",
    "standard-tuned": "standard tuned",
    "standard-default": "standard default",
}


def readme_header(arms: Sequence[Arm]) -> list[str]:
    return ["format"] + [cell for arm in arms for cell in (README_LABELS.get(arm, ARM_LABELS[arm]), "tokens")]


def relative(target: Path, start: Path) -> str:
    return Path(os.path.relpath(target, start)).as_posix()


def readme_block(result: Headline, report: str, chart: str, arms: Sequence[Arm] = HEADLINE_ARMS) -> str:
    """The README's headline between its markers: the chart and the table beneath it, each linking to the report's
    headline. Only the formats on the chart appear, and nothing here names a loss."""
    link = f"{report}#headline"
    lines = [BLOCK_START, "## Final comparison", ""]
    if result.bars:
        lines += [f"[![Right-answer rate where structure matters, by format]({chart})]({link})", ""]
        lines += table(readme_header(arms), headline_rows(result, link, arms))
    lines += [f"The full report is [here]({report}).", BLOCK_END]
    return "\n".join(lines) + "\n"


def apply_block(readme: str, block: str) -> str:
    """The README with its marked block replaced, or the block appended when it has none."""
    if BLOCK_START in readme and BLOCK_END in readme:
        before, rest = readme.split(BLOCK_START, 1)
        after = rest.split(BLOCK_END, 1)[1].lstrip("\n")
        return before + block + ("\n" + after if after else "")
    return readme.rstrip("\n") + "\n\n" + block


class LossCounts(NamedTuple):
    """How many cells of each kind a rival matched or beat full jsonrag in."""

    end_to_end: int
    retrieval: int


def summary_page(result: Headline, report: str, loss_counts: LossCounts, agreement: float | None) -> str:
    """The experiment's page in the earlier pages' shape: question, design, result and what it changed."""
    end_to_end, retrieval = loss_counts
    lines = [
        "# Final comparison: does jsonrag beat a standard pipeline tuned the same way?",
        "",
        f"Record and full report: [`{report}`]({report}).",
        "",
        "## Question",
        "",
        (
            "Does retrieval through a document's schema beat standard ways of retrieving over JSON documents, and does a model "
            "answer more questions correctly with it? Existing comparisons covered OpenAPI only, measured retrieval and never "
            "counted tokens."
        ),
        "",
        "## Design",
        "",
        (
            "A free retrieval sweep over eight formats (the shipped seven, and GeoJSON mapped out of the box) "
            "compared the standard pipeline (four chunkers, three rankings, two chunk sizes), the recipe pipeline and full jsonrag. "
            "An end-to-end slice then had DeepSeek V4.1 Flash and gpt-oss-20b answer 40 held-out questions per format under five "
            "arms (the best standard pipeline, jsonrag context only, jsonrag context plus tools, a jq agent and the whole document), "
            "each reply graded by a script and by a Qwen3.7 Flash judge. Every gold answer is computed by script; every choice was "
            "made on the tuning set."
        ),
        "",
        "## Result",
        "",
    ]
    if result.bars:
        lines += [
            "Where structure matters, the right-answer rate (script grade, mean of the two models) and tokens per answer:",
            "",
        ]
        lines += table(headline_header(), headline_rows(result, report))
    lines += [
        f"{end_to_end} end-to-end cells and {retrieval} retrieval cells are where a rival matched or beat full jsonrag; "
        "the report lists each. "
        + (f"The script and judge grades agree on {pct(agreement)} of replies. " if agreement is not None else "")
        + (
            f"Left off the README chart: {', '.join(each.format for each in result.left_off)}."
            if result.left_off
            else ""
        ),
        "",
        "## What it changed",
        "",
        "Nothing in the product yet: a fix the results reveal is its own work, measured once on the held-out questions.",
        "",
    ]
    return "\n".join(lines)


def add_index_row(index: str) -> str:
    """The experiments index with this experiment's row after the last row of its table, unchanged when it has one."""
    row = "| [Final-comparison](final-comparison.md) | Does jsonrag beat a standard text-splitting pipeline tuned the same way? |"
    if "(final-comparison.md)" in index:
        return index
    lines = index.splitlines()
    last = max(i for i, line in enumerate(lines) if line.startswith("| ["))
    return "\n".join([*lines[: last + 1], row, *lines[last + 1 :]]) + "\n"
