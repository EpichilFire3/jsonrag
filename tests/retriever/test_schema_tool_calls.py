"""Calls of the schema tools arrive at the retriever methods of the same names, and a refusal is an answer. The
search_options tool's answer is in test_schema_tool_options.py.

The layout of an answer's text is not fixed, so the tests read the values it holds. The values of `x-kind` have no
digits, so every number in a list_values answer is a count.
"""

import json
import re

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.search_arguments import SearchRefused

DONE = {"200": {"description": "Done"}}
CLOSE_VALUES = ["refund-a", "refund-b", "refund-c", "refund-d", "refund-e"]
REASONS = [*CLOSE_VALUES, "QQQQ", "ZZZZ"]

# 23 values, kind-a to kind-w. kind-a is in all 7 operations, kind-b to kind-t in 2, and kind-u to kind-w in 1.
KINDS = [f"kind-{letter}" for letter in "abcdefghijklmnopqrstuvw"]
KINDS_OF_EACH_PATH = {"/one": KINDS, "/two": KINDS[:20], **{f"/more{number}": KINDS[:1] for number in range(5)}}


def holding(name, target):
    return {"type": "object", "properties": {name: {"$ref": f"#/components/schemas/{target}"}}}


DEPOT = {
    "openapi": "3.0.3",
    "info": {"title": "Depot", "version": "1.0.0"},
    "paths": {
        **{path: {"get": {"x-kind": kinds, "responses": DONE}} for path, kinds in KINDS_OF_EACH_PATH.items()},
        "/parcels": {
            "post": {
                "operationId": "addParcel",
                "tags": REASONS,
                "x-reason": REASONS,
                "description": "Weighs the parcel on arrival",
                "responses": DONE,
            }
        },
    },
    "components": {
        "schemas": {
            "Kit": holding("part", "Part"),
            "Part": holding("bolt", "Bolt"),
            "Bolt": {"type": "string", "description": "A galvanised bolt"},
        }
    },
}
ADD_PARCEL = "/paths/~1parcels/post"
KIT = "/components/schemas/Kit"
MISSING = "/components/schemas/Missing"


@pytest.fixture(scope="module")
def depot():
    return OpenAPI30Retriever(json.dumps(DEPOT))


def list_kinds(text):
    """The `x-kind` values a text names, sorted."""
    return sorted(set(re.findall(r"kind-[a-w]\b", text)))


def test_list_values_answers_the_20_most_frequent_the_total_and_the_rest(depot):
    text, is_error = depot.call_tool("list_values", {"key": "x-kind"})
    assert (list_kinds(text), is_error) == (KINDS[:20], False)
    # kind-a 7 times, the others listed twice, 23 distinct values, and 3 in the rest.
    assert {"7", "2", "23", "3"} <= set(re.findall(r"\d+", text))


def test_list_values_prefix_narrows_the_answer(depot):
    text, _ = depot.call_tool("list_values", {"key": "x-kind", "prefix": "kind-u"})
    assert list_kinds(text) == ["kind-u"]


@pytest.mark.parametrize(
    "key",
    [
        pytest.param("x-reason", id="plain-string"),
        pytest.param("tag", id="inlined-as-an-enum"),
    ],
)
def test_absent_filter_value_is_answered_with_the_five_closest(depot, key):
    text, is_error = depot.call_tool("search", {"filters": [{"key": key, "equals": "refund-x"}]})
    named = [value for value in ["refund-x", *REASONS] if value in text]
    assert (named, is_error) == (["refund-x", *CLOSE_VALUES], True)


@pytest.mark.parametrize(
    ("name", "arguments", "error", "named"),
    [
        pytest.param("get", {"pointer": MISSING}, ValueError, "pointer", id="get-a-missing-node"),
        pytest.param("expand", {"pointer": MISSING}, ValueError, "pointer", id="expand-a-missing-node"),
        pytest.param(
            "list_values", {"key": "operationIx"}, SearchRefused, "operationId", id="values-of-an-unknown-key"
        ),
    ],
)
def test_refusal_is_the_words_of_the_method(depot, name, arguments, error, named):
    with pytest.raises(error, match=named) as refusal:
        getattr(depot, name)(**arguments)
    assert tuple(depot.call_tool(name, arguments, schema=True)) == (str(refusal.value), True)


@pytest.mark.parametrize(
    "bounds",
    [
        pytest.param({}, id="no-bound"),
        pytest.param({"min": True}, id="boolean"),
        pytest.param({"min": 1, "max": "b"}, id="number-and-string"),
    ],
)
def test_range_it_cannot_honour_is_an_error_naming_range(depot, bounds):
    text, is_error = depot.call_tool("search", {"filters": [{"key": "x-kind", "range": bounds}]})
    assert ("range" in text, is_error) == (True, True)


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param({"keyword": "weighs"}, id="dictionary"),
        pytest.param('{"keyword": "weighs"}', id="json-text"),
    ],
)
def test_search_answers_with_the_unit_that_matched(depot, arguments):
    text, is_error = depot.call_tool("search", arguments)
    assert (ADD_PARCEL in text, "Weighs the parcel on arrival" in text, "~1one" in text, is_error) == (
        True,
        True,
        False,
        False,
    )


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param({"keyword": "submarine"}, id="keyword"),
        pytest.param({"filters": [{"key": "x-kind", "range": {"min": "b", "max": "a"}}]}, id="range-reversed"),
    ],
)
def test_search_that_matches_nothing_is_not_an_error(depot, arguments):
    text, is_error = depot.call_tool("search", arguments)
    assert ("/paths/" in text, is_error) == (False, False)


@pytest.mark.parametrize(
    ("name", "arguments", "reaches_the_bolt"),
    [
        pytest.param("get", {"pointer": KIT}, True, id="get"),
        pytest.param("expand", {"pointer": KIT}, True, id="expand"),
        pytest.param("expand", {"pointer": KIT, "depth": 1}, False, id="expand-one-hop"),
        pytest.param("expand", {"pointer": KIT, "depth": 2}, True, id="expand-two-hops"),
    ],
)
def test_get_and_expand_answer_with_the_references_followed(depot, name, arguments, reaches_the_bolt):
    text, is_error = depot.call_tool(name, arguments, schema=True)
    assert ("part" in text, "A galvanised bolt" in text, is_error) == (True, reaches_the_bolt, False)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("get", '{"pointer": ', id="unparseable"),
        pytest.param("get", "", id="empty-text"),
        pytest.param("get", f'["{KIT}"]', id="array-for-object"),
        pytest.param("get", {}, id="pointer-missing"),
        pytest.param("get", {"pointer": 5}, id="number-for-string"),
        pytest.param("expand", {"pointer": KIT, "depth": "two"}, id="string-for-number"),
        pytest.param("expand", {"pointer": KIT, "depth": -1}, id="negative-depth"),
        pytest.param("list_values", {}, id="key-missing"),
        pytest.param("search", {}, id="nothing-to-search-for"),
    ],
)
def test_call_that_cannot_be_read_is_an_error(depot, name, arguments):
    text, is_error = depot.call_tool(name, arguments)
    assert (text.strip() != "", is_error) == (True, True)


@pytest.mark.parametrize(
    ("name", "arguments", "flags"),
    [
        # The preset offers search, aggregate and list_values without the schema flag; search_options it does not.
        pytest.param("search_options", {}, {"schema": False}, id="schema-set-left-out"),
        pytest.param("search_text", {"query": "parcel"}, {"measured": False}, id="measured-set-left-out"),
        pytest.param("drop_parcels", {}, {}, id="unknown-tool"),
    ],
)
def test_tool_of_a_set_left_out_is_an_error_naming_it(depot, name, arguments, flags):
    text, is_error = depot.call_tool(name, arguments, **flags)
    assert (name in text, is_error) == (True, True)
