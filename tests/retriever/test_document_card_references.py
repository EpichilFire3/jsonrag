"""The document card reads a security scheme through its reference (core-promotion spec, requirement 81).

A scheme behind a reference is listed as the same scheme written in its place is. One whose reference ends nowhere is
listed by its name alone, which is what the experiment's card, p3_agent.spec_card.build_spec_card, does.
"""

import json

import pytest

from jsonrag import OpenAPI30Retriever
from p3_agent.spec_card import build_spec_card

KEY = {"type": "apiKey", "in": "header", "name": "X-Key"}


def scheme(name):
    return {"$ref": f"#/components/securitySchemes/{name}"}


def describe(schemes):
    return {
        "openapi": "3.0.3",
        "info": {"title": "Registry", "version": "2.1.0"},
        "paths": {"/status": {"get": {"responses": {"200": {"description": "ok"}}}}},
        "components": {"securitySchemes": schemes},
    }


@pytest.mark.parametrize(
    "schemes",
    [
        pytest.param({"login": scheme("base"), "spare": KEY, "base": KEY}, id="one-reference"),
        pytest.param({"login": scheme("spare"), "spare": scheme("base"), "base": KEY}, id="chain-of-two"),
    ],
)
def test_scheme_behind_a_reference_is_listed_as_its_target_is(schemes):
    card = OpenAPI30Retriever(json.dumps(describe(schemes))).card
    written_in_place = OpenAPI30Retriever(json.dumps(describe(dict.fromkeys(schemes, KEY)))).card
    assert ("apiKey" in card, card) == (True, written_in_place)


@pytest.mark.parametrize(
    "schemes",
    [
        pytest.param({"login": scheme("missing"), "base": KEY}, id="does-not-resolve"),
        pytest.param({"login": scheme("login"), "base": KEY}, id="leads-to-itself"),
        pytest.param({"login": scheme("spare"), "spare": scheme("login"), "base": KEY}, id="leads-back"),
    ],
)
def test_scheme_whose_reference_ends_nowhere_is_listed_by_its_name_alone(build_original_graph, schemes):
    document = describe(schemes)
    card = OpenAPI30Retriever(json.dumps(document)).card
    assert ("login" in card, card) == (True, build_spec_card(build_original_graph(document)))
