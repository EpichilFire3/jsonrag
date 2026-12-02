"""JSONPath and search run over any JSON value in place of the document, as one unit whose pointers are into that value
(core-promotion spec, requirements 24, 53, 60 and 71)."""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.search import find_pointers, search_value
from jsonrag.search_arguments import SearchRefused

ORDERS = {
    "orders": [
        {"buyer": "Ann", "weight": 31, "note": "Leave the parcel outside"},
        {"buyer": "Bob", "weight": 12, "note": "Ring twice"},
        {"buyer": "Cleo", "weight": 40, "note": "A second parcel"},
    ]
}


@pytest.fixture
def pet_value(change_document):
    """The JSON value of a result: the one operation, whose response's reference to Pet is inlined."""
    content = {"application/json": {"schema": {"$ref": "#/components/schemas/Pet"}}}
    changes = {
        ("paths", "/pets", "get", "responses"): {"200": {"description": "Every pet.", "content": content}},
        ("components", "schemas", "Pet"): {"properties": {"nickname": {"type": "string"}}},
    }
    return OpenAPI30Retriever(json.dumps(change_document("3.0", changes))).get("/paths/~1pets/get").value


NICKNAME = "/responses/200/content/application~1json/schema/properties/nickname"


def test_jsonpath_runs_over_a_results_value(pet_value):
    assert find_pointers(pet_value, "$.responses..nickname") == [NICKNAME]


def test_search_runs_over_a_results_value(pet_value):
    hits = search_value(pet_value, "nickname")
    assert [(hit.pointer, hit.matches, hit.reached_by) for hit in hits] == [("", (NICKNAME,), None)]


@pytest.mark.parametrize(
    ("arguments", "matches"),
    [
        pytest.param({"keyword": "parcel"}, ["/orders/0/note", "/orders/2/note"], id="keyword"),
        pytest.param({"keyword": "parcel", "scope": "values", "within": "/orders/2"}, ["/orders/2/note"], id="within"),
        pytest.param({"jsonpath": "$.orders[?@.weight > 30].buyer"}, ["/orders/0/buyer", "/orders/2/buyer"], id="path"),
        pytest.param({"filters": [{"key": "buyer", "equals": "Bob"}]}, ["/orders/1/buyer"], id="equals"),
        pytest.param(
            {"filters": [{"key": "weight", "range": {"max": 31}}], "sort": "document", "limit": 1},
            ["/orders/0/weight", "/orders/1/weight"],
            id="range-with-a-sort-and-a-limit",
        ),
    ],
)
def test_supplied_value_is_one_unit(arguments, matches):
    hits = search_value(ORDERS, **arguments)
    assert [(hit.pointer, sorted(hit.matches)) for hit in hits] == [("", matches)]


def test_supplied_value_may_be_a_scalar():
    hits = search_value("Leave the parcel outside", "parcel")
    assert [(hit.matches, hit.value) for hit in hits] == [(("",), "Leave the parcel outside")]


def test_supplied_value_without_a_match_gives_no_hits():
    assert search_value(ORDERS, "submarine") == []


def test_marker_in_a_supplied_value_is_kept_as_data():
    value = {"owner": {"$seen": "#/components/schemas/Owner"}}
    assert [hit.value for hit in search_value(value, "owner", scope="keys")] == [value]


@pytest.mark.parametrize(
    ("arguments", "name"),
    [
        pytest.param({"filters": [{"key": "weight", "datatype": "integer"}]}, "datatype", id="datatype"),
        pytest.param({"keyword": "parcel", "sort": "name"}, "sort", id="sort-by-name"),
        pytest.param({"filters": [{"key": "operationId", "exists": True}]}, "operationId", id="absent-key"),
        pytest.param({"filters": [{"key": "buyer", "equals": "Anne"}]}, "Ann\\b", id="absent-value"),
        pytest.param({"keyword": "parcel", "within": "/orders/3"}, "within", id="within-names-no-node"),
        pytest.param({}, "keyword", id="no-argument"),
        pytest.param({"keyword": "--"}, "keyword", id="keyword-without-words"),
        pytest.param({"keyword": "parcel", "limit": 0}, "limit", id="limit-0"),
    ],
)
def test_search_a_supplied_value_cannot_honour_is_refused(arguments, name):
    with pytest.raises(SearchRefused, match=name):
        search_value(ORDERS, **arguments)
