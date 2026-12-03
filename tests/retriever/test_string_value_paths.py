"""A JSONPath over a supplied value that is a string treats it as a string, never as JSON text: `$` selects it and every
other path selects nothing (core-promotion spec, requirement 83a)."""

import pytest

from jsonrag.search import find_pointers, search_value

OBJECT_TEXT = '{"a": 1}'


@pytest.mark.parametrize(
    ("value", "path", "pointers"),
    [
        pytest.param(OBJECT_TEXT, "$", [""], id="root-of-object-text"),
        pytest.param(OBJECT_TEXT, "$.a", [], id="member-of-object-text"),
        pytest.param(OBJECT_TEXT, "$..a", [], id="name-at-any-depth-of-object-text"),
        pytest.param(OBJECT_TEXT, "$..*", [], id="every-node-of-object-text"),
        pytest.param("[1, 2]", "$[0]", [], id="item-of-array-text"),
        pytest.param("plain words", "$.a", [], id="member-of-plain-text"),
        pytest.param("", "$", [""], id="root-of-the-empty-string"),
        pytest.param(5, "$.a", [], id="member-of-a-number"),
    ],
)
def test_path_over_a_scalar_selects_it_only_at_the_root(value, path, pointers):
    assert find_pointers(value, path) == pointers


@pytest.mark.parametrize(
    ("path", "hits"),
    [
        pytest.param("$.a", [], id="member"),
        pytest.param("$", [(("",), OBJECT_TEXT)], id="root"),
    ],
)
def test_search_by_path_treats_a_supplied_string_as_a_string(path, hits):
    assert [(hit.matches, hit.value) for hit in search_value(OBJECT_TEXT, jsonpath=path)] == hits
