"""VERDICT.md for a recorded P1 run, from the run's own files: the manifest finish_run writes, and beside the result
tables the per-cell summaries (summaries.jsonl) and the analysis output (analysis_*.tsv). It applies the decision rule
again over the summaries, so it reports exactly what the runner decided between stages."""

import csv
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from pydantic import AliasChoices, Field

from jsonrag.contracts import Frozen
from jsonrag_eval.contracts import RunManifest
from p1_retrieval.contracts import Cell, CellSummary
from p1_retrieval.decision import (
    COMPARATOR,
    CONTROL,
    FALSE_NEGATIVE_LIMIT,
    MARGIN,
    Comparison,
    GridDecision,
    confirm,
    decide,
    recheck,
    select,
)

VERDICT = "VERDICT.md"
SUMMARIES = "summaries.jsonl"


class Ruling(Frozen):
    """A gap-filling ruling, the orchestrator's or one reported on a PRB ticket, listed for the user at Gate 2."""

    key: str = Field(description='Such as "R23", or "#28 implementer".')
    title: str
    text: str
    is_flagged: bool = Field(default=False, description="Marked FLAG FOR GATE 2 where it was ruled (ruling R25d).")


class Contrast(Frozen):
    """A row of analysis_effects.tsv, analysis_pairs.tsv or analysis_simple_effects.tsv, as analysis.R writes it."""

    model: str
    factor: str
    level: str
    reference: str = Field(validation_alias=AliasChoices("reference", "versus"))
    within: str | None = None
    at: str | None = None
    support: str | None = None
    effect: float | None
    lower: float | None
    upper: float | None
    rows: int
    inert: bool | None = None
    fit_step: str
    factor_inert: bool | None = None


class Fit(Frozen):
    """A row of analysis_models.tsv: one model's fit procedure, each step's outcome recorded."""

    model: str
    fit_step: str
    step_1: str
    step_2: str
    step_3: str
    step_4: str
    rows: int
    dropped_columns: str
    queries: int
    interaction: str


class Analysis(NamedTuple):
    effects: list[Contrast]
    pairs: list[Contrast]
    simple: list[Contrast]
    fits: list[Fit]
    run: dict[str, str]


def _read_tsv[M: Frozen](path: Path, model: type[M]) -> list[M]:
    """R writes NA for a missing value and TRUE or FALSE for a logical."""
    with path.open(newline="") as table:
        rows = csv.DictReader(table, delimiter="\t", quoting=csv.QUOTE_NONE)
        return [model.model_validate({k: None if v == "NA" else v for k, v in row.items()}) for row in rows]


def read_analysis(results: Path) -> Analysis:
    """The analysis output p1_retrieval.analysis wrote into the results directory."""
    with (results / "analysis_run.tsv").open(newline="") as table:
        run = {row["key"]: row["value"] for row in csv.DictReader(table, delimiter="\t", quoting=csv.QUOTE_NONE)}
    return Analysis(
        effects=_read_tsv(results / "analysis_effects.tsv", Contrast),
        pairs=_read_tsv(results / "analysis_pairs.tsv", Contrast),
        simple=_read_tsv(results / "analysis_simple_effects.tsv", Contrast),
        fits=_read_tsv(results / "analysis_models.tsv", Fit),
        run=run,
    )


def _number(value: float | None, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _interval(contrast: Contrast) -> str:
    return f"[{_number(contrast.lower, 4)}, {_number(contrast.upper, 4)}]"


def _table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> list[str]:
    lines = [f"| {' | '.join(header)} |", f"|{'---|' * len(header)}"]
    lines += [f"| {' | '.join(str(cell) for cell in row)} |" for row in rows]
    return lines if len(lines) > 2 else ["None."]


def _name(cell: Cell | None) -> str:
    return "none" if cell is None else f"`{cell.id}`"


def _report_grid(decision: GridDecision, grid: list[CellSummary]) -> list[str]:
    reasons = {entry.cell: "; ".join(entry.reasons) for entry in decision.disqualified}
    carried_f = decision.carried[0].filter if decision.carried else "n/a"
    lines = [
        f"## Decision rule on the grid (W-GURU decision set, {len(grid)} cells)",
        "",
        "Carried: "
        + (
            ", ".join(f"{_name(c)} (rank {i})" for i, c in enumerate(decision.carried, 1))
            or "none, no cell is eligible"
        )
        + ".",
        f"Best cell with E = full (dense retrieval, F = {carried_f}): {_name(decision.best_full)}.",
        f"Best cell with H = long (dense retrieval, F = {carried_f}): {_name(decision.best_long)}.",
        "Short-breadcrumb conditional: "
        + (
            f"fires for {', '.join(_name(c) for c in decision.conditional)}."
            if decision.conditional
            else "does not fire; H none and H long are within the margin for every P, E, R and F."
        ),
        "",
        "### Eligible cells within the margin of the best recall@10, in the rule's order",
        "",
    ]
    by_cell = {row.cell: row for row in grid}
    lines += _table(
        ["rank", "cell", "recall@10", "recall@10 per 1k tokens", "human recall@5", "indexes"],
        (
            (
                i,
                _name(c),
                _number(by_cell[c].overall.recall[10]),
                _number(by_cell[c].per_1k),
                _number(by_cell[c].human_recall_at_5),
                by_cell[c].indexes,
            )
            for i, c in enumerate(decision.ranked, 1)
        ),
    )
    lines += ["", "### Disqualified cells", "", "They stay in the summaries and in every table below.", ""]
    lines += _table(["cell", "reasons"], ((_name(cell), reason) for cell, reason in reasons.items()))
    status = {cell: f"carried ({i})" for i, cell in enumerate(decision.carried, 1)}
    lines += ["", "### Every grid cell on the decision set", ""]
    lines += _table(
        [
            "cell",
            "queries",
            "recall@5",
            "recall@10",
            "recall@20",
            "MRR",
            "injected tokens",
            "per 1k",
            "human recall@5",
            "p50 ms",
            "p95 ms",
            "status",
        ],
        (
            (
                _name(row.cell),
                row.overall.queries,
                *(_number(row.overall.recall.get(k)) for k in (5, 10, 20)),
                _number(row.overall.mrr),
                f"{row.injected_tokens:.0f}",
                _number(row.per_1k),
                _number(row.human_recall_at_5),
                f"{row.latency_p50 * 1000:.1f}",
                f"{row.latency_p95 * 1000:.1f}",
                "disqualified"
                if row.cell in reasons
                else status.get(row.cell, "eligible" if row.cell in decision.ranked else "outside the margin"),
            )
            for row in sorted(grid, key=lambda row: row.cell.id)
        ),
    )
    return lines


def _compared(comparisons: Iterable[Comparison], label: str) -> list[str]:
    return _table(
        ["workload", label, "versus", "recall@10", "versus recall@10", "outcome"],
        (
            (c.workload, _name(c.cell), _name(c.versus), _number(c.recall), _number(c.versus_recall), c.outcome)
            for c in comparisons
        ),
    )


def _report_confirmation(decision: GridDecision, summaries: list[CellSummary]) -> list[str]:
    confirmation = confirm(decision, summaries)
    losses = [c for c in confirmation.comparisons if c.outcome == "loses"]
    lines = [
        "## Confirmation on W-REST and W-SOC",
        "",
        (
            f"The carried configurations against the control cell {_name(CONTROL)} and operation + full + dense "
            f"{_name(COMPARATOR)}; beat or tie is within {MARGIN * 100:g} points of recall@10."
        ),
        "",
        *_compared(confirmation.comparisons, "carried"),
        "",
    ]
    lines += [
        f"- {_name(c.cell)} loses to {_name(c.versus)} beyond the margin on {c.workload}; it stays carried and "
        "Gate 2 decides."
        for c in losses
    ] or ["- Every carried configuration beats or ties both comparators."]
    if len(decision.carried) < 2:
        lines.append("- One configuration is carried, so there is no order to flip.")
    elif confirmation.flips:
        lines.append(
            f"- The order of the carried configurations flips on {', '.join(confirmation.flips)}; both are carried."
        )
    else:
        lines.append("- The order of the carried configurations holds on both workloads.")
    lines += ["", "### Breadcrumb fallback", "", *_compared(confirmation.breadcrumb, "H level"), ""]
    lines += [
        f"- {_name(c)}: no H level beats or ties none, so the dense text takes H none and the breadcrumb is kept "
        "only in the BM25 text."
        for c in confirmation.fallback
    ]
    lines += [f"- {_name(c)}: not judged, the confirmation ran no H = none sibling." for c in confirmation.unjudged]
    if not confirmation.fallback and not confirmation.unjudged:
        lines.append(
            "- The fallback does not apply: every carried configuration has H none, or an H level beats or ties none."
        )
    return lines


def _report_recheck(decision: GridDecision, summaries: list[CellSummary]) -> list[str]:
    result = recheck(decision, summaries)
    models = sorted({row.embedding_model for row in summaries if row.stage == "recheck"})
    rows = [("E", c) for c in result.embedded_text] + [("H", c) for c in result.breadcrumb]
    interactions = [(factor, c) for factor, c in rows if c in result.interactions]
    lines = [
        f"## Embedding re-check under {', '.join(models) or 'no model'}",
        "",
        (
            f"Re-embedded: the carried configurations, {_name(decision.best_full)} (best E = full) and "
            f"{_name(decision.best_long)} (best H = long)."
        ),
        "",
    ]
    lines += _table(
        ["workload", "factor", "carried", "alternative", "recall@10", "alternative recall@10", "outcome"],
        (
            (c.workload, factor, _name(c.cell), _name(c.versus), _number(c.recall), _number(c.versus_recall), c.outcome)
            for factor, c in rows
        ),
    )
    lines.append("")
    lines += [
        f"- {factor} x M interaction: {_name(c.cell)} loses to {_name(c.versus)} beyond the margin on {c.workload}. "
        f"Gate 2 decides whether {factor} is rerun with a second model."
        for factor, c in interactions
    ]
    if not interactions:
        lines.append("- No E x M or H x M interaction.")
    # Addendum 1 D: the runner re-embeds W-BIG only when the dry run projects the total within the cap, so a run that
    # skipped it holds no W-BIG re-check row.
    if any(row.stage == "recheck" and row.workload == "w-big" for row in summaries):
        lines.append("- W-BIG was re-checked for the carried configurations; not decisive, it is reported below.")
    else:
        lines.append(
            "- The W-BIG part of the re-check was skipped (Addendum 1 D: re-embedded only when the dry run projects "
            "the total within the cap); the summaries hold no W-BIG re-check row."
        )
    return lines


def _report_analysis(analysis: Analysis) -> list[str]:
    run = analysis.run
    lines = [
        "## Analysis (models A and B, card Addendum 1 C)",
        "",
        (
            f"{run.get('r')}; lme4 {run.get('lme4')}; emmeans {run.get('emmeans')}; seed {run.get('seed')}; margin "
            f"{run.get('margin')}. Effects: {run.get('effects')}."
        ),
        "",
        "### Fit procedure",
        "",
    ]
    lines += _table(
        ["model", "step reached", "step 1", "step 2", "step 3", "step 4", "rows", "queries", "interactions"],
        (
            (f.model, f.fit_step, f.step_1, f.step_2, f.step_3, f.step_4, f.rows, f.queries, f.interaction)
            for f in analysis.fits
        ),
    )
    dropped = "; ".join(f"model {f.model}: {f.dropped_columns or 'none'}" for f in analysis.fits)
    lines += [
        "",
        (
            "Limit of the card's analysis (ruling R14a): the grid never runs bm25-default with F = on, so the "
            "pre-registered formula is not estimable as Addendum 1 C says. lme4 dropped the inestimable columns ("
            f"{dropped}). Each contrast is computed where it is estimable: the retrievers compared at F off, the "
            "filter over the three retrievers that run both F levels, short breadcrumb only over the cells that have "
            "it."
        ),
        "",
        "### Factor claims",
        "",
    ]
    claims = {(e.model, e.factor): e for e in analysis.effects}
    lines += _table(
        ["model", "factor", "claim", "fit step"],
        ((m, f, "inert" if e.factor_inert else "not inert", e.fit_step) for (m, f), e in claims.items()),
    )
    lines += ["", "### Level effects against the reference (recall scale, 95 percent interval)", ""]
    lines += _table(
        ["model", "factor", "level", "versus", "effect", "interval", "rows", "inert", "fit step"],
        (
            (
                e.model,
                e.factor,
                e.level,
                e.reference,
                _number(e.effect, 4),
                _interval(e),
                e.rows,
                "yes" if e.inert else "no",
                e.fit_step,
            )
            for e in analysis.effects
        ),
    )
    lines += ["", "### Every pairwise contrast", ""]
    lines += _table(
        ["model", "factor", "level", "versus", "support", "effect", "interval", "rows", "inert", "fit step"],
        (
            (
                p.model,
                p.factor,
                p.level,
                p.reference,
                p.support,
                _number(p.effect, 4),
                _interval(p),
                p.rows,
                "yes" if p.inert else "no",
                p.fit_step,
            )
            for p in analysis.pairs
        ),
    )
    lines += ["", "### Two-way interactions as simple effects", ""]
    lines += [f"Model {f.model} reached step 4: no interaction is claimed." for f in analysis.fits if f.fit_step == "4"]
    lines += _table(
        ["model", "factor", "level", "versus", "within", "at", "effect", "interval", "rows", "fit step"],
        (
            (
                s.model,
                s.factor,
                s.level,
                s.reference,
                s.within,
                s.at,
                _number(s.effect, 4),
                _interval(s),
                s.rows,
                s.fit_step,
            )
            for s in analysis.simple
        ),
    )
    return lines


def _report_breakdowns(reported: list[CellSummary]) -> list[str]:
    lines = [
        "## Results per query style and per overlap bin",
        "",
        "The carried configurations, the control cell and operation + full + dense on the grid decision set.",
        "",
    ]
    lines += _table(
        ["cell", "breakdown", "group", "queries", "recall@10", "MRR"],
        (
            (_name(row.cell), b.by, b.group, b.queries, _number(b.recall.get(10)), _number(b.mrr))
            for row in reported
            for b in row.breakdowns
            if b.by in ("style", "overlap")
        ),
    )
    lines += ["", "## Full-set measure and pointer recall", ""]
    lines += _table(
        ["cell", "full set@10 (multi-operation queries)", "pointer recall@10 (field-level queries)"],
        (
            (
                _name(row.cell),
                _number((row.overall.full_set or {}).get(10)),
                _number((row.overall.pointer_recall or {}).get(10)),
            )
            for row in reported
        ),
    )
    lines += [
        "",
        (
            "Under operation+component a result list holds no component content, so a field-level gold pointer "
            "under components never counts for pointer recall there (ruling R22e)."
        ),
    ]
    return lines


def _report_filter(decision: GridDecision, grid: list[CellSummary]) -> list[str]:
    failed = {entry.cell.id for entry in decision.disqualified if entry.has_failed_filter}
    filtered = [row for row in grid if row.filter_false_negative_rate is not None]
    lines = [
        "## Filter false-negative rate (ruling R23)",
        "",
        (
            "Read literally, the card's clause counts only queries with no filterable term, which the filter never "
            "narrows, so the rate is zero for every cell by construction. Under ruling R23 it is the share of "
            "decision-set queries for which, after the rerun rule, some gold operation is outside the candidate set "
            f"and no listed equivalent remains; F = on is disqualified under this reading when it exceeds "
            f"{FALSE_NEGATIVE_LIMIT:.0%}. The user ruled for this reading on 2026-11-18 (the card's Addendum 2 D)."
        ),
        "",
    ]
    lines += _table(
        ["cell", "rate under R23", "literal reading", "queries rerun without the filter", "disqualified under R23"],
        (
            (
                _name(row.cell),
                f"{row.filter_false_negative_rate:.1%}",
                "0.0%",
                row.reruns,
                "yes" if row.cell.id in failed else "no",
            )
            for row in sorted(filtered, key=lambda row: row.cell.id)
        ),
    )
    return lines


def _report_sizes(grid: list[CellSummary]) -> list[str]:
    truncation = {
        (row.cell.partition, row.cell.embedded_text or "n/a", row.cell.breadcrumb): row.truncated_share
        for row in grid
        if row.truncated_share is not None
    }
    lines = [
        "## Truncation and chunk sizes",
        "",
        (
            "Truncation per (partition, embedded text, breadcrumb), in the embedding model's own tokens; the "
            "breadcrumb and the text share its 512 tokens (ruling R24d)."
        ),
        "",
    ]
    lines += _table(
        ["partition", "embedded text", "breadcrumb", "truncated"],
        ((*key, f"{share:.1%}") for key, share in sorted(truncation.items())),
    )
    chunked = {(row.cell.partition, row.window, row.oversized, row.segments) for row in grid if row.window is not None}
    lines += [""] + [
        f"- {partition}: W = {window} o200k_base tokens"
        + (
            f"; {oversized} of {segments} chunks over W ({oversized / segments:.1%}), counted and not cut (ruling R18)"
            if oversized is not None and segments
            else ""
        )
        + "."
        for partition, window, oversized, segments in sorted(chunked, key=str)
    ]
    return lines


def _report_not_decisive(summaries: list[CellSummary]) -> list[str]:
    rows = sorted(
        (row for row in summaries if not row.is_decisive),
        key=lambda row: (row.stage, row.workload, row.condition, row.cell.id, row.embedding_model),
    )
    lines = [
        "## Not decisive",
        "",
        "Small W-GURU documents, W-BIG and the pooled scope change no decision; they are reported here.",
        "",
    ]
    lines += _table(
        ["stage", "workload", "condition", "cell", "embedding model", "queries", "recall@10", "per 1k"],
        (
            (
                row.stage,
                row.workload,
                row.condition,
                _name(row.cell),
                row.embedding_model,
                row.overall.queries,
                _number(row.overall.recall.get(10)),
                _number(row.per_1k),
            )
            for row in rows
        ),
    )
    lines += ["", "### W-BIG per specification", ""]
    lines += _table(
        ["stage", "condition", "cell", "embedding model", "specification", "queries", "recall@10"],
        (
            (
                row.stage,
                row.condition,
                _name(row.cell),
                row.embedding_model,
                b.group,
                b.queries,
                _number(b.recall.get(10)),
            )
            for row in rows
            if row.workload == "w-big"
            for b in row.breakdowns
            if b.by == "specification"
        ),
    )
    return lines


def render_verdict(
    manifest: RunManifest, summaries: list[CellSummary], analysis: Analysis, rulings: Sequence[Ruling]
) -> str:
    decision = decide(summaries)
    grid = select(summaries, "grid")
    named = [*decision.carried, *(c for c in (CONTROL, COMPARATOR) if c not in decision.carried)]
    reported = [row for cell in named for row in grid if row.cell == cell]
    revisions = ", ".join(f"{model} at {revision}" for model, revision in sorted(manifest.model_revisions.items()))
    lines = [
        "# VERDICT: P1-retrieval",
        "",
        (
            f"Recorded run at commit `{manifest.commit}`, manifest status {manifest.status}. Models: {revisions}. "
            "Written from the run's per-cell summaries, analysis output and manifest; the user rules on it at Gate 2. "
            f"The margin is {MARGIN * 100:g} points of recall@10. A cell is named P.E.H.R.F, E left out where it does "
            "not apply."
        ),
        "",
        *_report_grid(decision, grid),
        "",
        *_report_confirmation(decision, summaries),
        "",
        *_report_recheck(decision, summaries),
        "",
        *_report_analysis(analysis),
        "",
        *_report_breakdowns(reported),
        "",
        *_report_filter(decision, grid),
        "",
        *_report_sizes(grid),
        "",
        *_report_not_decisive(summaries),
        "",
        "## Spend",
        "",
        (
            f"Logged spend USD {manifest.cost_usd:.4f}. OpenRouter credit balance USD {manifest.credit_before:.4f} "
            f"before the run and USD {manifest.credit_after:.4f} after."
        ),
        "",
        "## Rulings for Gate 2",
        "",
        "Every gap-filling ruling, the orchestrator's and each reported on a PRB ticket, for the user to rule on.",
    ]
    for ruling in rulings:
        flag = " (flagged for Gate 2)" if ruling.is_flagged else ""
        lines += ["", f"### {ruling.key} {ruling.title}{flag}", "", ruling.text]
    return "\n".join(lines) + "\n"


def write_verdict(directory: Path, rulings: Sequence[Ruling]) -> Path | None:
    """Write directory/VERDICT.md from directory/manifest.json and, in directory/results, the per-cell summaries and
    the analysis output; return its path. A directory without a manifest (a scratch run writes none) and a manifest
    whose status is partial or stopped get no verdict, and nothing is written: the decision rule needs every cell."""
    path = directory / "manifest.json"
    if not path.exists():
        return None
    manifest = RunManifest.model_validate_json(path.read_text())
    if manifest.status != "complete":
        return None
    results = directory / "results"
    lines = (results / SUMMARIES).read_text().splitlines()
    summaries = [CellSummary.model_validate_json(line) for line in lines if line]
    verdict = directory / VERDICT
    verdict.write_text(render_verdict(manifest, summaries, read_analysis(results), rulings))
    return verdict
