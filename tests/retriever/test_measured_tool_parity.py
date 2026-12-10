"""The measured tools answer as the agent experiment's tools do over the same document and vectors.

Each call goes to the retriever and to the experiment's own answer_call under the hash embedder. The retriever ranks by
hybrid, its default, and find_operations is the dense ranking all the same. Over the 4,000-token cap the two differ: the
experiment sent such an operation or component whole, and the product prunes it.

SHELTER has 17 operations, 11 of them on rooms, one more than a tool lists. "microchip" is in one operation.
"""

import json

import pytest
from matching_fixtures import count, find_pointer, hello, leave_out_list_lengths, read, reference

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag_eval.pinned import ToolCall
from p1_retrieval.indexes import Embeddings
from p3_agent.tools import OperationIndex, answer_call

EXPLICIT = ("find_operations", "get_operation", "expand_ref", "search_text")
DOG = "/components/schemas/Dog"
RECORD = "/components/schemas/Record"
NO_MATCH = {"query": "zebra quagga okapi"}


def tagged(tag, path_item):
    return {method: {**operation, "tags": [tag]} for method, operation in path_item.items()}


DOG_ID = {"name": "dogId", "in": "path", "required": True, "schema": {"type": "string"}}
SHELTER = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter", "version": "1.0.0"},
    "paths": {
        "/dogs": {
            **tagged("dogs", read("listDogs", "List the dogs in care", schema="Dog")),
            "post": {
                "operationId": "addDog",
                "summary": "Take in a dog",
                "tags": ["dogs"],
                "requestBody": {"content": {"application/json": {"schema": reference("Dog")}}},
                "responses": {"201": {"description": "Taken in"}},
            },
        },
        "/dogs/{dogId}": {
            "parameters": [DOG_ID],
            **tagged("dogs", read("readDog", "Read one dog by its microchip", schema="Dog")),
        },
        "/kennels": tagged("kennels", read("listKennels", "List kennels with free places")),
        "/intakes": tagged("kennels", read("fileIntake", "File an intake record", schema="Record")),
        "/reports": read("readReport", "Read the yearly report", words=4500),
        **{f"/rooms/r{number}": tagged("rooms", read(f"bookRoom{number}", "Book a room")) for number in range(11)},
    },
    "components": {
        "schemas": {
            "Dog": {"type": "object", "properties": {"name": {"type": "string"}, "owner": reference("Owner")}},
            "Owner": {"type": "object", "properties": {"email": {"type": "string"}}},
            "Record": {"type": "string", "description": hello(5000)},
        }
    },
}
WEBHOOKS_ONLY = {
    "openapi": "3.1.0",
    "info": {"title": "Pet events", "version": "1.0.0"},
    "webhooks": {"newPet": {"post": {"responses": {"200": {"description": "Received."}}}}},
}


def list_operation_ids(document):
    """The pointer of every operation of the document, the longest first."""
    ids = [
        find_pointer(path, method)
        for path, item in document["paths"].items()
        for method in item
        if method not in ("parameters", "servers", "summary", "description")
    ]
    return sorted(ids, key=len, reverse=True)


SHELTER_IDS = list_operation_ids(SHELTER)


def leave_out_ids(line, ids):
    """The line without the ids it holds and with its spaces closed up; a line that holds none is left as it is."""
    held = [unit_id for unit_id in ids if unit_id in line]
    for unit_id in held:
        line = line.replace(unit_id, "")
    return " ".join(line.split()) if held else line


def read_answer(answer, original, ids, unit_id=None):
    """A tool answer read against the experiment tool's answer to the same call (spec Behaviour 1).

    Every stub and render header carries the unit's id, and where on the line is not fixed. So each line is compared
    with the experiment's line with the ids left out of both, each line must still hold every id the experiment's line
    held, and a get answer's header must hold the id asked for. A list of two or more items in a render carries a
    `# N items` comment (spec Behaviour 5), which is left out of the answer before it is read. The second element of
    the pair is compared as it is.
    """
    text, is_error = tuple(answer)
    original_text, _original_is_error = original
    lines = leave_out_list_lengths(text).split("\n")
    original_lines = original_text.split("\n")
    return (
        [leave_out_ids(line, ids) for line in lines],
        [
            {held for held in ids if held in original_line} <= {held for held in ids if held in line}
            for line, original_line in zip(lines, original_lines)
        ],
        unit_id is None or unit_id in lines[0],
        is_error,
    )


def expect_answer(original, ids):
    """What read_answer gives for an answer that is the experiment's with each line's id where the product puts it."""
    original_text, original_is_error = original
    original_lines = original_text.split("\n")
    return (
        [leave_out_ids(line, ids) for line in original_lines],
        [True] * len(original_lines),
        True,
        original_is_error,
    )


@pytest.fixture(scope="module")
def answer_originally(build_original_graph, make_hash_embedder, tmp_path_factory):
    """Build the experiment's index of a document and return a function that answers a call as (text, is_error)."""

    def index(document):
        cache = FileEmbeddingCache(tmp_path_factory.mktemp("p3-cache"))
        original = OperationIndex(build_original_graph(document), Embeddings(make_hash_embedder(), cache))

        def answer(name, arguments):
            # The last argument builds the list of the experiment's retriever tool, which is not one of the four.
            return tuple(answer_call(ToolCall(id="call-1", name=name, arguments=arguments), EXPLICIT, original, str))

        return answer

    return index


@pytest.fixture(scope="module")
def original_shelter(answer_originally):
    return answer_originally(SHELTER)


@pytest.fixture(scope="module")
def shelter(make_hash_embedder):
    return OpenAPI30Retriever(json.dumps(SHELTER), embedder=make_hash_embedder())


@pytest.fixture(scope="module")
def events():
    return OpenAPI31Retriever(json.dumps(WEBHOOKS_ONLY))


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("find_operations", {"query": "dogs in care"}, id="find"),
        pytest.param("find_operations", {"query": "dogs in care", "method": "POST"}, id="find-by-method"),
        pytest.param("find_operations", {"query": "dogs in care", "tag": "kennels"}, id="find-by-tag"),
        pytest.param(
            "find_operations", {"query": "dogs in care", "method": "GET", "tag": "dogs"}, id="find-by-method-and-tag"
        ),
        pytest.param(
            "find_operations", {"query": "dogs in care", "method": "POST", "tag": "rooms"}, id="find-filtered-to-none"
        ),
        pytest.param("search_text", {"query": "microchip"}, id="search-one-match"),
        pytest.param("search_text", {"query": "book a room"}, id="search-more-than-ten-matches"),
        pytest.param("search_text", {"query": "bookRoom7"}, id="search-an-identifier"),
        pytest.param("search_text", NO_MATCH, id="search-no-match"),
        pytest.param("get_operation", {"id": find_pointer("/dogs/{dogId}")}, id="get-with-references-inlined"),
        pytest.param("get_operation", {"id": find_pointer("/intakes")}, id="get-with-a-reference-left-as-a-stub"),
        pytest.param("expand_ref", {"pointer": DOG}, id="expand"),
    ],
)
def test_measured_tool_answers_as_the_experiment_tool(shelter, original_shelter, name, arguments):
    text = json.dumps(arguments)
    answer = shelter.call_tool(name, text, measured=True, schema=False)
    original = original_shelter(name, text)
    asked = arguments["id"] if name == "get_operation" else None
    assert read_answer(answer, original, SHELTER_IDS, asked) == expect_answer(original, SHELTER_IDS)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("get_operation", '{"id": ', id="unparseable"),
        pytest.param("get_operation", "", id="empty-text"),
        pytest.param("get_operation", f'["{find_pointer("/dogs")}"]', id="array-for-object"),
        pytest.param("get_operation", '{"id": 5}', id="number-for-string"),
        pytest.param("get_operation", "{}", id="id-missing"),
    ],
)
def test_measured_tool_error_is_the_experiment_error(shelter, original_shelter, name, arguments):
    answer = shelter.call_tool(name, arguments, measured=True, schema=False)
    assert (tuple(answer), answer.is_error) == (original_shelter(name, arguments), True)


@pytest.mark.parametrize(
    "pointer",
    [
        pytest.param("/components/schemas/Nowhere", id="pointer-to-nothing"),
        pytest.param(find_pointer("/dogs"), id="pointer-no-reference-names"),
    ],
)
def test_measured_tool_error_is_the_experiment_error_and_a_miss_lists_the_ids_the_text_search_lists(
    shelter, original_shelter, pointer
):
    # Spec item 10: a miss "returns an error that lists the nearest ids: the ids of the units the product's text search
    # returns for the string sent, as many as that search lists". The experiment's words come first.
    arguments = json.dumps({"pointer": pointer})
    answer = shelter.call_tool("expand_ref", arguments, measured=True, schema=False)
    original, _ = original_shelter("expand_ref", arguments)
    hint = answer.text.removeprefix(original)
    # No id of SHELTER is part of another, so an id is listed when its text is in the answer.
    searched, _ = shelter.call_tool("search_text", {"query": pointer})
    listed = [unit_id for unit_id in SHELTER_IDS if unit_id in searched]
    assert (answer.text.startswith(original), answer.is_error) == (True, True)
    assert [unit_id for unit_id in SHELTER_IDS if unit_id in hint] == listed


@pytest.mark.parametrize("unknown", ["/paths/~1nowhere/get", "listDogs", "GET /dogs"])
def test_unknown_id_gets_the_experiment_error_and_an_id_that_works(shelter, original_shelter, unknown):
    arguments = json.dumps({"id": unknown})
    text, is_error = shelter.call_tool("get_operation", arguments)
    original, _ = original_shelter("get_operation", arguments)
    hint = text.removeprefix(original)
    # A miss lists the ids the text search returns for the string sent, as many as it lists (spec item 10). No id of
    # SHELTER is part of another, so an id is listed when its text is in the answer.
    searched, _ = shelter.call_tool("search_text", {"query": unknown})
    listed = [unit_id for unit_id in SHELTER_IDS if unit_id in searched]
    assert (text.startswith(original), is_error, "find_operations" in hint) == (True, True, True)
    assert [unit_id for unit_id in SHELTER_IDS if unit_id in hint] == listed
    assert [unit_id for unit_id in listed if shelter.call_tool("get_operation", {"id": unit_id}).is_error] == []


def test_unknown_id_in_a_document_without_operations_names_no_example(events):
    # "newPet" is no pointer, so it is a miss: an error listing the ids the text search returns for it, not one example
    # id (spec item 10). The one unit id the document could list is its webhook's pointer.
    webhook = "/webhooks/newPet/post"
    text, is_error = events.call_tool("get_operation", {"id": "newPet"})
    searched, _ = events.call_tool("search_text", {"query": "newPet"})
    assert ("such as" in text, webhook in text, is_error) == (False, webhook in searched, True)


PET_2 = {"description": "A pet.", "schema": {"$ref": "#/definitions/Pet"}}
PET_3 = {"description": "A pet.", "content": {"application/json": {"schema": reference("Pet")}}}


@pytest.mark.parametrize(
    ("version", "retriever_class", "response"),
    [
        pytest.param("2.0", Swagger20Retriever, PET_2, id="swagger-2.0"),
        pytest.param("3.1", OpenAPI31Retriever, PET_3, id="oas-3.1"),
    ],
)
def test_get_operation_answers_as_the_experiment_tool_in_every_version(
    change_document, answer_originally, hash_embedder, version, retriever_class, response
):
    document = change_document(version, {("paths", "/pets", "get", "responses"): {"200": response}})
    arguments = json.dumps({"id": find_pointer("/pets")})
    answer = retriever_class(json.dumps(document), embedder=hash_embedder).call_tool("get_operation", arguments)
    original = answer_originally(document)("get_operation", arguments)
    ids = list_operation_ids(document)
    assert read_answer(answer, original, ids, find_pointer("/pets")) == expect_answer(original, ids)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("find_operations", {"query": "book a room", "tag": "rooms"}, id="find"),
        pytest.param("search_text", {"query": "book a room"}, id="search"),
    ],
)
def test_measured_search_lists_at_most_ten_operations(shelter, name, arguments):
    text, _ = shelter.call_tool(name, arguments)
    assert sum("/rooms/r" in line for line in text.splitlines()) == 10


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("get_operation", {"id": find_pointer("/reports")}, id="operation"),
        pytest.param("expand_ref", {"pointer": RECORD}, id="component"),
    ],
)
def test_measured_tool_keeps_to_the_cap_the_experiment_passed(shelter, name, arguments):
    text, is_error = shelter.call_tool(name, arguments)
    assert (count(text) <= 4000, hello(1000) in text, is_error) == (True, True, False)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("find_operations", {"query": "new pet"}, id="find"),
        pytest.param("find_operations", {"query": "new pet", "method": "POST"}, id="find-by-method"),
        pytest.param("search_text", {"query": "received"}, id="search"),
    ],
)
def test_document_without_operations_is_answered_without_an_error(events, name, arguments):
    text, is_error = events.call_tool(name, arguments)
    assert ("newPet" in text, is_error) == (False, False)


def test_search_text_without_operations_answers_as_for_no_match(events, original_shelter):
    answer = events.call_tool("search_text", NO_MATCH)
    assert tuple(answer) == original_shelter("search_text", json.dumps(NO_MATCH))
