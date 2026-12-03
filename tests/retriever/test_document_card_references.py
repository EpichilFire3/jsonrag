"""The document card reads a security scheme through its reference (core-promotion spec, requirement 81).

A scheme behind a reference is listed as the same scheme written in its place is. One whose reference ends nowhere is
listed by its name alone, with no type after it. P3's card writes such a scheme with a type of None, so the card here
differs from it by design (requirement 81 narrows requirement 15), and the Auth line is given as a literal.
"""

import json

import pytest

from jsonrag import OpenAPI30Retriever

KEY = {"type": "apiKey", "in": "header", "name": "X-Key"}


def scheme(name):
    return {"$ref": f"#/components/securitySchemes/{name}"}


def describe(schemes, **info):
    return {
        "openapi": "3.0.3",
        "info": {"title": "Registry", "version": "2.1.0", **info},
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
    ("schemes", "auth_line"),
    [
        pytest.param({"login": scheme("missing"), "base": KEY}, "Auth: login, base (apiKey)", id="does-not-resolve"),
        pytest.param({"login": scheme("login"), "base": KEY}, "Auth: login, base (apiKey)", id="leads-to-itself"),
        pytest.param(
            {"login": scheme("spare"), "spare": scheme("login"), "base": KEY},
            "Auth: login, spare, base (apiKey)",
            id="leads-back",
        ),
        # Only a reference that starts with # is one within the document (requirement 8).
        pytest.param(
            {"base": KEY, "key": {"$ref": "/components/securitySchemes/base"}},
            "Auth: base (apiKey), key",
            id="no-leading-hash",
        ),
        # A type beside a reference that is not followed is no detail of the scheme.
        pytest.param(
            {"base": KEY, "key": {**scheme("missing"), "type": "apiKey"}},
            "Auth: base (apiKey), key",
            id="does-not-resolve-with-a-type-beside-it",
        ),
        pytest.param(
            {"base": KEY, "key": {"$ref": "/components/securitySchemes/base", "type": "http"}},
            "Auth: base (apiKey), key",
            id="no-leading-hash-with-a-type-beside-it",
        ),
    ],
)
def test_scheme_whose_reference_ends_nowhere_is_listed_by_its_name_alone(schemes, auth_line):
    card = OpenAPI30Retriever(json.dumps(describe(schemes))).card
    assert [line for line in card.splitlines() if line.startswith("Auth:")] == [auth_line]


@pytest.mark.parametrize(
    "description",
    [
        pytest.param("see [docs](http://x) {a}", id="prose-with-brackets"),
        pytest.param('{"type": "http"}', id="json-text-with-a-type"),
    ],
)
def test_scheme_whose_reference_ends_at_a_string_is_listed_by_its_name_alone(description):
    schemes = {"base": KEY, "key": {"$ref": "#/info/description"}}
    card = OpenAPI30Retriever(json.dumps(describe(schemes, description=description))).card
    assert [line for line in card.splitlines() if line.startswith("Auth:")] == ["Auth: base (apiKey), key"]
