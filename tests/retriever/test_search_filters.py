"""Direct search by filter: what each filter meets and how arguments combine in a unit (core-promotion spec,
requirements 16, 19, 38, 49, 50, 58, 59, 62, 63 and 69).

RANKS has one operation per value of the key `x-rank`, so the paths of the hits say which values a filter met.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever

DONE = {"200": {"description": "Done"}}
RANKS = {
    "openapi": "3.0.3",
    "info": {"title": "Ranks", "version": "1.0.0"},
    "paths": {
        f"/{name}": {"get": {"x-rank": value, "responses": DONE}}
        for name, value in {
            "twelve": 12,
            "decimal": 10.5,
            "twelve-text": "12",
            "beta": "beta",
            "true": True,
            "one": 1,
            "alphabet": "alphabet",
            "capital": "Zed",
            "null": None,
        }.items()
    },
}

LIMIT = {"name": "limit", "in": "query", "schema": {"type": "string"}}
TRACE = {"name": "trace", "in": "header", "schema": {"type": "string"}}
CLINIC = {
    "openapi": "3.0.3",
    "info": {"title": "Clinic", "version": "1.0.0"},
    "paths": {
        "/visits": {
            "get": {
                "operationId": "readVisits",
                "tags": ["care"],
                "description": "Holds each refund",
                "deprecated": True,
                "parameters": [LIMIT, TRACE],
                "responses": DONE,
            },
            "post": {"operationId": "addVisit", "tags": ["desk"], "description": "Takes a refund", "responses": DONE},
        }
    },
    "components": {
        "schemas": {
            "Patient": {
                "required": ["id", "name"],
                "x-grid": [["north", "south"], ["east"]],
                "properties": {
                    "id": {"type": "string"},
                    "name": {"type": "string"},
                    "customer_id": {"type": "integer", "format": "int64"},
                    "tag": {"type": "string"},
                },
            },
            # Two fields named total: an integer, and a date inside another field.
            "Bill": {
                "properties": {
                    "total": {"type": "integer"},
                    "period": {"properties": {"total": {"type": "string", "format": "date"}}},
                }
            },
        }
    },
}

READ_VISITS = "/paths/~1visits/get"
ADD_VISIT = "/paths/~1visits/post"
PATIENT = "/components/schemas/Patient"
BILL = "/components/schemas/Bill"
CUSTOMER_ID = f"{PATIENT}/properties/customer_id"


@pytest.fixture(scope="module")
def ranks():
    return OpenAPI30Retriever(json.dumps(RANKS))


@pytest.fixture(scope="module")
def clinic():
    return OpenAPI30Retriever(json.dumps(CLINIC))


def list_matches(hits):
    """The unit and the matched pointers of each hit."""
    return [(hit.pointer, sorted(hit.matches)) for hit in hits]


@pytest.mark.parametrize(
    ("condition", "names"),
    [
        pytest.param({"equals": 12}, ["twelve"], id="equals-number"),
        pytest.param({"equals": "12"}, ["twelve", "twelve-text"], id="equals-text-of-a-number"),
        pytest.param({"equals": True}, ["true"], id="equals-true"),
        pytest.param({"equals": "true"}, ["true"], id="equals-text-of-true"),
        pytest.param({"equals": 1}, ["one"], id="equals-one-is-not-true"),
        pytest.param({"in": [10.5, "beta"]}, ["decimal", "beta"], id="in"),
        pytest.param({"range": {"min": 10.5, "max": 12}}, ["twelve", "decimal"], id="range-includes-both-bounds"),
        pytest.param({"range": {"min": 12}}, ["twelve"], id="range-without-an-upper-bound"),
        pytest.param({"range": {"max": 10.5}}, ["decimal", "one"], id="range-without-a-lower-bound"),
        pytest.param(
            {"range": {"min": "Zed", "max": "alphabet"}}, ["alphabet", "capital"], id="range-in-code-point-order"
        ),
        pytest.param({"prefix": "al"}, ["alphabet"], id="prefix"),
        pytest.param(
            {"exists": True},
            ["twelve", "decimal", "twelve-text", "beta", "true", "one", "alphabet", "capital", "null"],
            id="exists",
        ),
        pytest.param(
            {},
            ["twelve", "decimal", "twelve-text", "beta", "true", "one", "alphabet", "capital", "null"],
            id="key-equals",
        ),
    ],
)
def test_value_filter_meets_the_values_it_describes(ranks, condition, names):
    hits = ranks.search(filters=[{"key": "x-rank", **condition}])
    assert list_matches(hits) == [(f"/paths/~1{name}/get", [f"/paths/~1{name}/get/x-rank"]) for name in names]


@pytest.mark.parametrize("value", [pytest.param(True, id="boolean"), pytest.param("true", id="text")])
def test_keyword_and_filter_are_met_by_two_nodes_of_one_operation(clinic, value):
    (hit,) = clinic.search("refund", filters=[{"key": "deprecated", "equals": value}])
    assert (hit.pointer, sorted(hit.matches), hit.value["description"], hit.value["deprecated"]) == (
        READ_VISITS,
        [f"{READ_VISITS}/deprecated", f"{READ_VISITS}/description"],
        "Holds each refund",
        True,
    )


def test_two_filters_are_met_by_two_nodes_of_one_operation(clinic):
    hits = clinic.search(filters=[{"key": "name", "equals": "limit"}, {"key": "in", "equals": "header"}])
    assert list_matches(hits) == [(READ_VISITS, [f"{READ_VISITS}/parameters/0/name", f"{READ_VISITS}/parameters/1/in"])]


@pytest.mark.parametrize(
    ("key", "value", "pointer"),
    [
        pytest.param("required", "id", f"{PATIENT}/required/0", id="array"),
        pytest.param("x-grid", "east", f"{PATIENT}/x-grid/1/0", id="array-inside-an-array"),
    ],
)
def test_array_element_has_the_key_of_the_outermost_array(clinic, key, value, pointer):
    assert list_matches(clinic.search(filters=[{"key": key, "equals": value}])) == [(PATIENT, [pointer])]


@pytest.mark.parametrize(
    "datatypes",
    [
        pytest.param(["integer"], id="type"),
        pytest.param(["int64"], id="format"),
        pytest.param(["integer", "int64"], id="type-and-format"),
    ],
)
def test_payload_datatype_is_held_by_the_field_it_describes(clinic, datatypes):
    hits = clinic.search(filters=[{"key": "customer_id", "datatype": datatype} for datatype in datatypes])
    assert list_matches(hits) == [(PATIENT, [CUSTOMER_ID])]


def test_datatype_without_a_key_is_met_by_any_node_of_it(clinic):
    assert list_matches(clinic.search(filters=[{"datatype": "integer"}])) == [
        (PATIENT, [CUSTOMER_ID]),
        (BILL, [f"{BILL}/properties/total"]),
    ]


def test_metaschema_datatype_is_the_type_the_metaschema_declares(clinic):
    hits = clinic.search(filters=[{"key": "deprecated", "datatype": "boolean"}])
    assert list_matches(hits) == [(READ_VISITS, [f"{READ_VISITS}/deprecated"])]


def test_two_datatypes_on_one_key_are_met_by_one_node(clinic):
    # Bill has a total that is an integer and another that is a date.
    assert clinic.search(filters=[{"key": "total", "datatype": "integer"}, {"key": "total", "datatype": "date"}]) == []


@pytest.mark.parametrize("datatype", ["string", "null"])
def test_each_type_of_a_type_list_is_a_payload_datatype(change_document, datatype):
    pet = {"properties": {"nickname": {"type": ["string", "null"]}}}
    retriever = OpenAPI31Retriever(json.dumps(change_document("3.1", {("components", "schemas", "Pet"): pet})))
    hits = retriever.search(filters=[{"key": "nickname", "datatype": datatype}])
    assert list_matches(hits) == [("/components/schemas/Pet", ["/components/schemas/Pet/properties/nickname"])]


def test_declared_filter_key_wins_over_a_document_key(clinic):
    # Patient has a property named tag.
    assert list_matches(clinic.search(filters=[{"key": "tag", "exists": True}])) == [
        (READ_VISITS, [READ_VISITS]),
        (ADD_VISIT, [ADD_VISIT]),
    ]


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param({"keyword": "submarine"}, id="keyword"),
        pytest.param({"jsonpath": "$.paths['/visits'].delete"}, id="jsonpath"),
        pytest.param({"filters": [{"key": "operationId", "range": {"min": "zzz"}}]}, id="range"),
        pytest.param({"filters": [{"key": "operationId", "range": {"min": "b", "max": "a"}}]}, id="range-reversed"),
        pytest.param({"filters": [{"key": "operationId", "prefix": "zzz"}]}, id="prefix"),
        pytest.param({"filters": [{"key": "operationId", "prefix": "%"}]}, id="prefix-that-is-a-wildcard-elsewhere"),
        pytest.param({"filters": [{"key": "deprecated", "exists": True}], "within": ADD_VISIT}, id="exists"),
        pytest.param(
            {"filters": [{"key": "operationId", "equals": "readVisits"}], "within": ADD_VISIT},
            id="exact-value-outside-within",
        ),
        pytest.param(
            {"filters": [{"key": "deprecated", "equals": True}, {"key": "operationId", "equals": "addVisit"}]},
            id="exact-values-never-in-one-unit",
        ),
    ],
)
def test_valid_search_that_matches_nothing_is_empty(clinic, arguments):
    assert clinic.search(**arguments) == []


def test_dictionary_form_searches_as_the_arguments_do(clinic):
    hits = clinic.search_arguments(
        {
            "keyword": "refund",
            "scope": "values",
            "filters": [{"key": "method", "in": ["GET", "POST"]}],
            "within": "/paths",
            "sort": "document",
            "limit": 1,
        }
    )
    assert list_matches(hits) == [(READ_VISITS, [READ_VISITS, f"{READ_VISITS}/description"])]
