"""get returns any node as a result, and expand returns it 4,000 tokens at a time.

Crate references Box, Box references Tag and Tag references Maker; the last three hold 3,000 tokens of text each, so one
of them fits under 4,000 and two do not. Kit, Part and Bolt are a chain that fits whole. A text of n words of "hello" is n
o200k_base tokens.
"""

import json

import pytest
import tiktoken

from jsonrag.openapi_retrievers import OpenAPI30Retriever

O200K_BASE = tiktoken.get_encoding("o200k_base")
HELLO_3000 = " ".join(["hello"] * 3000)


def linked(name, target, **keys):
    """An object schema with one property that references the component named."""
    return {"type": "object", **keys, "properties": {name: {"$ref": f"#/components/schemas/{target}"}}}


SHELF_ID = {"name": "shelfId", "in": "path", "required": True, "schema": {"type": "string"}}
CREATE = {
    "operationId": "addCrate",
    "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Kit"}}}},
    "responses": {"201": {"description": "Added"}},
}
BOLT = {"type": "string", "description": "A galvanised bolt"}
WAREHOUSE = {
    "openapi": "3.0.3",
    "info": {"title": "Warehouse", "version": "1.0.0"},
    "paths": {
        "/shelves/{shelfId}": {
            "servers": [{"url": "https://eu.warehouse.example"}],
            "parameters": [SHELF_ID],
            "post": CREATE,
        }
    },
    "components": {
        "schemas": {
            "Kit": linked("part", "Part"),
            "Part": linked("bolt", "Bolt"),
            "Bolt": BOLT,
            "Crate": linked("box", "Box"),
            "Box": linked("tag", "Tag", description=HELLO_3000),
            "Tag": linked("maker", "Maker", description=HELLO_3000),
            "Maker": {"type": "string", "description": HELLO_3000},
        }
    },
}

ADD_CRATE = "/paths/~1shelves~1{shelfId}/post"
KIT = "/components/schemas/Kit"
CRATE = "/components/schemas/Crate"


def holding(name, value):
    """An object schema with one property, as linked writes it, once its reference is replaced by value."""
    return {"type": "object", "properties": {name: value}}


WHOLE_KIT = holding("part", holding("bolt", BOLT))
WHOLE_ADD_CRATE = {
    "operationId": "addCrate",
    "parameters": [SHELF_ID],
    "requestBody": {"content": {"application/json": {"schema": WHOLE_KIT}}},
    "responses": {"201": {"description": "Added"}},
}


@pytest.fixture(scope="module")
def warehouse():
    return OpenAPI30Retriever(json.dumps(WAREHOUSE))


@pytest.mark.parametrize(
    ("pointer", "value"),
    [pytest.param(ADD_CRATE, WHOLE_ADD_CRATE, id="operation"), pytest.param(KIT, WHOLE_KIT, id="component-schema")],
)
def test_get_returns_the_node_with_its_references_inlined(warehouse, pointer, value):
    result = warehouse.get(pointer)
    assert (result.pointer, result.value, result.tokens, result.is_pruned, result.closed_references) == (
        pointer,
        value,
        len(O200K_BASE.encode_ordinary(result.text)),
        False,
        (),
    )


def test_operation_text_begins_with_the_method_and_path(warehouse):
    # The header also carries the unit's id, where on the line is not fixed (spec Behaviour 1).
    header = warehouse.get(ADD_CRATE).text.split("\n")[0]
    assert (header.startswith("POST /shelves/{shelfId}"), ADD_CRATE in header) == (True, True)


def test_operation_render_copies_in_the_path_level_parameters_alone(warehouse):
    text = warehouse.get(ADD_CRATE).text
    assert ("shelfId" in text.split("\n", 1)[1], "eu.warehouse.example" in text) == (True, False)


def test_component_text_is_unquoted(warehouse):
    text = warehouse.get(KIT).text
    assert ("A galvanised bolt" in text, "properties" in text, '"properties"' in text) == (True, True, False)


@pytest.mark.parametrize(
    ("method", "arguments"),
    [
        pytest.param("get", (ADD_CRATE,), id="get-operation"),
        pytest.param("get", (KIT,), id="get-component-schema"),
        pytest.param("expand", (KIT,), id="expand"),
        pytest.param("expand", (KIT, 1), id="expand-to-a-depth"),
    ],
)
def test_second_call_returns_the_first_result(warehouse, method, arguments):
    call = getattr(warehouse, method)
    assert call(*arguments) is call(*arguments)


def test_expansion_at_one_depth_is_not_returned_for_another():
    retriever = OpenAPI30Retriever(json.dumps(WAREHOUSE))
    retriever.expand(KIT, 0)
    assert retriever.expand(KIT).value == WHOLE_KIT


@pytest.mark.parametrize(
    ("key", "value"),
    [
        pytest.param("x-none", None, id="null"),
        pytest.param("x-no", False, id="false"),
        pytest.param("x-zero", 0, id="zero"),
        pytest.param("x-text", "", id="empty-string"),
        pytest.param("x-list", [], id="empty-array"),
        pytest.param("x-map", {}, id="empty-object"),
    ],
)
def test_node_that_is_falsy_or_empty_is_returned(change_document, key, value):
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", {("info", key): value})))
    # As JSON text, because 0 equals False in Python.
    assert json.dumps(retriever.get(f"/info/{key}").value) == json.dumps(value)


def test_empty_pointer_names_the_whole_document(change_document):
    document = change_document("3.0", {})
    assert OpenAPI30Retriever(json.dumps(document)).get("").value == document


def test_expand_stops_at_4000_tokens_with_omitted_markers(warehouse):
    result = warehouse.expand(CRATE)
    assert result.value == holding(
        "box",
        {
            "type": "object",
            "description": HELLO_3000,
            "properties": {"tag": {"$omitted": "#/components/schemas/Tag"}},
        },
    )
    assert (result.closed_references, result.tokens <= 4000, result.is_pruned) == (
        ("#/components/schemas/Tag",),
        True,
        False,
    )


def test_expand_on_a_markers_target_continues_the_expansion(warehouse):
    stub = warehouse.expand(CRATE).value["properties"]["box"]["properties"]["tag"]["$omitted"]
    result = warehouse.expand(stub.removeprefix("#"))
    assert (result.value, result.tokens <= 4000) == (
        {
            "type": "object",
            "description": HELLO_3000,
            "properties": {"maker": {"$omitted": "#/components/schemas/Maker"}},
        },
        True,
    )


@pytest.mark.parametrize(
    ("depth", "value"),
    [
        pytest.param(0, holding("part", {"$omitted": "#/components/schemas/Part"}), id="0"),
        pytest.param(1, holding("part", holding("bolt", {"$omitted": "#/components/schemas/Bolt"})), id="1"),
        pytest.param(2, WHOLE_KIT, id="2-reaches-the-end"),
        pytest.param(3, WHOLE_KIT, id="3-past-the-end"),
        pytest.param(None, WHOLE_KIT, id="none"),
    ],
)
def test_depth_bounds_the_references_followed(warehouse, depth, value):
    assert warehouse.expand(KIT, depth=depth).value == value


def test_depth_beyond_the_cap_does_not_lift_it(warehouse):
    result = warehouse.expand(CRATE, depth=3)
    assert (result.closed_references, result.tokens <= 4000) == (("#/components/schemas/Tag",), True)
