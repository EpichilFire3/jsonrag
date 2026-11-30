"""VERDICT.md of the P3-agent run (spec requirements 43 to 45): what the decision rules found, the results per workload and
query style, success-at-limit curves, tool-call distributions, tokens, providers served, spend against the balance and
each pre-registered hypothesis judged or unresolved. It decides nothing: Gate 2, the user's ruling, decides P3.

`render_verdict` is pure over the recorded graded rows and the run's status. The verify mode reads them again from the
run directory and checks that the written VERDICT.md is what they give, with no call.

    python -m p3_agent.verdict <run directory>            write VERDICT.md
    python -m p3_agent.verdict <run directory> --verify   exit 1 when VERDICT.md is not reproduced

The run directory holds graded_rows.jsonl, status.json (RunStatus), manifest.json (the run's manifest: `Manifest`), the
cost log, cost_log.tsv, and stage 3a's results under stage_3a/. When a model ran on the user's own provider key, the
manifest's `byok` holds what it billed there."""

import argparse
import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Literal, NamedTuple

import numpy as np

from jsonrag.contracts import Frozen
from jsonrag_eval.contracts import RunManifest
from jsonrag_eval.spend import CostLog
from p2_assembly.decision import TIE, bootstrap_sums, compute_sign_flip_p
from p3_agent.decision import (
    GPT_OSS,
    POINTERS,
    SCREEN_MODELS,
    STAGES,
    WHOLE_SPEC,
    Contrast,
    Decision,
    DecisionInputError,
    GradedRow,
    Index,
    RunStatus,
    classify,
    compare_pairs,
    decide,
    index_rows,
    mean_of,
    measure_floor,
)
from p3_agent.plan_grading import PRIMARY_LIMIT, SECONDARY_LIMIT, build_curves
from p3_agent.second_reading import HYBRID_CONVERGE, RERUNS, SecondRow, decide_second, read_second, second_rows
from p3_agent.stage_3a import Choice, Stage3a

VERDICT = "VERDICT.md"
ROWS = "graded_rows.jsonl"
STATUS = "status.json"
MANIFEST = "manifest.json"
COST_LOG = "cost_log.tsv"
POSTERITY = "posterity.json"
STAGE_3A = "stage_3a"  # the directory stage 3a writes stage_3a.json in
TOOL_CELLS = ("explicit", "card+tools", "hybrid", "retriever-tool", POINTERS)
STYLES: tuple[tuple[str, Callable[[GradedRow], bool]], ...] = (
    ("all", lambda row: True),
    ("llm", lambda row: row.style == "llm"),
    ("human", lambda row: row.style == "human"),
)


class CommitMove(Frozen):
    """A resume at a commit that descends from the one the run last ran at (Addendum 9): the commit, and the graded rows
    the run held when it resumed there, every one of them made at an earlier commit."""

    commit: str
    rows: int


class Byok(Frozen):
    """Spend billed to the user's own key at `provider` through OpenRouter (BYOK), which OpenRouter logs at cost 0, so the
    cost log and the balance leave it out. `usd` is OpenRouter's own figure for the run (its byok_usage for the key over
    the run, less any diagnostic call made on it); the verdict splits it over `model`'s rows by their tokens at the
    provider's listed prices (USD per token), less what OpenRouter billed for them, scaled to `usd`. `source` says how it
    was read."""

    provider: str
    model: str
    usd: float
    prompt_price: float
    completion_price: float
    source: str


class Manifest(RunManifest):
    """The P3 run's manifest: the contract's, with the spend cap in force (as p2_assembly's Manifest has). `commit` is
    the commit the run began at; `commit_moves` the resumes at later commits, in order; `byok` what the run billed to a
    key of the user's own, added after the run when it did."""

    cap_usd: float
    commit_moves: tuple[CommitMove, ...] = ()
    byok: Byok | None = None


class Posterity(Frozen):
    """What became of the posterity stage (requirements 62, 63 and 65): `label` is converge's default configuration."""

    state: Literal["run", "not applicable", "skipped", "cut short"]
    label: str
    detail: str = ""


class Spend(Frozen):
    """What the run spent: the cost log's total, the cap and the OpenRouter balance either side of the run, and what it
    billed to a key of the user's own, when it did (the manifest's `byok`)."""

    cap_usd: float
    logged_usd: float
    credit_before: float
    credit_after: float
    byok: Byok | None = None


class SecondView(NamedTuple):
    """Addendum 11's second reading: every row's second grade (second_reading.jsonl), the hybrid converge follow-up's
    rows, and the follow-up's status and spend when it ran."""

    seconds: Sequence[SecondRow]
    hybrid_rows: Sequence[GradedRow]
    hybrid_status: RunStatus | None
    hybrid_spend: Spend | None


class Reruns(NamedTuple):
    """Addendum 11's diagnostic re-runs (R1 to R3): their rows and spend. They decide nothing."""

    rows: Sequence[GradedRow]
    spend: Spend | None


def _table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> list[str]:
    lines = [f"| {' | '.join(header)} |", f"|{'---|' * len(header)}"]
    lines += [f"| {' | '.join(str(cell) for cell in row)} |" for row in rows]
    return lines if len(lines) > 2 else ["None."]


def _short(model: str) -> str:
    return model.rpartition("/")[2]


def _rate(rows: Sequence[GradedRow]) -> str:
    return f"{100 * sum(r.is_primary for r in rows) / len(rows):.1f}% ({len(rows)})" if rows else "n/a"


CONTRAST_HEADER = ("style", "model", "contrast", "tasks", "difference, points", "95% interval", "p", "outcome")


def _styled(
    index: Index, contrasts: Sequence[Contrast], tag: str, keep: Callable[[GradedRow], bool] = lambda _: True
) -> list[tuple[str, Contrast]]:
    """The contrasts as decided (all tasks), then the same pairs on each query style alone, Holm-corrected within one
    model and style. A style with no shared task for a pair reports no row for that model."""
    styled = [("all", c) for c in contrasts]
    for name, in_style in STYLES[1:]:
        for model in dict.fromkeys(c.model for c in contrasts):
            pairs = [(c.subject, c.base) for c in contrasts if c.model == model]
            try:
                found = compare_pairs(
                    index, model, pairs, f"{tag}|{name}", lambda r, in_style=in_style: in_style(r) and keep(r)
                )
            except DecisionInputError:
                continue
            styled += [(name, c) for c in found]
    return styled


def _contrast_rows(styled: Iterable[tuple[str, Contrast]]) -> list[list[object]]:
    return [
        [
            style,
            _short(c.model),
            f"`{c.subject}` - `{c.base}`",
            c.tasks,
            f"{c.delta:+.1f}",
            f"[{c.low:+.1f}, {c.high:+.1f}]",
            f"{c.p:.4f}",
            c.outcome,
        ]
        for style, c in styled
    ]


def _report_decision(decision: Decision, rows: Sequence[GradedRow]) -> list[str]:
    if decision.screen is None:
        return [f"The rules chose nothing: {decision.reason}."]
    screen = decision.screen
    screen_index, converge_index = index_rows(rows, "screen"), index_rows(rows, "converge")
    pooled = ", ".join(f"{c} {100 * r:.1f}%" for c, r in sorted(screen.pooled.items(), key=lambda kv: -kv[1]))
    pointers = _styled(screen_index, [p.success for p in screen.pointers], "pointers")
    lines = [
        f"- Screen lead: `{screen.lead}` (primary success pooled over both screen models: {pooled}).",
        f"- Eliminated (clearly worse than the lead on both screen models): {', '.join(screen.eliminated) or 'none'}.",
        f"- Runner-up: {f'`{screen.runner_up}`' if screen.runner_up else 'none carried'}.",
        "",
        (
            "Screen: each cell against the lead, paired by task, Holm-corrected within one model. The `all` rows decide; "
            "the per-style rows are reported beside them."
        ),
        "",
        *_table(CONTRAST_HEADER, _contrast_rows(_styled(screen_index, screen.contrasts, "screen"))),
        "",
        "explicit-pointers against explicit (reported, decides nothing):",
        "",
        *_table(
            (*CONTRAST_HEADER, "tokens per task: pointers / explicit"),
            (
                [
                    *row,
                    (
                        f"{mean_of(screen_index, POINTERS, [c.model], lambda r: r.tokens, dict(STYLES)[style]):.0f} / "
                        f"{mean_of(screen_index, 'explicit', [c.model], lambda r: r.tokens, dict(STYLES)[style]):.0f}"
                    ),
                ]
                for row, (style, c) in zip(_contrast_rows(pointers), pointers, strict=True)
            ),
        ),
        "",
    ]
    converge = decision.converge
    if converge is None:
        return [*lines, f"Converge: {decision.converge_note}."]
    veto = converge.veto
    floors = [
        (name, f)
        for name, in_style in STYLES
        for f in measure_floor(
            [r for r in rows if in_style(r)],
            converge.anchor,
            index_rows([r for r in rows if in_style(r)], "converge"),
        )
    ]
    lines += [
        f"- Default configuration: `{converge.default}`; serialisation {converge.serialisation}"
        + (" (minified clearly better on DeepSeek and Gemma)" if converge.serialisation == "minified" else " stands"),
        f"- Second configuration for small models: {f'`{converge.small}`' if converge.small else 'none'}.",
        f"- W-GURU ranking: {', '.join(f'`{c}`' for c in converge.ranking)}; out (clearly worse than the anchor): {', '.join(converge.out) or 'none'}.",
        f"- W-BIG veto: {'triggered, ' + veto.note if veto.is_triggered else 'not triggered'}.",
        "",
        "Converge on W-GURU: minified and the runner-up against the anchor, paired by task, Holm-corrected within one model.",
        "",
        *_table(
            CONTRAST_HEADER,
            _contrast_rows(_styled(converge_index, converge.contrasts, "converge", lambda r: r.workload == "w-guru")),
        ),
        "",
        "W-BIG veto: the chosen-before-veto configuration against each other candidate.",
        "",
        *_table(
            CONTRAST_HEADER,
            _contrast_rows(_styled(converge_index, veto.contrasts, "veto", lambda r: r.workload == "w-big")),
        ),
        "",
        "Small-model rule on W-GURU: the final configuration against each other candidate.",
        "",
        *_table(
            CONTRAST_HEADER,
            _contrast_rows(
                _styled(converge_index, converge.small_contrasts, "small", lambda r: r.workload == "w-guru")
            ),
        ),
        "",
        "A/A floor: the anchor repeated on its own tasks. A contrast inside it is not an effect. Never a candidate.",
        "",
        *_table(
            ("style", "model", "tasks", "tasks that differ", "difference, points", "95% interval"),
            (
                (name, _short(f.model), f.tasks, f.flips, f"{f.delta:+.1f}", f"[{f.low:+.1f}, {f.high:+.1f}]")
                for name, f in floors
            ),
        ),
    ]
    return lines


def _group(
    rows: Sequence[GradedRow], keys: Callable[[GradedRow], tuple[str, ...]]
) -> dict[tuple[str, ...], list[GradedRow]]:
    groups: dict[tuple[str, ...], list[GradedRow]] = defaultdict(list)
    for row in rows:
        groups[keys(row)].append(row)
    return dict(sorted(groups.items()))


def _report_stage(rows: Sequence[GradedRow], stage: str) -> list[str]:
    """Results per workload and per query style (success at limit 8), curves, call distributions, tokens and
    wall-clock, each per query style."""
    own = [r for r in rows if r.stage == stage]
    if not own:
        return ["No rows."]
    workloads = sorted({r.workload for r in own})
    columns = [(w, name, pred) for w in workloads for name, pred in STYLES]
    by_cell = _group(own, lambda r: (r.grade.model, r.label, "repeat" if r.is_repeat else ""))
    per_style = [
        (m, c, rep, name, [r for r in g if pred(r)]) for (m, c, rep), g in by_cell.items() for name, pred in STYLES
    ]
    return [
        "Success at limit 8 per workload and query style (tasks).",
        "",
        *_table(
            ("model", "cell", *(f"{w} {name}" for w, name, _ in columns)),
            (
                [
                    _short(m),
                    f"`{c}`{' (repeat)' if rep else ''}",
                    *(_rate([r for r in g if r.workload == w and pred(r)]) for w, _, pred in columns),
                ]
                for (m, c, rep), g in by_cell.items()
            ),
        ),
        "",
        "Success at limit 1 to 15 (percent), then the finished tasks by tool calls used (calls: tasks), per query style.",
        "",
        *_table(
            ("model", "cell", "style", *(str(n) for n in range(1, SECONDARY_LIMIT + 1)), "tool calls"),
            (
                [
                    _short(m),
                    f"`{c}`",
                    name,
                    *(f"{100 * x:.0f}" for x in curve.success),
                    ", ".join(f"{k}: {v}" for k, v in sorted(curve.tool_calls.items())),
                ]
                for m, c, rep, name, g in per_style
                if g and not rep
                for curve in build_curves(r.grade for r in g).values()
            ),
        ),
        "",
        (
            "Tokens, LLM calls and tool calls per task, then wall-clock seconds per task (p50 and p95 decide nothing: on "
            "hosted endpoints they mostly measure provider queues), per query style."
        ),
        "",
        *_table(
            (
                "model",
                "cell",
                "style",
                "prompt tokens",
                "output tokens",
                "LLM calls",
                "tool calls",
                "operation selection",
                "seconds p50",
                "seconds p95",
            ),
            (
                [
                    _short(m),
                    f"`{c}`{' (repeat)' if rep else ''}",
                    name,
                    *(
                        f"{sum(f(r) for r in g) / len(g):.1f}"
                        for f in (
                            lambda r: r.agent.prompt_tokens,
                            lambda r: r.agent.output_tokens,
                            lambda r: r.agent.llm_calls,
                            lambda r: r.grade.tool_calls,
                        )
                    ),
                    f"{100 * sum(r.grade.selected for r in g) / sum(r.grade.gold for r in g):.1f}%",
                    *(f"{np.percentile([r.agent.seconds for r in g], q):.1f}" for q in (50, 95)),
                ]
                for m, c, rep, name, g in per_style
                if g
            ),
        ),
    ]


def _report_posterity(rows: Sequence[GradedRow], posterity: Posterity | None) -> list[str]:
    """The stage's state, and when it ran the 16k rows beside the same tasks at the chosen budget (requirement 62). It
    decides nothing."""
    if posterity is None:
        return ["The posterity stage did not run."]
    if posterity.state not in ("run", "cut short"):
        return [f"The posterity stage was {posterity.state}: {posterity.detail}."]
    own = [r for r in rows if r.stage == "posterity"]
    tasks = {r.grade.task for r in own}
    base = [r for r in rows if r.stage == "converge" and not r.is_repeat and r.label == posterity.label]
    base = [r for r in base if r.grade.model in {x.grade.model for x in own} and r.grade.task in tasks]
    cut = [f"The posterity stage was cut short: {posterity.detail}.", ""] if posterity.state == "cut short" else []
    return [
        f"`{posterity.label}` on the same W-BIG converge tasks, DeepSeek only: 16k rank-greedy lists, then the chosen budget.",
        "",
        *cut,
        *_table(
            ("lists", "tasks", "success at limit 8", "prompt tokens", "cost, USD"),
            (
                [
                    name,
                    len(g),
                    _rate(g),
                    f"{sum(r.agent.prompt_tokens for r in g) / len(g):.0f}",
                    f"{sum(r.agent.cost for r in g):.4f}",
                ]
                for name, g in (("16k rank-greedy", own), ("chosen budget", base))
                if g
            ),
        ),
    ]


def _report_providers_spend(rows: Sequence[GradedRow], spend: Spend) -> list[str]:
    providers = _group(rows, lambda r: (r.grade.model,))
    stages = _group(rows, lambda r: (r.stage,))
    fall = spend.credit_before - spend.credit_after
    return [
        *_table(
            ("model", "providers served (replies)"),
            (
                (
                    _short(m),
                    ", ".join(f"{p}: {n}" for p, n in sorted(Counter(p for r in g for p in r.agent.providers).items())),
                )
                for (m,), g in providers.items()
            ),
        ),
        "",
        *_table(
            ("stage", "cost of the rows kept, USD"),
            ((s, f"{sum(r.agent.cost for r in g):.4f}") for (s,), g in stages.items()),
        ),
        "",
        (
            f"The run's cost log totals USD {spend.logged_usd:.4f} against the cap in force USD {spend.cap_usd:.2f}; the "
            "rows kept carry less, because replies from an off-pin provider are logged and their rows discarded. "
            f"OpenRouter balance before the run USD {spend.credit_before:.4f}, after billing settled USD "
            f"{spend.credit_after:.4f}: the balance fell by USD {fall:.4f}, USD {fall - spend.logged_usd:+.4f} against "
            "the cost log."
        ),
        *_report_byok(spend.byok, rows),
    ]


def _report_byok(byok: Byok | None, rows: Sequence[GradedRow]) -> list[str]:
    if byok is None:
        return []
    stages: dict[str, float] = defaultdict(float)
    for row in rows:
        if row.agent.model == byok.model:
            agent = row.agent
            stages[row.stage] += (
                agent.prompt_tokens * byok.prompt_price + agent.output_tokens * byok.completion_price - agent.cost
            )
    listed = sum(stages.values())
    scale = byok.usd / listed if listed else 0.0
    return [
        "",
        *_table(
            ("stage", f"{_short(byok.model)} billed to the user's own {byok.provider} key, USD"),
            ((s, f"{usd * scale:.4f}") for s, usd in sorted(stages.items())),
        ),
        "",
        (
            f"{_short(byok.model)} ran on the user's own {byok.provider} key through OpenRouter (BYOK): "
            f"USD {byok.usd:.4f} billed there, outside the cost log and the balance, which log those calls at USD 0. "
            f"{byok.source} Its split over the stages is each row's tokens at {byok.provider}'s listed price, scaled "
            "to that figure."
        ),
    ]


def _judge(diffs: np.ndarray, tag: str) -> str:
    """The outcome of per-task differences, the contrasts' own rule, for a hypothesis that is not a paired contrast
    of two cells; no difference cannot separate anything."""
    if not len(diffs):
        return "unresolved"
    low, high = bootstrap_sums(diffs, tag)
    return classify(diffs, compute_sign_flip_p(diffs), low, high)


def _per_model(models: Sequence[str], verdict: Callable[[str], str]) -> tuple[str, str]:
    """One judgement per model and an overall one that stands only when every model agrees."""
    results = {m: verdict(m) for m in models}
    overall = next(iter(set(results.values()))) if len(set(results.values())) == 1 else "unresolved"
    return overall, "; ".join(f"{_short(m)} {v}" for m, v in results.items())


def _want(outcome: str, good: Sequence[str], bad: Sequence[str]) -> str:
    return "supported" if outcome in good else "not supported" if outcome in bad else "unresolved"


def _report_hypotheses(rows: Sequence[GradedRow]) -> list[str]:
    """Requirement 45 over the screen rows: each judged by the contrast it names, supported or not supported whenever
    the contrasts settle it and unresolved when they cannot. A hypothesis is judged on each screen model and stands
    only when the models agree."""
    index = index_rows(rows, "screen")

    def multi(r: GradedRow) -> bool:
        return r.grade.gold >= 2

    def single(r: GradedRow) -> bool:
        return r.grade.gold == 1

    def big(r: GradedRow) -> bool:
        return r.workload == "w-big"

    def guru(r: GradedRow) -> bool:
        return r.workload == "w-guru"

    models = [m for m in SCREEN_MODELS if index.get(("implicit", m))]

    def judged(
        m: str, pairs: Sequence[tuple[str, str]], tag: str, keep: Callable[[GradedRow], bool] = lambda _: True
    ) -> list[str]:
        """The pairs' outcomes as one family; a pair with no shared task leaves every one unresolved."""
        try:
            return [c.outcome for c in compare_pairs(index, m, pairs, tag, keep)]
        except DecisionInputError:
            return ["unresolved"] * len(pairs)

    def h1(m: str) -> str:
        outcome = judged(m, [("hybrid", "implicit")], "h1", lambda r: big(r) and multi(r))[0]
        return _want(outcome, ("clearly better",), ("clearly worse", "equivalent"))

    def h2(m: str) -> str:
        margin = judged(m, [("implicit", "hybrid")], "h2", single)[0]
        tokens, llm_calls, tool_calls = (
            (mean_of(index, "implicit", [m], f, single), mean_of(index, "hybrid", [m], f, single))
            for f in (lambda r: r.tokens, lambda r: r.agent.llm_calls, lambda r: r.grade.tool_calls)
        )
        if math.isinf(tokens[0]) or math.isinf(tokens[1]):
            return "unresolved"
        is_fewer = tokens[0] < tokens[1] / TIE and llm_calls[0] < llm_calls[1] and tool_calls[0] < tool_calls[1]
        if margin == "clearly worse" or not is_fewer:
            return "not supported"
        return "unresolved" if margin == "unresolved" else "supported"

    def h3(m: str) -> str:
        on_big = judged(m, [("card+tools", "hybrid")], "h3b", big)[0]
        on_guru = judged(m, [("card+tools", "hybrid")], "h3g", guru)[0]
        if on_big == "clearly worse" and on_guru != "clearly worse":
            return "supported"
        return (
            "not supported"
            if on_big in ("clearly better", "equivalent") or on_guru == "clearly worse"
            else "unresolved"
        )

    def h4(m: str) -> str:
        outcome = judged(m, [(POINTERS, "explicit")], "pointers")[0]
        pointers, explicit = (mean_of(index, c, [m], lambda r: r.tokens) for c in (POINTERS, "explicit"))
        if math.isinf(pointers) or math.isinf(explicit):
            return "unresolved"
        if outcome == "clearly worse" or not pointers < explicit / TIE:
            return "not supported"
        return "unresolved" if outcome == "unresolved" else "supported"

    def h5(m: str) -> str:
        """Against the tool cells but explicit-pointers, a variant of explicit judged by its own contrast (hypothesis
        4; the user's Gate 1 ruling, 2026-11-28)."""
        rivals = [c for c in TOOL_CELLS if c not in ("retriever-tool", POINTERS)]
        rates = {c: mean_of(index, c, [m], lambda r: float(r.is_primary), multi) for c in ("retriever-tool", *rivals)}
        others = [c for c in rivals if not math.isinf(rates[c])]
        if math.isinf(rates["retriever-tool"]) or not others:
            return "unresolved"
        if min(rates[c] for c in others) < rates["retriever-tool"]:
            return "not supported"
        outcomes = judged(m, [("retriever-tool", c) for c in others], "h5", multi)
        if any(o in ("clearly better", "equivalent") for o in outcomes):
            return "not supported"
        return "unresolved" if "unresolved" in outcomes else "supported"

    def h7(m: str) -> str:
        results = []
        for cell in sorted({label for label, model in index if model == m}):
            gaps = np.array(
                [int(r.grade.succeeds_at(SECONDARY_LIMIT)) - int(r.is_primary) for r in index[cell, m].values()]
            )
            results.append(_judge(gaps, f"h7|{m}|{cell}"))
        return (
            "supported"
            if all(o == "equivalent" for o in results)
            else "not supported"
            if "clearly better" in results
            else "unresolved"
        )

    def h8(m: str) -> str:
        outcome = judged(m, [(WHOLE_SPEC, "implicit")], "h8")[0]
        return _want(outcome, ("equivalent", "clearly better"), ("clearly worse",))

    def gain(m: str) -> dict[str, int]:
        hybrid, implicit = index.get(("hybrid", m), {}), index.get(("implicit", m), {})
        return {t: int(hybrid[t].is_primary) - int(implicit[t].is_primary) for t in hybrid.keys() & implicit.keys()}

    small, large = gain(GPT_OSS), gain(SCREEN_MODELS[0])
    shared = sorted(small.keys() & large.keys())
    h6 = _want(
        _judge(np.array([small[t] - large[t] for t in shared]), "h6"),
        ("clearly worse",),
        ("clearly better", "equivalent"),
    )

    rows_out = [
        (1, "hybrid beats implicit on multi-operation W-BIG tasks", *_per_model(models, h1)),
        (
            2,
            "on single-operation tasks implicit is within the margin of hybrid at fewer tokens and calls",
            *_per_model(models, h2),
        ),
        (3, "card+tools trails hybrid on W-BIG but not on W-GURU", *_per_model(models, h3)),
        (
            4,
            "explicit-pointers is not clearly worse than explicit and uses fewer tokens",
            *_per_model([m for m in models if index.get((POINTERS, m))], h4),
        ),
        (
            5,
            "retriever-tool is the weakest tool cell on multi-operation tasks",
            *_per_model([m for m in models if index.get(("retriever-tool", m))], h5),
        ),
        (
            6,
            "gpt-oss-20b gains less from tools than DeepSeek (hybrid - implicit)",
            h6,
            "paired by task across the two models",
        ),
        (7, "success at limit 8 is within 3 points of success at limit 15 for every cell", *_per_model(models, h7)),
        (
            8,
            "whole-spec scores at least as well as implicit on specifications under 30k tokens",
            *_per_model([m for m in models if index.get((WHOLE_SPEC, m))], h8),
        ),
    ]
    return [
        *_table(("#", "hypothesis", "judgement", "per model"), rows_out),
        "",
        (
            "Hypothesis 8 placement: the spec card and list are injected in the user message ahead of the task; "
            "whole-spec's specification goes in the system prompt."
        ),
    ]


FAILURES = (
    "prose only",
    "unparseable",
    "wrong or missing operation",
    "invalid request",
    "no plan",
    "past 8 tool calls",
)


def _failure(second: SecondRow) -> str | None:
    """Why a row fails under the second reading: syntactic (unparseable), semantic (prose only, a wrong or missing
    operation, an invalid request), no final plan, or a plan past the primary limit; None for a success."""
    grade = second.grade
    if grade.succeeds_at(PRIMARY_LIMIT):
        return None
    if grade.is_success:
        return "past 8 tool calls"
    if second.reading == "no reply" or not grade.is_finished:
        return "no plan"
    if second.reading in ("prose only", "unparseable"):
        return second.reading
    return "wrong or missing operation" if grade.selected < grade.gold else "invalid request"


def _points(count: int, rows: int) -> str:
    return f"{100 * count / rows:+.1f}"


def _report_second(view: SecondView, rows: Sequence[GradedRow], status: RunStatus) -> tuple[list[str], Decision | None]:
    seconds = view.seconds
    groups: dict[tuple[str, str, str], list[SecondRow]] = defaultdict(list)
    for second in seconds:
        groups[second.stage, second.label + (" (repeat)" if second.is_repeat else ""), second.model].append(second)
    table = []
    for (stage, label, model), group in sorted(groups.items()):
        n = len(group)
        strict = sum(s.is_strict for s in group)
        repaired = sum(s.is_repaired for s in group)
        fixed = sum(s.grade.succeeds_at(PRIMARY_LIMIT) for s in group)
        kinds = Counter(_failure(s) for s in group)
        table.append(
            [
                stage,
                label,
                _short(model),
                n,
                f"{100 * strict / n:.1f}%",
                _points(repaired - strict, n),
                _points(fixed - repaired, n),
                f"{100 * fixed / n:.1f}%",
                *(kinds[kind] for kind in FAILURES),
            ]
        )
    readings = Counter((_short(s.model), s.reading) for s in seconds)
    names = sorted({reading for _, reading in readings})
    failed_strict = sum(not s.is_strict for s in seconds)
    syntactic = sum(s.is_repaired and not s.is_strict for s in seconds)
    artefact = sum(s.grade.succeeds_at(PRIMARY_LIMIT) and not s.is_repaired for s in seconds)
    kinds = Counter(_failure(s) for s in seconds)
    graded = [*second_rows(rows, seconds, "run"), *second_rows(view.hybrid_rows, seconds, "hybrid converge")]
    decision = decide_second(graded, status) if graded else None
    lines = [
        (
            "The first reading (the Decision above) is the pre-registered rule on phase 0's strict parse and grader. "
            "It decides for a deployment that reads a final reply strictly. This second reading tells a reply's syntax "
            "apart from its plan, as P2 reported a repaired reading beside its strict one: each final reply is read by "
            "a repair parser (the JSON is taken from the text around it, an open bracket is closed, a missing closer "
            "inserted, a bare placeholder quoted) and graded with two grader fixes (a gold path's query string may "
            "ride in the request's query; a placeholder stands for a value the task does not give). Addendum 11 wrote "
            "both down after the run's results were seen and before the hybrid converge follow-up was sent. On the "
            "run's own rows this reading is post hoc; on the follow-up's rows it was fixed before they existed. "
            "Neither reading changes a recorded row."
        ),
        "",
        (
            f"Of {len(seconds)} rows, {failed_strict} fail the strict reading: {syntactic} pass once the parser repairs "
            f"their JSON (syntactic failures), {artefact} more once the grader is fixed (grader artefacts). Under the "
            f"second reading {kinds['unparseable']} still fail on syntax (unparseable), "
            f"{kinds['prose only'] + kinds['wrong or missing operation'] + kinds['invalid request']} on the plan "
            f"(prose only {kinds['prose only']}, wrong or missing operation {kinds['wrong or missing operation']}, "
            f"invalid request {kinds['invalid request']}), {kinds['no plan']} give no plan, and "
            f"{kinds['past 8 tool calls']} succeed only past 8 tool calls."
        ),
        "",
        "Success at limit 8 under each reading, and the second reading's failures by kind, per stage, cell and model:",
        "",
        *_table(
            (
                "stage",
                "cell",
                "model",
                "rows",
                "strict",
                "+ parse repair, points",
                "+ grader fixes, points",
                "second reading",
                *FAILURES,
            ),
            table,
        ),
        "",
        "How the repair parser read each final reply:",
        "",
        *_table(
            ("model", *names),
            ((m, *(readings[m, name] for name in names)) for m in sorted({m for m, _ in readings})),
        ),
        "",
    ]
    if view.hybrid_status is not None and view.hybrid_spend is not None:
        spend = view.hybrid_spend
        lines += [
            (
                f"The hybrid converge follow-up is {view.hybrid_status.state} at commit "
                f"`{view.hybrid_status.commit or 'unrecorded'}`: {len(view.hybrid_rows)} rows, cost log USD "
                f"{spend.logged_usd:.4f} under its cap USD {spend.cap_usd:.2f}; balance USD {spend.credit_before:.4f} "
                f"before and USD {spend.credit_after:.4f} after."
            ),
            *_report_byok(spend.byok, view.hybrid_rows),
            "",
        ]
    else:
        lines += ["The hybrid converge follow-up has not run.", ""]
    if decision is None:
        return lines, None
    lines += [
        (
            "The pre-registered rules on the second reading's grades. Its converge rule compares the second reading's "
            "lead and runner-up on converge's tasks with no minified challenger and no A/A floor of their own (the "
            "minified question and the floor are the first reading's: Addendum 11)."
        ),
        "",
        *_report_decision(decision, graded),
    ]
    return lines, decision


def _report_dual(first: Decision, second: Decision | None) -> list[str]:
    def default(decision: Decision | None) -> str:
        if decision is None or decision.screen is None:
            return "none (the rules chose nothing)"
        if decision.converge is None:
            return f"none yet: screen lead `{decision.screen.lead}`, {decision.converge_note}"
        return f"`{decision.converge.default}`"

    return [
        f"- A deployment that reads the final reply strictly (phase 0's parse and grader): {default(first)}.",
        f"- A deployment that reads it through the repair parser (Addendum 11's second reading): {default(second)}.",
        "",
        (
            "The strict reading counts a plan whose JSON is wrapped in prose, left one bracket short or holding a bare "
            "placeholder as a failure; the second reading counts it as the plan it is, and keeps only failures of the "
            "plan itself. The gap between the two defaults is what a reply parser is worth to each cell: a cell that "
            "needs no tool loop writes clean JSON, the tool-calling cells mostly do not."
        ),
    ]


def _report_reruns(reruns: Reruns, rows: Sequence[GradedRow]) -> list[str]:
    def key(row: GradedRow) -> tuple[str, str, str, str, bool]:
        return (row.stage, row.label, row.grade.model, row.grade.task, row.is_repeat)

    run = {key(row): row for row in rows}
    table = []
    for row in reruns.rows:
        before = run.get(key(row))
        which = "R3" if row.stage == "posterity" else "R2" if before and before.agent.is_rejected else "R1"
        table.append(
            [
                which,
                row.stage,
                row.label,
                _short(row.grade.model),
                row.grade.task,
                "no row"
                if before is None
                else f"{before.agent.outcome}, {'success' if before.is_primary else 'failure'}",
                (
                    f"{row.agent.outcome}{', rejected' if row.agent.is_rejected else ''}, "
                    f"{'success' if row.is_primary else 'failure'}"
                ),
                row.agent.output_tokens,
            ]
        )
    spend = reruns.spend
    return [
        (
            "Addendum 11's diagnostic re-runs, in results_reruns/: R1 the two screen replies that stopped at max_tokens "
            "4,096, their tasks replayed from the run's own replies and the cut reply sent again at 16,384; R2 the two "
            "screen tasks whose tool call the provider rejected, replayed the same way and the rejected call sent again "
            "unchanged; R3 the posterity rows its wall clock cut. They decide nothing and no table above counts them."
        ),
        "",
        *_table(
            ("re-run", "stage", "cell", "model", "task", "in the run", "re-run (strict grade)", "output tokens"),
            table,
        ),
        "",
        *(
            [f"Cost log USD {spend.logged_usd:.4f} under the re-runs' own cap USD {spend.cap_usd:.2f}."]
            if spend is not None
            else []
        ),
    ]


def _report_list_budgets(choices: Sequence[Choice]) -> list[str]:
    """Stage 3a's pair per size class, a class with no P3 task marked as the fallback (requirement 66)."""
    if not choices:
        return ["No stage 3a result."]
    return _table(
        ("size class", "list budget", "division rule", "chosen by"),
        (
            [
                c.size_class,
                f"{c.budget // 1000}k",
                c.rule,
                "fallback: the class has no P3 task" if c.is_fallback else "visibility rates",
            ]
            for c in choices
        ),
    )


def render_verdict(
    rows: Sequence[GradedRow],
    status: RunStatus,
    spend: Spend,
    choices: Sequence[Choice] = (),
    posterity: Posterity | None = None,
    second: SecondView | None = None,
    reruns: Reruns | None = None,
) -> str:
    decision = decide(rows, status)
    sections: list[tuple[str, list[str]]] = [("Decision", _report_decision(decision, rows))]
    second_lines: list[str] = []
    if second is not None and second.seconds:
        second_lines, second_decision = _report_second(second, rows, status)
        sections.append(("Dual verdict", _report_dual(decision, second_decision)))
    sections.append(("List budgets", _report_list_budgets(choices)))
    for stage in STAGES:
        if stage != "posterity":
            sections.append((f"Results: {stage}", _report_stage(rows, stage)))
    sections += [
        ("Posterity (16k lists)", _report_posterity(rows, posterity)),
        ("Providers served and spend", _report_providers_spend(rows, spend)),
        ("Pre-registered hypotheses", _report_hypotheses(rows)),
    ]
    if second_lines:
        sections.append(("Second reading: repair parser and grader fixes (Addendum 11)", second_lines))
    if reruns is not None and reruns.rows:
        sections.append(("Diagnostic re-runs (Addendum 11, counted nowhere)", _report_reruns(reruns, rows)))
    head = [
        "# P3-agent verdict",
        "",
        (
            f"Run {status.state}{f' in {status.stage}' if status.stage else ''} at commit `{status.commit or 'unrecorded'}`. "
            "The user's Gate 2 decides P3; this verdict reports what the rules chose. Both query styles decide, and "
            "every decision and results table shows the per-style split. P3 measured the cells in its own tool-call loop, not through LangChain. "
            "Eight tool calls is an analysis limit; the run stops an agent at 15. "
            "P3 has no W-REST confirmation: the eligibility rule (requirement 15) leaves only 2 eligible W-REST queries, "
            "too few to draw a confirmation set, so the paper's claims about the chosen configuration rest on W-GURU "
            "and W-BIG only."
        ),
    ]
    return "\n\n".join(["\n".join(head), *(f"## {title}\n\n" + "\n".join(body) for title, body in sections)]) + "\n"


def read_choices(run: Path) -> tuple[Choice, ...]:
    """Stage 3a's choice per size class, none before stage 3a has written its results."""
    path = run / STAGE_3A / "stage_3a.json"
    return Stage3a.model_validate_json(path.read_text(encoding="utf-8")).choices if path.exists() else ()


def read_posterity(run: Path) -> Posterity | None:
    path = run / POSTERITY
    return Posterity.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else None


def read_run(run: Path) -> tuple[list[GradedRow], RunStatus, Spend, tuple[Choice, ...]]:
    lines = (run / ROWS).read_text(encoding="utf-8").splitlines()
    manifest = Manifest.model_validate_json((run / MANIFEST).read_text(encoding="utf-8"))
    if not (run / COST_LOG).exists():
        raise FileNotFoundError(run / COST_LOG)  # CostLog would create an empty one
    spend = Spend(
        cap_usd=manifest.cap_usd,
        logged_usd=CostLog(run / COST_LOG, manifest.cap_usd).total,
        credit_before=manifest.credit_before,
        credit_after=manifest.credit_after,
        byok=manifest.byok,
    )
    status = RunStatus.model_validate_json((run / STATUS).read_text(encoding="utf-8"))
    return [GradedRow.model_validate_json(line) for line in lines if line], status, spend, read_choices(run)


def read_follow_up(directory: Path) -> tuple[list[GradedRow], RunStatus | None, Spend | None]:
    """A follow-up run's rows, status and spend (`follow_up`), none of them before it has run."""
    if not (directory / MANIFEST).exists() or not (directory / ROWS).exists():
        return [], None, None
    rows, status, spend, _ = read_run(directory)
    return rows, status, spend


def read_second_view(run: Path) -> SecondView | None:
    seconds = read_second(run)
    if not seconds:
        return None
    rows, status, spend = read_follow_up(run.parent / HYBRID_CONVERGE)
    return SecondView(seconds, rows, status, spend)


def read_reruns(run: Path) -> Reruns | None:
    rows, _, spend = read_follow_up(run.parent / RERUNS)
    return Reruns(rows, spend) if rows else None


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m p3_agent.verdict", description="The P3-agent verdict.")
    parser.add_argument("run", type=Path, help="the run directory")
    parser.add_argument("--verify", action="store_true", help="check that VERDICT.md is what the recorded rows give")
    arguments = parser.parse_args(argv)
    text = render_verdict(
        *read_run(arguments.run),
        posterity=read_posterity(arguments.run),
        second=read_second_view(arguments.run),
        reruns=read_reruns(arguments.run),
    )
    if not arguments.verify:
        (arguments.run / VERDICT).write_text(text, encoding="utf-8")
        return
    if (arguments.run / VERDICT).read_text(encoding="utf-8") != text:
        raise SystemExit("VERDICT.md is not what the recorded rows give")
    print("verdict reproduced from the recorded rows")


if __name__ == "__main__":
    main()
