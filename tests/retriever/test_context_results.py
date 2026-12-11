"""What a Context holds: the prompt text and its o200k_base token count, and per result its pointers, display name, rank
score, rendered text and that text's token count, JSON value, closed references, and whether it was pruned or became a
one-line stub.

The rank scores are checked in test_hybrid_scores.py and the pruned result in test_matching_parity.py. A text of n words of
"hello" is n o200k_base tokens, so of the three long operations two fit 8,000 tokens and the third is a stub.
"""

import json

import pytest
from matching_fixtures import (
    OrderEmbedder,
    count,
    expect_render,
    find_pointer,
    hello,
    list_original_ids,
    read,
    read_render,
)

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever
from p3_agent.lists import format_stub, render_default
from p3_agent.spec_card import build_spec_card

PET_ID = {"name": "petId", "in": "path", "required": True, "schema": {"type": "string"}}
PET = {"type": "object", "properties": {"name": {"type": "string"}}}
PETS = {
    "openapi": "3.0.3",
    "info": {"title": "Pets", "version": "1.0.0"},
    "paths": {
        "/files": read("listFiles", "List the files", schema="File"),
        "/pets/{petId}": {"parameters": [PET_ID], **read("readPet", "Read one pet", schema="Pet")},
    },
    "components": {"schemas": {"Pet": PET, "File": {"type": "string", "description": hello(5000)}}},
}
LONG = {
    "openapi": "3.0.3",
    "info": {"title": "Long", "version": "1.0.0"},
    "paths": {
        path: read(f"read{path[1:].title()}", f"Read the {path[1:]} part", words=3000, schema="Pet")
        for path in ("/third", "/second", "/first")
    },
    "components": {"schemas": {"Pet": PET}},
}
WEBHOOKS_ONLY = {
    "openapi": "3.1.0",
    "info": {"title": "Pet events", "version": "1.0.0"},
    "webhooks": {"newPet": {"post": {"responses": {"200": {"description": "Received."}}}}},
}
# The ranked-list shape these cases were written for: a numeric cap of ten, no whole document, no rest unit (spec
# Behaviours 2, 3 and 4 make each a setting).
RANKED_LIST = {"result_cap": 10, "whole_document": False, "rest_unit": False}
PET_POINTERS = [find_pointer("/pets/{petId}"), find_pointer("/files")]


@pytest.fixture(scope="module")
def pets():
    """The Context that ranks the pet first and the files second: every operation of a document with under ten."""
    retriever = OpenAPI30Retriever(json.dumps(PETS), embedder=OrderEmbedder(["/pets/{petId}", "/files"]), **RANKED_LIST)
    return retriever.retrieve("read a pet")


@pytest.fixture(scope="module")
def long_retriever():
    embedder = OrderEmbedder(["/first", "/second", "/third"])
    return OpenAPI30Retriever(json.dumps(LONG), embedder=embedder, ranking="dense", **RANKED_LIST)


def test_results_are_identified_by_pointer_and_display_name_in_rank_order(pets):
    assert [(result.pointers, result.display_name) for result in pets.results] == [
        (("/paths/~1pets~1{petId}/get",), "GET /pets/{petId}"),
        (("/paths/~1files/get",), "GET /files"),
    ]


def test_result_holds_its_default_render_and_its_token_count(pets, build_original_graph):
    graph = build_original_graph(PETS)
    originals = [render_default(graph, operation) for operation in list_original_ids(["/pets/{petId}", "/files"])]
    # The header carries the unit's id (spec Behaviour 1); the token count is that of the text written.
    assert [
        (read_render(result.text, original.text, pointer), result.tokens)
        for result, original, pointer in zip(pets.results, originals, PET_POINTERS)
    ] == [(expect_render(original.text), count(result.text)) for result, original in zip(pets.results, originals)]
    assert len(pets.results) == len(originals)


def test_result_value_is_the_structure_its_text_serialises(pets):
    assert pets.results[0].value == {
        "operationId": "readPet",
        "summary": "Read one pet",
        "parameters": [PET_ID],
        "responses": {"200": {"description": "Done", "content": {"application/json": {"schema": PET}}}},
    }


def test_result_holds_the_closed_references_of_its_render(pets):
    # File alone is over the 4,000-token cap.
    assert [result.closed_references for result in pets.results] == [(), ("#/components/schemas/File",)]


def test_context_tokens_count_the_whole_prompt_text_card_included(pets, build_original_graph):
    card = build_spec_card(build_original_graph(PETS))
    assert (pets.text.startswith(f"{card}\n\nGET /pets/{{petId}}"), pets.tokens) == (True, count(pets.text))


def test_result_that_does_not_fit_is_marked_as_a_stub_without_value_or_references(long_retriever, build_original_graph):
    *_, stub = long_retriever.retrieve("read a part").results
    line = format_stub(build_original_graph(LONG), f"document#{find_pointer('/third')}")
    # The stub is the experiment's stub line with the unit's id on it (spec Behaviour 1).
    assert (
        stub.is_stub,
        read_render(stub.text, line, find_pointer("/third")),
        stub.tokens,
        stub.value,
        stub.closed_references,
        stub.is_pruned,
    ) == (
        True,
        (True, ""),
        count(stub.text),
        None,
        (),
        False,
    )


def test_get_on_the_pointer_of_a_stub_returns_its_default_render(long_retriever, build_original_graph):
    *_, stub = long_retriever.retrieve("read a part").results
    original = render_default(build_original_graph(LONG), f"document#{find_pointer('/third')}")
    assert read_render(long_retriever.get(stub.pointers[0]).text, original.text, find_pointer("/third")) == (
        expect_render(original.text)
    )


@pytest.mark.parametrize("ranking", ["hybrid", "dense"])
def test_context_of_a_document_without_primary_units_is_its_card(ranking, hash_embedder, build_original_graph):
    # With the whole document and the rest unit off (spec Behaviours 3 and 4), nothing but the card is left.
    retriever = OpenAPI31Retriever(json.dumps(WEBHOOKS_ONLY), embedder=hash_embedder, ranking=ranking, **RANKED_LIST)
    context = retriever.retrieve("a new pet")
    card = build_spec_card(build_original_graph(WEBHOOKS_ONLY))
    assert (context.text, context.tokens, list(context.results)) == (card, count(card), [])


# The two cases below are about the card alone. Spec Behaviour 4 ranks a rest-of-document unit for a document without
# primary units, and its stub would count against the minimum (spec Failure 31), so the whole document and the rest unit
# are off (spec Behaviours 3 and 4 make each a setting) and nothing but the card is left.
CARD_ALONE = {"whole_document": False, "rest_unit": False}


def test_minimum_budget_without_primary_units_is_the_card(hash_embedder, build_original_graph):
    card = build_spec_card(build_original_graph(WEBHOOKS_ONLY))
    retriever = OpenAPI31Retriever(json.dumps(WEBHOOKS_ONLY), embedder=hash_embedder, **CARD_ALONE)
    assert retriever.retrieve("a new pet", budget=count(card)).text == card


def test_budget_below_the_card_without_primary_units_is_refused_naming_the_card(hash_embedder, build_original_graph):
    card_tokens = count(build_spec_card(build_original_graph(WEBHOOKS_ONLY)))
    retriever = OpenAPI31Retriever(json.dumps(WEBHOOKS_ONLY), embedder=hash_embedder, **CARD_ALONE)
    with pytest.raises(ValueError, match=rf"\b{card_tokens}\b"):
        retriever.retrieve("a new pet", budget=card_tokens - 1)
