"""The request-construction tasks selected from W-GURU, and the record of their query ids
(.spec/p2-assembly-card.md, Behaviour 12 and 13; ticket #60 criteria 1, 2 and 4).

The task set is fixed with seed 20261109, comes from W-GURU only, and excludes phase 0's 40 tasks. A request-construction
task is a single-operation query of kind `op` that does not end in a question mark, whose gold operation has a required
non-path parameter or a request body, has at least one $ref on the request side, and has a stub-pretty render
(inline-stub, pretty) of at most 6,000 o200k_base tokens. The real corpus's counts (116 tasks, 92 llm and 24 human, depths
59, 30 and 27) and the committed request_tasks.json are data facts the recorded run holds, and are not checked here. The
query ids used are recorded, so P3-agent can draw from the rest.

The corpus is hand-written under a temporary root: one W-GURU document of nine operations and thirteen queries, each query
failing one filter or passing all of them, so every funnel count, the depth of each selected task and the order the seed
gives are exact. The request side is the parameters of the path item and the operation and the operation's requestBody,
read before any reference is followed, so a parameter given as a $ref is itself a request-side $ref. A reference back onto
the chain counts as one and is not followed; a reference that names nothing counts as one; a reference that is not local, a
value under an x- key, and a property that is named $ref are not references.
"""

import json
import random

import pytest

from p2_assembly.tasks import PHASE_0_TASKS, SEED, main, select_request_tasks

DOCUMENT = "guru-orders.json"
BIG_DESCRIPTION = " ".join(["hello"] * 7000)


def build_operation(operation_id, *, parameters=None, body=None, **fields):
    """An operation with the parameters and the request body given, if any, answering 200."""
    operation = {"operationId": operation_id, "responses": {"200": {"description": "ok"}}, **fields}
    if parameters is not None:
        operation["parameters"] = parameters
    if body is not None:
        operation["requestBody"] = {"content": {"application/json": {"schema": body}}}
    return operation


def ref(name):
    return {"$ref": f"#/components/schemas/{name}"}


ORDERS = {
    "openapi": "3.0.3",
    "info": {"title": "Hand orders", "version": "1.0.0"},
    "paths": {
        "/orders": {
            "get": build_operation("listOrders", parameters=[{"$ref": "#/components/parameters/Limit"}]),
            "post": build_operation("createOrder", body=ref("Order")),
            "put": build_operation("replaceOrder", body={"type": "object"}),
        },
        "/orders/{id}": {
            "delete": build_operation(
                "deleteOrder", parameters=[{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}]
            )
        },
        "/loop": {"post": build_operation("postLoop", body=ref("Loop"))},
        "/dangling": {"post": build_operation("postDangling", body=ref("Missing"))},
        "/remote": {"post": build_operation("postRemote", body={"$ref": "https://example.test/schemas/x.json"})},
        "/opaque": {
            "post": build_operation(
                "postOpaque",
                body={"type": "object", "properties": {"$ref": {"type": "string"}}},
                **{"x-note": ref("Item")},
            )
        },
        "/big": {"post": build_operation("postBig", body=ref("Item"), description=BIG_DESCRIPTION)},
        "/status": {"get": build_operation("getStatus")},
    },
    "components": {
        "parameters": {"Limit": {"name": "limit", "in": "query", "required": True, "schema": {"type": "integer"}}},
        "schemas": {
            "Order": {"type": "object", "properties": {"items": {"type": "array", "items": ref("Item")}}},
            "Item": {"type": "object", "properties": {"tag": ref("Tag")}},
            "Tag": {"type": "string"},
            "Loop": {"type": "object", "properties": {"again": ref("Loop")}},
        },
    },
}


def build_queries(phase_0_id):
    """(id, method, path, style, text, kind) of each query; ids guru-0001 to guru-0009 pass the filters on the document,
    the others fail one each."""
    return [
        ("guru-0001", "POST", "/orders", "llm", "create an order", "op"),  # depth 3: Order, Item, Tag
        ("guru-0002", "GET", "/orders", "human", "list orders under a limit", "op"),  # depth 1: the Limit parameter
        ("guru-0003", "PUT", "/orders", "llm", "replace an order", "op"),  # a body with no $ref
        ("guru-0004", "DELETE", "/orders/{id}", "llm", "delete an order", "op"),  # a path parameter only
        ("guru-0005", "POST", "/loop", "llm", "post a loop", "op"),  # depth 2: Loop, then Loop again
        ("guru-0006", "POST", "/dangling", "llm", "post to a dangling schema", "op"),  # depth 1: names nothing
        ("guru-0007", "POST", "/remote", "llm", "post to a remote schema", "op"),  # a reference that is not local
        ("guru-0008", "POST", "/opaque", "llm", "post an opaque value", "op"),  # an x- value and a property named $ref
        ("guru-0009", "POST", "/big", "llm", "post a big description", "op"),  # over the 6,000-token limit
        ("guru-0010", "POST", "/orders", "llm", "can I create an order?", "op"),  # ends in a question mark
        ("guru-0011", "POST", "/orders", "llm", "create an order and say so", "field"),  # not of kind op
        (phase_0_id, "POST", "/orders", "llm", "create an order for phase 0", "op"),  # one of phase 0's tasks
    ]


def write_corpus(root):
    """The hand corpus: the document, the twelve queries and one more that names two operations, their metadata, their
    equivalents and the sample file that gives the document its quartile."""
    phase_0_id = json.loads(PHASE_0_TASKS.read_text(encoding="utf-8"))["tasks"][0]["id"]
    directory = root / "w-guru"
    directory.mkdir(parents=True)
    (directory / DOCUMENT).write_text(json.dumps(ORDERS), encoding="utf-8")
    rows = [
        {
            "id": query_id,
            "workload": "w-guru",
            "doc": DOCUMENT,
            "style": style,
            "query": text,
            "gold_ops": [[method, path]],
            "gold_pointer": None,
        }
        for query_id, method, path, style, text, _ in build_queries(phase_0_id)
    ]
    rows.append({**rows[0], "id": "guru-0013", "gold_ops": [["POST", "/orders"], ["GET", "/orders"]]})  # two operations
    kinds = {query_id: kind for query_id, *_, kind in build_queries(phase_0_id)} | {"guru-0013": "op"}
    files = {
        "queries.jsonl": rows,
        "query_meta.jsonl": [
            {"id": row["id"], "kind": kinds[row["id"]], "persona": None, "author": None} for row in rows
        ],
        "gold_equiv.jsonl": [{"id": row["id"], "equiv": [[] for _ in row["gold_ops"]]} for row in rows],
    }
    for name, lines in files.items():
        (directory / name).write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    sample = {"docs": [{"doc": DOCUMENT, "quartile": 1}], "expansion_2026_11_11": {"docs": []}}
    (directory / "sample.json").write_text(json.dumps(sample), encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def hand_corpus(tmp_path_factory):
    return write_corpus(tmp_path_factory.mktemp("request-selection-corpus"))


@pytest.fixture(scope="module")
def selection(hand_corpus):
    return select_request_tasks(hand_corpus)


def test_selection_is_fixed_with_seed_20261109(selection):
    assert selection.seed == 20261109


def test_selection_counts_each_filter_in_the_order_the_spec_lists_them(selection):
    assert selection.funnel == [
        ("W-GURU queries", 13),
        ("single-operation queries of kind op", 11),
        ("not ending in a question mark", 10),
        ("outside phase 0's tasks", 9),
        ("a required non-path parameter or a request body", 8),
        ("a $ref on the request side", 5),
        ("stub-pretty at most 6,000 o200k_base tokens", 4),
    ]


def test_selection_keeps_each_query_that_passes_every_filter_with_its_style_and_request_side_depth(selection):
    assert sorted((task.query_id, task.style, task.depth) for task in selection.tasks) == [
        ("guru-0001", "llm", 3),
        ("guru-0002", "human", 1),
        ("guru-0005", "llm", 2),
        ("guru-0006", "llm", 1),
    ]


def test_selection_names_each_tasks_document_and_operation_and_counts_its_stub_pretty_tokens(selection):
    assert sorted((task.query_id, task.doc, task.operation, task.tokens > 0) for task in selection.tasks) == [
        ("guru-0001", DOCUMENT, f"{DOCUMENT}#/paths/~1orders/post", True),
        ("guru-0002", DOCUMENT, f"{DOCUMENT}#/paths/~1orders/get", True),
        ("guru-0005", DOCUMENT, f"{DOCUMENT}#/paths/~1loop/post", True),
        ("guru-0006", DOCUMENT, f"{DOCUMENT}#/paths/~1dangling/post", True),
    ]


def test_selection_counts_its_tasks_by_style_and_by_depth_with_three_standing_for_three_or_more(selection):
    assert selection.counts() == ({"llm": 3, "human": 1}, {1: 2, 2: 1, 3: 1})


def test_selection_lists_the_tasks_in_the_order_the_seed_shuffles_their_query_ids(selection):
    expected = ["guru-0001", "guru-0002", "guru-0005", "guru-0006"]
    random.Random(SEED).shuffle(expected)
    assert [task.query_id for task in selection.tasks] == expected


def test_main_records_the_seed_the_funnel_and_the_query_id_of_every_selected_task(hand_corpus, selection, tmp_path):
    output = tmp_path / "request_tasks.json"
    main(hand_corpus, output)
    record = json.loads(output.read_text(encoding="utf-8"))
    assert (record["seed"], [task["query_id"] for task in record["tasks"]], len(record["funnel"])) == (
        20261109,
        [task.query_id for task in selection.tasks],
        7,
    )
