"""Criterion 3 over enum values that are not strings (.spec/p1-retrieval-build.md, Behaviour 7; ticket
criterion 3, as the first ship review settled it): an operation may hold integer, float and boolean enum
values. A query naming such a value as text (3, 2.5, true, false) extracts a constraint whose value keeps
the held type: the int 3, not "3"; True, not "true". The filter then admits the operation holding it. The
shared constraint definition is type-strict (orchestrator ruling R11c), so a constraint of the wrong
type would admit nothing and the query would rerun. True is not 1, so naming true does not admit the
operation holding the integer 1, and naming 1 does not admit the one holding true.

Extracted constraints are read as (type, value) pairs. Their keys are not read, as in
test_rule_filter_extraction.py. Matching ignores case and takes whole tokens only (R20c). The float is
compared approximately; 2.5 is the held value passed through, so any tolerance holds it.

The kennel document has four operations and no tag. Each holds one kind of enum:

    GET    /kennels   enum size: 1, 3     (integers)
    POST   /kennels   enum nights: 2.5    (a float)
    GET    /heaters   enum heated: true   (a boolean)
    DELETE /heaters   enum force: false   (a boolean)

Hits, by index: 0 GET /kennels, 1 POST /kennels, 2 GET /heaters, 3 DELETE /heaters, 4 the leaf
/info/title (no operation, so never excluded).
"""

import pytest

KENNEL = "kennel.json"
KENNEL_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel", "version": "1.0.0"},
    "paths": {
        "/kennels": {
            "get": {
                "operationId": "listKennels",
                "parameters": [{"name": "size", "in": "query", "schema": {"type": "integer", "enum": [1, 3]}}],
                "responses": {"200": {"description": "The kennels"}},
            },
            "post": {
                "operationId": "bookKennel",
                "parameters": [{"name": "nights", "in": "query", "schema": {"type": "number", "enum": [2.5]}}],
                "responses": {"201": {"description": "Booked"}},
            },
        },
        "/heaters": {
            "get": {
                "operationId": "listHeaters",
                "parameters": [{"name": "heated", "in": "query", "schema": {"type": "boolean", "enum": [True]}}],
                "responses": {"200": {"description": "The heaters"}},
            },
            "delete": {
                "operationId": "removeHeaters",
                "parameters": [{"name": "force", "in": "query", "schema": {"type": "boolean", "enum": [False]}}],
                "responses": {"204": {"description": "Removed"}},
            },
        },
    },
}
KENNEL_HITS = [
    (KENNEL, ("/paths/~1kennels/get",)),
    (KENNEL, ("/paths/~1kennels/post",)),
    (KENNEL, ("/paths/~1heaters/get",)),
    (KENNEL, ("/paths/~1heaters/delete",)),
    (KENNEL, ("/info/title",)),
]


@pytest.fixture
def kennel_filter(build_filter):
    """The filter over the kennel document and KENNEL_HITS."""
    return build_filter({KENNEL: KENNEL_DOCUMENT}, KENNEL_HITS)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("kennels of size 3", [(int, 3)], id="integer-3"),
        pytest.param("kennels of size 1", [(int, 1)], id="integer-1-beside-boolean-true"),
        pytest.param("book 2.5 nights", [(float, pytest.approx(2.5))], id="float-2-5"),
        pytest.param("heated is true", [(bool, True)], id="boolean-true"),
        pytest.param("force is false", [(bool, False)], id="boolean-false"),
        pytest.param("heated is TRUE", [(bool, True)], id="boolean-named-in-upper-case"),
    ],
)
def test_query_naming_a_non_string_enum_value_extracts_it_with_its_held_type(kennel_filter, query, expected):
    selection = kennel_filter.select(query)
    assert [(type(constraint.value), constraint.value) for constraint in selection.extracted] == expected


@pytest.mark.parametrize(
    "query",
    [
        pytest.param("kennels of size 4", id="number-that-is-no-enum-value"),
        pytest.param("the 3rd kennel", id="held-number-inside-a-longer-word"),
    ],
)
def test_number_that_is_no_enum_value_of_the_index_extracts_nothing(kennel_filter, query):
    assert list(kennel_filter.select(query).extracted) == []


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("kennels of size 3", [0, 4], id="integer"),
        pytest.param("book 2.5 nights", [1, 4], id="float"),
        pytest.param("force is false", [3, 4], id="false"),
        pytest.param("heated is true", [2, 4], id="true-admits-the-boolean-not-the-integer-1"),
        pytest.param("kennels of size 1", [0, 4], id="integer-1-admits-the-integer-not-the-boolean-true"),
    ],
)
def test_non_string_enum_value_leaves_only_segments_of_operations_holding_it(kennel_filter, query, expected):
    assert sorted(kennel_filter.select(query).candidates) == expected
