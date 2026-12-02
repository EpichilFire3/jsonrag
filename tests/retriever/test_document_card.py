"""The document card is the spec card the experiments measured (core-promotion spec, requirements 13, 29 and 37).

It is compared with P3's own, p3_agent.spec_card.build_spec_card, on the same document. Over 800 o200k_base tokens the
tags with the fewest operations go first, then the servers beyond the first, then the text is cut with a marker.
"""

import json

import pytest
import tiktoken

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from p3_agent.spec_card import build_spec_card

O200K_BASE = tiktoken.get_encoding("o200k_base")


def operation(*tags):
    return {"tags": list(tags), "responses": {"200": {"description": "ok"}}}


def describe(title, **parts):
    return {"openapi": "3.0.3", "info": {"title": title, "version": "2.1.0"}, **parts}


def rare_tag(number):
    return f"rarely-used-archive-grouping-for-old-paper-records-kept-in-the-basement-{number:02d}"


PETS = {"/pets": {"get": operation("pets"), "post": operation("pets", "admin")}, "/status": {"get": operation()}}
SERVERS = [{"url": "https://pets.example.test/v1"}, {"url": "https://eu.pets.example.test/v1"}]

REGISTRY = describe(
    "Registry",
    servers=SERVERS,
    tags=[{"name": "admin"}, {"name": "unused"}],
    paths=PETS,
    components={
        "securitySchemes": {
            "key": {"type": "apiKey", "in": "header", "name": "X-Key"},
            "login": {
                "type": "oauth2",
                "flows": {"clientCredentials": {"tokenUrl": "https://auth.example.test/token", "scopes": {}}},
            },
        }
    },
)
BARE = describe("Bare", paths={"/status": {"get": {"responses": {"200": {"description": "ok"}}}}})
MANY_TAGS = describe(
    "Archive",
    servers=SERVERS,
    paths={
        **{f"/archive{n:02d}": {"get": operation("common", rare_tag(n))} for n in range(60)},
        "/adoptions": {"get": operation("adoptions"), "post": operation("adoptions")},
    },
)
MANY_SERVERS = describe(
    "Regions",
    servers=[{"url": f"https://region-{n:03d}.pets.example.test/api/v1/registry"} for n in range(100)],
    paths=PETS,
)
LONG_TITLE = describe(" ".join(["hello"] * 1000), servers=SERVERS, paths=PETS)
EXTENSION_PATH = describe("Extended", paths={**PETS, "x-internal": {"get": operation("internal")}})
SWAGGER = {
    "swagger": "2.0",
    "info": {"title": "Pets", "version": "1.0.0"},
    "host": "pets.example.test",
    "basePath": "/v2",
    "schemes": ["https", "http"],
    "paths": PETS,
    "securityDefinitions": {"key": {"type": "apiKey", "in": "header", "name": "X-Key"}, "login": {"type": "basic"}},
}
OPENAPI_3_1 = {**REGISTRY, "openapi": "3.1.0"}
WEBHOOKS_ONLY = {
    "openapi": "3.1.0",
    "info": {"title": "Pet events", "version": "1.0.0"},
    "webhooks": {"newPet": {"post": operation("events")}},
}


@pytest.mark.parametrize(
    ("retriever_class", "document"),
    [
        pytest.param(OpenAPI30Retriever, REGISTRY, id="every-field"),
        pytest.param(OpenAPI30Retriever, BARE, id="no-servers-auth-or-tags"),
        pytest.param(OpenAPI30Retriever, MANY_TAGS, id="tags-trimmed"),
        pytest.param(OpenAPI30Retriever, MANY_SERVERS, id="servers-trimmed"),
        pytest.param(OpenAPI30Retriever, LONG_TITLE, id="text-cut"),
        pytest.param(OpenAPI30Retriever, EXTENSION_PATH, id="extension-under-paths"),
        pytest.param(Swagger20Retriever, SWAGGER, id="swagger-2.0"),
        pytest.param(OpenAPI31Retriever, OPENAPI_3_1, id="oas-3.1"),
        pytest.param(OpenAPI31Retriever, WEBHOOKS_ONLY, id="webhooks-only"),
    ],
)
def test_card_equals_the_experiment_card(build_original_graph, retriever_class, document):
    assert retriever_class(json.dumps(document)).card == build_spec_card(build_original_graph(document))


@pytest.mark.parametrize(
    "document",
    [
        pytest.param(MANY_TAGS, id="tags"),
        pytest.param(MANY_SERVERS, id="servers"),
        pytest.param(LONG_TITLE, id="title"),
    ],
)
def test_card_over_800_tokens_is_trimmed_to_at_most_800(document):
    card = OpenAPI30Retriever(json.dumps(document)).card
    # A card cut far below the cap, or to nothing, would also be under it.
    assert 0 < len(O200K_BASE.encode_ordinary(card)) <= 800


def test_swagger_card_holds_the_server_made_of_host_and_base_path():
    assert "pets.example.test/v2" in Swagger20Retriever(json.dumps(SWAGGER)).card
