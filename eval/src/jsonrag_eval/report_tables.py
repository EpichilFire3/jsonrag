"""The figures of the final comparison's report, computed from the rows the sweep and the slice stored: right-answer rates
with their outcome segments, the headline over the cases where structure matters, every case full jsonrag was matched or
beaten, the script-and-judge agreement and the per-question cost of pasting a document that does not fit.

Every function is pure and reads rows only, so every number it returns traces to rows. Every right-answer rate is right
answers over all the questions of its cell: "ran out of window", "does not fit the window" and "not built" stay in the
denominator as segments of their own (spec Failure 32, 33).
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from statistics import fmean
from typing import NamedTuple

from jsonrag.contracts import Frozen
from jsonrag_eval.question_sets import Format, Kind, QuestionRecords
from jsonrag_eval.slice_arms import Arm
from jsonrag_eval.slice_run import FORMATS
from jsonrag_eval.slice_run import Row as SliceRow
from jsonrag_eval.sweep import Row as SweepRow
from jsonrag_eval.sweep import Rung
from jsonrag_eval.sweep_choice import CHOICE_BUDGET, Choices

STRUCTURE_KINDS: tuple[Kind, ...] = ("deep_fact", "count_list", "absent_null")
HEADLINE_ARMS: tuple[Arm, ...] = ("jsonrag-tools", "standard", "jq-agent")
FULL_JSONRAG: Arm = "jsonrag-tools"
# Behaviour 12 names the arms that can beat full jsonrag: a standard pipeline, the jq agent and the whole document; the
# jsonrag-context arm is full jsonrag without its tools, so it is not a competitor.
RIVAL_ARMS: tuple[Arm, ...] = ("standard", "jq-agent", "whole-document")
NO_FIT = "does not fit the window"


class Tally(NamedTuple):
    """The outcomes of one cell's questions."""

    right: int
    wrong: int
    ran_out: int
    no_fit: int
    not_built: int

    @property
    def total(self) -> int:
        return sum(self)

    @property
    def rate(self) -> float | None:
        return self.right / self.total if self.total else None

    @property
    def rate_over_fit(self) -> float | None:
        """Right answers over the questions whose document fits the window: the whole-document arm's second rate."""
        return self.right / (self.total - self.no_fit) if self.total > self.no_fit else None


def tally(rows: Iterable[SliceRow]) -> Tally:
    counts = Counter(row.outcome for row in rows)
    return Tally(counts["right"], counts["wrong"], counts["ran out of window"], counts[NO_FIT], counts["not built"])


def judge_rate(rows: Sequence[SliceRow]) -> float | None:
    """The share of the rows the judge graded right: a row with no reply has no grade, so it is not right."""
    return sum(row.judge_grade == "right" for row in rows) / len(rows) if rows else None


def tokens_per_answer(rows: Sequence[SliceRow]) -> float:
    return fmean(row.prompt_tokens + row.output_tokens for row in rows)


def mean_over_models(rows: Sequence[SliceRow]) -> float | None:
    """The script-grade right rate of each model that has rows, averaged: each bar of the README chart."""
    by_model: dict[str, list[SliceRow]] = defaultdict(list)
    for row in rows:
        by_model[row.model].append(row)
    rates = [tally(found).rate for found in by_model.values()]
    return fmean(r for r in rates if r is not None) if rates else None


def oversize_questions(rows: Iterable[SliceRow]) -> set[str]:
    """The questions on a document too large for the whole-document window, read from the whole-document arm's rows."""
    return {row.question for row in rows if row.arm == "whole-document" and row.outcome == NO_FIT}


def is_structure_row(row: SliceRow, oversize: set[str]) -> bool:
    """Spec Behaviour 28: a question on a document too large for the window, or of a deep-fact, counting-and-listing or
    absent-or-null kind; either condition suffices."""
    return row.kind in STRUCTURE_KINDS or row.question in oversize


class Bar(Frozen):
    format: Format
    arm: Arm
    rate: float
    tokens: float
    questions: int


class LeftOff(Frozen):
    format: Format
    reason: str


class Headline(Frozen):
    """The bars of the README chart (full jsonrag beat both other arms on that format) and the formats left off it."""

    bars: tuple[Bar, ...]
    left_off: tuple[LeftOff, ...]

    @property
    def formats(self) -> tuple[Format, ...]:
        return tuple(dict.fromkeys(bar.format for bar in self.bars))


def structure_rows(rows: Sequence[SliceRow]) -> list[SliceRow]:
    oversize = oversize_questions(rows)
    return [row for row in rows if is_structure_row(row, oversize)]


def headline(rows: Sequence[SliceRow]) -> Headline:
    matters = structure_rows(rows)
    bars: list[Bar] = []
    left_off: list[LeftOff] = []
    formats: set[Format] = {row.format for row in rows}
    for fmt in sorted(formats, key=FORMATS.index):
        by_arm: dict[Arm, list[SliceRow]] = {
            arm: [r for r in matters if r.format == fmt and r.arm == arm] for arm in HEADLINE_ARMS
        }
        absent = [arm for arm, found in by_arm.items() if not found]
        if absent:
            left_off.append(
                LeftOff(format=fmt, reason=f"no rows over the structure-matters questions for {', '.join(absent)}")
            )
            continue
        rates = {arm: mean_over_models(found) or 0.0 for arm, found in by_arm.items()}
        if rates[FULL_JSONRAG] <= max(rates["standard"], rates["jq-agent"]):
            left_off.append(
                LeftOff(
                    format=fmt,
                    reason=f"full jsonrag {rates[FULL_JSONRAG]:.1%} does not beat both the best standard pipeline "
                    f"{rates['standard']:.1%} and the jq agent {rates['jq-agent']:.1%}",
                )
            )
            continue
        bars += [
            Bar(
                format=fmt,
                arm=arm,
                rate=rates[arm],
                tokens=tokens_per_answer(found),
                questions=len({r.question for r in found}),
            )
            for arm, found in by_arm.items()
        ]
    return Headline(bars=tuple(bars), left_off=tuple(left_off))


class Loss(Frozen):
    """A cell, a format by question kind by model, where a rival matched or beat full jsonrag under the script grade, with
    the judge grade beside each. `of` is the rival's denominator: the whole-document arm's is the questions that fit."""

    format: Format
    kind: Kind
    model: str
    rival: Arm
    questions: int
    jsonrag: float
    rival_rate: float
    of: int
    judge_jsonrag: float
    judge_rival: float


def losses(rows: Sequence[SliceRow]) -> list[Loss]:
    cells: dict[tuple[Format, Kind, str, Arm], list[SliceRow]] = defaultdict(list)
    for row in rows:
        cells[row.format, row.kind, row.model, row.arm].append(row)
    found = []
    for (fmt, kind, model, arm), ours in cells.items():
        if arm != FULL_JSONRAG:
            continue
        mine = tally(ours).rate or 0.0
        for rival in RIVAL_ARMS:
            theirs = cells.get((fmt, kind, model, rival), [])
            counts = tally(theirs)
            rate = counts.rate_over_fit if rival == "whole-document" else counts.rate
            if rate is not None and rate >= mine:
                of = counts.total - counts.no_fit if rival == "whole-document" else counts.total
                fit = [r for r in theirs if r.outcome != NO_FIT] if rival == "whole-document" else theirs
                found.append(
                    Loss(
                        format=fmt,
                        kind=kind,
                        model=model,
                        rival=rival,
                        questions=len(ours),
                        jsonrag=mine,
                        rival_rate=rate,
                        of=of,
                        judge_jsonrag=judge_rate(ours) or 0.0,
                        judge_rival=judge_rate(fit) or 0.0,
                    )
                )
    return sorted(found, key=lambda loss: (loss.format, loss.kind, loss.model, RIVAL_ARMS.index(loss.rival)))


class RetrievalLoss(Frozen):
    """A group (a format, W-GURU, W-SOC and W-REST apart within OpenAPI small) by question kind where the chosen standard
    pipeline or the recipe pipeline matched or beat full jsonrag on the every-field score."""

    group: str
    kind: Kind
    rung: Rung
    questions: int
    jsonrag: float
    rival_rate: float


def retrieval_losses(rows: Iterable[SweepRow], records: QuestionRecords, choices: Choices) -> list[RetrievalLoss]:
    """Compared at the end-to-end budget. Full jsonrag is its hybrid ranking, the preset the slice runs; the standard
    pipeline is the format's chosen one (its chunker, size, ranking and top-k); the recipe pipeline is its hybrid ranking
    at that chosen top-k. A row of a rung that could not be built counts as every field missing."""
    document_of = {q.id: q.document for q in records.questions}
    chosen = {choice.format: choice.setting for choice in choices.choices}
    cells: dict[tuple[str, Kind, Rung], list[bool]] = defaultdict(list)
    for row in rows:
        setting = chosen.get(row.format)
        is_jsonrag = row.rung == "jsonrag" and row.ranking == "hybrid"
        is_standard = (
            row.rung == "standard"
            and setting is not None
            and (row.chunker, row.size, row.ranking, row.k)
            == (setting.pipeline.chunker, setting.pipeline.size, setting.pipeline.ranking, setting.k)
        )
        is_recipe = row.rung == "recipe" and row.ranking == "hybrid" and setting is not None and row.k == setting.k
        if row.budget == CHOICE_BUDGET and (is_jsonrag or is_standard or is_recipe):
            workload = document_of[row.question].split("/")[0]
            group = workload if row.format == "openapi-small" else row.format
            cells[group, row.kind, row.rung].append(row.every_field is True)
    found = []
    for (group, kind, rung), ours in cells.items():
        if rung != "jsonrag":
            continue
        for rival in ("standard", "recipe"):
            theirs = cells.get((group, kind, rival))
            if theirs and fmean(theirs) >= fmean(ours):
                found.append(
                    RetrievalLoss(
                        group=group,
                        kind=kind,
                        rung=rival,
                        questions=len(ours),
                        jsonrag=fmean(ours),
                        rival_rate=fmean(theirs),
                    )
                )
    return sorted(found, key=lambda loss: (loss.group, loss.kind, loss.rung))


class Agreement(Frozen):
    format: Format
    graded: int
    agreed: int


def agreements(rows: Iterable[SliceRow]) -> list[Agreement]:
    """Per format, the replies whose script grade and judge grade are the same; an unreadable judge verdict is a difference."""
    graded: Counter[Format] = Counter()
    agreed: Counter[Format] = Counter()
    for row in rows:
        if row.script_grade is not None:
            graded[row.format] += 1
            agreed[row.format] += row.script_grade == row.judge_grade
    return [Agreement(format=fmt, graded=graded[fmt], agreed=agreed[fmt]) for fmt in sorted(graded)]


def disagreements(rows: Iterable[SliceRow]) -> list[SliceRow]:
    return [row for row in rows if row.script_grade is not None and row.script_grade != row.judge_grade]


class TokenCost(Frozen):
    document: str
    questions: int
    tokens: int


def token_costs(rows: Sequence[SliceRow], records: QuestionRecords) -> list[TokenCost]:
    """The per-question cost of pasting each document too large for the window: what the whole-document arm counted with
    no call, averaged over the document's questions."""
    document_of = {q.id: q.document for q in records.questions}
    by_document: dict[str, dict[str, int]] = defaultdict(dict)
    for row in rows:
        if row.arm == "whole-document" and row.outcome == NO_FIT:
            by_document[document_of[row.question]][row.question] = row.given_tokens
    return [
        TokenCost(document=document, questions=len(costs), tokens=round(fmean(costs.values())))
        for document, costs in sorted(by_document.items())
    ]


class Point(Frozen):
    format: Format
    arm: Arm
    rate: float
    tokens: float


def scatter_points(rows: Sequence[SliceRow]) -> list[Point]:
    """One point per format and arm over all its questions: the script-grade rate averaged over the models, against the
    tokens one answer took."""
    cells: dict[tuple[Format, Arm], list[SliceRow]] = defaultdict(list)
    for row in rows:
        cells[row.format, row.arm].append(row)
    return [
        Point(format=fmt, arm=arm, rate=mean_over_models(found) or 0.0, tokens=tokens_per_answer(found))
        for (fmt, arm), found in sorted(cells.items())
    ]
