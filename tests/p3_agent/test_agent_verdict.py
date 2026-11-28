"""The P3-agent verdict's content (.epf3/spec/p3-agent-card.md, requirements 32, 43 and 45, Addendum 2 requirement 72,
Addendum 4 requirement 74; ticket criterion 9).

The verdict reports, in P2's shape, the decision table per model and contrast, the A/A floor, results per workload and
per query style, tokens with wall-clock p50 and p95 (reported, deciding nothing), the providers served and spend against
the balance, each pre-registered hypothesis judged or unresolved, the veto when it triggered with no eligible candidate,
that P3 has no W-REST confirmation, and that Gate 2 decides.

The run's rows come from tests/p3_agent/agent_rows.py: a screen in which hybrid leads, implicit is clearly worse than it
on both models, and converge rows in which the cheaper unresolved runner-up is chosen. 4100 rows at USD 0.0005 each log
USD 2.05; the balance is USD 9.13 before the run and 7.08 after. Each model's rows are served by a provider of its own:
Parasail for DeepSeek, Nebius for Gemma, Cerebras for gpt-oss-20b.

Screen contrasts against the lead hybrid, on the 150 screen tasks (the 100 W-GURU tasks for whole-spec), hand-checked in
tests/p3_agent/agent_rows.py: on DeepSeek explicit is 4 losses behind (unresolved), implicit and retriever-tool 10
(clearly worse), card+tools level (equivalent); on gpt-oss-20b explicit and retriever-tool are level, implicit and
card+tools 10 behind; whole-spec is 10 behind on both. Task i is llm-style when i % 3 == 0, so the 150 tasks split 50
llm-style and 100 human-persona.

A table is read as P2's verdict tests read one: a markdown row is a line starting with "|", cells stripped and
lower-cased, separator rows left out. A number is read as P2's are: a number inside a name (gpt-oss-20b) is not one.
A hypothesis is read from the lines that state it in the spec's words.
"""

import re

import pytest
from agent_rows import (
    CARD_TOOLS,
    CHEAPER_2_PERCENT,
    CHEAPER_10_PERCENT,
    EXPLICIT,
    IMPLICIT,
    LEAD,
    NO_RUNNER_UP_MISSES,
    POINTERS,
    RETRIEVER,
    SCREEN_MISSES,
    SPEND,
    VERDICT_STATUS,
    WHOLE_SPEC,
    build_run_rows,
)

from p3_agent.decision import DEEPSEEK, GEMMA
from p3_agent.verdict import CONTRAST_HEADER, STYLES, render_verdict

RUNNER_UP_CHOSEN = {(DEEPSEEK, "runner-up", "w-guru"): (2, 0), (GEMMA, "runner-up", "w-guru"): (2, 0)}
# No runner-up carried; the anchor, chosen, clearly worse than the minified cell on W-BIG on DeepSeek.
ANCHOR_WORSE_THAN_MINIFIED = {(DEEPSEEK, "minified", "w-big"): (0, 10)}

STYLE_NAMES = [name for name, _ in STYLES]
SLOW_SECONDS = 120.0
FAST_SECONDS = 12.0

PROVIDERS = [
    pytest.param("Parasail", id="deepseek-provider"),
    pytest.param("Nebius", id="gemma-provider"),
    pytest.param("Cerebras", id="gpt-oss-provider"),
]

# (model, subject cell, tasks, outcome against the lead) for the style "all".
SCREEN_OUTCOMES = [
    pytest.param("deepseek", EXPLICIT, 150, "unresolved", id="deepseek-explicit"),
    pytest.param("deepseek", IMPLICIT, 150, "clearly worse", id="deepseek-implicit"),
    pytest.param("deepseek", CARD_TOOLS, 150, "equivalent", id="deepseek-card-tools"),
    pytest.param("deepseek", RETRIEVER, 150, "clearly worse", id="deepseek-retriever-tool"),
    pytest.param("deepseek", WHOLE_SPEC, 100, "clearly worse", id="deepseek-whole-spec"),
    pytest.param("gpt-oss", EXPLICIT, 150, "equivalent", id="gpt-oss-explicit"),
    pytest.param("gpt-oss", IMPLICIT, 150, "clearly worse", id="gpt-oss-implicit"),
    pytest.param("gpt-oss", CARD_TOOLS, 150, "clearly worse", id="gpt-oss-card-tools"),
    pytest.param("gpt-oss", RETRIEVER, 150, "equivalent", id="gpt-oss-retriever-tool"),
    pytest.param("gpt-oss", WHOLE_SPEC, 100, "clearly worse", id="gpt-oss-whole-spec"),
]

# Implicit's tasks for the DeepSeek and gpt-oss-20b rows: the first 12 as in agent_rows, and the multi-operation W-BIG
# tasks (125 to 149, gold 2) given as extra misses. Hybrid misses none of them.
HYBRID_BEATS_IMPLICIT = frozenset(range(12)) | frozenset(range(125, 135))
HYBRID_ONE_AHEAD_OF_IMPLICIT = frozenset(range(12)) | {125}

# Hypotheses 2, 3, 4 and 8 (requirement 45), located by the first words of the spec's statement. Tasks 0 to 99 are W-GURU
# and single-operation, 100 to 124 W-BIG and single-operation, 125 to 149 W-BIG and multi-operation (gold 2); hybrid, the
# lead, misses tasks 0 and 1 on both screen models. Every cell below misses a set of tasks on both models, so any way of
# reading the contrast (per model, or pooled over the two) gives the same outcome.
HYBRID_MISSES = frozenset({0, 1})
# Implicit equals hybrid on the 125 single-operation tasks and misses 10 of the 25 multi-operation ones more: equivalent
# on single-operation tasks, clearly worse on multi-operation. card+tools misses 12 of the 25 multi-operation W-BIG tasks
# more (clearly worse on W-BIG) and equals hybrid on W-GURU. whole-spec misses 10 more of its 100 W-GURU tasks than
# implicit (clearly worse). explicit-pointers equals explicit on success (6 and 2 misses) and uses 10 percent fewer
# tokens.
SETTLED_IMPLICIT = HYBRID_MISSES | frozenset(range(125, 135))
SETTLED_CARD_TOOLS = HYBRID_MISSES | frozenset(range(125, 137))
SETTLED_WHOLE_SPEC = HYBRID_MISSES | frozenset(range(10, 20))
# Implicit misses 3 single-operation W-GURU tasks more than hybrid (3 of 125, 2.4 points, inside the 3 point margin but
# not equivalent): unresolved. card+tools misses 2 multi-operation W-BIG tasks more (p 0.5 per model, 0.125 pooled):
# unresolved. whole-spec misses 3 W-GURU tasks more than implicit (3 of 100, inside the margin, not equivalent):
# unresolved.
# explicit is 1 task behind hybrid on DeepSeek (equivalent), so no runner-up is carried.
UNSEPARATED_IMPLICIT = HYBRID_MISSES | frozenset({10, 11, 12})
UNSEPARATED_CARD_TOOLS = HYBRID_MISSES | frozenset({125, 126})
UNSEPARATED_WHOLE_SPEC = UNSEPARATED_IMPLICIT | frozenset({20, 21, 22})
HYPOTHESES = [
    pytest.param("implicit is within the margin", id="2-implicit-within-the-margin-of-hybrid-on-single-operation"),
    pytest.param("card+tools trails hybrid", id="3-card-tools-trails-hybrid-on-w-big-not-on-w-guru"),
    pytest.param("explicit-pointers is not clearly worse", id="4-explicit-pointers-not-clearly-worse-than-explicit"),
    pytest.param("whole-spec scores at least as well", id="8-whole-spec-as-well-as-implicit"),
]
UNSEPARATED_HYPOTHESES = [
    pytest.param("implicit is within the margin", id="2-implicit-within-the-margin-of-hybrid-on-single-operation"),
    pytest.param("card+tools trails hybrid", id="3-card-tools-trails-hybrid-on-w-big-not-on-w-guru"),
    pytest.param("whole-spec scores at least as well", id="8-whole-spec-as-well-as-implicit"),
]


@pytest.fixture(scope="module")
def verdict():
    """The verdict of the complete run whose cheaper unresolved runner-up is chosen."""
    rows = build_run_rows(RUNNER_UP_CHOSEN, tokens={"runner-up": CHEAPER_2_PERCENT})
    return render_verdict(rows, VERDICT_STATUS, SPEND)


@pytest.fixture(scope="module")
def slow_verdict():
    """The same verdict over rows of which a tenth are slow, so wall-clock p50 and p95 differ."""
    rows = build_run_rows(RUNNER_UP_CHOSEN, tokens={"runner-up": CHEAPER_2_PERCENT})
    return render_verdict([with_slow_tail(row) for row in rows], VERDICT_STATUS, SPEND)


@pytest.fixture(scope="module")
def settled_verdict():
    """The verdict of a run in which hybrid is 10 of 25 multi-operation W-BIG tasks ahead of implicit."""
    misses = {**SCREEN_MISSES, IMPLICIT: (HYBRID_BEATS_IMPLICIT, HYBRID_BEATS_IMPLICIT)}
    return render_verdict(build_run_rows(screen_misses=misses), VERDICT_STATUS, SPEND)


@pytest.fixture(scope="module")
def unseparated_verdict():
    """The verdict of a run in which hybrid is 1 of 25 multi-operation W-BIG tasks ahead of implicit."""
    misses = {**SCREEN_MISSES, IMPLICIT: (HYBRID_ONE_AHEAD_OF_IMPLICIT, HYBRID_ONE_AHEAD_OF_IMPLICIT)}
    return render_verdict(build_run_rows(screen_misses=misses), VERDICT_STATUS, SPEND)


@pytest.fixture(scope="module")
def separated_verdict():
    """The verdict of a run whose screen contrasts settle hypotheses 2, 3, 4 and 8: implicit equal to hybrid on
    single-operation tasks at fewer tokens and LLM calls, card+tools clearly worse than hybrid on W-BIG and level on
    W-GURU, explicit-pointers level with explicit at fewer tokens, whole-spec clearly worse than implicit."""
    misses = {
        **SCREEN_MISSES,
        IMPLICIT: (SETTLED_IMPLICIT, SETTLED_IMPLICIT),
        CARD_TOOLS: (SETTLED_CARD_TOOLS, SETTLED_CARD_TOOLS),
        WHOLE_SPEC: (SETTLED_WHOLE_SPEC, SETTLED_WHOLE_SPEC),
    }
    tokens = {IMPLICIT: (6_000, 600), POINTERS: CHEAPER_10_PERCENT}
    rows = build_run_rows(screen_misses=misses, screen_tokens=tokens, screen_calls={IMPLICIT: 2})
    return render_verdict(rows, VERDICT_STATUS, SPEND)


@pytest.fixture(scope="module")
def unseparated_hypotheses_verdict():
    """The verdict of a run whose screen contrasts cannot separate implicit from hybrid on single-operation tasks,
    card+tools from hybrid on W-BIG, or whole-spec from implicit. Implicit is cheaper than hybrid in tokens, LLM calls
    and tool calls (the "fewer tokens and calls" half of hypothesis 2 holds), so only its success contrast is in doubt."""
    misses = {
        **NO_RUNNER_UP_MISSES,
        IMPLICIT: (UNSEPARATED_IMPLICIT, UNSEPARATED_IMPLICIT),
        CARD_TOOLS: (UNSEPARATED_CARD_TOOLS, UNSEPARATED_CARD_TOOLS),
        WHOLE_SPEC: (UNSEPARATED_WHOLE_SPEC, UNSEPARATED_WHOLE_SPEC),
    }
    rows = build_run_rows(
        runner_up=False,
        screen_misses=misses,
        screen_tokens={IMPLICIT: (6_000, 600)},
        screen_calls={IMPLICIT: 2},
        screen_tool_calls={IMPLICIT: 1},
    )
    return render_verdict(rows, VERDICT_STATUS, SPEND)


@pytest.fixture(scope="module")
def unseparated_pointers_verdict():
    """The verdict of a run in which explicit-pointers uses fewer tokens than explicit but misses 4 tasks more on both
    screen models (explicit misses 6 and 2, pointers 10 and 6): inside the margin and not equivalent, so its contrast
    cannot separate it from explicit and only the success half of hypothesis 4 is in doubt."""
    misses = {**SCREEN_MISSES, POINTERS: (10, 6)}
    return render_verdict(
        build_run_rows(screen_misses=misses, screen_tokens={POINTERS: CHEAPER_10_PERCENT}), VERDICT_STATUS, SPEND
    )


def with_slow_tail(row):
    """The row taking 120 seconds when its task index ends in 9, 12 seconds otherwise: a tenth of every task set, of
    every style and of every workload is slow, so the 50th percentile is 12 and the 95th 120 on any grouping."""
    seconds = SLOW_SECONDS if int(row.grade.task[-3:]) % 10 == 9 else FAST_SECONDS
    return row.model_copy(update={"agent": row.agent.model_copy(update={"seconds": seconds})})


def read_numbers(text):
    """The numbers in text, as floats; a number that is part of a name is not one, and a number written with thousands
    separators is one number."""
    found = re.findall(r"(?<![\w.,])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\w|\.\d|,\d)", text)
    return [float(number.replace(",", "")) for number in found]


def has_number(text, value, tolerance):
    """Whether text holds a number within tolerance of value."""
    return any(abs(number - value) <= tolerance for number in read_numbers(text))


def read_tables(text):
    """Each markdown table in text as (header cells, row cells), stripped and lower-cased, separator rows left out."""
    tables = []
    current = []
    for line in [*text.splitlines(), ""]:
        if line.strip().startswith("|"):
            current.append([cell.strip().lower() for cell in line.strip().strip("|").split("|")])
        elif current:
            tables.append(current)
            current = []
    parsed = []
    for rows in tables:
        body = [row for row in rows[1:] if not all(re.fullmatch(r":?-+:?", cell) for cell in row)]
        parsed.append((rows[0], body))
    return parsed


def read_contrast_rows(text):
    """The rows of every table in text headed by the contrast header, each as a mapping from column to cell."""
    header = [name.lower() for name in CONTRAST_HEADER]
    found = []
    for columns, rows in read_tables(text):
        if columns == header:
            found.extend(dict(zip(header, row, strict=False)) for row in rows)
    return found


def read_seconds_tables(text):
    """The tables in text whose header has a wall-clock p50 column and a p95 column."""
    return [
        (header, rows)
        for header, rows in read_tables(text)
        if any("p50" in name for name in header) and any("p95" in name for name in header)
    ]


def column_of(header, word):
    """The index of the first column of the header whose name has the word."""
    return next(index for index, name in enumerate(header) if word in name)


def mentions(text, name):
    """Whether text names the cell as a whole name: explicit is not found in explicit-pointers, nor hybrid in
    hybrid+minified."""
    return re.search(rf"(?<![\w+-]){re.escape(name)}(?![\w+-])", text) is not None


def contrast_outcomes(text, model, cell, style, tasks):
    """The outcomes of the model's contrast rows in the style between the cell and the lead, over that many tasks."""
    outcomes = []
    for row in read_contrast_rows(text):
        names_both = mentions(row["contrast"], cell) and mentions(row["contrast"], LEAD)
        if row["style"] == style and model in row["model"] and names_both and has_number(row["tasks"], tasks, 0):
            outcomes.append(row["outcome"])
    return outcomes


def hypothesis_lines(text, phrase):
    """The lines of text, lower-cased, that state the hypothesis by its words in the spec."""
    return [line.lower() for line in text.splitlines() if phrase in line.lower()]


@pytest.mark.parametrize("provider", PROVIDERS)
def test_verdict_names_every_provider_served(provider, verdict):
    assert provider in verdict


def test_verdict_reports_the_balance_before_the_run(verdict):
    assert has_number(verdict, 9.13, 0.006)


def test_verdict_reports_the_balance_after_the_run(verdict):
    assert has_number(verdict, 7.08, 0.006)


def test_verdict_reports_the_logged_spend(verdict):
    assert has_number(verdict, 2.05, 0.006)


def test_verdict_says_gate_2_decides(verdict):
    assert re.search(r"Gate 2", verdict) is not None


@pytest.mark.parametrize(("model", "cell", "tasks", "outcome"), SCREEN_OUTCOMES)
def test_verdict_contrast_table_holds_each_screen_contrast_per_model(model, cell, tasks, outcome, verdict):
    assert contrast_outcomes(verdict, model, cell, "all", tasks) == [outcome]


@pytest.mark.parametrize(("style", "tasks"), [("all", 150), ("llm", 50), ("human", 100)])
def test_verdict_contrast_table_is_split_by_query_style(style, tasks, verdict):
    assert len(contrast_outcomes(verdict, "deepseek", IMPLICIT, style, tasks)) == 1


def test_verdict_shows_the_aa_floor(verdict):
    assert re.search(r"A/A", verdict) is not None


def test_verdict_reports_results_per_workload(verdict):
    assert {name for name in ("w-guru", "w-big") if name in verdict.lower()} == {"w-guru", "w-big"}


def test_verdict_reports_results_per_query_style(verdict):
    assert {name for name in ("llm", "human") if name in verdict.lower()} == {"llm", "human"}


def test_verdict_reports_wall_clock_p50_and_p95_of_each_group(slow_verdict):
    tables = read_seconds_tables(slow_verdict)
    pairs = {
        (tuple(read_numbers(row[column_of(header, "p50")])), tuple(read_numbers(row[column_of(header, "p95")])))
        for header, rows in tables
        for row in rows
    }
    assert (bool(tables), pairs) == (True, {((FAST_SECONDS,), (SLOW_SECONDS,))})


def test_verdict_tokens_table_is_split_by_query_style(verdict):
    tables = read_seconds_tables(verdict)
    styles = {row[column_of(header, "style")] for header, rows in tables for row in rows}
    assert (bool(tables), styles) == (True, set(STYLE_NAMES))


def test_verdict_judges_a_hypothesis_the_data_settles(settled_verdict):
    lines = hypothesis_lines(settled_verdict, "hybrid beats implicit")
    assert (bool(lines), any("unresolved" in line for line in lines)) == (True, False)


def test_verdict_reports_a_hypothesis_the_data_cannot_separate_as_unresolved(unseparated_verdict):
    lines = hypothesis_lines(unseparated_verdict, "hybrid beats implicit")
    assert (bool(lines), any("unresolved" in line for line in lines)) == (True, True)


@pytest.mark.parametrize("phrase", HYPOTHESES)
def test_verdict_judges_each_hypothesis_the_screen_contrasts_settle(phrase, separated_verdict):
    lines = hypothesis_lines(separated_verdict, phrase)
    assert (bool(lines), any("unresolved" in line for line in lines)) == (True, False)


@pytest.mark.parametrize("phrase", UNSEPARATED_HYPOTHESES)
def test_verdict_reports_each_hypothesis_the_screen_contrasts_cannot_separate_as_unresolved(
    phrase, unseparated_hypotheses_verdict
):
    lines = hypothesis_lines(unseparated_hypotheses_verdict, phrase)
    assert (bool(lines), any("unresolved" in line for line in lines)) == (True, True)


def test_verdict_reports_hypothesis_4_as_unresolved_when_its_contrast_cannot_separate_the_cells(
    unseparated_pointers_verdict,
):
    lines = hypothesis_lines(unseparated_pointers_verdict, "explicit-pointers is not clearly worse")
    assert (bool(lines), any("unresolved" in line for line in lines)) == (True, True)


# Hypotheses 5 and 6 are reported with a judgement: supported, not supported or unresolved.
@pytest.mark.parametrize(
    "phrase",
    [
        pytest.param("retriever-tool is the weakest", id="5-retriever-tool-weakest-tool-cell-on-multi-operation"),
        pytest.param("gpt-oss-20b gains less from tools", id="6-gpt-oss-gains-less-from-tools-than-deepseek"),
    ],
)
def test_verdict_reports_hypotheses_5_and_6_with_a_judgement(phrase, verdict):
    lines = hypothesis_lines(verdict, phrase)
    assert (bool(lines), any("supported" in line or "unresolved" in line for line in lines)) == (True, True)


# Screen tasks 125 to 134, ten of the multi-operation W-BIG tasks (125 to 149), missed on both screen models.
TEN_MULTI_OPERATION = frozenset(range(125, 135))


@pytest.fixture(scope="module")
def retriever_level_with_pointers_verdict():
    """The verdict of a run in which retriever-tool misses ten multi-operation tasks on both screen models that
    explicit, card+tools and hybrid all succeed on (clearly worse against each), and explicit-pointers misses the same
    ten (level with retriever-tool)."""
    misses = {**SCREEN_MISSES, RETRIEVER: (TEN_MULTI_OPERATION,) * 2, POINTERS: (TEN_MULTI_OPERATION,) * 2}
    return render_verdict(build_run_rows(screen_misses=misses), VERDICT_STATUS, SPEND)


def test_verdict_judges_hypothesis_5_against_the_tool_cells_but_explicit_pointers(
    retriever_level_with_pointers_verdict,
):
    # Gate 1 (2026-11-28): explicit-pointers is a variant of explicit, judged by hypothesis 4 alone, so retriever-tool
    # level with it is still the weakest tool cell.
    lines = hypothesis_lines(retriever_level_with_pointers_verdict, "retriever-tool is the weakest")
    assert (bool(lines), any("not supported" in line or "unresolved" in line for line in lines)) == (True, False)


def test_verdict_judges_success_at_limit_8_against_limit_15_when_every_task_finishes_within_both(verdict):
    # Every fixture row finishes after 2 tool calls, so success at limit 8 equals success at limit 15 in every cell.
    lines = hypothesis_lines(verdict, "within 3 points")
    assert (bool(lines), any("unresolved" in line for line in lines)) == (True, False)


def test_verdict_states_there_is_no_w_rest_confirmation(verdict):
    assert "w-rest" in verdict.lower()


def test_verdict_reports_the_veto_triggered_with_no_eligible_candidate():
    rows = build_run_rows(ANCHOR_WORSE_THAN_MINIFIED, runner_up=False)
    assert re.search(r"no eligible candidate", render_verdict(rows, VERDICT_STATUS, SPEND), re.IGNORECASE) is not None
