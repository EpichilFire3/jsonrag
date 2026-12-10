"""Run 1's retrieval sweep at 8,000 tokens and what it decides: both tuned choices, check 1 and the recall figures.

Every question with retrieval gold is scored under the standard default (the stored file text, the 1,000-character
splitter, embedding ranking, until full), every standard pipeline at k of 5, 10, 20 and until full, and jsonrag at each of
the 64 run-time settings (spec Behaviour 12-14). A scope's questions are swept together and one product retriever is held
at a time, so the 64 builds of a scope never sit in memory side by side (spec Failure 40).

jsonrag tuned is picked by the rule that picks standard tuned (sweep_choice.pick): the setting with the highest every-field
score on a format's tuning questions (ties: the higher fraction, then the grid's order), and for a format with no tuning
rows the setting chosen for the most shipped formats. Check 1 passes when jsonrag tuned is at least standard tuned on 2 of the 4 formats.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from statistics import fmean
from typing import Literal

from jsonrag.contracts import Frozen
from jsonrag_eval.question_sets import Format, SplitQuestion
from jsonrag_eval.rerun_product import PRODUCT_GRID, SHIPPED_SETTING, ProductSetting
from jsonrag_eval.sweep import STANDARD_PIPELINES, Pipeline, Row, Sweeper, make_row
from jsonrag_eval.sweep_choice import (
    CHOICE_BUDGET,
    CHOICE_TOP_KS,
    Basis,
    Choices,
    pick,
    tabulate,
    write_table,
)
from jsonrag_eval.sweep_chunkers import STORED_CHARS, STORED_TEXT
from jsonrag_eval.sweep_rungs import RANKINGS, UNTIL_FULL, assemble
from jsonrag_eval.sweep_scoring import score_context

STANDARD_DEFAULT = Pipeline(chunker=STORED_TEXT, size=STORED_CHARS, ranking="embedding")
CHECK_ONE_FORMATS: tuple[Format, ...] = ("openapi-small", "openapi-large", "crd", "cyclonedx")
CHECK_ONE_NEEDED = 2
RECALL_RANKS = (5, 10)
Side = Literal["standard default", "standard tuned", "jsonrag default", "jsonrag tuned"]
SIDES: tuple[Side, ...] = ("standard default", "standard tuned", "jsonrag default", "jsonrag tuned")
Subset = Literal["all questions", "run 0's drawn questions", "questions run 0 never drew"]
RUN_ZERO: Subset = "run 0's drawn questions"
NEVER_DRAWN: Subset = "questions run 0 never drew"
SUBSETS: tuple[Subset, ...] = ("all questions", RUN_ZERO, NEVER_DRAWN)


def scope_rows(
    sweeper: Sweeper,
    questions: Sequence[SplitQuestion],
    pipelines: Sequence[Pipeline] = STANDARD_PIPELINES,
    grid: Sequence[ProductSetting] = PRODUCT_GRID,
) -> Iterator[Row]:
    """Every run 1 row of one scope's questions: the standard default, each pipeline at each top-k, each product setting."""
    documents = sweeper.documents(sweeper.scope_of(questions[0]))
    for pipeline in (STANDARD_DEFAULT, *pipelines):
        pool = sweeper.pool(documents, pipeline.chunker, pipeline.size)
        for question in questions:
            ranked = pool.rank(question.text, pipeline.ranking)
            for k in (UNTIL_FULL,) if pipeline == STANDARD_DEFAULT else CHOICE_TOP_KS:
                context = assemble(ranked, k, CHOICE_BUDGET)
                yield make_row(
                    question, "standard", pipeline, pipeline.ranking, CHOICE_BUDGET, k, context, ranked=ranked
                )
    for setting in grid:
        yield from sweeper.product_rows(questions, setting, CHOICE_BUDGET)


def by_scope(sweeper: Sweeper, questions: Iterable[SplitQuestion]) -> list[list[SplitQuestion]]:
    """The questions with retrieval gold, grouped by scope in the order of their first question."""
    scopes: dict[tuple[str, ...], list[SplitQuestion]] = {}
    for question in questions:
        if score_context(question.gold, []) is not None:
            scopes.setdefault(sweeper.scope_of(question), []).append(question)
    return list(scopes.values())


def tune_rows(sweeper: Sweeper, questions: Iterable[SplitQuestion]) -> Iterator[Row]:
    for scope in by_scope(sweeper, questions):
        yield from scope_rows(sweeper, scope)


def chosen_rows(
    sweeper: Sweeper, questions: Iterable[SplitQuestion], standard: Choices, product: "ProductChoices"
) -> Iterator[Row]:
    """The held-out rows of the four retrieved columns' settings at every ranking, which the report's recall figures read
    (spec Verification 7 and 8a): so GeoJSON's lexical every-field figure exists though its setting was never tuned."""
    tuned = {c.format: c.setting for c in standard.choices}
    for scope in by_scope(sweeper, questions):
        fmt = scope[0].format
        pipeline = tuned[fmt].pipeline
        pipelines = tuple(pipeline.model_copy(update={"ranking": ranking}) for ranking in RANKINGS)
        grid = dict.fromkeys((*SHIPPED_SETTING.at_rankings(), *product.setting_of(fmt).at_rankings()))
        yield from scope_rows(sweeper, scope, pipelines, tuple(grid))


class ProductChoice(Frozen):
    format: Format
    setting: ProductSetting
    basis: Basis
    every_field: float | None = None
    wins: int | None = None


class ProductChoices(Frozen):
    """What tuning chose for jsonrag tuned, written once and read by every later step."""

    choices: tuple[ProductChoice, ...]

    def setting_of(self, fmt: Format) -> ProductSetting:
        return next(c.setting for c in self.choices if c.format == fmt)


def choose_product(rows: Iterable[Row]) -> ProductChoices:
    """jsonrag tuned per format, from the rows at the choice budget by the rule that picks standard tuned; ValueError for
    a held-out row, so that no choice rests on one."""
    grouped: dict[Format, dict[ProductSetting, list[Row]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.split != "tuning":
            raise ValueError(f"row of {row.question} is a {row.split} row: a choice reads tuning rows only")
        if row.setting is not None and row.every_field is not None and row.budget == CHOICE_BUDGET:
            grouped[row.format][row.setting].append(row)
    scores: dict[Format, dict[ProductSetting, tuple[float, float]]] = {
        fmt: {
            s: (fmean(r.every_field is True for r in found), fmean(r.fraction or 0.0 for r in found))
            for s, found in each.items()
        }
        for fmt, each in grouped.items()
    }
    return ProductChoices(choices=tuple(ProductChoice(**p._asdict()) for p in pick(scores, PRODUCT_GRID.index)))


class FormatCheck(Frozen):
    """One format's figures in a check: jsonrag's best and standard tuned's; `holds` when jsonrag's is at least it."""

    format: Format
    jsonrag: float | None
    standard: float | None
    holds: bool


class Check(Frozen):
    name: Literal["check 1", "check 2"]
    figures: tuple[FormatCheck, ...]
    needed: int
    passed: bool


def judge_figures(name: Literal["check 1", "check 2"], figures: Sequence[FormatCheck], needed: int) -> Check:
    return Check(name=name, figures=tuple(figures), needed=needed, passed=sum(f.holds for f in figures) >= needed)


def figure(fmt: Format, jsonrag: float | None, standard: float | None) -> FormatCheck:
    holds = jsonrag is not None and standard is not None and jsonrag >= standard
    return FormatCheck(format=fmt, jsonrag=jsonrag, standard=standard, holds=holds)


def check_one(standard: Choices, product: ProductChoices) -> Check:
    """jsonrag tuned's every-field score against standard tuned's on the four formats with retrieval gold."""
    ours = {c.format: c.every_field for c in product.choices if c.basis == "tuned"}
    theirs = {c.format: c.every_field for c in standard.choices if c.basis == "tuned"}
    return judge_figures(
        "check 1", [figure(f, ours.get(f), theirs.get(f)) for f in CHECK_ONE_FORMATS], CHECK_ONE_NEEDED
    )


def sides_of(row: Row, standard: Choices, product: ProductChoices) -> list[tuple[Side, str]]:
    """The retrieved columns whose setting the row was scored at, each with the ranking the row used: a column's setting
    at another ranking is still that column's, which is how a ranking is compared (the shipped setting can also be the
    tuned one)."""
    if row.rung == "standard":
        if row.chunker == STORED_TEXT:
            return [("standard default", row.ranking)]
        tuned = next(c.setting for c in standard.choices if c.format == row.format)
        is_tuned = (row.chunker, row.size, row.k) == (tuned.pipeline.chunker, tuned.pipeline.size, tuned.k)
        return [("standard tuned", row.ranking)] if is_tuned else []
    if row.setting is None:
        return []
    columns: tuple[tuple[Side, ProductSetting], ...] = (
        ("jsonrag default", SHIPPED_SETTING),
        ("jsonrag tuned", product.setting_of(row.format)),
    )
    return [
        (side, row.setting.ranking_label) for side, each in columns if row.setting.beside_ranking == each.beside_ranking
    ]


class Recall(Frozen):
    """The share of a column's questions at one ranking whose first gold piece arrives within 5 and within 10 ranks, and
    their every-field score, over one of the three subsets of questions."""

    format: Format
    side: Side
    ranking: str
    subset: Subset
    questions: int
    at_5: float
    at_10: float
    every_field: float


def recall(
    rows: Iterable[Row], standard: Choices, product: ProductChoices, run_zero: frozenset[str] = frozenset()
) -> list[Recall]:
    """Per format, column, ranking and subset of questions (run 0's drawn ones are `run_zero`)."""
    found: dict[tuple[Format, Side, str, Subset], list[Row]] = defaultdict(list)
    for row in rows:
        if row.every_field is not None:
            subsets: tuple[Subset, ...] = ("all questions", RUN_ZERO if row.question in run_zero else NEVER_DRAWN)
            for side, ranking in sides_of(row, standard, product):
                for subset in subsets:
                    found[row.format, side, ranking, subset].append(row)
    at_5, at_10 = RECALL_RANKS
    return [
        Recall(
            format=fmt,
            side=side,
            ranking=ranking,
            subset=subset,
            questions=len(each),
            at_5=fmean(r.first_gold is not None and r.first_gold <= at_5 for r in each),
            at_10=fmean(r.first_gold is not None and r.first_gold <= at_10 for r in each),
            every_field=fmean(r.every_field is True for r in each),
        )
        for (fmt, side, ranking, subset), each in sorted(
            found.items(), key=lambda item: (item[0][0], SIDES.index(item[0][1]), item[0][2], SUBSETS.index(item[0][3]))
        )
    ]


def write_tables(rows: Sequence[Row], standard: Choices, product: ProductChoices) -> str:
    """The standard cells as the run 0 table writes them, then each product setting's figures per format."""
    lines = [write_table(tabulate([r for r in rows if r.rung == "standard"], standard)), ""]
    lines += ["format | jsonrag setting | questions | every field | fraction | chosen", "-|-|-|-|-|-"]
    cells: dict[tuple[Format, ProductSetting], list[Row]] = defaultdict(list)
    for row in rows:
        if row.setting is not None and row.every_field is not None and row.budget == CHOICE_BUDGET:
            cells[row.format, row.setting].append(row)
    for (fmt, setting), found in sorted(cells.items(), key=lambda i: (i[0][0], PRODUCT_GRID.index(i[0][1]))):
        chosen = "chosen" if setting == product.setting_of(fmt) else ""
        every = fmean(r.every_field is True for r in found)
        lines.append(
            f"{fmt} | {setting.label} | {len(found)} | {every:.3f} | {fmean(r.fraction or 0.0 for r in found):.3f} | {chosen}"
        )
    return "\n".join(lines) + "\n"
