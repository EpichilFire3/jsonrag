"""The pre-registered decision rules of the P3-agent card (spec requirements 24 to 32, 48, Addendum 2's 72): the screen's
lead, eliminations and runner-up, the explicit-pointers contrast, and converge's default configuration, minified outcome,
W-BIG veto and small-model configuration.

`decide` is pure over the recorded graded rows and the run's status, so rerunning it on them gives every contrast and
choice again with no call. Every comparison is paired by task, on llm-style and human-persona tasks together, and
Holm-corrected within one model and metric; success is the primary grade (success at limit 8). A run that is not
complete chooses nothing (requirement 48). The A/A repeat is read only as the noise floor and is never a candidate."""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple

import numpy as np

from jsonrag.contracts import Frozen
from p2_assembly.decision import (
    ALPHA,
    MARGIN_POINTS,
    TIE,
    bootstrap_sums,
    compute_sign_flip_p,
    correct_holm,
)
from p3_agent.plan_grading import PRIMARY_LIMIT, PlanGrade

DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GEMMA = "google/gemma-4-31b-it"
GPT_OSS = "openai/gpt-oss-20b"
SCREEN_MODELS = (DEEPSEEK, GPT_OSS)
LARGE_MODELS = (DEEPSEEK, GEMMA)
WHOLE_SPEC = "whole-spec"
POINTERS = "explicit-pointers"
MINIFIED_SUFFIX = "+minified"
# Requirement 32's last tie-break, least complex first; stands in for lines of code (ruling in the ticket's ledger).
COMPLEXITY = ("implicit", "explicit", "retriever-tool", "card+tools", "hybrid", WHOLE_SPEC, POINTERS)

Outcome = Literal["clearly worse", "clearly better", "equivalent", "unresolved"]
Stage = Literal["screen", "converge", "confirmation", "posterity"]


class DecisionInputError(Exception):
    """The recorded rows are partial: a defect upstream of the rule, never decided around."""


class GradedRow(Frozen):
    """One graded agent task: `grade` is plan_grading's `PlanGrade` (cell, model, task, tool calls, gold, selected and
    success), the rest is what the run records beside it. The serialisation is unquoted except in converge's minified
    cell. A cell that cannot run on a specification (whole-spec over 30,000 tokens) has no row."""

    grade: PlanGrade
    stage: Stage
    serialisation: Literal["unquoted", "minified"]
    workload: Literal["w-guru", "w-big"]
    style: Literal["llm", "human"]
    is_repeat: bool  # the A/A repeat of the anchor
    llm_calls: int
    prompt_tokens: int
    output_tokens: int
    cost: float
    providers: tuple[str, ...]
    seconds: float

    @property
    def cell(self) -> str:
        return self.grade.cell

    @property
    def model(self) -> str:
        return self.grade.model

    @property
    def task(self) -> str:
        return self.grade.task

    @property
    def gold(self) -> int:
        return self.grade.gold

    @property
    def selected(self) -> int:
        return self.grade.selected

    @property
    def tool_calls(self) -> int:
        return self.grade.tool_calls

    @property
    def is_finished(self) -> bool:
        return self.grade.is_finished

    @property
    def is_success(self) -> bool:
        return self.grade.is_success

    @property
    def label(self) -> str:
        return self.cell + (MINIFIED_SUFFIX if self.serialisation == "minified" else "")

    @property
    def tokens(self) -> int:
        return self.prompt_tokens + self.output_tokens

    def succeeds_at(self, limit: int) -> bool:
        return self.grade.succeeds_at(limit)

    @property
    def is_primary(self) -> bool:
        return self.succeeds_at(PRIMARY_LIMIT)


class RunStatus(Frozen):
    state: Literal["complete", "paused", "stopped"]
    reason: str = ""
    stage: str = ""
    commit: str = ""
    cap: float = 8.0  # the cap in force
    balance_before: float | None = None
    balance_after: float | None = None


class Contrast(NamedTuple):
    """`subject` against `base` on one model, paired by task. Points are percentage points; `p` is Holm-adjusted within
    the family the contrast was computed in."""

    model: str
    subject: str
    base: str
    tasks: int
    delta: float
    low: float  # the 95 percent paired bootstrap interval
    high: float
    raw_p: float
    p: float
    outcome: Outcome


class Pointers(NamedTuple):
    """Requirement 26: explicit-pointers against explicit on success and tokens, reported and deciding nothing."""

    success: Contrast
    tokens_pointers: float
    tokens_explicit: float


@dataclass(frozen=True)
class Floor:
    """The A/A repeat of the anchor against its first run: the noise a contrast has to exceed."""

    model: str
    tasks: int
    flips: int
    delta: float
    low: float
    high: float


@dataclass(frozen=True)
class ScreenDecision:
    lead: str
    pooled: Mapping[str, float]  # primary success pooled over both screen models, per lead candidate
    contrasts: tuple[Contrast, ...]
    eliminated: tuple[str, ...]
    runner_up: str | None  # named only when it is unresolved against the lead on either model
    pointers: tuple[Pointers, ...]


@dataclass(frozen=True)
class Veto:
    contrasts: tuple[Contrast, ...]  # the chosen configuration against each other candidate on W-BIG
    target: str | None  # the next-ranked eligible candidate
    is_triggered: bool
    note: str


@dataclass(frozen=True)
class ConvergeDecision:
    anchor: str
    minified: str
    runner_up: str | None
    contrasts: tuple[Contrast, ...]  # minified and the runner-up against the anchor on W-GURU
    out: tuple[str, ...]  # clearly worse than the anchor on DeepSeek or Gemma
    ranking: tuple[str, ...]  # W-GURU order over the candidates still in
    veto: Veto
    default: str
    small: str | None
    small_contrasts: tuple[Contrast, ...]
    floor: tuple[Floor, ...]

    @property
    def serialisation(self) -> str:
        return "minified" if self.default == self.minified else "unquoted"


@dataclass(frozen=True)
class Decision:
    state: str
    reason: str = ""
    screen: ScreenDecision | None = None
    converge: ConvergeDecision | None = None
    converge_note: str = ""


type Index = Mapping[tuple[str, str], Mapping[str, GradedRow]]  # (label, model) -> task -> row


def index_rows(rows: Sequence[GradedRow], stage: Stage, *, repeat: bool = False) -> Index:
    index: dict[tuple[str, str], dict[str, GradedRow]] = defaultdict(dict)
    for row in rows:
        if row.stage == stage and row.is_repeat == repeat:
            index[row.label, row.model][row.task] = row
    return index


def paired(
    index: Index, model: str, subject: str, base: str, keep: Callable[[GradedRow], bool] = lambda _: True
) -> np.ndarray:
    """Per shared task, the subject's primary success minus the base's."""
    own, other = index.get((subject, model)), index.get((base, model))
    if not own or not other:
        raise DecisionInputError(f"{subject if not own else base} has no rows on {model}")
    shared = sorted(task for task in own.keys() & other.keys() if keep(own[task]))
    if not shared:
        raise DecisionInputError(f"{subject} and {base} share no task on {model}")
    return np.array([int(own[task].is_primary) - int(other[task].is_primary) for task in shared])


def classify(diffs: np.ndarray, p: float, low: float, high: float) -> Outcome:
    """Integer counts against the margin: a loss above 3 points is a net loss above 3n/100 tasks."""
    tasks, net = len(diffs), int(diffs.sum())
    if 100 * net < -MARGIN_POINTS * tasks and p < ALPHA:
        return "clearly worse"
    if 100 * net > MARGIN_POINTS * tasks and p < ALPHA:
        return "clearly better"
    if 100 * low >= -MARGIN_POINTS * tasks and 100 * high <= MARGIN_POINTS * tasks:
        return "equivalent"
    return "unresolved"


def compare_pairs(
    index: Index,
    model: str,
    pairs: Sequence[tuple[str, str]],
    tag: str,
    keep: Callable[[GradedRow], bool] = lambda _: True,
) -> list[Contrast]:
    """Each (subject, base) pair on one model, Holm-corrected as one family. The bootstrap is seeded by the contrast's
    own identity, so it reruns alone."""
    diffs = [paired(index, model, subject, base, keep) for subject, base in pairs]
    bounds = [bootstrap_sums(d, f"{tag}|{model}|{s}|{b}") for d, (s, b) in zip(diffs, pairs, strict=True)]
    raw = [compute_sign_flip_p(d) for d in diffs]
    adjusted = correct_holm(raw)
    return [
        Contrast(
            model,
            subject,
            base,
            len(d),
            100 * int(d.sum()) / len(d),
            100 * low / len(d),
            100 * high / len(d),
            r,
            p,
            classify(d, p, low, high),
        )
        for d, (subject, base), (low, high), r, p in zip(diffs, pairs, bounds, raw, adjusted, strict=True)
    ]


def mean_of(index: Index, label: str, models: Sequence[str], value: Callable[[GradedRow], float]) -> float:
    rows = [row for model in models for row in index.get((label, model), {}).values()]
    return sum(map(value, rows)) / len(rows) if rows else float("inf")


def _complexity(label: str) -> tuple[int, bool]:
    cell = label.removesuffix(MINIFIED_SUFFIX)
    return COMPLEXITY.index(cell) if cell in COMPLEXITY else len(COMPLEXITY), label.endswith(MINIFIED_SUFFIX)


def order_cheapest(labels: Sequence[str], index: Index, models: Sequence[str]) -> list[str]:
    """Requirement 32: fewest tokens, differences under 2 percent tie, then LLM calls per task, then complexity."""
    left, ordered = list(labels), []
    while left:
        tokens = {label: mean_of(index, label, models, lambda row: row.tokens) for label in left}
        low = min(tokens.values())
        tied = [label for label in left if tokens[label] < low * TIE]
        best = min(
            tied, key=lambda label: (mean_of(index, label, models, lambda row: row.llm_calls), _complexity(label))
        )
        ordered.append(best)
        left.remove(best)
    return ordered


def _primary_rate(rows: Sequence[GradedRow]) -> float:
    return sum(row.is_primary for row in rows) / len(rows)


def decide_screen(rows: Sequence[GradedRow]) -> ScreenDecision:
    screen = [row for row in rows if row.stage == "screen" and row.model in SCREEN_MODELS]
    index = index_rows(rows, "screen")
    candidates = sorted({row.cell for row in screen} - {WHOLE_SPEC, POINTERS})
    if not candidates:
        raise DecisionInputError("the screen has no row of a cell that can lead")
    pooled = {cell: _primary_rate([row for row in screen if row.cell == cell]) for cell in candidates}
    models = SCREEN_MODELS

    def rank(cells: Sequence[str]) -> list[str]:
        """Highest pooled success first; cells with the same rate in requirement 32's order."""
        by_rate: dict[float, list[str]] = defaultdict(list)
        for cell in cells:
            by_rate[pooled[cell]].append(cell)
        return [c for rate in sorted(by_rate, reverse=True) for c in order_cheapest(by_rate[rate], index, models)]

    lead = rank(candidates)[0]
    others = [cell for cell in (*candidates, WHOLE_SPEC) if cell != lead and index.get((cell, DEEPSEEK))]
    contrasts = [
        c for model in models for c in compare_pairs(index, model, [(cell, lead) for cell in others], "screen")
    ]
    by_cell: dict[str, dict[str, Outcome]] = defaultdict(dict)
    for c in contrasts:
        by_cell[c.subject][c.model] = c.outcome
    eliminated = tuple(cell for cell in others if all(by_cell[cell][m] == "clearly worse" for m in models))
    survivors = [cell for cell in others if cell not in eliminated and cell != WHOLE_SPEC]
    best = rank(survivors)[0] if survivors else None
    is_carried = best is not None and any(outcome == "unresolved" for outcome in by_cell[best].values())
    pointers = tuple(
        Pointers(
            compare_pairs(index, model, [(POINTERS, "explicit")], "pointers")[0],
            mean_of(index, POINTERS, [model], lambda row: row.tokens),
            mean_of(index, "explicit", [model], lambda row: row.tokens),
        )
        for model in models
        if index.get((POINTERS, model))
    )
    return ScreenDecision(lead, pooled, tuple(contrasts), eliminated, best if is_carried else None, pointers)


def _outcomes(contrasts: Sequence[Contrast]) -> dict[tuple[str, str], Outcome]:
    return {(c.subject, c.model): c.outcome for c in contrasts}


def decide_converge(rows: Sequence[GradedRow], screen: ScreenDecision) -> ConvergeDecision:
    """Requirements 28 to 31 and 72 over the converge rows. The rows are the anchor (the lead, unquoted), the lead in
    minified, the runner-up when carried and the anchor's repeat."""
    anchor, minified, runner = screen.lead, screen.lead + MINIFIED_SUFFIX, screen.runner_up
    index = index_rows(rows, "converge")

    def guru(row: GradedRow) -> bool:
        return row.workload == "w-guru"

    def big(row: GradedRow) -> bool:
        return row.workload == "w-big"

    challengers = [minified, *([runner] if runner else [])]
    contrasts = [
        c
        for model in (*LARGE_MODELS, GPT_OSS)
        for c in compare_pairs(index, model, [(label, anchor) for label in challengers], "converge", guru)
    ]
    seen = _outcomes(contrasts)
    out = tuple(label for label in challengers if any(seen[label, m] == "clearly worse" for m in LARGE_MODELS))
    # Requirement 29: minified stands in the ranking only by being clearly better on both DeepSeek and Gemma.
    is_minified_in = all(seen[minified, m] == "clearly better" for m in LARGE_MODELS)
    pool = [anchor, *(c for c in challengers if c not in out and (c != minified or is_minified_in))]

    def rank(models: Sequence[str], labels: Sequence[str]) -> list[str]:
        better = [c for c in labels if c != anchor and all(seen[c, m] == "clearly better" for m in models)]
        rest = [c for c in labels if c not in better]
        return [*order_cheapest(better, index, models), *order_cheapest(rest, index, models)]

    ranking = rank(LARGE_MODELS, pool)
    chosen = ranking[0]

    # Requirement 72: the veto's target is the next-ranked eligible candidate, never the minified cell.
    versus = [label for label in (anchor, *challengers) if label != chosen]
    veto_contrasts = [
        c
        for model in LARGE_MODELS
        for c in compare_pairs(index, model, [(chosen, other) for other in versus], "veto", big)
    ]
    worse = {c.base for c in veto_contrasts if c.outcome == "clearly worse"}
    eligible = [label for label in ranking[1:] if label != minified]
    if eligible and eligible[0] in worse:
        veto = Veto(tuple(veto_contrasts), eligible[0], True, f"{chosen} is clearly worse on W-BIG than {eligible[0]}")
        chosen = eligible[0]
    elif not eligible and worse:
        note = (
            f"{chosen} is clearly worse on W-BIG than {', '.join(sorted(worse))}: triggered with no eligible candidate"
        )
        veto = Veto(tuple(veto_contrasts), None, True, note)
    else:
        veto = Veto(tuple(veto_contrasts), eligible[0] if eligible else None, False, "")

    small_contrasts = [
        c
        for model in (*LARGE_MODELS, GPT_OSS)
        for c in compare_pairs(index, model, [(chosen, other) for other in pool if other != chosen], "small", guru)
    ]
    rivals = _outcomes_by_base(small_contrasts)
    gains = [
        label
        for label in pool
        if label != chosen
        and rivals[label, GPT_OSS] == "clearly worse"
        and all(rivals[label, m] != "clearly worse" for m in LARGE_MODELS)
    ]
    small = rank((GPT_OSS,), gains)[0] if gains else None  # the best on gpt-oss under the same ranking
    return ConvergeDecision(
        anchor,
        minified,
        runner,
        tuple(contrasts),
        out,
        tuple(ranking),
        veto,
        chosen,
        small,
        tuple(small_contrasts),
        _floor(rows, anchor, index),
    )


def _outcomes_by_base(contrasts: Sequence[Contrast]) -> dict[tuple[str, str], Outcome]:
    return {(c.base, c.model): c.outcome for c in contrasts}


def _floor(rows: Sequence[GradedRow], anchor: str, index: Index) -> tuple[Floor, ...]:
    repeat = index_rows(rows, "converge", repeat=True)
    result = []
    for model in (*LARGE_MODELS, GPT_OSS):
        first, again = index.get((anchor, model), {}), repeat.get((anchor, model), {})
        shared = sorted(first.keys() & again.keys())
        if not shared:
            continue
        diffs = np.array([int(again[t].is_primary) - int(first[t].is_primary) for t in shared])
        low, high = bootstrap_sums(diffs, f"floor|{model}|{anchor}")
        n = len(shared)
        flips = sum(first[t].is_primary != again[t].is_primary for t in shared)
        result.append(Floor(model, n, flips, 100 * int(diffs.sum()) / n, 100 * low / n, 100 * high / n))
    return tuple(result)


def decide(rows: Sequence[GradedRow], status: RunStatus) -> Decision:
    """A run that is not complete chooses nothing (requirement 48). A complete run without converge rows has only the
    screen's findings."""
    if status.state != "complete":
        return Decision(status.state, f"the run is {status.state}: {status.reason or 'no reason recorded'}")
    screen = decide_screen(rows)
    if not any(row.stage == "converge" for row in rows):
        return Decision("complete", screen=screen, converge_note="converge has no rows")
    return Decision("complete", screen=screen, converge=decide_converge(rows, screen))
