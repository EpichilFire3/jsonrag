"""The pre-registered decision rule of stage 2b (the P2-assembly spec, requirements 20, 23 to 27, 42, 43, 47 and 66 to 67,
Addendum 8's 74 to 76): every non-anchor cell is compared with the anchor per model and metric, paired by task, and the
outcomes choose the default cell, a second configuration for the small model and the default budget.

`decide` is pure over the recorded tables (graded rows, stage 2a's per-operation rows, the run's status), so rerunning
it on them gives every contrast, the default and the second configuration again. The graded rows are the six cells'
and, once it has run, the convergence cell's, told apart by label. The convergence cell is the one thing it cannot
settle alone: when the two single-factor winners are not one tested cell it names the cell to run and returns no
default; the caller runs that cell (one cell, no repeat) and calls `decide` again with its rows.

A run that is not complete (stopped at the spend cap or the wall clock, or paused) chooses no default. In a complete
run every plan cell and the anchor have graded rows on every pinned model and both metrics, else IncompleteScores.

Reading, grading and the paid convergence run are `decision_run`'s, not this module's."""

import hashlib
import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal, NamedTuple, get_args

import numpy as np

from jsonrag_eval.pinned import PINS
from p2_assembly.grading import GradedRow
from p2_assembly.operation_rows import OperationRow, p95_tokens
from p2_assembly.phase_0 import SMALL_MODEL
from p2_assembly.plan_2b import ANCHOR, Cell, Plan2b
from p2_assembly.stage_2b import RunStatus, State

MODELS = tuple(PINS)
LARGE_MODELS = tuple(model for model in MODELS if model != SMALL_MODEL)  # the pinned models but the small one
MARGIN_POINTS = 3
ALPHA = 0.05
RESAMPLES = 10_000
TIE = 1.02  # requirement 24: p95 token differences under 2 percent tie
POLICY_COMPLEXITY = ("pointers", "inline-stub", "budgeted-1k")  # requirement 75, least complex first
SERIALISATION_COMPLEXITY = ("minified", "pretty", "unquoted")  # then the sixth, whichever it is

Metric = Literal["request validity", "factual accuracy"]
METRICS: tuple[Metric, ...] = get_args(Metric)
Outcome = Literal["clearly worse", "clearly better", "equivalent", "unresolved"]
Scores = Mapping[tuple[str, Metric, str], Mapping[str, bool]]  # (model, metric, cell label) -> task -> strict score


class DecisionInputError(Exception):
    """The tables the rule reads are partial or an earlier stage's record is missing: a defect upstream of the rule,
    stopped on as requirement 32 stops on stage 2a's, never decided around."""


class MissingOperationRows(DecisionInputError):
    """Stage 2a has no row of the convergence cell over the 2b task operations."""


class IncompleteScores(DecisionInputError):
    """A plan cell or the anchor has no graded rows on a pinned model and metric of a complete run."""


class NoSharedTasks(DecisionInputError):
    """A cell and the anchor have no task in common on a model and metric, so nothing is paired."""


class Contrast(NamedTuple):
    """One cell against the anchor on one model and metric. `p` is the p value the outcome used: Holm-adjusted for the
    six-cell stage's cells, the raw one for the convergence cell. Points are percentage points."""

    model: str
    metric: Metric
    cell: Cell
    tasks: int
    delta: float
    low: float  # the 95 percent paired bootstrap interval
    high: float
    raw_p: float
    p: float
    outcome: Outcome


@dataclass(frozen=True)
class Decision:
    state: State
    reason: str = ""  # why a run that is not complete chose nothing
    contrasts: tuple[Contrast, ...] = ()
    eliminated: tuple[Cell, ...] = ()
    policy_winner: Cell | None = None
    serialisation_winner: Cell | None = None
    convergence: Cell | None = None  # the cell to run, or that ran
    convergence_note: str = ""  # why the cell did not run or what is awaited
    default: Cell | None = None
    second: Cell | None = None
    budget: Literal["1k", "4k"] | None = None
    budget_note: str = ""


def compute_sign_flip_p(diffs: np.ndarray) -> float:
    """Requirement 74: the exact two-sided sign-flip p of the paired differences, a binomial test on the non-zero ones."""
    nonzero = int(np.count_nonzero(diffs))
    spread = abs(2 * int(np.count_nonzero(diffs > 0)) - nonzero)
    extreme = sum(math.comb(nonzero, ups) for ups in range(nonzero + 1) if abs(2 * ups - nonzero) >= spread)
    return extreme / 2**nonzero


def correct_holm(p_values: Sequence[float]) -> list[float]:
    """Step-down adjusted p values, kept monotone."""
    adjusted = [0.0] * len(p_values)
    running = 0.0
    for rank, index in enumerate(sorted(range(len(p_values)), key=p_values.__getitem__)):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def bootstrap_sums(diffs: np.ndarray, identity: str) -> tuple[float, float]:
    """Percentile bounds of the resampled net task counts, seeded by the contrast's own identity so it reruns alone."""
    seed = int.from_bytes(hashlib.sha256(identity.encode()).digest()[:8])
    resamples = np.random.default_rng(seed).integers(0, len(diffs), size=(RESAMPLES, len(diffs)))
    sums = diffs[resamples].sum(axis=1)
    return float(np.percentile(sums, 2.5)), float(np.percentile(sums, 97.5))


class _Pair(NamedTuple):
    diffs: np.ndarray
    raw_p: float
    low: float  # net task counts
    high: float


def _pair_scores(model: str, metric: Metric, cell: Cell, scores: Scores, subset: str | None = None) -> _Pair:
    if (model, metric, ANCHOR.label) not in scores or (model, metric, cell.label) not in scores:
        missing = ANCHOR if (model, metric, ANCHOR.label) not in scores else cell
        raise IncompleteScores(f"{missing.label} has no graded rows for {metric} on {model}")
    anchor, own = scores[model, metric, ANCHOR.label], scores[model, metric, cell.label]
    if not anchor.keys() & own.keys():
        raise NoSharedTasks(f"{cell.label} and the anchor share no task for {metric} on {model}")
    diffs = np.array([int(own[task]) - int(anchor[task]) for task in sorted(anchor.keys() & own.keys())])
    subset = subset or ("llm-style" if metric == "request validity" else "all")
    low, high = bootstrap_sums(diffs, f"{model}|{metric}|{cell.label}|{subset}")
    return _Pair(diffs, compute_sign_flip_p(diffs), low, high)


def _make_contrast(model: str, metric: Metric, cell: Cell, pair: _Pair, p: float) -> Contrast:
    tasks, net = len(pair.diffs), int(pair.diffs.sum())
    # Thresholds are compared on integer counts: a loss above 3 points is a net loss above 3n/100 tasks.
    if 100 * net < -MARGIN_POINTS * tasks and p < ALPHA:
        outcome: Outcome = "clearly worse"
    elif 100 * net > MARGIN_POINTS * tasks and p < ALPHA:
        outcome = "clearly better"
    elif 100 * pair.low >= -MARGIN_POINTS * tasks and 100 * pair.high <= MARGIN_POINTS * tasks:
        outcome = "equivalent"
    else:
        outcome = "unresolved"
    return Contrast(
        model,
        metric,
        cell,
        tasks,
        100 * net / tasks,
        100 * pair.low / tasks,
        100 * pair.high / tasks,
        pair.raw_p,
        p,
        outcome,
    )


def read_scores(rows: Sequence[GradedRow], plan: Plan2b) -> Scores:
    """Strict scores by model, metric and cell, A/A repeats left out. Request validity is decided on the llm-style
    request tasks alone (requirement 42); human-style tasks do not enter."""
    llm_style = {task.query_id for task in plan.request_tasks if task.style == "llm"}
    scores: dict[tuple[str, Metric, str], dict[str, bool]] = {}
    for row in rows:
        if row.is_repeat or (row.kind == "request" and row.task not in llm_style):
            continue
        metric: Metric = "request validity" if row.kind == "request" else "factual accuracy"
        scores.setdefault((row.model, metric, row.cell), {})[row.task] = row.strict
    return scores


def compare_subset(
    model: str, metric: Metric, cell: Cell, scores: Scores, tasks: Collection[str], subset: str
) -> Contrast | None:
    """One cell against the anchor over the given tasks alone, uncorrected, the bootstrap seeded by `subset` as well as
    the contrast's identity (requirement 74). Descriptive or exploratory: no decision reads it. None when no task of
    the subset has rows on both cells."""
    keys: list[tuple[str, Metric, str]] = [(model, metric, ANCHOR.label), (model, metric, cell.label)]
    kept: Scores = {key: {task: s for task, s in scores.get(key, {}).items() if task in tasks} for key in keys}
    if not kept[keys[0]].keys() & kept[keys[1]].keys():
        return None
    pair = _pair_scores(model, metric, cell, kept, subset)
    return _make_contrast(model, metric, cell, pair, pair.raw_p)


def _compute_six_cell_contrasts(plan: Plan2b, scores: Scores) -> list[Contrast]:
    """The non-anchor cells, Holm-corrected within one model and metric (requirement 23). IncompleteScores when the
    anchor or a cell has no rows on a pinned model and metric."""
    contrasts = []
    for model in MODELS:
        for metric in METRICS:
            cells = plan.cells[1:]
            pairs = [_pair_scores(model, metric, cell, scores) for cell in cells]
            adjusted = correct_holm([pair.raw_p for pair in pairs])
            contrasts += [_make_contrast(model, metric, cell, pair, p) for cell, pair, p in zip(cells, pairs, adjusted)]
    return contrasts


def _compute_convergence_contrasts(cell: Cell, scores: Scores) -> list[Contrast]:
    """A single contrast per model and metric, outside the Holm family (requirement 26)."""
    return [
        _make_contrast(model, metric, cell, pair, pair.raw_p)
        for model in MODELS
        for metric in METRICS
        for pair in [_pair_scores(model, metric, cell, scores)]
    ]


class _Evidence(NamedTuple):
    outcomes: Mapping[tuple[str, Metric, Cell], Outcome]
    tokens: Mapping[Cell, float]  # p95 o200k_base over the 2b task operations; inf when no render has a count

    def is_worse(self, cell: Cell, models: Sequence[str]) -> bool:
        """The cell is clearly worse on any of the models, on either metric."""
        return any(
            self.outcomes.get((model, metric, cell)) == "clearly worse" for model in models for metric in METRICS
        )

    def is_better(self, cell: Cell, models: Sequence[str], metric: Metric) -> bool:
        """The cell is clearly better on the metric on every one of the models; the anchor never is."""
        return all(self.outcomes.get((model, metric, cell)) == "clearly better" for model in models)

    def pick(self, cells: Sequence[Cell], models: Sequence[str]) -> Cell:
        """Requirement 24's order: clearly better on request validity, then on factual accuracy, then the lowest p95
        tokens, with lower complexity breaking a tie and, among several clearly better, the fewest tokens first."""
        for metric in METRICS:
            better = [cell for cell in cells if self.is_better(cell, models, metric)]
            if better:
                return self._pick_cheapest(better)
        return self._pick_cheapest(cells)

    def _pick_cheapest(self, cells: Sequence[Cell]) -> Cell:
        low = min(self.tokens[cell] for cell in cells)
        tied = [cell for cell in cells if self.tokens[cell] == low or self.tokens[cell] < low * TIE]
        return min(tied, key=_rank_complexity)


def _rank_complexity(cell: Cell) -> tuple[int, int]:
    """Requirement 75: a cell ranks by its policy first, then its serialisation; the sixth ranks last."""
    serialisation = cell.serialisation
    return (
        POLICY_COMPLEXITY.index(cell.policy),
        SERIALISATION_COMPLEXITY.index(serialisation)
        if serialisation in SERIALISATION_COMPLEXITY
        else len(SERIALISATION_COMPLEXITY),
    )


def _has_passing_round_trips(rows: Sequence[OperationRow], cell: Cell, operations: frozenset[tuple[str, str]]) -> bool:
    """Requirement 67: stage 2a's rows over the 2b task operations. A render with no text (over the node cap) is not a
    failure; a genuine round-trip failure is. MissingOperationRows when the cell has no row at all, an upstream defect
    like those requirement 32 stops on."""
    own = [
        row for row in rows if (row.policy, row.serialisation) == cell and (row.document, row.operation) in operations
    ]
    if not own:
        raise MissingOperationRows(f"stage 2a has no rows of {cell.label} over the 2b task operations")
    return all(row.is_round_trip is not False for row in own)


def decide(
    graded: Sequence[GradedRow], plan: Plan2b, operation_rows: Sequence[OperationRow], status: RunStatus
) -> Decision:
    """The decision over the run's graded rows: the six cells' and, once it has run, the convergence cell's, told apart
    by label. A run that is not complete chooses no default (requirements 38, 45)."""
    if status.state != "complete":
        return Decision(status.state, f"the run is {status.state}: {status.reason or 'no reason recorded'}")
    scores = read_scores(graded, plan)
    contrasts = _compute_six_cell_contrasts(plan, scores)
    eliminated = _find_eliminated(contrasts)
    operations = frozenset((task.doc, task.operation) for task in (*plan.request_tasks, *plan.factual_tasks))

    def build_evidence(more: Sequence[Cell] = ()) -> _Evidence:
        return _Evidence(
            {(c.model, c.metric, c.cell): c.outcome for c in contrasts},
            {cell: p95_tokens(operation_rows, cell, operations) or math.inf for cell in (*plan.cells, *more)},
        )

    table = build_evidence()
    survivors = [cell for cell in plan.cells if cell not in eliminated]
    by_policy = [cell for cell in survivors if cell.serialisation == ANCHOR.serialisation]
    by_serialisation = [cell for cell in survivors if cell.policy == ANCHOR.policy]
    policy_winner = table.pick(by_policy, LARGE_MODELS)
    serialisation_winner = table.pick(by_serialisation, LARGE_MODELS)
    combination = Cell(policy_winner.policy, serialisation_winner.serialisation)
    budgeted = Cell("budgeted-1k", ANCHOR.serialisation)
    budget: Literal["1k", "4k"] = "4k" if table.is_worse(budgeted, LARGE_MODELS) else "1k"
    decision = Decision(
        "complete",
        contrasts=tuple(contrasts),
        eliminated=tuple(eliminated),
        policy_winner=policy_winner,
        serialisation_winner=serialisation_winner,
        budget=budget,
        budget_note="4k's accuracy is untested" if budget == "4k" else "",
    )
    if combination in plan.cells:
        return _with_second(decision, combination, plan, table)
    decision = replace(decision, convergence=combination)
    winners = [policy_winner, serialisation_winner]
    if not _has_passing_round_trips(operation_rows, combination, operations):
        note = f"{combination.label} has no passing round-trip rows over the 2b task operations, so it did not run"
        return _with_second(replace(decision, convergence_note=note), table.pick(winners, LARGE_MODELS), plan, table)
    if not any(row.cell == combination.label for row in graded):
        return replace(decision, convergence_note=f"{combination.label} must run, one cell and no repeat")
    contrasts += _compute_convergence_contrasts(combination, scores)
    table = build_evidence((combination,))
    if table.is_worse(combination, LARGE_MODELS):
        eliminated.append(combination)
        note = f"{combination.label} is clearly worse on DeepSeek or Gemma; the first-ranked single-factor winner is the default"
        decision = replace(decision, convergence_note=note)
        default = table.pick(winners, LARGE_MODELS)
    else:
        default = combination
    decision = replace(decision, contrasts=tuple(contrasts), eliminated=tuple(eliminated))
    return _with_second(decision, default, plan, table)


def _find_eliminated(contrasts: Sequence[Contrast]) -> list[Cell]:
    """Requirement 24: a cell clearly worse on DeepSeek or Gemma, on either metric."""
    return list(dict.fromkeys(c.cell for c in contrasts if c.model in LARGE_MODELS and c.outcome == "clearly worse"))


def _with_second(decision: Decision, default: Cell, plan: Plan2b, table: _Evidence) -> Decision:
    """Requirements 25, 47 and 76: a default clearly worse on gpt-oss-20b alone carries the best tested cell on it, over
    the cells not eliminated and not clearly worse there; the anchor stays a candidate."""
    candidates = [*plan.cells, *([decision.convergence] if decision.convergence in table.tokens else [])]
    pool = [cell for cell in candidates if cell not in decision.eliminated and not table.is_worse(cell, (SMALL_MODEL,))]
    second = table.pick(pool, (SMALL_MODEL,)) if table.is_worse(default, (SMALL_MODEL,)) else None
    return replace(decision, default=default, second=second)


def report(decision: Decision) -> str:
    """Each contrast's outcome, then the eliminations, winners, default, second configuration and budget."""
    if decision.default is None and decision.state != "complete":
        return f"no default: {decision.reason}"
    lines = [
        f"{c.model} {c.metric} {c.cell.label}: {c.delta:+.1f} points [{c.low:+.1f}, {c.high:+.1f}], "
        f"p {c.p:.4f}, {c.outcome}"
        for c in decision.contrasts
    ]
    lines.append("eliminated: " + (", ".join(cell.label for cell in decision.eliminated) or "none"))
    lines.append(
        f"policy winner {_format_cell(decision.policy_winner)}; serialisation winner {_format_cell(decision.serialisation_winner)}"
    )
    lines.append(f"convergence cell: {_format_cell(decision.convergence)} {decision.convergence_note}".rstrip())
    lines.append(f"default: {_format_cell(decision.default)}")
    lines.append(f"second configuration: {_format_cell(decision.second)}")
    lines.append(f"default budget: {decision.budget} {decision.budget_note}".rstrip())
    return "\n".join(lines)


def _format_cell(cell: Cell | None) -> str:
    return cell.label if cell else "none"
