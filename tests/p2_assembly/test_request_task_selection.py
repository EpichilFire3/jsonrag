"""The request-construction tasks selected from W-GURU, and the record of their query ids
(.spec/p2-assembly-card.md, Behaviour 12 and 13; ticket #60 criteria 1, 2 and 4).

The task set is fixed with seed 20261109, comes from W-GURU only, and excludes phase 0's 40 tasks; every eligible
query is used. A request-construction task is a single-operation query of kind `op` that does not end in a
question mark, whose gold operation has a required non-path parameter or a request body, has at least one $ref on
the request side, and has a stub-pretty render (inline-stub, pretty) of at most 6,000 o200k_base tokens. Given the
corpus counted on 2026-11-19, 116 tasks qualify: 92 llm-style and 24 human-style, and by the deepest $ref chain on
the request side 59 at depth 1, 30 at depth 2 and 27 at depth 3 or more. The query ids used are recorded, so
P3-agent can draw from the rest; the committed record is experiments/phase_2/P2-assembly/request_tasks.json.

The corpus is read-only data, read for real through the shared corpus_root fixture. The selection runs once for
the session (across the xdist workers), and main writes its record once, into a temporary directory. The filters are checked per selected
task against the corpus itself: the W-GURU queries, their metadata file, phase 0's task file, and each task's
specification read as written. Where OpenAPI allows two readings the check takes the permissive one, so it cannot
fail a correct filter: parameters declared on the path item count as the operation's, a parameter in a header or a
cookie is a non-path parameter, and a Swagger 2.0 body or formData parameter is a request body. The request side is
the parameters of the path item and the operation and the operation's requestBody, read before any reference is
followed, so a parameter given as a $ref is itself a request-side $ref. W-GURU's references are all local.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from build_once import build_once

from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import load_queries
from p1_retrieval.chunkers import count_o200k_tokens
from p2_assembly.operation import render_operation
from p2_assembly.tasks import main, select_request_tasks

pytestmark = pytest.mark.slow  # selects over every W-GURU query of the built corpus

CHECKOUT = Path(__file__).resolve().parents[2]
COMMITTED_RECORD = CHECKOUT / "experiments" / "phase_2" / "P2-assembly" / "request_tasks.json"
PHASE_0_TASK_FILE = CHECKOUT / "experiments" / "phase_0" / "P0-llm-screen" / "harness" / "tasks.json"
REQUEST_BODY_LOCATIONS = ("body", "formData")
REFERENCE_HOPS = 16


def contains_ref(node):
    """Whether a $ref key appears anywhere in node."""
    if isinstance(node, dict):
        return "$ref" in node or any(contains_ref(value) for value in node.values())
    if isinstance(node, list):
        return any(contains_ref(value) for value in node)
    return False


def follow_reference(document, node, resolve):
    """node with its local $ref followed until it is an object without one; {} when it names nothing."""
    for _ in range(REFERENCE_HOPS):
        if not (isinstance(node, dict) and "$ref" in node):
            break
        node = resolve(document, node["$ref"][1:])
    return node if isinstance(node, dict) else {}


def read_operation(task, document, graph, resolve):
    """What the filter checks read for one selected task, from its specification as written."""
    pointer = task.operation.split("#", 1)[1]
    path_item_pointer, method = pointer.rsplit("/", 1)
    path_item = resolve(document, path_item_pointer)
    path_item = path_item if isinstance(path_item, dict) else {}
    operation = resolve(document, pointer)
    operation = operation if isinstance(operation, dict) else {}
    written_parameters = [*path_item.get("parameters", []), *operation.get("parameters", [])]
    return SimpleNamespace(
        query_id=task.query_id,
        method=method,
        path=path_item_pointer[len("/paths/") :].replace("~1", "/").replace("~0", "~"),
        parameters=[follow_reference(document, parameter, resolve) for parameter in written_parameters],
        has_request_body="requestBody" in operation,
        request_side=[written_parameters, operation.get("requestBody")],
        stub_pretty_tokens=count_o200k_tokens(render_operation(graph, task.operation, "inline-stub")["pretty"].text),
    )


def meets_parameter_or_body_filter(read):
    """The filter of requirement 13, read permissively."""
    return read.has_request_body or any(
        parameter.get("in") in REQUEST_BODY_LOCATIONS
        or (parameter.get("in") != "path" and parameter.get("required") is True)
        for parameter in read.parameters
    )


@pytest.fixture(scope="module")
def w_guru_selection(corpus_root, tmp_path_factory):
    """The request tasks the selection picks from the built corpus, made once across the xdist workers."""
    return build_once(tmp_path_factory, "p2-request-selection", lambda: select_request_tasks(corpus_root))


@pytest.fixture(scope="module")
def written_record(corpus_root, tmp_path_factory):
    """The record main writes for the built corpus, parsed, written once across the xdist workers."""

    def write_record():
        output = tmp_path_factory.mktemp("request-tasks") / "request_tasks.json"
        main(corpus_root, output)
        return json.loads(output.read_text(encoding="utf-8"))

    return build_once(tmp_path_factory, "p2-request-record", write_record)


@pytest.fixture(scope="module")
def w_guru_queries(corpus_root):
    """Every W-GURU query, by id."""
    return {query.id: query for query in load_queries("w-guru", corpus_root)}


@pytest.fixture(scope="module")
def w_guru_kinds(corpus_root):
    """The kind of every W-GURU query, by id, from its metadata file."""
    lines = (corpus_root / "w-guru" / "query_meta.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    return {row["id"]: row["kind"] for row in rows}


@pytest.fixture(scope="module")
def selected_operations(w_guru_selection, corpus_root, build_loaded, json_pointers, tmp_path_factory):
    """What the filter checks read for every selected task, each specification loaded once, read once across the
    xdist workers."""

    def read_operations():
        workload = corpus_root / "w-guru"
        loaded = {
            name: build_loaded(workload, name, OpenApiAdapter(root=workload))
            for name in sorted({task.doc for task in w_guru_selection.tasks})
        }
        return [
            read_operation(task, loaded[task.doc].document, loaded[task.doc].graph, json_pointers.resolve)
            for task in w_guru_selection.tasks
        ]

    return build_once(tmp_path_factory, "p2-request-operations", read_operations)


def test_selection_is_fixed_with_seed_20261109(w_guru_selection):
    assert w_guru_selection.seed == 20261109


def test_selection_counts_116_request_tasks_on_the_w_guru_corpus(w_guru_selection):
    assert len(w_guru_selection.tasks) == 116


def test_selection_uses_each_query_id_once(w_guru_selection):
    assert len({task.query_id for task in w_guru_selection.tasks}) == 116


def test_selection_counts_92_llm_style_and_24_human_style_tasks(w_guru_selection):
    by_style, _ = w_guru_selection.counts()
    assert by_style == {"llm": 92, "human": 24}


def test_selection_counts_59_30_and_27_tasks_by_request_side_depth(w_guru_selection):
    _, by_depth = w_guru_selection.counts()
    assert by_depth == {1: 59, 2: 30, 3: 27}


def test_every_selected_task_is_a_w_guru_query(w_guru_selection, w_guru_queries):
    assert [task.query_id for task in w_guru_selection.tasks if task.query_id not in w_guru_queries] == []


def test_every_selected_task_document_is_a_w_guru_specification(w_guru_selection, corpus_root):
    assert [task.doc for task in w_guru_selection.tasks if not (corpus_root / "w-guru" / task.doc).is_file()] == []


def test_no_selected_task_is_one_of_phase_0_tasks(w_guru_selection):
    phase_0 = {task["id"] for task in json.loads(PHASE_0_TASK_FILE.read_text(encoding="utf-8"))["tasks"]}
    assert sorted({task.query_id for task in w_guru_selection.tasks} & phase_0) == []


def test_every_selected_task_is_a_single_operation_query(w_guru_selection, w_guru_queries):
    assert [
        task.query_id
        for task in w_guru_selection.tasks
        if task.query_id in w_guru_queries and len(w_guru_queries[task.query_id].gold) != 1
    ] == []


def test_every_selected_task_is_of_kind_op(w_guru_selection, w_guru_kinds):
    assert [
        (task.query_id, w_guru_kinds.get(task.query_id))
        for task in w_guru_selection.tasks
        if w_guru_kinds.get(task.query_id) != "op"
    ] == []


def test_no_selected_task_ends_in_a_question_mark(w_guru_selection, w_guru_queries):
    assert [
        task.query_id
        for task in w_guru_selection.tasks
        if task.query_id in w_guru_queries and w_guru_queries[task.query_id].text.endswith("?")
    ] == []


def test_every_selected_task_style_is_its_query_style(w_guru_selection, w_guru_queries):
    assert [
        (task.query_id, task.style)
        for task in w_guru_selection.tasks
        if task.query_id in w_guru_queries and task.style != w_guru_queries[task.query_id].style
    ] == []


def test_every_selected_task_operation_is_its_query_gold_operation(selected_operations, w_guru_queries):
    assert [
        (read.query_id, read.method, read.path)
        for read in selected_operations
        if read.query_id in w_guru_queries
        and (read.method.lower(), read.path)
        not in {
            (operation.method.lower(), operation.path)
            for gold in w_guru_queries[read.query_id].gold
            for operation in gold.operations
        }
    ] == []


def test_every_selected_task_has_a_required_non_path_parameter_or_a_request_body(selected_operations):
    assert [read.query_id for read in selected_operations if not meets_parameter_or_body_filter(read)] == []


def test_every_selected_task_has_a_ref_on_the_request_side(selected_operations):
    assert [read.query_id for read in selected_operations if not contains_ref(read.request_side)] == []


def test_every_selected_task_stub_pretty_render_is_at_most_6000_o200k_tokens(selected_operations):
    assert [
        (read.query_id, read.stub_pretty_tokens) for read in selected_operations if read.stub_pretty_tokens > 6000
    ] == []


def test_main_records_the_query_id_of_every_selected_task(written_record, w_guru_selection):
    assert sorted(task["query_id"] for task in written_record["tasks"]) == sorted(
        task.query_id for task in w_guru_selection.tasks
    )


def test_main_records_seed_20261109(written_record):
    assert written_record["seed"] == 20261109


def test_committed_record_lists_the_query_ids_the_selection_selects(w_guru_selection):
    committed = json.loads(COMMITTED_RECORD.read_text(encoding="utf-8"))
    assert sorted(task["query_id"] for task in committed["tasks"]) == sorted(
        task.query_id for task in w_guru_selection.tasks
    )
