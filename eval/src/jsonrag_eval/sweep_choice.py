"""The best standard pipeline per format, chosen on tuning rows alone, and the table the sweep is read from.

For a shipped format the choice is the pipeline and top-k with the highest every-field score at an 8,000-token budget over
that format's tuning questions (ties: the higher fraction, then the sweep's own order). The unseen formats have no tuning
questions, so each takes the pipeline that is the choice for the most shipped formats, ties broken by its mean tuning
score over the shipped formats: a newcomer cannot tune on a new format either (spec Behaviour 3).
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from statistics import fmean
from typing import Literal, NamedTuple

from jsonrag.contracts import Frozen
from jsonrag_eval.question_sets import SHIPPED, UNSEEN, Format
from jsonrag_eval.sweep import RUNGS, STANDARD_PIPELINES, TOP_KS, Pipeline, Row, Rung
from jsonrag_eval.sweep_chunkers import CHUNKERS
from jsonrag_eval.sweep_rungs import RANKINGS, UNTIL_FULL, TopK

CHOICE_BUDGET = 8_000
Basis = Literal["tuned", "most shipped formats"]
# Run 1's top-k values: run 0's and until full, the order a tie that every score leaves falls back on.
CHOICE_TOP_KS: tuple[TopK, ...] = (*TOP_KS, UNTIL_FULL)


class Setting(Frozen):
    pipeline: Pipeline
    k: TopK


class Choice(Frozen):
    format: Format
    setting: Setting
    basis: Basis
    every_field: float | None = None  # the tuned choice's mean tuning score; null for an unseen format
    wins: int | None = None  # the shipped formats this setting is the choice for; null for a tuned one


class Choices(Frozen):
    """What tuning chose. It is written once and read by the held-out run, which never changes it."""

    choices: tuple[Choice, ...]


def _scores(rows: Iterable[Row]) -> dict[Format, dict[Setting, tuple[float, float]]]:
    """Mean every-field score and mean fraction per format and setting, over the scored standard rows at the budget."""
    grouped: dict[Format, dict[Setting, list[Row]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.split != "tuning":
            raise ValueError(f"row of {row.question} is a {row.split} row: a choice reads tuning rows only")
        if (
            row.rung == "standard"
            and row.budget == CHOICE_BUDGET
            and row.every_field is not None
            and row.chunker in CHUNKERS  # the standard default is measured beside the grid, never chosen from it
        ):
            assert row.chunker and row.size and row.k
            setting = Setting(pipeline=Pipeline(chunker=row.chunker, size=row.size, ranking=row.ranking), k=row.k)
            grouped[row.format][setting].append(row)
    return {
        fmt: {
            setting: (fmean(r.every_field is True for r in found), fmean(r.fraction or 0.0 for r in found))
            for setting, found in settings.items()
        }
        for fmt, settings in grouped.items()
    }


def _order(setting: Setting) -> int:
    """The sweep's own order, for a tie that every score leaves."""
    return STANDARD_PIPELINES.index(setting.pipeline) * len(CHOICE_TOP_KS) + CHOICE_TOP_KS.index(setting.k)


class Pick[S](NamedTuple):
    """One format's choice before it is a model: the setting, how it was reached and its tuning score."""

    format: Format
    setting: S
    basis: Basis
    every_field: float | None
    wins: int | None


def pick[S](scores: Mapping[Format, Mapping[S, tuple[float, float]]], order: Callable[[S], int]) -> list[Pick[S]]:
    """The choice rule over any setting type: each shipped format with scores takes its best setting (ties: the higher
    fraction, then the lower `order`), and every other format, each unseen one and a shipped one with no tuning rows
    (FHIR, whose questions carry no retrieval gold), takes the setting that is the choice for the most shipped formats,
    ties broken by its mean tuning score."""
    tuned = {
        fmt: max(scores[fmt], key=lambda s: (scores[fmt][s][0], scores[fmt][s][1], -order(s)))
        for fmt in SHIPPED
        if fmt in scores
    }
    picks = [Pick(fmt, setting, "tuned", scores[fmt][setting][0], None) for fmt, setting in tuned.items()]
    if tuned:
        wins: dict[S, int] = defaultdict(int)
        for setting in tuned.values():
            wins[setting] += 1
        mean_tuning = {s: fmean(scores[fmt][s][0] for fmt in tuned if s in scores[fmt]) for s in wins}
        winner = max(wins, key=lambda s: (wins[s], mean_tuning[s], -order(s)))
        picks += [
            Pick(fmt, winner, "most shipped formats", None, wins[winner])
            for fmt in (*SHIPPED, *UNSEEN)
            if fmt not in tuned
        ]
    return picks


def choose(rows: Iterable[Row]) -> Choices:
    """One tuned choice per shipped format that has tuning rows, and the configuration best on the most shipped formats
    for every other format. ValueError for a held-out row, so that no choice can rest on one."""
    return Choices(choices=tuple(Choice(**p._asdict()) for p in pick(_scores(rows), _order)))


class Cell(Frozen):
    """One line of the table: a rung at a setting over one format's questions."""

    format: Format
    rung: Rung
    chunker: str | None
    size: int | None
    ranking: str
    budget: int
    k: TopK | None
    questions: int
    every_field: float
    fraction: float
    is_chosen: bool


def _cell_order(item: tuple[tuple, list[Row]]) -> tuple:
    fmt, rung, chunker, size, ranking, budget, k = item[0]
    until_full = (k == UNTIL_FULL, k if isinstance(k, int) else 0)
    return fmt, RUNGS.index(rung), chunker or "", size or 0, RANKINGS.index(ranking), budget, until_full


def tabulate(rows: Iterable[Row], choices: Choices) -> list[Cell]:
    """Every rung and setting with its every-field and fraction means per format, the chosen standard pipeline marked.
    A failed rung (no score) has no cell: the rows hold its note."""
    chosen = {(c.format, c.setting) for c in choices.choices}
    grouped: dict[tuple, list[Row]] = defaultdict(list)
    for row in rows:
        if row.every_field is not None:
            grouped[row.format, row.rung, row.chunker, row.size, row.ranking, row.budget, row.k].append(row)
    return [
        Cell(
            format=fmt,
            rung=rung,
            chunker=chunker,
            size=size,
            ranking=ranking,
            budget=budget,
            k=k,
            questions=len(found),
            every_field=fmean(r.every_field is True for r in found),
            fraction=fmean(r.fraction or 0.0 for r in found),
            is_chosen=rung == "standard"
            and budget == CHOICE_BUDGET
            and (fmt, Setting(pipeline=Pipeline(chunker=chunker, size=size, ranking=ranking), k=k)) in chosen,
        )
        for (fmt, rung, chunker, size, ranking, budget, k), found in sorted(grouped.items(), key=_cell_order)
    ]


def write_table(cells: Iterable[Cell]) -> str:
    lines = [
        "format | rung | chunker | size | ranking | budget | k | questions | every field | fraction | chosen",
        "-|-|-|-|-|-|-|-|-|-|-",
    ]
    lines += [
        f"{c.format} | {c.rung} | {c.chunker or '-'} | {c.size or '-'} | {c.ranking} | {c.budget} | {c.k or '-'} "
        f"| {c.questions} | {c.every_field:.3f} | {c.fraction:.3f} | {'chosen' if c.is_chosen else ''}"
        for c in cells
    ]
    return "\n".join(lines) + "\n"
