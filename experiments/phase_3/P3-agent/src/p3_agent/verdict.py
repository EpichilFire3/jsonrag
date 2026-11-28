"""VERDICT.md of the P3-agent run (spec requirements 43 to 45): what the decision rules found, the results per workload and
query style, success-at-limit curves, tool-call distributions, tokens, providers served, spend against the balance and
each pre-registered hypothesis judged or unresolved. It decides nothing: Gate 2, the user's ruling, decides P3.

`render_verdict` is pure over the recorded graded rows and the run's status. The verify mode reads them again from the
run directory and checks that the written VERDICT.md is what they give, with no call.

    python -m p3_agent.verdict <run directory>            write VERDICT.md
    python -m p3_agent.verdict <run directory> --verify   exit 1 when VERDICT.md is not reproduced"""

import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

import numpy as np

from p2_assembly.decision import TIE, bootstrap_sums, compute_sign_flip_p
from p3_agent.decision import (
    GPT_OSS,
    POINTERS,
    SCREEN_MODELS,
    WHOLE_SPEC,
    Contrast,
    Decision,
    GradedRow,
    Index,
    RunStatus,
    classify,
    compare_pairs,
    decide,
    index_rows,
    mean_of,
)
from p3_agent.plan_grading import PRIMARY_LIMIT, SECONDARY_LIMIT

VERDICT = "VERDICT.md"
ROWS = "graded_rows.jsonl"
STATUS = "status.json"
STAGES = ("screen", "converge", "confirmation", "posterity")
TOOL_CELLS = ("explicit", "card+tools", "hybrid", "retriever-tool", POINTERS)
STYLES = (
    ("all", lambda row: True),
    ("llm", lambda row: row.style == "llm"),
    ("human", lambda row: row.style == "human"),
)


def _table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> list[str]:
    lines = [f"| {' | '.join(header)} |", f"|{'---|' * len(header)}"]
    lines += [f"| {' | '.join(str(cell) for cell in row)} |" for row in rows]
    return lines if len(lines) > 2 else ["None."]


def _short(model: str) -> str:
    return model.rpartition("/")[2]


def _rate(rows: Sequence[GradedRow], limit: int = PRIMARY_LIMIT) -> str:
    return f"{100 * sum(r.succeeds_at(limit) for r in rows) / len(rows):.1f}% ({len(rows)})" if rows else "n/a"


def _contrast_rows(contrasts: Iterable[Contrast]) -> list[list[object]]:
    return [
        [
            _short(c.model),
            f"`{c.subject}` - `{c.base}`",
            c.tasks,
            f"{c.delta:+.1f}",
            f"[{c.low:+.1f}, {c.high:+.1f}]",
            f"{c.p:.4f}",
            c.outcome,
        ]
        for c in contrasts
    ]


CONTRAST_HEADER = ("model", "contrast", "tasks", "difference, points", "95% interval", "p", "outcome")


def _report_decision(decision: Decision) -> list[str]:
    if decision.screen is None:
        return [f"The rules chose nothing: {decision.reason}."]
    screen = decision.screen
    pooled = ", ".join(f"{c} {100 * r:.1f}%" for c, r in sorted(screen.pooled.items(), key=lambda kv: -kv[1]))
    lines = [
        f"- Screen lead: `{screen.lead}` (primary success pooled over both screen models: {pooled}).",
        f"- Eliminated (clearly worse than the lead on both screen models): {', '.join(screen.eliminated) or 'none'}.",
        f"- Runner-up: {f'`{screen.runner_up}`' if screen.runner_up else 'none carried'}.",
        "",
        "Screen: each cell against the lead, paired by task, Holm-corrected within one model.",
        "",
        *_table(CONTRAST_HEADER, _contrast_rows(screen.contrasts)),
        "",
        "explicit-pointers against explicit (reported, decides nothing):",
        "",
        *_table(
            (*CONTRAST_HEADER, "tokens per task: pointers / explicit"),
            (
                [*row, f"{p.tokens_pointers:.0f} / {p.tokens_explicit:.0f}"]
                for p, row in zip(screen.pointers, _contrast_rows(p.success for p in screen.pointers), strict=True)
            ),
        ),
        "",
    ]
    converge = decision.converge
    if converge is None:
        return [*lines, f"Converge: {decision.converge_note}."]
    veto = converge.veto
    lines += [
        f"- Default configuration: `{converge.default}`; serialisation {converge.serialisation}"
        + (" (minified clearly better on DeepSeek and Gemma)" if converge.serialisation == "minified" else " stands"),
        f"- Second configuration for small models: {f'`{converge.small}`' if converge.small else 'none'}.",
        f"- W-GURU ranking: {', '.join(f'`{c}`' for c in converge.ranking)}; out (clearly worse than the anchor): {', '.join(converge.out) or 'none'}.",
        f"- W-BIG veto: {'triggered, ' + veto.note if veto.is_triggered else 'not triggered'}.",
        "",
        "Converge on W-GURU: minified and the runner-up against the anchor, paired by task, Holm-corrected within one model.",
        "",
        *_table(CONTRAST_HEADER, _contrast_rows(converge.contrasts)),
        "",
        "W-BIG veto: the chosen-before-veto configuration against each other candidate.",
        "",
        *_table(CONTRAST_HEADER, _contrast_rows(veto.contrasts)),
        "",
        "Small-model rule on W-GURU: the final configuration against each other candidate.",
        "",
        *_table(CONTRAST_HEADER, _contrast_rows(converge.small_contrasts)),
        "",
        "A/A floor: the anchor repeated on its own tasks. A contrast inside it is not an effect. Never a candidate.",
        "",
        *_table(
            ("model", "tasks", "tasks that differ", "difference, points", "95% interval"),
            (
                (_short(f.model), f.tasks, f.flips, f"{f.delta:+.1f}", f"[{f.low:+.1f}, {f.high:+.1f}]")
                for f in converge.floor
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
    """Results per workload and per query style (success at limit 8), curves, call distributions and tokens."""
    own = [r for r in rows if r.stage == stage]
    if not own:
        return ["No rows."]
    workloads = sorted({r.workload for r in own})
    columns = [(w, name, pred) for w in workloads for name, pred in STYLES]
    by_cell = _group(own, lambda r: (r.model, r.label, "repeat" if r.is_repeat else ""))
    lines = [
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
        "Success at limit 1 to 15 (percent), then the finished tasks by tool calls used (calls: tasks).",
        "",
        *_table(
            ("model", "cell", *(str(n) for n in range(1, SECONDARY_LIMIT + 1)), "tool calls"),
            (
                [
                    _short(m),
                    f"`{c}`",
                    *(f"{100 * sum(r.succeeds_at(n) for r in g) / len(g):.0f}" for n in range(1, SECONDARY_LIMIT + 1)),
                    ", ".join(
                        f"{k}: {v}" for k, v in sorted(Counter(r.tool_calls for r in g if r.is_finished).items())
                    ),
                ]
                for (m, c, rep), g in by_cell.items()
                if not rep
            ),
        ),
        "",
        "Tokens, LLM calls and tool calls per task.",
        "",
        *_table(
            ("model", "cell", "prompt tokens", "output tokens", "LLM calls", "tool calls", "operation selection"),
            (
                [
                    _short(m),
                    f"`{c}`{' (repeat)' if rep else ''}",
                    *(
                        f"{sum(f(r) for r in g) / len(g):.1f}"
                        for f in (
                            lambda r: r.prompt_tokens,
                            lambda r: r.output_tokens,
                            lambda r: r.llm_calls,
                            lambda r: r.tool_calls,
                        )
                    ),
                    f"{100 * sum(r.selected for r in g) / sum(r.gold for r in g):.1f}%",
                ]
                for (m, c, rep), g in by_cell.items()
            ),
        ),
    ]
    return lines


def _report_posterity(rows: Sequence[GradedRow]) -> list[str]:
    """Requirement 62: the 16k rows beside the chosen budget's rows on the same tasks."""
    posterity = {r.task: r for r in rows if r.stage == "posterity"}
    if not posterity:
        return ["Not run, skipped or not applicable."]
    same = [
        r
        for r in rows
        if r.stage == "converge"
        and not r.is_repeat
        and r.task in posterity
        and r.model == next(iter(posterity.values())).model
    ]
    chosen = [
        r
        for r in same
        if r.cell == next(iter(posterity.values())).cell
        and r.serialisation == next(iter(posterity.values())).serialisation
    ]
    return _table(
        ("budget", "success at limit 8 (tasks)"),
        [("16k, rank-greedy", _rate(list(posterity.values()))), ("chosen budget", _rate(chosen))],
    )


def _report_providers_spend(rows: Sequence[GradedRow], status: RunStatus) -> list[str]:
    providers = _group(rows, lambda r: (r.model,))
    spend = _group(rows, lambda r: (r.stage,))
    total = sum(r.cost for r in rows)
    delta = (
        None
        if status.balance_before is None or status.balance_after is None
        else status.balance_before - status.balance_after
    )
    return [
        *_table(
            ("model", "providers served (replies)"),
            (
                (
                    _short(m),
                    ", ".join(f"{p}: {n}" for p, n in sorted(Counter(p for r in g for p in r.providers).items())),
                )
                for (m,), g in providers.items()
            ),
        ),
        "",
        *_table(("stage", "logged cost, USD"), ((s, f"{sum(r.cost for r in g):.4f}") for (s,), g in spend.items())),
        "",
        f"Logged cost USD {total:.4f} against the cap in force USD {status.cap:.2f}. OpenRouter balance before the run "
        f"{_usd(status.balance_before)}, after billing settled {_usd(status.balance_after)}"
        + ("" if delta is None else f"; the balance fell by USD {delta:.4f}")
        + ".",
    ]


def _usd(value: float | None) -> str:
    return "not read" if value is None else f"USD {value:.4f}"


def _diffs(
    index: Index,
    model: str,
    subject: str,
    base: str,
    keep: Callable[[GradedRow], bool],
    limit_of: Callable[[GradedRow], int] = lambda r: int(r.is_primary),
) -> np.ndarray:
    own, other = index.get((subject, model), {}), index.get((base, model), {})
    return np.array([limit_of(own[t]) - limit_of(other[t]) for t in sorted(own.keys() & other.keys()) if keep(own[t])])


def _judge(diffs: np.ndarray, tag: str) -> str:
    """The outcome of per-task differences, the contrasts' own rule, for a hypothesis the verdict judges."""
    if not len(diffs):
        return "no rows"
    low, high = bootstrap_sums(diffs, tag)
    return classify(diffs, compute_sign_flip_p(diffs), low, high)


def _per_model(models: Sequence[str], verdict: Callable[[str], str]) -> tuple[str, str]:
    """One judgement per model and an overall one that stands only when every model agrees."""
    results = {m: verdict(m) for m in models}
    overall = next(iter(set(results.values()))) if len(set(results.values())) == 1 else "unresolved"
    return overall, "; ".join(f"{_short(m)} {v}" for m, v in results.items())


def _report_hypotheses(rows: Sequence[GradedRow]) -> list[str]:
    """Requirement 45 over the screen rows: each judged by the contrast it names, unresolved when the data cannot
    separate the cells. 'supported' needs the named outcome on every screen model."""
    index = index_rows(rows, "screen")

    def multi(r: GradedRow) -> bool:
        return r.workload == "w-big" and r.gold >= 2

    def single(r: GradedRow) -> bool:
        return r.gold == 1

    def big(r: GradedRow) -> bool:
        return r.workload == "w-big"

    def guru(r: GradedRow) -> bool:
        return r.workload == "w-guru"

    models = [m for m in SCREEN_MODELS if index.get(("implicit", m))]

    def want(outcome: str, good: str, bad: Sequence[str]) -> str:
        return "supported" if outcome == good else "not supported" if outcome in bad else "unresolved"

    def h1(m: str) -> str:
        return want(
            _judge(_diffs(index, m, "hybrid", "implicit", multi), f"h1|{m}"),
            "clearly better",
            ("clearly worse", "equivalent"),
        )

    def h2(m: str) -> str:
        outcome = _judge(_diffs(index, m, "implicit", "hybrid", single), f"h2|{m}")
        cheaper = all(
            mean_of(index, "implicit", [m], f) < mean_of(index, "hybrid", [m], f)
            for f in (lambda r: r.tokens, lambda r: r.llm_calls + r.tool_calls)
        )
        return (
            want(outcome, "equivalent", ("clearly worse",)) if cheaper or outcome != "equivalent" else "not supported"
        )

    def h3(m: str) -> str:
        on_big = _judge(_diffs(index, m, "card+tools", "hybrid", big), f"h3b|{m}")
        on_guru = _judge(_diffs(index, m, "card+tools", "hybrid", guru), f"h3g|{m}")
        if on_big == "clearly worse" and on_guru != "clearly worse":
            return "supported"
        return (
            "not supported"
            if on_big in ("clearly better", "equivalent") or on_guru == "clearly worse"
            else "unresolved"
        )

    def h5(m: str) -> str:
        others = [c for c in TOOL_CELLS if c != "retriever-tool" and index.get((c, m))]
        rates = {c: mean_of(index, c, [m], lambda r: float(r.is_primary)) for c in (*others, "retriever-tool")}
        if min(rates, key=lambda c: rates[c]) != "retriever-tool":
            return "not supported"
        contrasts = compare_pairs(index, m, [("retriever-tool", c) for c in others], "h5", multi)
        return "supported" if all(c.outcome == "clearly worse" for c in contrasts) else "unresolved"

    def h7(m: str) -> str:
        results = []
        for cell in sorted({r.cell for r in rows if r.stage == "screen" and r.model == m}):
            own = list(index.get((cell, m), {}).values())
            gaps = np.array([int(r.succeeds_at(SECONDARY_LIMIT)) - int(r.is_primary) for r in own])
            results.append(_judge(gaps, f"h7|{m}|{cell}"))
        return (
            "supported"
            if all(o == "equivalent" for o in results)
            else "not supported"
            if "clearly better" in results
            else "unresolved"
        )

    def h8(m: str) -> str:
        return (
            want(
                _judge(_diffs(index, m, WHOLE_SPEC, "implicit", lambda r: True), f"h8|{m}"),
                "clearly better",
                ("clearly worse",),
            )
            if index.get((WHOLE_SPEC, m))
            else "no rows"
        )

    def gain(m: str) -> dict[str, int]:
        return {
            t: int(index[("hybrid", m)][t].is_primary) - int(index[("implicit", m)][t].is_primary)
            for t in index[("hybrid", m)].keys() & index[("implicit", m)].keys()
        }

    both = [m for m in SCREEN_MODELS if index.get(("hybrid", m)) and index.get(("implicit", m))]
    if len(both) == 2:
        small, large = gain(GPT_OSS), gain(SCREEN_MODELS[0])
        shared = sorted(small.keys() & large.keys())
        h6 = want(
            _judge(np.array([small[t] - large[t] for t in shared]), "h6"),
            "clearly worse",
            ("clearly better", "equivalent"),
        )
    else:
        h6 = "no rows"

    def h4(m: str) -> str:
        c = compare_pairs(index, m, [(POINTERS, "explicit")], "pointers")[0]
        fewer = (
            mean_of(index, POINTERS, [m], lambda r: r.tokens)
            < mean_of(index, "explicit", [m], lambda r: r.tokens) / TIE
        )
        return (
            "unresolved"
            if c.outcome == "unresolved"
            else "supported"
            if c.outcome != "clearly worse" and fewer
            else "not supported"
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
    return _table(("#", "hypothesis", "judgement", "per model"), rows_out)


def render_verdict(rows: Sequence[GradedRow], status: RunStatus) -> str:
    decision = decide(rows, status)
    sections: list[tuple[str, list[str]]] = [("Decision", _report_decision(decision))]
    for stage in STAGES:
        sections.append((f"Results: {stage}", _report_stage(rows, stage)))
    sections += [
        ("Posterity: 16k lists beside the chosen budget", _report_posterity(rows)),
        ("Providers served and spend", _report_providers_spend(rows, status)),
        ("Pre-registered hypotheses", _report_hypotheses(rows)),
    ]
    head = [
        "# P3-agent verdict",
        "",
        (
            f"Run {status.state}{f' in {status.stage}' if status.stage else ''} at commit `{status.commit or 'unrecorded'}`. "
            "The user's Gate 2 decides P3; this verdict reports what the rules chose. Both query styles decide and every "
            "table is split by style. P3 measured the cells in its own tool-call loop, not through LangChain. "
            "Eight tool calls is an analysis limit; the run stops an agent at 15. "
            "P3 has no W-REST confirmation: the eligibility rule (requirement 15) leaves only 2 eligible W-REST queries, "
            "too few to draw a confirmation set, so the paper's claims about the chosen configuration rest on W-GURU "
            "and W-BIG only."
        ),
    ]
    return "\n\n".join(["\n".join(head), *(f"## {title}\n\n" + "\n".join(body) for title, body in sections)]) + "\n"


def read_run(run: Path) -> tuple[list[GradedRow], RunStatus]:
    lines = (run / ROWS).read_text(encoding="utf-8").splitlines()
    return [GradedRow.model_validate_json(line) for line in lines if line], RunStatus.model_validate_json(
        (run / STATUS).read_text(encoding="utf-8")
    )


def main(argv: Sequence[str]) -> int:
    run = Path(argv[0])
    text = render_verdict(*read_run(run))
    if "--verify" not in argv[1:]:
        (run / VERDICT).write_text(text, encoding="utf-8")
        return 0
    if (run / VERDICT).read_text(encoding="utf-8") != text:
        print("VERDICT.md is not what the recorded rows give", file=sys.stderr)
        return 1
    print("verdict reproduced from the recorded rows")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
