"""Success at every tool-call limit, and the tool calls of finished tasks, per cell and model (.epf3/spec/
p3-agent-card.md, Behaviour 20 and 22).

No cell is ever disqualified for tool-call counts; the verdict reports, per cell and model, success at every limit from 1
to 15 and the distribution of tool calls per finished task (requirement 22). Success at a limit is the task's final plan
succeeding with the agent finished within that many tool calls (requirement 20, read at each limit), over every task of
the cell, a task that never finished being a failure. The spec states no scale for success (a share or a percentage), so
the curves are compared as ratios: between limits of one curve, and between cells; zero is zero on either scale.

Each graded row is built by hand as PlanGrade, the grader's own row: a task that succeeded, one whose final plan failed,
and one that reached 15 tool calls with no final plan.
"""

import pytest

from p3_agent.plan_grading import PlanGrade, build_curves

CELL = "tools-only"
OTHER_CELL = "card-and-tools"
MODEL = "openai/gpt-oss-20b"
OTHER_MODEL = "deepseek/deepseek-v4.1-flash"


def succeeded(cell, model, task, tool_calls):
    """The row of a task whose final plan, given after the tool calls given, covers both its gold operations."""
    return PlanGrade(
        cell=cell,
        model=model,
        task=task,
        tool_calls=tool_calls,
        is_finished=True,
        gold=2,
        selected=2,
        extras=0,
        is_success=True,
    )


def failed(cell, model, task, tool_calls):
    """The row of a task whose final plan, given after the tool calls given, covers one of its two gold operations."""
    return PlanGrade(
        cell=cell,
        model=model,
        task=task,
        tool_calls=tool_calls,
        is_finished=True,
        gold=2,
        selected=1,
        extras=0,
        is_success=False,
    )


def unfinished(cell, model, task):
    """The row of a task whose agent reached 15 tool calls with no final plan."""
    return PlanGrade(
        cell=cell,
        model=model,
        task=task,
        tool_calls=15,
        is_finished=False,
        gold=2,
        selected=0,
        extras=0,
        is_success=False,
    )


def test_success_curve_rises_at_the_tool_calls_each_task_finished_with():
    curves = build_curves([succeeded(CELL, MODEL, "guru-0001", 3), succeeded(CELL, MODEL, "guru-0002", 11)])
    success = curves[(CELL, MODEL)].success
    assert [value / success[14] for value in success] == pytest.approx([0.0] * 2 + [0.5] * 8 + [1.0] * 5)


def test_success_share_counts_tasks_that_never_finished():
    curves = build_curves(
        [
            succeeded(CELL, MODEL, "guru-0001", 3),
            succeeded(OTHER_CELL, MODEL, "guru-0001", 3),
            unfinished(OTHER_CELL, MODEL, "guru-0002"),
        ]
    )
    assert curves[(OTHER_CELL, MODEL)].success[14] / curves[(CELL, MODEL)].success[14] == pytest.approx(0.5)


def test_cell_whose_tasks_never_finish_is_kept_with_zero_success():
    curves = build_curves([succeeded(CELL, MODEL, "guru-0001", 3), unfinished(OTHER_CELL, MODEL, "guru-0001")])
    assert list(curves[(OTHER_CELL, MODEL)].success) == pytest.approx([0.0] * 15)


def test_cell_whose_tasks_never_finish_has_no_tool_call_distribution():
    curves = build_curves([unfinished(CELL, MODEL, "guru-0001"), unfinished(CELL, MODEL, "guru-0002")])
    assert curves[(CELL, MODEL)].tool_calls == {}


def test_tool_call_distribution_counts_each_finished_task():
    curves = build_curves(
        [
            succeeded(CELL, MODEL, "guru-0001", 3),
            succeeded(CELL, MODEL, "guru-0002", 3),
            failed(CELL, MODEL, "guru-0003", 11),
            unfinished(CELL, MODEL, "guru-0004"),
        ]
    )
    assert curves[(CELL, MODEL)].tool_calls == {3: 2, 11: 1}


def test_curves_are_built_per_cell_and_model():
    curves = build_curves(
        [
            succeeded(CELL, MODEL, "guru-0001", 3),
            succeeded(CELL, OTHER_MODEL, "guru-0001", 3),
            succeeded(OTHER_CELL, MODEL, "guru-0001", 3),
        ]
    )
    assert set(curves) == {(CELL, MODEL), (CELL, OTHER_MODEL), (OTHER_CELL, MODEL)}


def test_curves_do_not_pool_models_within_a_cell():
    curves = build_curves([succeeded(CELL, MODEL, "guru-0001", 3), failed(CELL, OTHER_MODEL, "guru-0001", 3)])
    assert list(curves[(CELL, OTHER_MODEL)].success) == pytest.approx([0.0] * 15)
