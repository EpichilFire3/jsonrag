"""The verdict's breakdowns (.spec/p2-assembly-card.md, Behaviour 28, Addendum requirements 52 and 70; ticket criteria 1,
2 and 6).

The verdict reports human-style results separately and does not let them decide, request tasks by the deepest `$ref`
chain on the request side, factual tasks by reference depth, phase 0's C1 contrast on the operations where both inlining
rules give identical text, the A/A repeat for each model, and, per contrast, how many tasks' texts differ between the
two cells and the same contrast over those tasks alone. C1 is pointers + minified against the anchor on the plan's tasks
whose operation inline-stub renders to the cycles-only text (an implementer ruling, tested as the code's documented
contract). The texts-differ count compares each cell's render hash with the anchor's per task, from the plan; the
convergence cell has no hashes and is reported as differing on every task it ran on, "n of n". On a run that is not
complete, C1 and the texts-differ figures say "Not computed: the run is <state>."

The A/A repeat section gives, per model and per subset (llm-style request validity, human-style requests, factual
accuracy), the anchor's rate, the repeat's rate, the number of tasks that differ and the difference in points, the
repeat minus the anchor, net over the shared tasks; "no rows" when no task is shared.

group_tasks gives the plan's tasks in the verdict's groups; render_verdict writes the verdict. Inputs come from
tests/p2_assembly/verdict_stub.py through render_case: the verdict plan's depths, its render hashes (pointers + minified
sends the anchor's text on 129 llm-style tasks, so their texts differ on 171) and a six-cell run, complete unless a
case says otherwise. Statements are looked for under the verdict's own headings.

The breakdowns give rates per group: pointers + minified's rate on DeepSeek's request validity at depth 1 is over the
depth-1 tasks alone, and the human-style figures sit under "### Human-style request tasks" within "## Breakdowns".

Figures follow by hand. The anchor misses the first 40 tasks of each group and hits the rest. Nine losses of pointers +
minified on DeepSeek's request validity fall on llm-style indices 40 to 48: at depth 1 (163 tasks) pointers + minified
hits 163 - 49 = 114, a rate of 69.94 percent (the anchor 123, 75.46; over all 300 llm-style tasks 251, 83.67), over
the 171 tasks whose texts differ the change is -9/171 = -5.26 points, over the first 137 llm-style tasks (the
identical-text tasks of the C1 case) -9/137 = -6.57 points, and over all 300 -3.00 points. Twelve losses on DeepSeek's
24 human-style tasks leave pointers + minified at half the anchor's: a rate of 50 percent, 50 points apart, the anchor
hitting all 24. In the A/A cases every repeat misses; the anchor hits 270 of the
300 llm-style tasks on DeepSeek (ten gains), 280 on Gemma (twenty) and 260 on gpt-oss-20b, so 270, 280 and 260 tasks
differ, -90.00, -93.33 and -86.67 points; on every model it hits all 24 human-style tasks (24 differ, -100 points) and
160 of the 200 factual tasks (160 differ, -80 points). Deltas are matched within 0.06 points, so one or more decimals
serve; shares as a fraction or a percentage.
"""

import re

import pytest
from decision_stub import ANCHOR, HUMAN_STYLE, POINTERS, REQUEST_VALIDITY, SIXTH_BETTER
from gate_stub import DEEPSEEK, GEMMA
from verdict_stub import VERDICT_PLAN, has_number, has_rate, is_near, read_items, read_numbers, read_section

from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.plan_2b import Cell
from p2_assembly.verdict import group_tasks

NINE_REQUEST_LOSSES = {(DEEPSEEK, REQUEST_VALIDITY, POINTERS): (9, 0)}
LLM_IDS = [derive_task_id(task) for task in VERDICT_PLAN.request_tasks if task.style == "llm"]
FACTUAL_IDS = [derive_task_id(task) for task in VERDICT_PLAN.factual_tasks]
# The tasks whose operation inline-stub renders to the cycles-only text: the first 137 llm-style and 61 factual tasks.
IDENTICAL_TEXT = frozenset(LLM_IDS[:137] + FACTUAL_IDS[:61])
NOT_DECIDING = r"decides? nothing|(?:not|never|no)\s+(?:\w+\s+){0,2}decid|not used by the rule"
BREAKDOWNS = "Breakdowns"
HUMAN_STYLE_SUBSECTION = "Human-style request tasks"
C1_SECTION = "Phase 0's C1 contrast"
TEXTS_DIFFER = "Tasks whose texts differ"
A_A_REPEAT = "The A/A repeat"
# With the sixth clearly better on DeepSeek and Gemma and pointers + minified the cheapest policy cell, the convergence
# cell is pointers + yaml, which round-trips in stage 2a's rows and runs.
POINTERS_YAML = Cell("pointers", "yaml")
CONVERGED_LABEL = r"pointers\s*\+\s*yaml"
N_OF_N = r"(?<![\w.,])(\d+) of \1(?!\w|[.,]\d)"
# The anchor gains ten llm-style tasks on DeepSeek and twenty on Gemma, so each model's A/A figures differ.
A_A_EFFECTS = {(DEEPSEEK, REQUEST_VALIDITY, ANCHOR): (0, 10), (GEMMA, REQUEST_VALIDITY, ANCHOR): (0, 20)}
UNFINISHED = [
    pytest.param("stopped", "logged cost reached the USD 3.00 spend cap", id="stopped"),
    pytest.param("paused", "gpt-oss-20b used its 8 attempts", id="paused"),
]


def test_group_tasks_folds_factual_depths_from_2_up():
    tasks = group_tasks(VERDICT_PLAN)
    assert {depth: len(ids) for depth, ids in tasks.facts_by_depth.items()} == {0: 92, 1: 41, 2: 67}


def test_group_tasks_folds_request_depths_from_3_up():
    tasks = group_tasks(VERDICT_PLAN)
    assert sorted(len(ids) for ids in tasks.llm_by_depth.values()) == [55, 82, 163]


def test_group_tasks_keeps_human_style_tasks_apart():
    tasks = group_tasks(VERDICT_PLAN)
    assert (len(tasks.human), tasks.human & tasks.llm) == (24, frozenset())


def test_request_validity_tasks_leave_out_human_style():
    tasks = group_tasks(VERDICT_PLAN)
    assert len(tasks.pick("request validity")) == 300


@pytest.mark.parametrize(
    ("least", "most", "count"),
    [
        pytest.param(1, 2, 108, id="depth-1-or-more"),
        pytest.param(2, 2, 67, id="depth-2-or-more"),
        pytest.param(0, 0, 92, id="depth-0"),
        pytest.param(1, 1, 41, id="depth-1"),
    ],
)
def test_factual_tasks_at_a_depth_range(least, most, count):
    tasks = group_tasks(VERDICT_PLAN)
    assert len(tasks.pick_facts_at(least, most)) == count


@pytest.mark.parametrize(
    "count",
    [
        pytest.param(163, id="depth-1"),
        pytest.param(82, id="depth-2"),
        pytest.param(55, id="depth-3-or-more"),
    ],
)
def test_verdict_reports_request_tasks_by_request_side_depth(count, render_case):
    verdict = render_case()
    assert count in read_numbers(read_section(verdict, BREAKDOWNS))


@pytest.mark.parametrize(
    "count",
    [
        pytest.param(92, id="depth-0"),
        pytest.param(41, id="depth-1"),
        pytest.param(67, id="depth-2-or-more"),
    ],
)
def test_verdict_reports_factual_tasks_by_reference_depth(count, render_case):
    verdict = render_case()
    assert count in read_numbers(read_section(verdict, BREAKDOWNS))


def test_depth_breakdown_rates_the_depth_1_tasks_alone(render_case):
    verdict = render_case(NINE_REQUEST_LOSSES)
    assert has_rate(read_section(verdict, BREAKDOWNS), 69.939)


def test_verdict_reports_human_style_results_apart(render_case):
    verdict = render_case({(DEEPSEEK, HUMAN_STYLE, POINTERS): (12, 0)})
    human = read_section(read_section(verdict, BREAKDOWNS), HUMAN_STYLE_SUBSECTION, level=3)
    assert has_rate(human, 50.0) or has_number(human, -50.0, 0.06)


def test_verdict_says_human_style_results_do_not_decide(render_case):
    verdict = render_case()
    assert is_near(verdict, "human", NOT_DECIDING, 200)


@pytest.mark.parametrize(
    "count",
    [
        pytest.param(137, id="llm-style-identical-text-tasks"),
        pytest.param(61, id="factual-identical-text-tasks"),
    ],
)
def test_c1_contrast_counts_the_identical_text_tasks(count, render_case):
    verdict = render_case(NINE_REQUEST_LOSSES, identical=IDENTICAL_TEXT)
    assert count in read_numbers(read_section(verdict, C1_SECTION))


def test_c1_contrast_delta_is_over_the_identical_text_tasks(render_case):
    verdict = render_case(NINE_REQUEST_LOSSES, identical=IDENTICAL_TEXT)
    assert has_number(read_section(verdict, C1_SECTION), -6.569, 0.06)


@pytest.mark.parametrize(("state", "reason"), UNFINISHED)
def test_c1_contrast_is_not_computed_on_a_run_that_is_not_complete(state, reason, render_case):
    verdict = render_case(identical=IDENTICAL_TEXT, state=state, reason=reason)
    assert is_near(read_section(verdict, C1_SECTION), "not computed", rf"\b{state}\b", 40)


def test_verdict_counts_the_tasks_whose_texts_differ(render_case):
    verdict = render_case(NINE_REQUEST_LOSSES)
    assert 171 in read_numbers(read_section(verdict, TEXTS_DIFFER))


def test_contrast_over_differing_texts_uses_those_tasks(render_case):
    verdict = render_case(NINE_REQUEST_LOSSES)
    assert has_number(read_section(verdict, TEXTS_DIFFER), -5.263, 0.06)


def test_convergence_cell_is_reported_differing_on_every_task_it_ran_on(render_case):
    verdict = render_case(SIXTH_BETTER, convergence=POINTERS_YAML)
    items = read_items(read_section(verdict, TEXTS_DIFFER).splitlines())
    converged = [item for item in items if re.search(CONVERGED_LABEL, item)]
    assert any(re.search(N_OF_N, item) for item in converged)


@pytest.mark.parametrize(("state", "reason"), UNFINISHED)
def test_texts_differ_figures_are_not_computed_on_a_run_that_is_not_complete(state, reason, render_case):
    verdict = render_case(NINE_REQUEST_LOSSES, state=state, reason=reason)
    assert is_near(read_section(verdict, TEXTS_DIFFER), "not computed", rf"\b{state}\b", 40)


@pytest.mark.parametrize(
    ("differing", "points"),
    [
        pytest.param(270, -90.0, id="deepseek"),
        pytest.param(280, -93.333, id="gemma"),
        pytest.param(260, -86.667, id="gpt-oss-20b"),
    ],
)
def test_a_a_repeat_counts_each_models_differing_request_tasks(differing, points, render_case):
    verdict = render_case(A_A_EFFECTS, repeats=True)
    section = read_section(verdict, A_A_REPEAT)
    assert (differing in read_numbers(section), has_number(section, points, 0.06)) == (True, True)


@pytest.mark.parametrize(
    ("differing", "points"),
    [
        pytest.param(24, -100.0, id="human-style-requests"),
        pytest.param(160, -80.0, id="factual-accuracy"),
    ],
)
def test_a_a_repeat_reports_each_subset(differing, points, render_case):
    verdict = render_case(A_A_EFFECTS, repeats=True)
    section = read_section(verdict, A_A_REPEAT)
    assert (differing in read_numbers(section), has_number(section, points, 0.06)) == (True, True)


def test_a_a_repeat_says_no_rows_when_no_task_is_shared(render_case):
    verdict = render_case()
    assert "no rows" in read_section(verdict, A_A_REPEAT).lower()
