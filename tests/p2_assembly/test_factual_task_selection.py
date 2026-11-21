"""The 150 factual tasks generated from W-GURU, and the record of them (.spec/p2-assembly-card.md, Behaviour 14,
requirement 12 and 13 as context, Failure 33, Data flow of the task set; ticket #61 criteria 1 and 2).

The factual tasks are generated from the specifications with no LLM, with seed 20261109, from W-GURU only. There
are 150: 50 each at reference depth 0, 1, and 2 or more, at most 2 per operation, from operations whose
stub-pretty render (inline-stub, pretty) is at most 6,000 o200k_base tokens. Each has one atomic answer: whether a
field is required, its declared type, its default, its minimum or maximum, or whether a named value is in its
enum. The record main writes holds the seed, the eligible counts keyed by depth as a string, and the tasks with
every FactualTask field; the committed record is experiments/phase_2/P2-assembly/factual_tasks.json.

The corpus is read-only data, read for real through the shared corpus_root fixture. The selection is made once
for the session (tests/p2_assembly/conftest.py); the selection main makes for the record is made a second time
with every network connection refused, which is how "no LLM call" is observed, since the network is the only way to
reach one. The size limit is checked by rendering each selected operation from its specification and counting the
tokens here.

Addendum 5 (requirements 60 and 61): no query id is recorded for a factual task. A factual question names its fact
by its logical pointer within the operation, written as if every $ref were replaced by its target, so no logical
pointer passes through a $ref and no question names the place a reference led to; the answer is never a pointer.
An enum question answered false names a value taken from another enum in the same document that is not a member.
Each document's enum values are gathered here from the specification as the loader parses it, in both the str and
the JSON spelling, so a subject spelt either way is found.
"""

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import pytest

from jsonrag_eval.queries import load_queries
from p1_retrieval.chunkers import count_o200k_tokens
from p2_assembly import factual_tasks
from p2_assembly.factual_tasks import FactualTask, main
from p2_assembly.operation import render_operation

pytestmark = pytest.mark.slow

CHECKOUT = Path(__file__).resolve().parents[2]
COMMITTED_RECORD = CHECKOUT / "experiments" / "phase_2" / "P2-assembly" / "factual_tasks.json"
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


def operation_method_and_path(operation):
    """The lower-case method and the unescaped path of an operation id "<doc>#/paths/<path>/<method>"."""
    pointer = operation.split("#", 1)[1]
    path_item_pointer, method = pointer.rsplit("/", 1)
    path = path_item_pointer[len("/paths/") :].replace("~1", "/").replace("~0", "~")
    return method.lower(), path


def enum_value_spellings(node):
    """Every value of every enum list under node, spelt with str() and as JSON text."""
    if isinstance(node, dict):
        members = node["enum"] if isinstance(node.get("enum"), list) else []
        own = {spelling for value in members for spelling in (str(value), json.dumps(value, default=str))}
        return own.union(*(enum_value_spellings(value) for value in node.values()))
    if isinstance(node, list):
        return set().union(*(enum_value_spellings(value) for value in node))
    return set()


@pytest.fixture(scope="module")
def document_enum_values(factual_documents):
    """The spellings of every enum value of each selected task's specification, by document name."""
    return {name: enum_value_spellings(loaded.document) for name, loaded in factual_documents.items()}


@pytest.fixture(scope="module")
def written_record(corpus_root, factual_documents, refuse_connections, tmp_path_factory):
    """The record main writes for the built corpus, parsed, with every network connection refused while it
    selects and records, and each document served from the copy the session loaded from the corpus."""
    output = tmp_path_factory.mktemp("factual-tasks") / "factual_tasks.json"
    read_file = factual_tasks.load
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        patch.setattr(
            factual_tasks,
            "load",
            lambda root, name: factual_documents[name].source if name in factual_documents else read_file(root, name),
        )
        main(corpus_root, output)
    return json.loads(output.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def w_guru_gold_operations(corpus_root):
    """The (lower-case method, path) of every gold operation of every W-GURU query."""
    return {
        (operation.method.lower(), operation.path)
        for query in load_queries("w-guru", corpus_root)
        for gold in query.gold
        for operation in gold.operations
    }


def test_selection_is_fixed_with_seed_20261109(factual_selection):
    assert factual_selection.seed == 20261109


def test_selection_counts_150_factual_tasks(factual_selection):
    assert len(factual_selection.tasks) == 150


def test_selection_counts_50_tasks_at_each_reference_depth(factual_selection):
    assert factual_selection.counts() == {0: 50, 1: 50, 2: 50}


def test_no_operation_gives_more_than_2_tasks(factual_selection):
    per_operation = Counter((task.doc, task.operation) for task in factual_selection.tasks)
    assert [(operation, count) for operation, count in per_operation.items() if count > 2] == []


def test_every_task_operation_stub_pretty_render_is_at_most_6000_o200k_tokens(factual_selection, factual_documents):
    tokens = {
        (task.doc, task.operation): count_o200k_tokens(
            render_operation(factual_documents[task.doc].graph, task.operation, "inline-stub")["pretty"].text
        )
        for task in factual_selection.tasks
    }
    assert [(operation, count) for operation, count in tokens.items() if count > 6000] == []


def test_selection_made_with_every_network_connection_refused_is_the_seeded_selection(
    written_record, factual_selection
):
    assert [FactualTask(**row) for row in written_record["tasks"]] == factual_selection.tasks


def test_every_task_document_is_a_w_guru_specification(factual_selection, corpus_root):
    assert [task.doc for task in factual_selection.tasks if not (corpus_root / "w-guru" / task.doc).is_file()] == []


def test_every_task_operation_is_a_w_guru_gold_operation(factual_selection, w_guru_gold_operations):
    assert [
        task.operation
        for task in factual_selection.tasks
        if operation_method_and_path(task.operation) not in w_guru_gold_operations
    ] == []


def test_no_depth_takes_more_tasks_than_it_has_eligible(factual_selection):
    counts = factual_selection.counts()
    assert [
        (depth, counts.get(depth, 0), factual_selection.eligible.get(depth, 0))
        for depth in (0, 1, 2)
        if counts.get(depth, 0) > factual_selection.eligible.get(depth, 0)
    ] == []


def test_every_task_kind_is_a_listed_answer_kind(factual_selection):
    assert [(task.operation, task.kind) for task in factual_selection.tasks if task.kind not in LISTED_KINDS] == []


@pytest.mark.parametrize(("kind", "type_names"), KIND_ANSWER_TYPES)
def test_every_task_answer_is_atomic_for_its_kind(kind, type_names, factual_selection):
    assert [
        (task.operation, task.logical, task.answer)
        for task in factual_selection.tasks
        if task.kind == kind and type(task.answer).__name__ not in type_names
    ] == []


def test_every_enum_task_names_its_value_as_subject(factual_selection):
    assert [
        (task.operation, task.logical, task.subject)
        for task in factual_selection.tasks
        if task.kind == "enum" and type(task.subject) is not str
    ] == []


def test_main_records_seed_20261109(written_record):
    assert written_record["seed"] == 20261109


def test_main_records_every_task_of_the_selection(written_record, factual_selection, json_rows):
    assert json_rows(written_record["tasks"]) == json_rows(asdict(task) for task in factual_selection.tasks)


def test_main_records_eligible_counts_keyed_by_depth_as_a_string(written_record, factual_selection):
    assert written_record["eligible"] == {str(depth): count for depth, count in factual_selection.eligible.items()}


def test_main_records_the_nine_fields_of_every_task(written_record):
    assert [sorted(row) for row in written_record["tasks"] if set(row) != TASK_FIELDS] == []


def test_committed_record_lists_the_selection_tasks(factual_selection, json_rows):
    committed = json.loads(COMMITTED_RECORD.read_text(encoding="utf-8"))
    assert json_rows(committed["tasks"]) == json_rows(asdict(task) for task in factual_selection.tasks)


def test_main_records_no_query_id(written_record):
    keys = [*written_record, *(key for row in written_record["tasks"] for key in row)]
    assert sorted({key for key in keys if "query" in key.lower()}) == []


def test_no_task_logical_pointer_passes_through_a_ref(factual_selection):
    assert [
        (task.operation, task.logical) for task in factual_selection.tasks if "$ref" in task.logical.split("/")
    ] == []


def test_no_question_names_the_physical_pointer_of_a_referenced_fact(factual_selection):
    assert [
        (task.operation, task.physical, task.question)
        for task in factual_selection.tasks
        if task.depth >= 1 and task.physical != task.logical and task.physical in task.question
    ] == []


def test_no_task_answer_is_a_pointer(factual_selection):
    assert [
        (task.operation, task.kind, task.answer)
        for task in factual_selection.tasks
        if isinstance(task.answer, str)
        and (task.answer.startswith("#/") or task.answer in (task.logical, task.physical))
    ] == []


def test_every_enum_task_answered_false_names_a_value_of_another_enum_in_its_document(
    factual_selection, document_enum_values
):
    assert [
        (task.operation, task.logical, task.subject)
        for task in factual_selection.tasks
        if task.kind == "enum" and task.answer is False and task.subject not in document_enum_values[task.doc]
    ] == []
