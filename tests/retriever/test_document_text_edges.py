"""Edges of a document given as text (core-promotion spec, requirement 5: a number where a string belongs becomes the
exact text the author wrote; requirement 34: a document that does not parse raises the loader's error)."""

import pytest

from jsonrag.loader import LoadError
from jsonrag.openapi_retrievers import OpenAPI30Retriever

JSON_INFO = '{"openapi": "3.0.3", "info": {"title": "Pets", "version": VALUE}, "paths": {}}'


@pytest.mark.parametrize("written", ["NaN", "Infinity", "-Infinity"])
def test_number_token_with_no_json_form_where_a_string_belongs_becomes_the_text_written(list_coercions, written):
    retriever = OpenAPI30Retriever(JSON_INFO.replace("VALUE", written))
    # The original is not compared, because NaN is not equal to itself.
    assert [(pointer, coerced) for pointer, _, coerced in list_coercions(retriever)] == [("/info/version", written)]


@pytest.mark.parametrize(
    "text",
    [
        pytest.param('"/pets/{id}"', id="json-string-with-braces"),
        pytest.param('"[pets]"', id="json-string-with-brackets"),
        pytest.param("/pets/{id}", id="yaml-text-with-braces"),
    ],
)
def test_text_that_reads_as_a_bare_string_raises_the_loaders_error(text):
    with pytest.raises(LoadError):
        OpenAPI30Retriever(text)


def test_text_with_a_lone_surrogate_raises_the_loaders_error():
    text = '{"openapi": "3.0.3", "info": {"title": "\ud800", "version": "1.0.0"}, "paths": {}}'
    with pytest.raises(LoadError):
        OpenAPI30Retriever(text)
