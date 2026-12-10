"""Run 1's retrieval sweep at 8,000 tokens and what it decides: both tuned choices, check 1 and the recall figures.

Every question with retrieval gold is scored under the standard default (the stored file text, the 1,000-character
splitter, embedding ranking, until full), every standard pipeline at k of 5, 10, 20 and until full, and jsonrag at each of
the 64 run-time settings (spec Behaviour 12-14). A scope's questions are swept together and one product retriever is held
at a time, so the 64 builds of a scope never sit in memory side by side (spec Failure 40).

jsonrag tuned is the setting with the highest every-field score on a format's tuning questions (ties: the higher fraction,
then the grid's order); a format with no tuning rows takes the setting chosen for the most shipped formats, the rule that
picks its standard tuned pipeline. Check 1 passes when jsonrag tuned is at least standard tuned on 2 of the 4 formats.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from statistics import fmean
from typing import Literal

from jsonrag.contracts import Frozen
from jsonrag_eval.question_sets import SHIPPED, UNSEEN, Format, SplitQuestion
from jsonrag_eval.rerun_product import PRODUCT_GRID, SHIPPED_SETTING, ProductSetting
from jsonrag_eval.sweep import STANDARD_PIPELINES, Pipeline, Row, Sweeper, make_row
from jsonrag_eval.sweep_choice import CHOICE_BUDGET, CHOICE_TOP_KS, Choices, Setting, tabulate, write_table
from jsonrag_eval.sweep_chunkers import STORED_CHARS, STORED_TEXT
from jsonrag_eval.sweep_rungs import UNTIL_FULL, assemble
from jsonrag_eval.sweep_scoring import score_context

STANDARD_DEFAULT = Pipeline(chunker=STORED_TEXT, size=STORED_CHARS, ranking="embedding")
CHECK_ONE_FORMATS: tuple[Format, ...] = ("openapi-small", "openapi-large", "crd", "cyclonedx")
CHECK_ONE_NEEDED = 2
RECALL_RANKS = (5, 10)
Side = Literal["standard default", "standard tuned", "jsonrag default", "jsonrag tuned"]
SIDES: tuple[Side, ...] = ("standard default", "standard tuned", "jsonrag default", "jsonrag tuned")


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
    """The held-out rows of the four retrieved columns' settings only, which the report's recall figures read."""
    tuned = {c.format: c.setting for c in standard.choices}
    for scope in by_scope(sweeper, questions):
        fmt = scope[0].format
        grid = tuple(dict.fromkeys((SHIPPED_SETTING, product.setting_of(fmt))))
        yield from scope_rows(sweeper, scope, (tuned[fmt].pipeline,), grid)


class ProductChoice(Frozen):
    format: Format
    setting: ProductSetting
    basis: Literal["tuned", "most shipped formats"]
    every_field: float | None = None
    wins: int | None = None


class ProductChoices(Frozen):
    """What tuning chose for jsonrag tuned, written once and read by every later step."""

    choices: tuple[ProductChoice, ...]

    def setting_of(self, fmt: Format) -> ProductSetting:
        return next(c.setting for c in self.choices if c.format == fmt)


def choose_product(rows: Iterable[Row]) -> ProductChoices:
    """jsonrag tuned per format, from the rows at the choice budget; ValueError for a held-out row, so that no choice
    rests on one."""
    grouped: dict[Format, dict[ProductSetting, list[Row]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.split != "tuning":
            raise ValueError(f"row of {row.question} is a {row.split} row: a choice reads tuning rows only")
        if row.setting is not None and row.every_field is not None and row.budget == CHOICE_BUDGET:
            grouped[row.format][row.setting].append(row)
    scores = {
        fmt: {
            s: (fmean(r.every_field is True for r in found), fmean(r.fraction or 0.0 for r in found))
            for s, found in each.items()
        }
        for fmt, each in grouped.items()
    }
    tuned = {
        fmt: max(scores[fmt], key=lambda s: (scores[fmt][s], -PRODUCT_GRID.index(s)))
        for fmt in SHIPPED
        if fmt in scores
    }
    choices = [
        ProductChoice(format=fmt, setting=s, basis="tuned", every_field=scores[fmt][s][0]) for fmt, s in tuned.items()
    ]
    if tuned:
        wins: dict[ProductSetting, int] = defaultdict(int)
        for setting in tuned.values():
            wins[setting] += 1
        mean = {s: fmean(scores[fmt][s][0] for fmt in tuned if s in scores[fmt]) for s in wins}
        winner = max(wins, key=lambda s: (wins[s], mean[s], -PRODUCT_GRID.index(s)))
        choices += [
            ProductChoice(format=fmt, setting=winner, basis="most shipped formats", wins=wins[winner])
            for fmt in (*SHIPPED, *UNSEEN)
            if fmt not in tuned
        ]
    return ProductChoices(choices=tuple(choices))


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


def sides_of(row: Row, standard: Choices, product: ProductChoices) -> list[Side]:
    """The retrieved columns whose setting the row was scored at (the shipped setting can also be the tuned one)."""
    if row.rung == "standard":
        if row.chunker == STORED_TEXT:
            return ["standard default"]
        assert row.chunker and row.size and row.k
        setting = Setting(pipeline=Pipeline(chunker=row.chunker, size=row.size, ranking=row.ranking), k=row.k)
        chosen = {(c.format, c.setting) for c in standard.choices}
        return ["standard tuned"] if (row.format, setting) in chosen else []
    found: list[Side] = []
    if row.setting == SHIPPED_SETTING:
        found.append("jsonrag default")
    if row.setting is not None and row.setting == product.setting_of(row.format):
        found.append("jsonrag tuned")
    return found


class Recall(Frozen):
    """The share of a column's questions whose first gold piece arrives within 5 and within 10 ranks."""

    format: Format
    side: Side
    questions: int
    at_5: float
    at_10: float


def recall(rows: Iterable[Row], standard: Choices, product: ProductChoices) -> list[Recall]:
    ranks: dict[tuple[Format, Side], list[int | None]] = defaultdict(list)
    for row in rows:
        if row.every_field is not None:
            for side in sides_of(row, standard, product):
                ranks[row.format, side].append(row.first_gold)
    at_5, at_10 = RECALL_RANKS
    return [
        Recall(
            format=fmt,
            side=side,
            questions=len(found),
            at_5=fmean(r is not None and r <= at_5 for r in found),
            at_10=fmean(r is not None and r <= at_10 for r in found),
        )
        for (fmt, side), found in sorted(ranks.items(), key=lambda item: (item[0][0], SIDES.index(item[0][1])))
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
