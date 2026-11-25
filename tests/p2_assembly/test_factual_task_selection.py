"""The factual tasks generated from W-GURU, and the record of them (.spec/p2-assembly-card.md, Behaviour 14,
requirement 12 and 13 as context, Failure 33, Data flow of the task set; ticket #61 criteria 1 and 2).

The factual tasks are generated from the specifications with no LLM, with seed 20261109, from W-GURU only: at most 50 at
each reference depth 0, 1, and 2 or more, at most 2 per operation, from operations whose stub-pretty render (inline-stub,
pretty) is at most 6,000 o200k_base tokens. Each has one atomic answer: whether a field is required, its declared type,
its default, its minimum or maximum, or whether a named value is in its enum. The record main writes holds the seed, the
eligible counts keyed by depth as a string, and the tasks with every FactualTask field. The real corpus's 150 tasks, 50 at
each depth, and the committed factual_tasks.json are data facts the recorded run holds, and are not checked here.

The corpus is hand-written (tests/p2_assembly/conftest.py: factual_corpus): two documents of six gold operations, one over
the token limit, with the references, defaults, enums, bounds and extension values the walker reads. The selection is made
once for the session; the selection main makes for the record is made a second time with every network connection
refused, which is how "no LLM call" is observed, since the network is the only way to reach one. The size limit is checked
by rendering each selected operation from its specification and counting the tokens here.

Addendum 5 (requirements 60 and 61): no query id is recorded for a factual task. A factual question names its fact
by its logical pointer within the operation, written as if every $ref were replaced by its target, so no logical
pointer passes through a $ref and no question names the place a reference led to; the answer is never a pointer.
"""

import json
from collections import Counter
from dataclasses import asdict

import pytest

from p1_retrieval.chunkers import count_o200k_tokens
from p2_assembly.factual_tasks import main, select_factual_tasks
from p2_assembly.operation import render_operation

LISTED_KINDS = {"required", "type", "default", "minimum", "maximum", "enum"}
TASK_FIELDS = {"doc", "operation", "kind", "logical", "physical", "subject", "depth", "answer", "question"}

# The type names an answer of each kind may have: "whether" answers are booleans, a declared type is a string, a
# bound is a number and never a boolean, and a default is any atomic value but never null.
KIND_ANSWER_TYPES = [
    pytest.param("required", {"bool"}, id="required"),
    pytest.param("enum", {"bool"}, id="enum"),
    pytest.param("type", {"str"}, id="type"),
    pytest.param("minimum", {"int", "float"}, id="minimum"),
    pytest.param("maximum", {"int", "float"}, id="maximum"),
    pytest.param("default", {"bool", "int", "float", "str"}, id="default"),
]


@pytest.fixture(scope="module")
def written_record(factual_corpus, tmp_path_factory):
    """The record main writes for the hand corpus, parsed."""
    output = tmp_path_factory.mktemp("factual-tasks") / "factual_tasks.json"
    main(factual_corpus, output)
    return json.loads(output.read_text(encoding="utf-8"))


def test_selection_is_fixed_with_seed_20261109(factual_selection):
    assert factual_selection.seed == 20261109


def test_selection_is_the_same_selection_again(factual_corpus, factual_selection):
    assert select_factual_tasks(factual_corpus) == factual_selection


def test_selection_made_with_every_network_connection_refused_is_the_seeded_selection(
    factual_corpus, factual_selection, no_hosted_endpoint
):
    assert select_factual_tasks(factual_corpus) == factual_selection


def test_no_operation_gives_more_than_2_tasks(factual_selection):
    assert max(Counter(task.operation for task in factual_selection.tasks).values()) <= 2


def test_selection_holds_every_operation_with_a_fact_under_the_size_limit_and_none_over_it(factual_selection):
    operations = {task.operation.split("#")[1] for task in factual_selection.tasks}
    assert operations == {
        "/paths/~1items/get",
        "/paths/~1items/post",
        "/paths/~1items~1{id}/get",
        "/paths/~1owners/get",
        "/paths/~1owners~1{id}/delete",
    }


def test_every_task_operation_stub_pretty_render_is_at_most_6000_o200k_tokens(factual_selection, factual_documents):
    assert [
        task.operation
        for task in factual_selection.tasks
        if count_o200k_tokens(
            render_operation(factual_documents[task.doc].graph, task.operation, "inline-stub")["pretty"].text
        )
        > 6000
    ] == []


def test_no_depth_takes_more_tasks_than_it_has_eligible(factual_selection):
    counts = factual_selection.counts()
    assert [depth for depth, eligible in factual_selection.eligible.items() if counts[depth] > eligible] == []


def test_every_task_kind_is_a_listed_answer_kind(factual_selection):
    assert {task.kind for task in factual_selection.tasks} <= LISTED_KINDS


@pytest.mark.parametrize(("kind", "type_names"), KIND_ANSWER_TYPES)
def test_every_task_answer_is_atomic_for_its_kind(kind, type_names, factual_selection):
    assert [
        (task.operation, type(task.answer).__name__)
        for task in factual_selection.tasks
        if task.kind == kind and type(task.answer).__name__ not in type_names
    ] == []


def test_every_enum_task_names_its_value_as_subject(factual_selection):
    assert [task for task in factual_selection.tasks if task.kind == "enum" and not task.subject] == []


def test_main_records_seed_20261109(written_record):
    assert written_record["seed"] == 20261109


def test_main_records_every_task_of_the_selection(written_record, factual_selection, json_rows):
    assert json_rows(written_record["tasks"]) == json_rows(asdict(task) for task in factual_selection.tasks)


def test_main_records_eligible_counts_keyed_by_depth_as_a_string(written_record, factual_selection):
    assert written_record["eligible"] == {str(depth): count for depth, count in factual_selection.eligible.items()}


def test_main_records_the_nine_fields_of_every_task_and_no_query_id(written_record):
    assert {tuple(sorted(row)) for row in written_record["tasks"]} == {tuple(sorted(TASK_FIELDS))}


def test_no_task_logical_pointer_passes_through_a_ref(factual_selection):
    assert [task.logical for task in factual_selection.tasks if "$ref" in task.logical] == []


def test_no_question_names_the_physical_pointer_of_a_referenced_fact(factual_selection):
    assert [
        task.question
        for task in factual_selection.tasks
        if task.physical != task.logical and task.depth > 0 and task.physical in task.question
    ] == []


def test_no_task_answer_is_a_pointer(factual_selection):
    assert [
        task.answer for task in factual_selection.tasks if isinstance(task.answer, str) and task.answer.startswith("/")
    ] == []
