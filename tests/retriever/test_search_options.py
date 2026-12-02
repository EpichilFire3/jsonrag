"""Search options and list_values say what a document offers direct search (core-promotion spec, requirements 23, 25, 40,
50, 57, 63 and 66)."""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.search_arguments import SearchRefused

DONE = {"200": {"description": "Done"}}
OFFICE = {
    "openapi": "3.0.3",
    "info": {"title": "Office", "version": "1.0.0"},
    "paths": {
        "/people": {
            "get": {"operationId": "readPeople", "tags": ["people"], "deprecated": True, "responses": DONE},
            "post": {"operationId": "addPerson", "tags": ["people"], "responses": DONE},
        },
        "/bills": {"get": {"operationId": "readBills", "tags": ["billing"], "deprecated": True, "responses": DONE}},
    },
    "components": {
        "schemas": {
            "Person": {
                "required": ["id", "name"],
                "properties": {"id": {"type": "integer", "format": "int64"}, "name": {"type": "string"}},
            },
            "Bill": {
                "required": ["id"],
                "properties": {"id": {"type": "string"}, "tag": {"type": "string", "format": "date"}},
            },
        }
    },
}

# 22 values, v00 to v21, of which the last is there twice.
CODES = [f"v{number:02d}" for number in range(22)] + ["v21"]
STORE = {
    "openapi": "3.0.3",
    "info": {"title": "Store", "version": "1.0.0"},
    "paths": {
        f"/shelf{number}": {"get": {"x-code": code, "responses": DONE}} for number, code in enumerate(CODES, start=1)
    },
}


@pytest.fixture(scope="module")
def office():
    return OpenAPI30Retriever(json.dumps(OFFICE))


@pytest.fixture(scope="module")
def store():
    return OpenAPI30Retriever(json.dumps(STORE))


def test_declared_filter_keys_are_listed_with_their_values_and_counts(office):
    assert office.search_options().declared == {
        "method": {"GET": 2, "POST": 1},
        "tag": {"people": 2, "billing": 1},
    }


@pytest.mark.parametrize(
    ("key", "distinct"),
    [
        pytest.param("operationId", 3, id="each-value-once"),
        pytest.param("deprecated", 1, id="one-value-twice"),
        pytest.param("required", 2, id="array-elements"),
        pytest.param("properties", 0, id="objects-only"),
    ],
)
def test_document_key_is_listed_with_its_number_of_distinct_values(office, key, distinct):
    assert office.search_options().keys[key] == distinct


def test_declared_key_is_not_among_the_document_keys(office):
    # Bill has a property named tag.
    assert {"method", "tag"}.isdisjoint(office.search_options().keys)


def test_datatypes_of_both_vocabularies_are_listed(office):
    # No source names the two vocabularies' keys; the payload one is the one that holds a format.
    metaschema, payload = sorted(office.search_options().datatypes.values(), key=lambda types: "int64" in types)
    assert sorted(payload) == ["date", "int64", "integer", "string"]
    assert ({"array", "boolean", "object", "string"} <= set(metaschema), "date" in metaschema) == (True, False)


def test_the_three_sorts_are_listed(office):
    assert sorted(office.search_options().sorts) == ["document", "name", "relevance"]


def test_omitted_key_is_absent_from_search_options(change_document):
    document = change_document("3.0", {("paths", "/pets", "get", "cache"): {"ttl": 60}})
    keys = OpenAPI30Retriever(json.dumps(document)).search_options().keys
    assert ("responses" in keys, "cache" in keys, "ttl" in keys) == (True, False, False)


@pytest.mark.parametrize(
    ("key", "values"),
    [
        pytest.param("method", (("GET", 2), ("POST", 1)), id="declared-key"),
        pytest.param("required", (("id", 2), ("name", 1)), id="array-elements"),
        pytest.param("deprecated", (("true", 2),), id="boolean"),
    ],
)
def test_values_of_a_key_are_listed_with_their_counts(office, key, values):
    listed = office.list_values(key)
    assert (listed.values, listed.distinct, listed.rest) == (values, len(values), 0)


def test_only_the_20_most_frequent_values_are_listed(store):
    listed = store.list_values("x-code")
    assert (listed.values[0], len(listed.values), listed.distinct, listed.rest) == (("v21", 2), 20, 22, 2)


@pytest.mark.parametrize(
    ("prefix", "values"),
    [
        pytest.param("v2", [("v20", 1), ("v21", 2)], id="two-values"),
        pytest.param("w", [], id="no-value"),
    ],
)
def test_prefix_narrows_the_listed_values(store, prefix, values):
    listed = store.list_values("x-code", prefix=prefix)
    assert (sorted(listed.values), listed.distinct, listed.rest) == (values, len(values), 0)


def test_values_of_an_unknown_key_are_refused_with_the_closest_keys(office):
    with pytest.raises(SearchRefused, match="key") as refusal:
        office.list_values("operationIx")
    assert "operationId" in str(refusal.value)
