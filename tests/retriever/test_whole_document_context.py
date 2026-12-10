"""A small document is passed whole (spec Behaviour 3): when the document card plus the whole document, in the product's
serialisation (unquoted, jsonrag.serialise.write's default), fits the budget, the Context is the card plus the whole
document, with no ranked results. The setting is on by default; off, the Context holds ranked results.

TARN has five operations of 1,150 words of "hello" each, about 6,000 tokens in all (each such word is one o200k_base
token, matching_fixtures.py).
"""

import json

import pytest
from matching_fixtures import count, find_pointer, hello

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.serialise import write

TARN_PATHS = ("/alder", "/birch", "/cedar", "/dogwood", "/elm")
TARN = {
    "openapi": "3.0.3",
    "info": {"title": "Tarn", "version": "1.0.0"},
    "paths": {
        path: {
            "get": {
                "summary": f"Read the {path[1:]} row",
                "description": hello(1150),
                "responses": {"200": {"description": "Done"}},
            }
        }
        for path in TARN_PATHS
    },
}
TARN_OPERATIONS = {find_pointer(path) for path in TARN_PATHS}
QUESTION = "Which call reads the cedar row"


@pytest.fixture(scope="module")
def tarn_text():
    # Arrangement: the document is about 6,000 tokens as the product writes it.
    assert 5_500 <= count(write(TARN)) <= 6_500
    return json.dumps(TARN)


def test_document_that_fits_beside_the_card_is_the_context_whole(tarn_text):
    retriever = OpenAPI30Retriever(tarn_text)
    context = retriever.retrieve(QUESTION, budget=8_000)
    assert (context.text.startswith(retriever.card), write(TARN) in context.text, context.results) == (True, True, ())


def test_whole_document_off_gives_ranked_results(tarn_text):
    context = OpenAPI30Retriever(tarn_text, whole_document=False).retrieve(QUESTION, budget=8_000)
    assert TARN_OPERATIONS <= {result.pointers[0] for result in context.results}


def test_document_that_does_not_fit_beside_the_card_is_ranked(tarn_text):
    # 4,000 tokens cannot hold a document of about 6,000.
    context = OpenAPI30Retriever(tarn_text, rest_unit=False).retrieve(QUESTION, budget=4_000)
    assert (write(TARN) in context.text, context.results[0].pointers[0] in TARN_OPERATIONS) == (False, True)


def test_whole_document_context_holds_one_match_of_the_document_at_its_root(tarn_text):
    whole = OpenAPI30Retriever(tarn_text).retrieve(QUESTION, budget=8_000)
    ranked = OpenAPI30Retriever(tarn_text, whole_document=False).retrieve(QUESTION, budget=8_000)
    # The root of a document is the empty JSON pointer (RFC 6901). The ranked Context holds results (arrangement).
    assert (
        [(match.pointers, match.text) for match in whole.whole],
        whole.results,
        ranked.whole,
        len(ranked.results) > 0,
    ) == ([(("",), write(TARN))], (), (), True)
