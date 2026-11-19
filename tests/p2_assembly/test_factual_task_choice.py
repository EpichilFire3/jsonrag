"""The choice of the factual tasks from the candidates of each operation, with a reference depth short of 50
(.spec/p2-assembly-card.md, Behaviour 14, Failure 33; ticket #61 criteria 1 and 4).

There are 150 factual tasks, 50 each at reference depth 0, 1, and 2 or more, at most 2 per operation. If a reference
depth has fewer than 50 eligible factual tasks, the shortfall is filled from the other depths. choose_factual_tasks
takes the candidates of each operation (operation id to its tasks) and returns the tasks to run: a short depth gets
every task it can hold within at most 2 per operation, then the shortfall is filled from the other depths up to 150
in all, as far as at most 2 per operation allows.

Each scenario is a hand-built set of candidates, written as (the depths of one operation's tasks, how many such
operations). Every expected count is derived by hand from those bounds and is the only split they allow: where one
other depth holds exactly 50, or every depth is held to what it can hold, the fill can come from one place only.
No candidate is deeper than 2, because whether a task's depth is raw or folded into 2 is not stated.

Kinds are chosen least-used first, one choice at a time, within the per-depth and per-operation limits (Addendum 5,
requirement 61). The kind scenarios give depth 0 kinds in unequal supply, one task per operation, and give depths 1
and 2 kinds depth 0 does not have, so the expected counts are the same whether "least used" is counted within the
depth or across the selection, and whichever kind wins a tie. Choosing one at a time, the least used kind next,
uses the kinds evenly until the scarcest runs out, then the rest evenly.
"""

from collections import Counter

import pytest

from p2_assembly.factual_tasks import FactualTask, choose_factual_tasks


def field_task(operation, depth, index):
    """A task asking whether the operation's index-th parameter is required, answered True."""
    pointer = operation.split("#", 1)[1]
    logical = f"{pointer}/parameters/{index}"
    return FactualTask(
        doc="atlas.yaml",
        operation=operation,
        kind="required",
        logical=logical,
        physical=logical,
        subject=None,
        depth=depth,
        answer=True,
        question=f"Is the parameter at {logical} required?",
    )


def candidates_of(shape):
    """Candidates keyed by operation id: for each (depths, operations) entry, that many operations, each holding one
    task per listed depth."""
    candidates = {}
    for depths, operations in shape:
        for _ in range(operations):
            operation = f"atlas.yaml#/paths/~1op{len(candidates)}/get"
            candidates[operation] = [field_task(operation, depth, index) for index, depth in enumerate(depths)]
    return candidates


KIND_ANSWERS = {
    "required": (None, True),
    "type": (None, "string"),
    "default": (None, "none"),
    "minimum": (None, 1),
    "maximum": (None, 100),
    "enum": ("active", True),
}


def kind_task(operation, depth, kind):
    """A task of the given kind about the operation's first parameter, with an answer of that kind."""
    pointer = operation.split("#", 1)[1]
    logical = f"{pointer}/parameters/0/schema"
    subject, answer = KIND_ANSWERS[kind]
    return FactualTask(
        doc="atlas.yaml",
        operation=operation,
        kind=kind,
        logical=logical,
        physical=logical,
        subject=subject,
        depth=depth,
        answer=answer,
        question=f"What is the {kind} of the schema at {logical}?",
    )


def kind_candidates(shape):
    """Candidates keyed by operation id: for each (depth, kind, operations) entry, that many operations, each holding
    one task of that kind at that depth."""
    candidates = {}
    for depth, kind, operations in shape:
        for _ in range(operations):
            operation = f"atlas.yaml#/paths/~1kind{len(candidates)}/get"
            candidates[operation] = [kind_task(operation, depth, kind)]
    return candidates


KIND_SCENARIOS = [
    pytest.param(
        ((0, "required", 100), (0, "minimum", 25), (1, "type", 60), (2, "default", 60)),
        {"required": 25, "minimum": 25, "type": 50, "default": 50},
        id="two-kinds-at-depth-0-even-until-minimum-runs-out",
    ),
    pytest.param(
        ((0, "required", 100), (0, "minimum", 20), (0, "enum", 10), (1, "type", 60), (2, "default", 60)),
        {"required": 20, "minimum": 20, "enum": 10, "type": 50, "default": 50},
        id="three-kinds-at-depth-0-enum-runs-out-at-10-then-even",
    ),
]


def depth_counts(tasks):
    """The number of tasks at depth 0, 1 and 2, zero included."""
    counter = Counter(task.depth for task in tasks)
    return {depth: counter[depth] for depth in (0, 1, 2)}


DEPTH_1_SHORT_BY_27 = (((0,), 100), ((1,), 23), ((2,), 50))

SCENARIOS = [
    pytest.param((((0,), 60), ((1,), 60), ((2,), 60)), {0: 50, 1: 50, 2: 50}, id="no-depth-short"),
    pytest.param((((0,), 60), ((1,), 50), ((2,), 60)), {0: 50, 1: 50, 2: 50}, id="depth-1-at-50"),
    pytest.param((((0,), 100), ((1,), 49), ((2,), 50)), {0: 51, 1: 49, 2: 50}, id="depth-1-at-49"),
    pytest.param(DEPTH_1_SHORT_BY_27, {0: 77, 1: 23, 2: 50}, id="depth-1-short-by-27"),
    pytest.param((((0,), 100), ((2,), 50)), {0: 100, 1: 0, 2: 50}, id="depth-1-empty"),
    pytest.param((((0,), 23), ((1,), 100), ((2,), 50)), {0: 23, 1: 77, 2: 50}, id="depth-0-short-by-27"),
    pytest.param((((0,), 50), ((1,), 100), ((2,), 23)), {0: 50, 1: 77, 2: 23}, id="depth-2-short-by-27"),
    pytest.param((((0,), 30), ((1,), 23), ((2,), 200)), {0: 30, 1: 23, 2: 97}, id="depths-0-and-1-short"),
    pytest.param((((0,), 10), ((1,), 20), ((2,), 30)), {0: 10, 1: 20, 2: 30}, id="every-depth-short"),
    pytest.param(
        (((0, 0, 0, 0, 0), 30), ((1,), 23), ((2, 2, 2, 2, 2), 30)),
        {0: 60, 1: 23, 2: 60},
        id="per-operation-limit-stops-the-fill-at-143",
    ),
    pytest.param(
        (((1, 1, 1), 10), ((0,), 100), ((2,), 50)),
        {0: 80, 1: 20, 2: 50},
        id="short-depth-held-to-2-per-operation",
    ),
    pytest.param(
        (((1, 1, 0, 0, 0), 11), ((1, 0, 0, 0), 1), ((0,), 30), ((2,), 100)),
        {0: 31, 1: 23, 2: 96},
        id="short-depth-shares-operations-with-depth-0",
    ),
]


@pytest.fixture(scope="module")
def first_choice():
    """The tasks chosen once from candidates with depth 1 short by 27."""
    return choose_factual_tasks(candidates_of(DEPTH_1_SHORT_BY_27))


@pytest.mark.parametrize(("shape", "expected"), SCENARIOS)
def test_choice_fills_a_short_depth_from_the_other_depths(shape, expected):
    chosen = choose_factual_tasks(candidates_of(shape))
    assert depth_counts(chosen) == expected


@pytest.mark.parametrize(("shape", "expected"), SCENARIOS)
def test_choice_takes_at_most_2_tasks_from_one_operation(shape, expected):
    chosen = choose_factual_tasks(candidates_of(shape))
    per_operation = Counter(task.operation for task in chosen)
    assert [(operation, count) for operation, count in per_operation.items() if count > 2] == []


@pytest.mark.parametrize(("shape", "expected"), SCENARIOS)
def test_every_chosen_task_is_a_candidate_chosen_once(shape, expected):
    candidates = candidates_of(shape)
    offered = {task for tasks in candidates.values() for task in tasks}
    chosen = choose_factual_tasks(candidates)
    assert [task for task, count in Counter(chosen).items() if count > 1 or task not in offered] == []


def test_the_same_candidates_give_the_same_list(first_choice):
    assert choose_factual_tasks(candidates_of(DEPTH_1_SHORT_BY_27)) == first_choice


@pytest.mark.parametrize(("shape", "expected"), KIND_SCENARIOS)
def test_choice_takes_the_least_used_kind_first(shape, expected):
    chosen = choose_factual_tasks(kind_candidates(shape))
    assert dict(Counter(task.kind for task in chosen)) == expected
