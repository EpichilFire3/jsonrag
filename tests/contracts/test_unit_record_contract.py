"""The unit record contract: an id that is the document URI plus an RFC 6901 JSON Pointer, a
separate display name, filterable, text and other values keyed by path relative to the unit root,
inherited values keyed by (source unit id, relative path) with their leaf class, outgoing edges, a
size in tokens and a nullable source position, and no embedded text and no breadcrumb
(.spec/p1-harness-core.md, requirements 4 and 5)."""

import json

import pytest
from pydantic import ValidationError

from jsonrag.contracts import UnitRecord

PATH_ITEM = "file:///corpus/openapi/petstore.json#/paths/~1pets"

VALID_INHERITED = {"source": PATH_ITEM, "path": "/parameters/0/name", "leaf_class": "V", "value": "limit"}


def _load(record):
    """Read a unit record the way an artifact is read: from its JSON text."""
    return UnitRecord.model_validate_json(json.dumps(record))


def collect_refused_fields(refusal):
    """The top-level fields a refusal names."""
    return {error["loc"][0] for error in refusal.value.errors()}


@pytest.mark.parametrize(
    "unit_id",
    [
        pytest.param("file:///corpus/openapi/petstore.json#", id="document-root"),
        pytest.param(
            "file:///corpus/postman/acme.postman_collection.json#/item/0/item/0/item/0",
            id="postman-request-three-folders-deep",
        ),
        pytest.param(
            "file:///corpus/openapi/adyen-bin-lookup.json#/paths/~1createTestCardRanges/post",
            id="escaped-slash",
        ),
        pytest.param("file:///corpus/openapi/petstore.json#/components/schemas/a~0b", id="escaped-tilde"),
        pytest.param("file:///corpus/openapi/petstore.json#/paths/", id="empty-reference-token"),
        pytest.param("https://specs.example.test/petstore.json#/paths", id="https-uri"),
    ],
)
def test_unit_record_accepts_an_id_made_of_document_uri_and_json_pointer(unit_id, contract_payloads):
    record = _load({**contract_payloads[UnitRecord], "id": unit_id})
    assert record.id == unit_id


@pytest.mark.parametrize(
    "unit_id",
    [
        pytest.param("POST /createTestCardRanges", id="display-name"),
        pytest.param("#/paths/~1pets/get", id="pointer-without-document-uri"),
        pytest.param("file:///corpus/openapi/petstore.json#paths/~1pets/get", id="pointer-without-leading-slash"),
        pytest.param("file:///corpus/openapi/petstore.json#/components/schemas/a~2b", id="unknown-escape"),
        pytest.param("file:///corpus/openapi/petstore.json#/components/schemas/a~", id="dangling-tilde"),
        pytest.param("", id="empty"),
    ],
)
def test_unit_record_refuses_an_id_that_is_not_document_uri_and_json_pointer(unit_id, contract_payloads):
    with pytest.raises(ValidationError) as refusal:
        _load({**contract_payloads[UnitRecord], "id": unit_id})
    assert [error["loc"] for error in refusal.value.errors()] == [("id",)]


def test_unit_record_refuses_a_record_without_an_id(contract_payloads):
    record = dict(contract_payloads[UnitRecord])
    del record["id"]
    with pytest.raises(ValidationError) as refusal:
        _load(record)
    assert [(error["type"], error["loc"]) for error in refusal.value.errors()] == [("missing", ("id",))]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("parent", "folder:Payments", id="parent-is-a-display-name"),
        pytest.param("children", [f"{PATH_ITEM}/get", "GET /pets"], id="child-is-a-display-name"),
    ],
)
def test_unit_record_refuses_relatives_that_are_not_unit_ids(field, value, contract_payloads):
    with pytest.raises(ValidationError) as refusal:
        _load({**contract_payloads[UnitRecord], field: value})
    assert collect_refused_fields(refusal) == {field}


def test_unit_record_keeps_its_display_name_apart_from_its_id(contract_payloads):
    record = _load(
        {
            **contract_payloads[UnitRecord],
            "id": "file:///corpus/openapi/adyen-bin-lookup.json#/paths/~1createTestCardRanges/post",
            "display_name": "POST /createTestCardRanges",
        }
    )
    assert (record.id, record.display_name) == (
        "file:///corpus/openapi/adyen-bin-lookup.json#/paths/~1createTestCardRanges/post",
        "POST /createTestCardRanges",
    )


@pytest.mark.parametrize(
    "display_name",
    [
        pytest.param("schema:Card", id="schema-card"),
        pytest.param("POST {{baseUrl}}/cancels", id="unresolved-postman-variable"),
        pytest.param("folder:Remboursements été", id="nfc-accents"),
        pytest.param("folder:café", id="nfd-accent"),
        pytest.param("GET /商品/{id}", id="cjk"),
        pytest.param("folder:مدفوعات", id="right-to-left"),
        pytest.param("folder:\U0001F469‍\U0001F4BB team", id="emoji-with-joiner"),
        pytest.param("folder:Pay​ments", id="zero-width-space"),
        pytest.param("  GET /pets  ", id="leading-and-trailing-spaces"),
        pytest.param("GET /pets?name=<b>'; DROP TABLE units; -- %s", id="interpolation-payloads"),
        pytest.param("null", id="literal-null"),
    ],
)
def test_unit_record_stores_any_display_name_as_data(display_name, contract_payloads):
    record = _load({**contract_payloads[UnitRecord], "display_name": display_name})
    assert record.display_name == display_name


def test_unit_record_serialises_exactly_its_specified_fields(contract_payloads):
    record = _load(contract_payloads[UnitRecord])
    assert set(json.loads(record.model_dump_json())) == {
        "schema_version",
        "id",
        "type",
        "display_name",
        "version",
        "parent",
        "children",
        "filterable",
        "text",
        "other",
        "inherited",
        "edges",
        "size",
        "position",
    }


@pytest.mark.parametrize("values", ["filterable", "text", "other"])
@pytest.mark.parametrize(
    "key",
    [
        pytest.param("method", id="bare-name"),
        pytest.param("request.method", id="dotted-path"),
        pytest.param("/request/~2method", id="unknown-escape"),
    ],
)
def test_unit_record_refuses_a_value_key_that_is_not_a_json_pointer(values, key, contract_payloads):
    with pytest.raises(ValidationError) as refusal:
        _load({**contract_payloads[UnitRecord], values: {key: "POST"}})
    assert collect_refused_fields(refusal) == {values}


@pytest.mark.parametrize(
    "leaf",
    [
        pytest.param("", id="empty-string"),
        pytest.param(" ", id="one-space"),
        pytest.param("null", id="string-null"),
        pytest.param("true", id="string-true"),
        pytest.param("0", id="string-zero"),
        pytest.param(0, id="zero"),
        pytest.param(-1, id="minus-one"),
        pytest.param(9007199254740993, id="two-to-the-53-plus-one"),
        pytest.param(1.5, id="decimal"),
        pytest.param(True, id="true"),
        pytest.param(False, id="false"),
        pytest.param(None, id="null"),
        pytest.param([], id="empty-array-like-security"),
        pytest.param({}, id="empty-object"),
        pytest.param('line one\nline two\r\n\ttabbed "quoted" \\ backslash', id="control-characters"),
        pytest.param("café", id="nfc-accent"),
        pytest.param("café", id="nfd-accent"),
        pytest.param("商品 \U0001F469‍\U0001F4BB", id="cjk-and-emoji"),
        pytest.param("<script>alert(1)</script>'; DROP TABLE units; -- %s {0}", id="interpolation-payloads"),
        pytest.param("nul\u0000byte", id="null-byte"),
    ],
)
def test_unit_record_keeps_every_leaf_value_unchanged(leaf, contract_payloads):
    record = _load({**contract_payloads[UnitRecord], "other": {"/x-leaf": leaf}})
    assert json.loads(record.model_dump_json())["other"] == {"/x-leaf": leaf}


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(["oauth2"], id="array-holding-a-string"),
        pytest.param({"type": "bearer"}, id="object-holding-a-key"),
        pytest.param([[]], id="array-holding-an-empty-array"),
    ],
)
def test_unit_record_refuses_a_non_empty_container_as_a_leaf(value, contract_payloads):
    with pytest.raises(ValidationError) as refusal:
        _load({**contract_payloads[UnitRecord], "other": {"/security": value}})
    assert collect_refused_fields(refusal) == {"other"}


def test_unit_record_holds_a_path_item_parameter_as_an_inherited_value_keyed_by_source_and_path(
    contract_payloads,
):
    record = _load({**contract_payloads[UnitRecord], "inherited": [VALID_INHERITED]})
    assert json.loads(record.model_dump_json())["inherited"] == [
        {"source": PATH_ITEM, "path": "/parameters/0/name", "leaf_class": "V", "value": "limit"}
    ]


@pytest.mark.parametrize(
    "inherited",
    [
        pytest.param({**VALID_INHERITED, "source": "folder:Payments"}, id="source-is-a-display-name"),
        pytest.param({**VALID_INHERITED, "source": "#/paths/~1pets"}, id="source-without-document-uri"),
        pytest.param({**VALID_INHERITED, "path": "parameters/0/name"}, id="path-not-a-pointer"),
        pytest.param({**VALID_INHERITED, "leaf_class": "v"}, id="leaf-class-in-lower-case"),
        pytest.param({**VALID_INHERITED, "leaf_class": "X"}, id="leaf-class-that-does-not-exist"),
        pytest.param(
            {"source": PATH_ITEM, "path": "/parameters/0/name", "value": "limit"},
            id="leaf-class-missing",
        ),
        pytest.param({**VALID_INHERITED, "value": ["limit"]}, id="value-not-a-leaf"),
    ],
)
def test_unit_record_refuses_a_malformed_inherited_value(inherited, contract_payloads):
    with pytest.raises(ValidationError) as refusal:
        _load({**contract_payloads[UnitRecord], "inherited": [inherited]})
    assert collect_refused_fields(refusal) == {"inherited"}


@pytest.mark.parametrize(
    "position",
    [
        pytest.param(None, id="no-source-position"),
        pytest.param({"line": 12, "column": 7}, id="line-and-column"),
    ],
)
def test_unit_record_keeps_a_nullable_source_position(position, contract_payloads):
    record = _load({**contract_payloads[UnitRecord], "position": position})
    assert json.loads(record.model_dump_json())["position"] == position


@pytest.mark.parametrize(
    "size",
    [
        pytest.param("many", id="word"),
        pytest.param(12.5, id="fractional"),
    ],
)
def test_unit_record_refuses_a_size_that_is_not_a_token_count(size, contract_payloads):
    with pytest.raises(ValidationError) as refusal:
        _load({**contract_payloads[UnitRecord], "size": size})
    assert collect_refused_fields(refusal) == {"size"}
