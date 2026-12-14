"""Direct search refuses what it cannot honour, naming the argument and what search options allow. An empty result would
read as "nothing there".

The tests pin no measure of closeness, so DEPOT has five keys and five values one character from the one asked for, and
others that share nothing with it.
"""

import json
import re

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.search_arguments import SearchRefused
from jsonrag.validation import CoercionDiagnostic

CLOSE_VALUES = ["refund-a", "refund-b", "refund-c", "refund-d", "refund-e"]
CLOSE_KEYS = ["x-depot-a", "x-depot-b", "x-depot-c", "x-depot-d", "x-depot-e"]
DEPOT = {
    "openapi": "3.0.3",
    "info": {"title": "Depot", "version": "1.0.0"},
    "paths": {
        "/parcels": {
            "get": {
                "operationId": "readParcels",
                "deprecated": True,
                "parameters": [{"name": "limit", "in": "query", "schema": {"type": "string"}}],
                **dict.fromkeys(CLOSE_KEYS, "some text"),
                "x-kind": [*CLOSE_VALUES, "QQQQ", "ZZZZ"],
                "responses": {"200": {"description": "Done"}},
            }
        }
    },
    "components": {"schemas": {"Parcel": {"properties": {"weight": {"type": "integer"}}}}},
}


@pytest.fixture(scope="module")
def depot():
    return OpenAPI30Retriever(json.dumps(DEPOT))


def list_named(names, refusal):
    """Which of the names a refusal's message holds."""
    return [name for name in names if name in str(refusal.value)]


@pytest.mark.parametrize(
    ("condition", "absent"),
    [
        pytest.param({"equals": "refund-x"}, ["refund-x"], id="equals"),
        pytest.param({"in": ["refund-a", "refund-x", "refund-y"]}, ["refund-x", "refund-y"], id="members-of-in"),
    ],
)
def test_absent_exact_value_is_refused_with_the_five_closest(depot, condition, absent):
    with pytest.raises(SearchRefused, match="filter") as refusal:
        depot.search(filters=[{"key": "x-kind", **condition}])
    assert list_named([*absent, *CLOSE_VALUES, "QQQQ", "ZZZZ"], refusal) == [*absent, *CLOSE_VALUES]


def test_unknown_filter_key_is_refused_with_the_five_closest(depot):
    with pytest.raises(SearchRefused, match="filter") as refusal:
        depot.search(filters=[{"key": "x-depot-q", "exists": True}])
    assert list_named(["x-depot-q", *CLOSE_KEYS, "operationId", "openapi"], refusal) == ["x-depot-q", *CLOSE_KEYS]


@pytest.mark.parametrize(
    ("datatype", "named"),
    [
        pytest.param("integr", ["integr", "integer"], id="misspelled"),
        # A parameter's `in` is one of a closed set of values, which is not a datatype.
        pytest.param("query", ["query"], id="value-of-a-closed-set"),
    ],
)
def test_unknown_datatype_is_refused_with_the_closest(depot, datatype, named):
    with pytest.raises(SearchRefused, match="datatype") as refusal:
        depot.search(filters=[{"datatype": datatype}])
    assert list_named(named, refusal) == named


def test_jsonpath_that_does_not_parse_is_refused_with_its_position(depot):
    with pytest.raises(SearchRefused, match="jsonpath") as refusal:
        depot.search(jsonpath="$.paths[")
    assert re.findall(r"\d+", str(refusal.value)) != []


def write_long_filter(conditions):
    """A path over the one parameter that only the last of its conditions selects."""
    absent = [f"@.name == 'absent{number}'" for number in range(conditions - 1)]
    return f"$.paths..parameters[?{' || '.join([*absent, "@.name == 'limit'"])}]"


@pytest.mark.parametrize("conditions", [10, 200])
def test_jsonpath_filter_with_many_conditions_is_answered(depot, conditions):
    assert depot.find_pointers(write_long_filter(conditions)) == ["/paths/~1parcels/get/parameters/0"]


@pytest.mark.parametrize(
    "path",
    [
        pytest.param(write_long_filter(1000), id="too-many-conditions"),
        pytest.param(f"$.paths[?{'(' * 1000}@.name == 'limit'{')' * 1000}]", id="nested-too-deeply"),
    ],
)
def test_jsonpath_filter_past_the_limit_is_refused_for_its_length_not_its_syntax(depot, path):
    with pytest.raises(SearchRefused, match="too many filter conditions") as refusal:
        depot.search(jsonpath=path)
    assert "does not parse" not in str(refusal.value)


@pytest.mark.parametrize(
    ("arguments", "name"),
    [
        pytest.param({"keyword": "done", "within": "/paths/~1missing"}, "within", id="within-names-no-node"),
        pytest.param({"filters": [{"key": "deprecated"}], "sort": "relevance"}, "sort", id="relevance-no-keyword"),
        pytest.param({}, "keyword", id="no-argument"),
        pytest.param({"within": "/paths", "sort": "name", "limit": 5}, "keyword", id="nothing-to-search-for"),
        pytest.param({"keyword": ""}, "keyword", id="empty-keyword"),
        pytest.param({"keyword": " -- "}, "keyword", id="keyword-without-words"),
        pytest.param({"keyword": "done", "limit": 0}, "limit", id="limit-0"),
        pytest.param({"keyword": "done", "scope": "titles"}, "scope", id="unknown-scope"),
        pytest.param({"keyword": "done", "sort": "size"}, "sort", id="unknown-sort"),
        pytest.param({"filters": [{"key": "x-kind", "range": {}}]}, "range", id="range-without-a-bound"),
        pytest.param({"filters": [{"key": "x-kind", "range": {"min": True}}]}, "range", id="range-with-a-boolean"),
        pytest.param({"filters": [{"key": "x-kind", "range": {"min": 1, "max": "b"}}]}, "range", id="range-mixed"),
        pytest.param({"filters": [{"key": "x-kind", "equals": ["refund-a"]}]}, "equals", id="array-as-a-value"),
        pytest.param({"filters": [{"equals": "refund-a"}]}, "key", id="value-without-a-key"),
    ],
)
def test_search_it_cannot_honour_is_refused_naming_the_argument(depot, arguments, name):
    with pytest.raises(SearchRefused, match=name):
        depot.search(**arguments)


@pytest.mark.parametrize(
    ("arguments", "parts"),
    [
        pytest.param({"keyword": 5}, ["keyword"], id="number-as-a-keyword"),
        pytest.param({"keyword": "done", "colour": "red"}, ["colour"], id="unknown-argument"),
        pytest.param({"keyword": "done", "limit": 0}, ["limit"], id="limit-0"),
        pytest.param({"keyword": "done", "limit": "5"}, ["limit"], id="text-as-a-limit"),
        pytest.param(
            {"filters": [{"key": "deprecated"}, {"key": "x-kind", "prefix": 7}]},
            ["filters", "1", "prefix"],
            id="inside-the-second-filter",
        ),
        pytest.param({}, ["keyword"], id="no-argument"),
    ],
)
def test_dictionary_failing_its_schema_is_refused_naming_the_path(depot, arguments, parts):
    with pytest.raises(SearchRefused) as refusal:
        depot.search_arguments(arguments)
    assert list_named(parts, refusal) == parts


def test_absent_value_in_the_dictionary_form_lists_the_closest(depot):
    # GET as a whole word is the value that occurs, not the one asked for.
    with pytest.raises(SearchRefused, match=r"\bGET\b"):
        depot.search_arguments({"filters": [{"key": "method", "equals": "GETT"}]})


def test_within_at_an_omitted_key_quotes_its_diagnostic(change_document):
    document = change_document("3.0", {("paths", "/pets", "get", "cache"): {"ttl": 60}})
    retriever = OpenAPI30Retriever(json.dumps(document))
    (omission,) = [entry.message for entry in retriever.diagnostics if isinstance(entry, CoercionDiagnostic)]
    with pytest.raises(SearchRefused, match="within") as refusal:
        retriever.search("pets", within="/paths/~1pets/get/cache")
    assert omission in str(refusal.value)
