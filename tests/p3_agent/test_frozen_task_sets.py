"""The frozen agent task sets as committed (.epf3/spec/p3-agent-card.md, requirements 15 and 16, Addendum 4 item 73;
ticket #100 criteria 2 to 6).

experiments/phase_3/P3-agent/task_sets.json holds the recorded seed, the eligible count per workload and the two sets,
screen (75 W-GURU, 75 W-BIG) and converge (100 W-GURU, 100 W-BIG), each row the task's id, workload, style and
operation count. No W-REST set is drawn. No task id is one of phase 0's 40 (tasks[].id of phase 0's tasks.json) or
P2's 116 (tasks[].query_id of P2's request_tasks.json), screen and converge share no task, and both llm-style and
human-persona tasks are present.

Each row is checked against its query in the corpus annotations (eval/corpus/annotations, read by load_queries, the
built corpus not being needed): the query exists in the row's workload, carries the row's style and as many gold
operations as the row's count, and its kind is not field. Every file read here is committed in the checkout.
"""

import json
from collections import Counter

import pytest
from agent_task_files import ANNOTATIONS, FROZEN_TASK_SETS, P2_TASK_FILE, PHASE_0_TASK_FILE

from jsonrag_eval.queries import load_queries
from p3_agent.task_sets import SEED

SET_NAMES = ("screen", "converge")


@pytest.fixture(scope="module")
def frozen():
    """The committed task sets file, parsed."""
    return json.loads(FROZEN_TASK_SETS.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def frozen_rows(frozen):
    """Every row of both frozen sets, screen first."""
    return [row for name in SET_NAMES for row in frozen["sets"][name]]


@pytest.fixture(scope="module")
def annotated_queries():
    """Every W-GURU and W-BIG query of the corpus annotations, by id."""
    return {query.id: query for workload in ("w-guru", "w-big") for query in load_queries(workload, root=ANNOTATIONS)}


def test_frozen_file_holds_only_the_screen_and_converge_sets(frozen):
    assert sorted(frozen["sets"]) == ["converge", "screen"]


def test_frozen_sets_hold_their_count_per_workload(frozen):
    counts = Counter((name, row["workload"]) for name in SET_NAMES for row in frozen["sets"][name])
    assert counts == {
        ("screen", "w-guru"): 75,
        ("screen", "w-big"): 75,
        ("converge", "w-guru"): 100,
        ("converge", "w-big"): 100,
    }


def test_frozen_screen_and_converge_share_no_task(frozen):
    screen = {row["id"] for row in frozen["sets"]["screen"]}
    converge = {row["id"] for row in frozen["sets"]["converge"]}
    assert screen & converge == set()


def test_frozen_sets_hold_each_task_once(frozen_rows):
    ids = [row["id"] for row in frozen_rows]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize(
    ("task_file", "id_key"),
    [pytest.param(PHASE_0_TASK_FILE, "id", id="phase-0"), pytest.param(P2_TASK_FILE, "query_id", id="p2")],
)
def test_frozen_sets_share_no_id_with_an_earlier_phase(task_file, id_key, frozen_rows):
    earlier = {task[id_key] for task in json.loads(task_file.read_text(encoding="utf-8"))["tasks"]}
    assert {row["id"] for row in frozen_rows} & earlier == set()


def test_frozen_file_records_the_seed_the_draw_uses(frozen):
    assert frozen["seed"] == SEED


def test_frozen_sets_hold_llm_style_and_human_persona_tasks(frozen_rows):
    assert {row["style"] for row in frozen_rows} == {"llm", "human"}


def test_every_frozen_task_is_a_query_of_its_workload(frozen_rows, annotated_queries):
    strays = [
        row["id"]
        for row in frozen_rows
        if row["id"] not in annotated_queries or annotated_queries[row["id"]].workload != row["workload"]
    ]
    assert strays == []


# A row whose id is no annotated query is test_every_frozen_task_is_a_query_of_its_workload's failure; the checks below
# read the rows that name one.


def test_every_frozen_task_records_the_style_of_its_query(frozen_rows, annotated_queries):
    mismatched = [
        row["id"]
        for row in frozen_rows
        if row["id"] in annotated_queries and annotated_queries[row["id"]].style != row["style"]
    ]
    assert mismatched == []


def test_every_frozen_task_records_the_operation_count_of_its_query(frozen_rows, annotated_queries):
    mismatched = [
        row["id"]
        for row in frozen_rows
        if row["id"] in annotated_queries and len(annotated_queries[row["id"]].gold) != row["operations"]
    ]
    assert mismatched == []


def test_no_frozen_task_is_a_field_question(frozen_rows, annotated_queries):
    fields = [
        row["id"]
        for row in frozen_rows
        if row["id"] in annotated_queries and annotated_queries[row["id"]].kind == "field"
    ]
    assert fields == []
