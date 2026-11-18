"""The card's pre-registered decision rule (P1-retrieval, Decision rule, with Addendum 1), applied to per-cell summaries
with no person choosing: the runner calls it between stages and VERDICT.md reports what it decided. Only rows on the
decision set (CellSummary.is_decisive) decide anything; the rest are reported."""

from collections.abc import Iterable, Sequence
from math import inf, isclose
from typing import Literal

from pydantic import Field

from jsonrag.contracts import Frozen
from jsonrag_eval.queries import Workload
from p1_retrieval.contracts import Cell, CellSummary, Stage

MARGIN = 0.03
LATENCY_LIMIT = 0.25
FALSE_NEGATIVE_LIMIT = 0.02
CARRIED_AT_MOST = 2
RECHECK_WORKLOADS: tuple[Workload, ...] = ("w-guru", "w-rest")
CONTROL = Cell(partition="recursive-json", embedded_text=None, breadcrumb="none", retriever="dense", filter="off")
COMPARATOR = Cell(partition="operation", embedded_text="full", breadcrumb="none", retriever="dense", filter="off")


def is_within_margin(difference: float) -> bool:
    """Whether two recall@10 values differing by this much tie under the card's margin; exactly 3 points is a tie,
    and isclose keeps a float difference such as 0.80 - 0.77 from falling just outside."""
    return abs(difference) <= MARGIN or isclose(abs(difference), MARGIN)


class Disqualified(Frozen):
    cell: Cell
    reasons: tuple[str, ...]
    has_failed_filter: bool = Field(description="The filter false-negative rate is among the reasons (ruling R23).")


class GridDecision(Frozen):
    """What the rule decides from the grid."""

    disqualified: tuple[Disqualified, ...]
    ranked: tuple[Cell, ...]
    carried: tuple[Cell, ...]
    best_full: Cell | None
    best_long: Cell | None
    conditional: tuple[Cell, ...]


class Comparison(Frozen):
    """Two configurations' recall@10 on one workload, judged against the margin."""

    workload: Workload
    cell: Cell
    versus: Cell
    recall: float
    versus_recall: float

    @property
    def outcome(self) -> Literal["beats", "ties", "loses"]:
        difference = self.recall - self.versus_recall
        if is_within_margin(difference):
            return "ties"
        return "beats" if difference > 0 else "loses"


class Confirmation(Frozen):
    """The confirmation clause and the breadcrumb fallback on W-REST and W-SOC."""

    comparisons: tuple[Comparison, ...]
    flips: tuple[Workload, ...]
    breadcrumb: tuple[Comparison, ...]
    fallback: tuple[Cell, ...]
    unjudged: tuple[Cell, ...]


class Recheck(Frozen):
    """The embedding re-check: each carried configuration against the best E = full and the best H = long cell."""

    embedded_text: tuple[Comparison, ...]
    breadcrumb: tuple[Comparison, ...]

    @property
    def interactions(self) -> tuple[Comparison, ...]:
        return tuple(c for c in (*self.embedded_text, *self.breadcrumb) if c.outcome == "loses")


def select(summaries: Iterable[CellSummary], stage: Stage) -> list[CellSummary]:
    """The stage's rows on the decision set, the only rows the rule reads."""
    return [row for row in summaries if row.stage == stage and row.is_decisive]


def _sort_key(row: CellSummary) -> tuple[float, float, int, bool, bool, bool, str]:
    """The card's order after the margin: recall@10 per 1k injected tokens, recall@5 on human-style queries, then
    complexity (fewer indexes, no breadcrumb, one view, dense-only), then the cell id (ruling R4)."""
    human = row.human_recall_at_5
    cell = row.cell
    return (
        -row.per_1k,
        -human if human is not None else inf,
        row.indexes,
        cell.breadcrumb != "none",
        cell.embedded_text == "multi-view",
        cell.retriever != "dense",
        cell.id,
    )


def rank(rows: Sequence[CellSummary]) -> list[CellSummary]:
    """The rows whose recall@10 is within the margin of the best, in the card's order."""
    if not rows:
        return []
    best = max(row.overall.recall[10] for row in rows)
    return sorted((r for r in rows if is_within_margin(best - r.overall.recall[10])), key=_sort_key)


def _disqualify(rows: Sequence[CellSummary]) -> list[Disqualified]:
    slowest: dict[str, CellSummary] = {}
    for row in rows:
        if row.cell.retriever not in slowest or row.latency_p95 > slowest[row.cell.retriever].latency_p95:
            slowest[row.cell.retriever] = row
    disqualified = []
    for row in rows:
        failed = (check for check in row.checks if not check.has_passed)
        reasons = [f"failed correctness check {check.name}: {check.detail}" for check in failed]
        rate = row.filter_false_negative_rate
        has_failed_filter = rate is not None and rate > FALSE_NEGATIVE_LIMIT
        if has_failed_filter:
            reasons.append(f"filter false-negative rate {rate:.1%} above {FALSE_NEGATIVE_LIMIT:.0%}")
        worst = slowest[row.cell.retriever]
        if worst.latency_p95 > LATENCY_LIMIT:
            reasons.append(
                f"retriever {row.cell.retriever} p95 latency {worst.latency_p95 * 1000:.0f} ms (in {worst.cell.id}) "
                f"above {LATENCY_LIMIT * 1000:.0f} ms"
            )
        if reasons:
            disqualified.append(
                Disqualified(cell=row.cell, reasons=tuple(reasons), has_failed_filter=has_failed_filter)
            )
    return disqualified


def _find_conditional(rows: Sequence[CellSummary]) -> list[Cell]:
    """The H = short cells to add: one for each P, E, R, F whose H none and H long recall@10 differ outside the
    margin. Short rows are ignored, so the rule applied again after they ran names the same cells."""
    recall = {row.cell: row.overall.recall[10] for row in rows}
    short = []
    for cell, long_recall in recall.items():
        none_recall = recall.get(cell.model_copy(update={"breadcrumb": "none"}))
        if cell.breadcrumb != "long" or none_recall is None:
            continue
        if not is_within_margin(long_recall - none_recall):
            short.append(cell.model_copy(update={"breadcrumb": "short"}))
    return sorted(short, key=lambda cell: cell.id)


def decide(summaries: Iterable[CellSummary]) -> GridDecision:
    """The rule over the grid rows on the decision set: disqualified cells with their reasons, the eligible cells
    within the margin in the card's order, the carried configurations (the top two, or one when only one is
    eligible), the best E = full and the best H = long cell among dense cells with F as the first carried
    configuration has it, and the H = short cells the conditional adds."""
    rows = select(summaries, "grid")
    disqualified = _disqualify(rows)
    excluded = {entry.cell.id for entry in disqualified}
    eligible = [row for row in rows if row.cell.id not in excluded]
    ranked = [row.cell for row in rank(eligible)]
    carried = ranked[:CARRIED_AT_MOST]
    best_full = best_long = None
    if carried:
        dense = [row for row in eligible if row.cell.retriever == "dense" and row.cell.filter == carried[0].filter]
        best_full = next((row.cell for row in rank([r for r in dense if r.cell.embedded_text == "full"])), None)
        best_long = next((row.cell for row in rank([r for r in dense if r.cell.breadcrumb == "long"])), None)
    return GridDecision(
        disqualified=tuple(disqualified),
        ranked=tuple(ranked),
        carried=tuple(carried),
        best_full=best_full,
        best_long=best_long,
        conditional=tuple(_find_conditional(rows)),
    )


type Keyed = dict[tuple[Workload, Cell], CellSummary]


def _compare(rows: Keyed, workload: Workload, cell: Cell, versus: Cell) -> Comparison:
    """A missing row raises: the run enters a stage only when every cell of the stage before it finished."""
    for needed in (cell, versus):
        if (workload, needed) not in rows:
            raise ValueError(f"no {workload} row for {needed.id} in this stage's summaries")
    return Comparison(
        workload=workload,
        cell=cell,
        versus=versus,
        recall=rows[workload, cell].overall.recall[10],
        versus_recall=rows[workload, versus].overall.recall[10],
    )


def confirm(decision: GridDecision, summaries: Iterable[CellSummary]) -> Confirmation:
    """The confirmation on W-REST and W-SOC: each carried configuration against the control cell and operation + full
    + dense (beat or tie within the margin, or lose); the workloads where the rule's order of the carried
    configurations flips, which keeps both carried; and the breadcrumb fallback, which sets H none for the dense text
    of a carried configuration none of whose H levels beats or ties its H = none sibling on both workloads."""
    rows: Keyed = {(row.workload, row.cell): row for row in select(summaries, "confirmation")}
    workloads: tuple[Workload, ...] = ("w-rest", "w-soc")
    comparisons = [
        _compare(rows, workload, cell, versus)
        for workload in workloads
        for cell in decision.carried
        for versus in (CONTROL, COMPARATOR)
        if cell != versus
    ]
    flips: tuple[Workload, ...] = tuple(
        workload
        for workload in workloads
        if decision.carried and rank([rows[workload, cell] for cell in decision.carried])[0].cell != decision.carried[0]
    )
    breadcrumb: list[Comparison] = []
    fallback, unjudged = [], []
    for cell in decision.carried:
        if cell.breadcrumb == "none":
            continue
        sibling = cell.model_copy(update={"breadcrumb": "none"})
        if not all((workload, sibling) in rows for workload in workloads):
            unjudged.append(cell)
            continue
        levels = (cell.model_copy(update={"breadcrumb": level}) for level in ("short", "long"))
        judged = [
            [_compare(rows, workload, level, sibling) for workload in workloads]
            for level in levels
            if all((workload, level) in rows for workload in workloads)
        ]
        breadcrumb += [comparison for compared in judged for comparison in compared]
        if all(any(c.outcome == "loses" for c in compared) for compared in judged):
            fallback.append(cell)
    return Confirmation(
        comparisons=tuple(comparisons),
        flips=flips,
        breadcrumb=tuple(breadcrumb),
        fallback=tuple(fallback),
        unjudged=tuple(unjudged),
    )


def recheck(decision: GridDecision, summaries: Iterable[CellSummary]) -> Recheck:
    """The embedding re-check on its decision rows, W-GURU's decision set and W-REST: each carried configuration
    against the best E = full cell where its E is not full, and against the best H = long cell where its H is not
    long. A loss beyond the margin is an E x M or H x M interaction for Gate 2. A re-checked configuration without
    a decisive row on either workload raises, as in the confirmation."""
    rows: Keyed = {(row.workload, row.cell): row for row in select(summaries, "recheck")}
    rechecked = [*decision.carried, *(c for c in (decision.best_full, decision.best_long) if c is not None)]
    for workload in RECHECK_WORKLOADS:
        for cell in rechecked:
            if (workload, cell) not in rows:
                raise ValueError(f"no {workload} row for {cell.id} in the re-check's summaries")
    pairs = {"embedded_text": (decision.best_full, "full"), "breadcrumb": (decision.best_long, "long")}
    compared: dict[str, list[Comparison]] = {}
    for factor, (alternative, level) in pairs.items():
        compared[factor] = [
            _compare(rows, workload, cell, alternative)
            for cell in decision.carried
            if alternative is not None and getattr(cell, factor) not in (None, level)
            for workload in RECHECK_WORKLOADS
        ]
    return Recheck(embedded_text=tuple(compared["embedded_text"]), breadcrumb=tuple(compared["breadcrumb"]))
