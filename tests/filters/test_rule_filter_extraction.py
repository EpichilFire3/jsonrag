"""The rule tier extracts a filter from the query text: HTTP method words, tag names, enum values present
in the index and path fragments (.spec/p1-retrieval-build.md, Behaviour 7; ticket criteria 1, 3 and 8).
The query's record, a p1_retrieval.filters.Selection, says what was extracted (ticket, What to build).

The scope is the pets document and its nine segments (conftest.py). Every query below was checked by
hand against that document: its other words are no method, tag, enum value or path of it.

An extracted constraint is read by its value alone, in lower case (extracted_values in conftest.py): the
spec names the method, tag or enum value an extracted filter holds, but neither the key a constraint
files it under nor the case of a method. A constraint under a wrong key still fails the candidate tests,
because it admits no operation.

Matching ignores case and takes whole words only, so a value inside a longer word is not named; and
extraction names only values some operation of the scope holds, so a method no operation has, a tag only
the root declares and an enum value only a component schema holds are not extracted (orchestrator
ruling R20b and R20c). A path fragment matches whole path segments, so "/pet" is no fragment of "/pets"
(R11c).
"""

import pytest

EVERY_SEGMENT = [0, 1, 2, 3, 4, 5, 6, 7, 8]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("which operations answer a GET request", ["get"], id="get"),
        pytest.param("which operations answer a POST request", ["post"], id="post"),
        pytest.param("which operations answer a DELETE request", ["delete"], id="delete"),
        pytest.param("which operations answer a get request", ["get"], id="method-word-in-lower-case"),
        pytest.param("which operations\tanswer a\nGET request", ["get"], id="method-word-between-tab-and-newline"),
        pytest.param("answer a GET, please", ["get"], id="method-word-before-a-comma"),
    ],
)
def test_query_naming_an_http_method_extracts_that_method(segment_filter, extracted_values, query, expected):
    assert extracted_values(segment_filter.select(query)) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("anything about pets", ["pets"], id="tag-of-four-operations"),
        pytest.param("anything about the store", ["store"], id="tag-of-two-operations"),
    ],
)
def test_query_naming_a_tag_of_the_index_extracts_it(segment_filter, extracted_values, query, expected):
    assert extracted_values(segment_filter.select(query)) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("which ones are sold", ["sold"], id="enum-of-an-operation-parameter"),
        pytest.param("which ones are available", ["available"], id="first-value-of-the-enum"),
        pytest.param("which ones are approved", ["approved"], id="enum-of-another-operation"),
        pytest.param("orders for the emea region", ["emea"], id="enum-of-an-inherited-path-level-parameter"),
        pytest.param("which ones are SOLD", ["sold"], id="enum-value-in-upper-case"),
    ],
)
def test_query_naming_an_enum_value_of_the_index_extracts_it(segment_filter, extracted_values, query, expected):
    assert extracted_values(segment_filter.select(query)) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("which ones are sold or expired", ["sold"], id="word-beside-an-enum-value"),
        pytest.param("filter the status by sold", ["sold"], id="name-of-the-enum-parameter"),
    ],
)
def test_word_that_is_no_enum_value_of_the_index_extracts_nothing_for_it(
    segment_filter, extracted_values, query, expected
):
    assert extracted_values(segment_filter.select(query)) == expected


NO_FILTERABLE_TERM = [
    pytest.param("how many legs does a spider have", id="plain-words"),
    pytest.param("", id="empty-query"),
    pytest.param(" \t\n ", id="whitespace-only"),
    pytest.param("which ones are expired", id="word-that-is-no-enum-value"),
    pytest.param("forget the target", id="method-inside-a-longer-word"),
    pytest.param("petsitters wanted", id="tag-inside-a-longer-word"),
    pytest.param("a soldier", id="enum-value-inside-a-longer-word"),
    pytest.param("path query header string true", id="filterable-values-of-other-kinds"),
    pytest.param("listPets", id="operation-id"),
    pytest.param("what lives under /owners", id="path-of-no-operation"),
    pytest.param("what lives under /pet", id="path-fragment-not-at-a-segment-boundary"),
    pytest.param("null None 0", id="literal-null-none-and-zero"),
    pytest.param("Zeige mir alle Haustiere in 東京", id="non-ascii-words"),
    pytest.param("how many legs does a spider have " * 500, id="very-long-query"),
    pytest.param("which operations answer a PUT request", id="method-no-operation-has"),
    pytest.param("anything about admin", id="tag-only-the-root-declares"),
    pytest.param("is it a dog", id="enum-value-only-a-component-holds"),
]


@pytest.mark.parametrize("query", NO_FILTERABLE_TERM)
def test_query_with_no_filterable_term_extracts_nothing(segment_filter, query):
    assert list(segment_filter.select(query).extracted) == []


@pytest.mark.parametrize("query", NO_FILTERABLE_TERM)
def test_query_with_no_filterable_term_leaves_the_candidate_set_unchanged(segment_filter, query):
    assert sorted(segment_filter.select(query).candidates) == EVERY_SEGMENT
