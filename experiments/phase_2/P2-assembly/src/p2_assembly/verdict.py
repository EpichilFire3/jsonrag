"""VERDICT.md of the P2-assembly run (the P2-assembly spec, requirements 28 to 30a and 44 with Addendum 8's 70 and 77, and
the reporting lines of Addenda 3, 4, 5, 6 and 7): what the decision rule found, how results break down, the evidence on
each pre-registered hypothesis and what the run cannot claim. It decides nothing: the choice is the user's at Gate 2.

`render_verdict` is pure over `Inputs`, the recorded tables read back: the run's graded rows and status, the frozen plan,
stage 2a's tables and per-operation rows, its ceiling record and the task ids whose inline-stub text is what cycles-only
inlining gives. `write_verdict` reads those from a run directory and writes VERDICT.md beside the rows.

    python -m p2_assembly.verdict <run directory> <plan_2b.json> <stage 2a directory> <ceiling record>"""

import sys
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.pinned import PINS
from p1_retrieval.run import CORPUS, find_main_checkout
from p2_assembly.ceiling import CeilingRecord, read_ceiling
from p2_assembly.decision import (
    LARGE_MODELS,
    METRICS,
    MODELS,
    Contrast,
    Decision,
    Metric,
    Scores,
    compare_subset,
    read_scores,
)
from p2_assembly.decision_run import read_recorded_run
from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.grading import GradedRow
from p2_assembly.operation import measure_references
from p2_assembly.operation_rows import OPERATION_ROWS, OperationRow, p95_tokens
from p2_assembly.phase_0 import SMALL_MODEL, load_phase_0
from p2_assembly.plan_2b import ANCHOR, FIXED_CELLS, Cell, Plan2b
from p2_assembly.stage_2a_tables import (
    DOCUMENT_P95,
    DocumentP95,
    Stage2aTables,
    read_document_p95,
    read_stage_2a_tables,
)
from p2_assembly.stage_2b import RunStatus
from p2_assembly.tasks import CARD_COUNT

VERDICT = "VERDICT.md"
POINTERS = Cell("pointers", "minified")
BUDGETED = Cell("budgeted-1k", "minified")
PRETTY = Cell("inline-stub", "pretty")
UNQUOTED = Cell("inline-stub", "unquoted")
REQUEST: Metric = "request validity"
FACTUAL: Metric = "factual accuracy"
WORSE = "clearly worse"
STRIPE_TOKENS = 16_000
STRIPE_DOCUMENT = "stripe_spec3.json"  # the W-BIG file (eval/corpus/data/w-big) the hypothesis names
FACT_DEPTHS = {0: "depth 0", 1: "depth 1", 2: "depth 2 or more"}


@dataclass(frozen=True)
class Inputs:
    plan: Plan2b
    status: RunStatus
    graded: Sequence[GradedRow]
    decision: Decision
    operation_rows: Sequence[OperationRow]
    tables: Stage2aTables
    ceiling: CeilingRecord
    identical_text: frozenset[str]  # task ids whose operation's inline-stub text equals cycles-only inlining's
    documents: Sequence[DocumentP95] | None = None  # stage 2a's per-document p95; None when the table is absent


@dataclass(frozen=True)
class Tasks:
    """The plan's task ids in the groups the verdict reports. Human-style tasks are reported and decide nothing."""

    llm_by_depth: Mapping[str, frozenset[str]]
    human: frozenset[str]
    facts_by_depth: Mapping[int, frozenset[str]]  # 2 stands for 2 or more

    @property
    def llm(self) -> frozenset[str]:
        return frozenset().union(*self.llm_by_depth.values())

    @property
    def facts(self) -> frozenset[str]:
        return frozenset().union(*self.facts_by_depth.values())

    def pick(self, metric: Metric) -> frozenset[str]:
        return self.llm if metric == REQUEST else self.facts

    @property
    def facts_labelled(self) -> dict[str, frozenset[str]]:
        return {FACT_DEPTHS[depth]: ids for depth, ids in self.facts_by_depth.items()}

    def pick_facts_at(self, least: int, most: int = 2) -> frozenset[str]:
        """The factual tasks at reference depth `least` to `most`, 2 standing for 2 or more."""
        return frozenset().union(*(ids for depth, ids in self.facts_by_depth.items() if least <= depth <= most))


def group_tasks(plan: Plan2b) -> Tasks:
    llm: dict[str, set[str]] = {"depth 1": set(), "depth 2": set(), "depth 3 or more": set()}
    for task in plan.request_tasks:
        if task.style == "llm":
            llm[f"depth {task.depth}" if task.depth < 3 else "depth 3 or more"].add(task.query_id)
    facts: dict[int, set[str]] = {depth: set() for depth in FACT_DEPTHS}
    for fact in plan.factual_tasks:
        facts[min(fact.depth, 2)].add(derive_task_id(fact))
    return Tasks(
        {name: frozenset(ids) for name, ids in llm.items()},
        frozenset(task.query_id for task in plan.request_tasks if task.style != "llm"),
        {depth: frozenset(ids) for depth, ids in facts.items()},
    )


def _format_table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> list[str]:
    lines = [f"| {' | '.join(header)} |", f"|{'---|' * len(header)}"]
    lines += [f"| {' | '.join(str(cell) for cell in row)} |" for row in rows]
    return lines if len(lines) > 2 else ["None."]


def _format_cell(cell: Cell | None) -> str:
    return "none" if cell is None else f"`{cell.label}`"


def _shorten_model(model: str) -> str:
    return model.rpartition("/")[2]


def _format_rate(scores: Mapping[str, bool], tasks: Collection[str]) -> str:
    hits = [scores[task] for task in sorted(tasks) if task in scores]
    return f"{100 * sum(hits) / len(hits):.1f}% ({sum(hits)}/{len(hits)})" if hits else "no rows"


def _format_figure(value: float | None, spec: str) -> str:
    return "" if value is None else format(value, spec)


def _format_contrast(contrast: Contrast | None, is_descriptive: bool = False) -> str:
    if contrast is None:
        return "no tasks"
    figure = f"{contrast.delta:+.1f} points [{contrast.low:+.1f}, {contrast.high:+.1f}]"
    # A descriptive figure carries no outcome label, so that it is not read as a decision.
    return (
        f"{figure} (n={contrast.tasks})"
        if is_descriptive
        else f"{figure}, p {contrast.raw_p:.4f}, {contrast.outcome} (n={contrast.tasks})"
    )


def _measure_p95(inputs: Inputs, cell: Cell) -> float | None:
    operations = {(task.doc, task.operation) for task in (*inputs.plan.request_tasks, *inputs.plan.factual_tasks)}
    return p95_tokens(inputs.operation_rows, cell, operations)


def _report_breakdown(
    index: Mapping[tuple[str, str, bool], Mapping[str, bool]],
    labels: Sequence[str],
    groups: Mapping[str, Collection[str]],
) -> list[str]:
    header = ["model", "cell", *(f"{name} (n={len(ids)})" for name, ids in groups.items())]
    rows = [
        (
            _shorten_model(model),
            label,
            *(_format_rate(index.get((model, label, False), {}), ids) for ids in groups.values()),
        )
        for model in MODELS
        for label in labels
    ]
    return _format_table(header, rows)


def _report_decision(inputs: Inputs) -> list[str]:
    decision, status = inputs.decision, inputs.status
    lines = [
        f"Run {status.state} at commit `{status.commit}`, logged cost USD {status.cost_usd:.4f}.",
        "The user's Gate 2 chooses; this verdict reports what the rule found and what it cannot claim.",
        "",
    ]
    if decision.default is None:
        reason = decision.reason or decision.convergence_note or "no default was reached"
        return [*lines, f"The rule chose no default: {reason}."]
    lines += [
        f"- Default: {_format_cell(decision.default)}.",
        f"- Second configuration for small models: {_format_cell(decision.second)}.",
        f"- Default budget: {decision.budget}{f'; {decision.budget_note}' if decision.budget_note else ''}.",
        f"- Eliminated (clearly worse on DeepSeek or Gemma): {', '.join(map(_format_cell, decision.eliminated)) or 'none'}.",
        f"- Policy winner {_format_cell(decision.policy_winner)}; serialisation winner {_format_cell(decision.serialisation_winner)}; "
        f"convergence cell {_format_cell(decision.convergence)}. {decision.convergence_note}".rstrip(),
        "",
        (
            "Each cell against the anchor, paired by task, per model and metric. Request validity is decided on the "
            "llm-style request tasks. Points are percentage points; `p` is Holm-corrected for the six-cell stage and "
            "uncorrected for the convergence cell."
        ),
        "",
    ]
    return lines + _format_table(
        ["model", "metric", "cell", "tasks", "difference", "95% interval", "p", "outcome"],
        (
            (
                _shorten_model(c.model),
                c.metric,
                _format_cell(c.cell),
                c.tasks,
                f"{c.delta:+.1f}",
                f"[{c.low:+.1f}, {c.high:+.1f}]",
                f"{c.p:.4f}",
                c.outcome,
            )
            for c in decision.contrasts
        ),
    )


def _report_repeat(index: Mapping[tuple[str, str, bool], Mapping[str, bool]], tasks: Tasks) -> list[str]:
    """The A/A repeat: the anchor sent again as its own call, the run's noise floor."""
    subsets = {
        "request validity (llm-style)": tasks.llm,
        "human-style requests": tasks.human,
        "factual accuracy": tasks.facts,
    }
    rows = []
    for model in MODELS:
        first, again = index.get((model, ANCHOR.label, False), {}), index.get((model, ANCHOR.label, True), {})
        for name, ids in subsets.items():
            shared = [task for task in sorted(ids) if task in first and task in again]
            net = sum(int(again[task]) - int(first[task]) for task in shared)
            flips = sum(first[task] != again[task] for task in shared)
            rows.append(
                (
                    _shorten_model(model),
                    name,
                    _format_rate(first, shared),
                    _format_rate(again, shared),
                    flips,
                    f"{100 * net / len(shared):+.1f}" if shared else "no rows",
                )
            )
    return _format_table(["model", "tasks", "anchor", "anchor repeat", "tasks that differ", "difference, points"], rows)


def _report_breakdowns(
    inputs: Inputs, index: Mapping[tuple[str, str, bool], Mapping[str, bool]], tasks: Tasks
) -> list[str]:
    labels = [cell.label for cell in inputs.plan.cells]
    if inputs.decision.convergence and any(row.cell == inputs.decision.convergence.label for row in inputs.graded):
        labels.append(inputs.decision.convergence.label)
    return [
        "## Breakdowns",
        "",
        "Strict scores. Request tasks by the deepest `$ref` chain on the request side, llm-style only (these decide):",
        "",
        *_report_breakdown(index, labels, tasks.llm_by_depth),
        "",
        "Factual tasks by reference depth:",
        "",
        *_report_breakdown(index, labels, tasks.facts_labelled),
        "",
        "### Human-style request tasks",
        "",
        "Reported apart and not used by the rule.",
        "",
        *_report_breakdown(index, labels, {"human-style requests": tasks.human}),
    ]


def _report_when_complete(inputs: Inputs, heading: str, report: Callable[[], list[str]]) -> list[str]:
    """The section under its heading; a run that is not complete has nothing computed to report."""
    state = inputs.decision.state
    return [f"## {heading}", "", *(report() if state == "complete" else [f"Not computed: the run is {state}."])]


def _report_c1(inputs: Inputs, scores: Scores, tasks: Tasks) -> list[str]:
    """Phase 0's C1 contrast, pointers + minified against the anchor, on the operations where once-per-operation and
    cycles-only inlining give identical text (a ruling, decision D7). Descriptive: no decision reads it."""
    shares = [
        f"{row.workload} {row.once_per_operation_equals_cycles_only_share:.1%}"
        for row in inputs.tables.shares
        if row.once_per_operation_equals_cycles_only_share is not None
    ]
    lines = [
        (
            f"Operations where both inlining rules give identical text, by workload: {', '.join(shares) or 'not measured'}. "
            f"The contrast is {_format_cell(POINTERS)} against the anchor on the 2b tasks whose operation is one of them "
            f"({len(inputs.identical_text & (tasks.llm | tasks.facts))} tasks). Descriptive; no decision reads it."
        ),
        "",
    ]
    rows = []
    for model in MODELS:
        for metric in METRICS:
            ids = tasks.pick(metric)
            rows.append(
                (
                    _shorten_model(model),
                    metric,
                    _format_contrast(
                        compare_subset(
                            model, metric, POINTERS, scores, ids & inputs.identical_text, "C1 identical text"
                        ),
                        is_descriptive=True,
                    ),
                )
            )
    return lines + _format_table(["model", "metric", "pointers + minified against the anchor"], rows)


def _report_differing_texts(inputs: Inputs, scores: Scores, tasks: Tasks) -> list[str]:
    """Requirement 70: per contrast, the tasks whose texts differ between the two cells, and the contrast over those
    alone, a descriptive figure."""
    hashes = inputs.plan.render_hashes
    lines = [
        (
            "Per contrast, how many tasks' texts differ between the cell and the anchor, and the same contrast over those tasks "
            "only. Descriptive; no decision reads it. The convergence cell is not in the plan's render hashes: its text differs from the "
            "anchor's on every task with a render, so its figure is the whole contrast over the tasks it ran on."
        ),
        "",
    ]
    rows = []
    for cell in inputs.plan.cells[1:]:
        for metric in METRICS:
            ids = tasks.pick(metric)
            differing = frozenset(
                task for task in ids if hashes.get(task, {}).get(cell.label) != hashes.get(task, {}).get(ANCHOR.label)
            )
            for model in MODELS:
                contrast = compare_subset(model, metric, cell, scores, differing, f"texts differ|{cell.label}")
                rows.append(
                    (
                        _format_cell(cell),
                        metric,
                        f"{len(differing)} of {len(ids)}",
                        _shorten_model(model),
                        _format_contrast(contrast, True),
                    )
                )
    convergence = inputs.decision.convergence
    if convergence is not None:
        ran = frozenset(row.task for row in inputs.graded if row.cell == convergence.label and not row.is_repeat)
        for metric in METRICS:
            rendered = tasks.pick(metric) & ran
            for model in MODELS:
                contrast = compare_subset(
                    model, metric, convergence, scores, rendered, f"texts differ|{convergence.label}"
                )
                rows.append(
                    (
                        _format_cell(convergence),
                        metric,
                        f"{len(rendered)} of {len(rendered)}",
                        _shorten_model(model),
                        _format_contrast(contrast, True),
                    )
                )
    return lines + _format_table(["cell", "metric", "tasks that differ", "model", "over those tasks only"], rows)


def _report_undetected_loss(inputs: Inputs) -> list[str]:
    """Requirement 29: whenever a cheaper unresolved cell wins."""
    decision, lines = inputs.decision, []
    anchor_tokens = _measure_p95(inputs, ANCHOR)
    for role, cell in (("default", decision.default), ("second configuration", decision.second)):
        tokens = cell and _measure_p95(inputs, cell)
        unresolved = [c for c in decision.contrasts if c.cell == cell and c.outcome == "unresolved"]
        if cell and cell != ANCHOR and tokens and anchor_tokens and tokens < anchor_tokens and unresolved:
            worst = min(c.low for c in unresolved)
            lines.append(
                f"The {role}, {_format_cell(cell)}, is cheaper than the anchor ({tokens:.0f} against {anchor_tokens:.0f} "
                f"o200k_base tokens at p95) and unresolved on {len(unresolved)} contrast(s). A loss smaller than the run "
                f"can detect has not been ruled out: its widest interval reaches {worst:+.1f} points."
            )
    return ["## A cheaper unresolved cell", "", *(lines or ["No cheaper unresolved cell wins."])]


def _has_outcome(contrast: Contrast | None, outcome: str) -> bool:
    """The contrast has the outcome; a contrast over no tasks has none."""
    return contrast is not None and contrast.outcome == outcome


def _judge_holds(hold_by_model: Mapping[str, bool]) -> str:
    """Requirement 77: supported when the condition holds on DeepSeek and Gemma, else unresolved; and where it holds."""
    held_on = [_shorten_model(model) for model in LARGE_MODELS if hold_by_model[model]]
    judgement = "supported" if len(held_on) == len(LARGE_MODELS) else "unresolved"
    where = f"holds on {', '.join(held_on)}" if held_on else "holds on neither DeepSeek nor Gemma"
    return f"**{judgement}** ({where})"


def _count_failures(inputs: Inputs) -> tuple[Mapping[str, int], int]:
    """Deref-control library failures by workload, and the renders over the node cap, from the excluded table."""
    failed = {
        (row.workload, row.document, row.operation)
        for row in inputs.tables.excluded
        if row.policy == "deref-control" and row.reason == "library failure"
    }
    by_workload: dict[str, int] = defaultdict(int)
    for workload, _, _ in failed:
        by_workload[workload] += 1
    return by_workload, sum(row.reason == "over the node cap" for row in inputs.tables.excluded)


def _find_stripe(inputs: Inputs, policy: str) -> DocumentP95 | None:
    """Stage 2a's per-document row of the Stripe document under the policy, None when the table or the row is absent."""
    rows = inputs.documents or ()
    return next((row for row in rows if row.document == STRIPE_DOCUMENT and row.policy == policy), None)


def _judge_stripe(inputs: Inputs) -> str:
    """Hypothesis 1 (requirements 44 and 77), from stage 2a's per-document table: true when deref-control's p95 o200k_base
    tokens on pretty is above STRIPE_TOKENS on the Stripe document and inline-stub's is smaller, else false. Library
    failures are renders with no text: counted apart, in no p95. Unresolved only when the table is absent, or holds no
    p95 for one of the two policies on Stripe (every render of it had no text)."""
    claim = f"1. deref-control exceeds {STRIPE_TOKENS:,} tokens at p95 on Stripe ({STRIPE_DOCUMENT}), and inline-stub is smaller there"
    if inputs.documents is None:
        return (
            f"{claim}: **unresolved**. Stage 2a's per-document p95 table ({DOCUMENT_P95}) is absent from its output, so "
            "Stripe's p95 was not measured."
        )
    deref, stub = _find_stripe(inputs, "deref-control"), _find_stripe(inputs, "inline-stub")
    if deref is None or stub is None or deref.p95_o200k_base is None or stub.p95_o200k_base is None:
        return (
            f"{claim}: **unresolved**. Stage 2a's per-document table has no p95 on pretty for both policies on "
            f"{STRIPE_DOCUMENT} (no rows, or every render of one had no text)."
        )
    is_true = deref.p95_o200k_base > STRIPE_TOKENS and stub.p95_o200k_base < deref.p95_o200k_base
    return (
        f"{claim}: **{'true' if is_true else 'false'}**. On pretty, p95 o200k_base tokens: deref-control "
        f"{deref.p95_o200k_base:.0f}, inline-stub {stub.p95_o200k_base:.0f}. Library failures counted apart, in no p95: "
        f"deref-control {deref.library_failures} of {deref.operations} operations, inline-stub {stub.library_failures} of "
        f"{stub.operations} (renders over the node cap: {deref.over_cap} and {stub.over_cap})."
    )


def _report_document_sizes(inputs: Inputs) -> list[str]:
    """Hypothesis 1's evidence (requirement 84): each W-BIG document's pretty render sizes under the two policies, the
    shares over every operation and the token statistics over every render with a count."""
    if inputs.documents is None:
        return []
    rows = (
        (
            row.document,
            row.policy,
            row.operations,
            f"{row.sendable_share:.4f}",
            f"{row.over_the_line_share:.4f}",
            row.over_cap,
            row.library_failures,
            *(
                _format_figure(value, ".0f")
                for value in (row.median_o200k_base, row.p95_o200k_base, row.max_o200k_base)
            ),
        )
        for row in inputs.documents
    )
    header = ("document", "policy", "operations", "sendable", "over the line", "over cap", "library failures")
    return [
        "",
        "Per-document size on pretty, in o200k_base tokens. The shares are over every operation, over-cap and library-failure ones included; the statistics are over every render with a count, renders over the line included and over-cap renders not.",
        "",
        *_format_table((*header, "median", "p95", "max"), rows),
    ]


def _report_hypotheses(inputs: Inputs, scores: Scores, tasks: Tasks) -> list[str]:
    outcomes = {(c.model, c.metric, c.cell): c.outcome for c in inputs.decision.contrasts}

    def has_outcome_on(cell: Cell, models: Iterable[str], outcome: str) -> bool:
        return any(outcomes.get((model, metric, cell)) == outcome for model in models for metric in METRICS)

    lines = [
        "## Pre-registered hypotheses",
        "",
        (
            "Each is judged by the contrast it names, with no test beyond the decision rule's own. Any outcome the condition does not "
            "meet is unresolved. The depth-restricted contrasts are exploratory, not Holm-corrected. No hypothesis changes the default."
        ),
        "",
        _judge_stripe(inputs),
        *_report_document_sizes(inputs),
    ]
    if inputs.decision.state != "complete":
        reason = f"the run is not complete ({inputs.decision.state})"
        names = (
            "2. Minified and the best of ts-like, yaml and flat-paths save tokens against pretty",
            "3. Unquoted costs gpt-oss-20b more accuracy than the larger models",
            "4. Pointers is clearly worse on factual tasks at reference depth 1 or more",
            "5. Budgeted-1k loses factual accuracy as reference depth grows",
        )
        return [*lines, *(f"{name}: **unresolved**, {reason}." for name in names)]

    sixth = next((cell for cell in inputs.plan.cells if cell not in FIXED_CELLS), None)
    cheaper = {cell: _measure_p95(inputs, cell) for cell in (ANCHOR, PRETTY, *([sixth] if sixth else []))}
    missing = [_format_cell(cell) for cell, tokens in cheaper.items() if tokens is None]
    saves_tokens = {cell: (cheaper[cell] or 0) < (cheaper[PRETTY] or 0) for cell in cheaper if cell != PRETTY}
    # Minified is clearly worse than pretty exactly when pretty is clearly better than the anchor.
    is_minified_worse = has_outcome_on(PRETTY, LARGE_MODELS, "clearly better")
    is_sixth_worse = sixth is not None and has_outcome_on(sixth, LARGE_MODELS, WORSE)
    is_supported = (
        all(saves_tokens.values()) and sixth is not None and not (is_minified_worse or is_sixth_worse) and not missing
    )
    lines += [
        (
            f"2. Minified and the best of ts-like, yaml and flat-paths ({_format_cell(sixth)}) save tokens against pretty with no clearly worse "
            f"result on DeepSeek or Gemma: **{'supported' if is_supported else 'unresolved'}**. p95 tokens, pretty {cheaper[PRETTY] or 'n/a'}, "
            f"minified {cheaper[ANCHOR] or 'n/a'}, sixth {cheaper.get(sixth) if sixth else 'n/a'}; minified clearly worse than pretty on a "
            f"large model: {is_minified_worse}; the sixth clearly worse: {is_sixth_worse}. Ts-like is a TypeScript object literal and "
            "differs from Maninger's type-declaration format, which was not measured."
            + (f" Unresolved: no p95 for {', '.join(missing)}." if missing else "")
        ),
    ]
    is_small_worse = has_outcome_on(UNQUOTED, [SMALL_MODEL], WORSE)
    is_large_worse = has_outcome_on(UNQUOTED, LARGE_MODELS, WORSE)
    lines.append(
        f"3. Unquoted costs gpt-oss-20b more accuracy than the larger models: "
        f"**{'supported' if is_small_worse and not is_large_worse else 'unresolved'}** ({_format_cell(UNQUOTED)} clearly worse on gpt-oss-20b: "
        f"{is_small_worse}; on DeepSeek or Gemma: {is_large_worse})."
    )

    deep = tasks.pick_facts_at(1)
    pointers = {model: compare_subset(model, FACTUAL, POINTERS, scores, deep, "depth 1 or more") for model in MODELS}
    holds_on = {model: _has_outcome(contrast, WORSE) for model, contrast in pointers.items()}
    lines += [
        f"4. Pointers is clearly worse on factual tasks at reference depth 1 or more: {_judge_holds(holds_on)}.",
        *(f"    - {_shorten_model(model)}: {_format_contrast(contrast)}" for model, contrast in pointers.items()),
    ]
    at_depth = {
        model: compare_subset(model, FACTUAL, BUDGETED, scores, tasks.pick_facts_at(2), "depth 2 or more")
        for model in MODELS
    }
    at_zero = {
        model: compare_subset(model, FACTUAL, BUDGETED, scores, tasks.pick_facts_at(0, 0), "depth 0")
        for model in MODELS
    }
    holds_on = {
        model: _has_outcome(at_depth[model], WORSE) and (zero := at_zero[model]) is not None and zero.outcome != WORSE
        for model in MODELS
    }
    lines += [
        (
            f"5. Budgeted-1k loses factual accuracy as reference depth grows (clearly worse at depth 2 or more, not at depth 0): "
            f"{_judge_holds(holds_on)}."
        ),
        *(
            f"    - {_shorten_model(model)}, depth 2 or more: {_format_contrast(at_depth[model])}; depth 0: {_format_contrast(at_zero[model])}"
            for model in MODELS
        ),
    ]
    return lines


def _report_reachability(inputs: Inputs) -> list[str]:
    """Requirement 69: the share judged on minified; a convergence cell on budgeted-1k with another serialisation reads
    its own serialisation's rows."""
    heading = "Gold fields visible in their operation's render, on minified"
    lines = [f"{heading} (renders with no text and renders over the line counted apart):", ""]
    lines += _format_table(
        ["workload", "policy", "pointers", "visible", "visible share", "over the line", "no text"],
        (
            (
                r.workload,
                r.policy,
                r.pointers,
                r.visible,
                _format_figure(r.visible_share, ".4f"),
                r.over_the_line,
                r.no_text,
            )
            for r in inputs.tables.reachability
        ),
    )
    cell = inputs.decision.convergence
    if cell and cell.policy == BUDGETED.policy and cell.serialisation != BUDGETED.serialisation:
        rows = [r for r in inputs.tables.fields if (r.policy, r.serialisation) == cell]
        grouped: dict[str, list[str]] = defaultdict(list)
        for row in rows:
            grouped[row.workload].append(row.visibility if row.render in ("rendered", "over the line") else "no text")
        lines += ["", f"The convergence cell {_format_cell(cell)} reads the rows of its own serialisation:", ""]
        lines += _format_table(
            ["workload", "pointers", "visible", "over the line", "no text"],
            (
                (
                    w,
                    len(v) - v.count("no text") - v.count("over the line"),
                    v.count("visible"),
                    v.count("over the line"),
                    v.count("no text"),
                )
                for w, v in sorted(grouped.items())
            ),
        )
    return lines


def _report_stage_2a(inputs: Inputs) -> list[str]:
    failures, over_cap = _count_failures(inputs)
    deref = _find_stripe(inputs, "deref-control")
    in_stripe = (
        f"{deref.library_failures} in Stripe's document"
        if deref
        else "none counted in Stripe's document (no per-document row)"
    )
    cells = [row for row in inputs.tables.cells if row.serialisation == "minified"]
    sixth = inputs.tables.sixth_cell
    ceiling, status = inputs.ceiling, inputs.status
    lines = [
        "## Stage 2a",
        "",
        (
            "Per workload and policy on minified: p95 o200k_base tokens, inlined coverage (weighted by field count, the unweighted "
            "mean over operations) and the renders with no text."
        ),
        "",
        *_format_table(
            ["workload", "policy", "operations", "no text", "p95 tokens", "coverage mean", "coverage operations"],
            (
                (
                    r.workload,
                    r.policy,
                    r.operations,
                    r.excluded,
                    _format_figure(r.p95_o200k_base, ".0f"),
                    _format_figure(r.coverage_mean, ".4f"),
                    r.coverage_operations,
                )
                for r in cells
            ),
        ),
        "",
        "The `x-` share, the unweighted per-operation mean on the anchor render (inline-stub + minified):",
        "",
        *_format_table(
            ["workload", "operations", "over the node cap", "x- token share"],
            (
                (
                    r.workload,
                    r.operations,
                    r.extension_share_over_cap,
                    _format_figure(r.extension_token_share, ".4f"),
                )
                for r in inputs.tables.shares
            ),
        ),
        "",
        *_report_reachability(inputs),
        "",
        (
            f"Baseline defect: deref-control, the library's output, failed on {sum(failures.values())} operation(s) "
            f"({', '.join(f'{w} {n}' for w, n in sorted(failures.items())) or 'none'}), {in_stripe}; "
            f"{over_cap} render(s) were over the node cap. Both are reported apart from the token statistics."
        ),
        "",
        (
            (
                f"Stage 2a's ceiling was measured: {ceiling.ceiling_minutes} minutes from an estimate of "
                f"{ceiling.estimate_seconds:.0f} s (steps timed: {', '.join(ceiling.steps)}), at commit `{ceiling.commit}`. "
                if ceiling.sample
                else f"Stage 2a's ceiling was not measured: the estimator was skipped (--no-estimator), and stage 2a ran "
                f"under its {ceiling.ceiling_minutes}-minute maximum, at commit `{ceiling.commit}`. "
            )
            + f"Stage 2b's ceiling: "
            f"{status.ceiling_minutes if status.ceiling_minutes is not None else 'not recorded'} minutes from an estimate of "
            f"{f'{status.estimate_seconds:.0f} s' if status.estimate_seconds is not None else 'not recorded'}."
        ),
        "",
        (
            f"The sixth cell: the plan names {inputs.plan.sixth or 'none'}; stage 2a's rows name "
            f"{(sixth[0].rows_sixth or 'none') if sixth else 'no check'} "
            f"({(sixth[0].check or 'not run') if sixth else 'not run'}). "
            f"Convergence cell: {inputs.decision.convergence_note or _format_cell(inputs.decision.convergence)}."
        ),
    ]
    return lines


def _report_tasks(inputs: Inputs, tasks: Tasks) -> list[str]:
    plan = inputs.plan
    return [
        "## Task set",
        "",
        f"{len(plan.request_tasks)} request tasks (the card counted {CARD_COUNT}): {len(tasks.llm)} llm-style, {len(tasks.human)} human-style. "
        "Factual tasks by reference depth: "
        + ", ".join(f"{name} {len(ids)}" for name, ids in tasks.facts_labelled.items())
        + f" ({len(plan.factual_tasks)} in all).",
    ]


def _report_limits() -> list[str]:
    rows = [(_shorten_model(model), pin.provider, pin.quantization or "undisclosed") for model, pin in PINS.items()]
    return [
        "## Limits",
        "",
        "What this run does not show (the spec's out-of-scope section):",
        "",
        "- The carried LLMs and phase 0's findings stand as recorded and were not re-tested.",
        "- Accuracy above 6,000 tokens or on W-BIG: large operations were left out of stage 2b.",
        "- Accuracy of the 4k and 16k budgets: under the size limit they cut almost nothing.",
        "- TSCG, multi-operation tasks, retrieval, agent loops and frontier models.",
        (
            "- Accuracy inside a real result list: each task supplies the right operation alone, so stage 2b is an upper bound "
            "on what a ten-result list delivers."
        ),
        "- A list-level token budget and how it is divided: P3-agent sets these.",
        "- Comparing Sonnet 5 with gpt-oss-20b from phase 0's rows: descriptive analysis with no new calls, changing no P2 decision.",
        (
            "- The paper's section on result assembly must separately state that the measured renders keep `x-` keys, carry no "
            "breadcrumb line and use per-result budgets."
        ),
        "",
        "Precision of each pinned endpoint (Groq does not disclose it):",
        "",
        *_format_table(["model", "provider", "precision"], rows),
    ]


def render_verdict(inputs: Inputs) -> str:
    tasks = group_tasks(inputs.plan)
    index: dict[tuple[str, str, bool], dict[str, bool]] = defaultdict(dict)
    for row in inputs.graded:
        index[row.model, row.cell, row.is_repeat][row.task] = row.strict
    scores = read_scores(inputs.graded, inputs.plan)
    lines = [
        "# VERDICT: P2-assembly",
        "",
        *_report_decision(inputs),
        "",
        "## The A/A repeat",
        "",
        "The anchor sent a second time as its own call, per model: the difference between two identical cells is the noise floor.",
        "",
        *_report_repeat(index, tasks),
        "",
        *_report_breakdowns(inputs, index, tasks),
        "",
        *_report_when_complete(inputs, "Phase 0's C1 contrast", lambda: _report_c1(inputs, scores, tasks)),
        "",
        *_report_when_complete(
            inputs, "Tasks whose texts differ", lambda: _report_differing_texts(inputs, scores, tasks)
        ),
        "",
        *_report_undetected_loss(inputs),
        "",
        *_report_hypotheses(inputs, scores, tasks),
        "",
        *_report_stage_2a(inputs),
        "",
        *_report_tasks(inputs, tasks),
        "",
        *_report_limits(),
    ]
    return "\n".join(lines) + "\n"


def find_same_text_tasks(corpus: Path, plan: Plan2b) -> frozenset[str]:
    """The task ids whose operation inline-stub renders to the text cycles-only inlining gives."""
    workload = corpus / "w-guru"
    found: set[str] = set()
    for doc in sorted({task.doc for task in (*plan.request_tasks, *plan.factual_tasks)}):
        source = load(workload, doc)
        graph = OpenApiAdapter(root=workload).build(source.document, source.uri, source.sha256)
        found |= {
            derive_task_id(task)
            for task in (*plan.request_tasks, *plan.factual_tasks)
            if task.doc == doc and measure_references(graph, task.operation).is_cycles_only_same
        }
    return frozenset(found)


def write_verdict(directory: Path, plan_path: Path, stage_2a: Path, ceiling_path: Path, corpus: Path) -> Path:
    """directory/VERDICT.md from the run directory's rows and status, the frozen plan and stage 2a's output. The run's
    records are read as `decision_run` reads them (RunRecordError when the directory holds no run status)."""
    run = read_recorded_run(directory, plan_path, stage_2a / OPERATION_ROWS, load_phase_0(corpus))
    document_table = stage_2a / DOCUMENT_P95
    inputs = Inputs(
        run.plan,
        run.status,
        run.graded,
        run.decision,
        run.operation_rows,
        read_stage_2a_tables(stage_2a),
        read_ceiling(ceiling_path),
        find_same_text_tasks(corpus, run.plan),
        read_document_p95(document_table) if document_table.exists() else None,
    )
    verdict = directory / VERDICT
    verdict.write_text(render_verdict(inputs))
    return verdict


if __name__ == "__main__":
    run, plan, stage_2a, ceiling = (Path(argument) for argument in sys.argv[1:5])
    print(write_verdict(run, plan, stage_2a, ceiling, find_main_checkout() / CORPUS))
