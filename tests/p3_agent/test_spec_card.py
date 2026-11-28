"""The spec card (.epf3/spec/p3-agent-card.md, Behaviour 7; ticket #101 criterion 4).

A spec card holds the specification's title, version, servers, auth schemes, operation count, and tags with their
operation counts, at most 800 o200k_base tokens; beyond that, tags with the fewest operations are cut first.

The spec gives no layout, so a fact is asserted as text the card holds, a count as the number beside its tag with only
non-word characters between them (ledger ruling R6). The auth schemes are named after their types, so the card holds
the name whichever of the two it lists.

The registry document is small: 7 operations, kennels on 5 of them, adoptions on 2. No other text in it holds the
digits 2, 5 or 7. The archive document's card is over 800 tokens with every tag: 62 operations, kennels on 40,
adoptions on 2, and 60 tags of one operation each, every one a long name of about twenty tokens.
"""

import copy
import re

import pytest
import tiktoken

from jsonrag.openapi import OpenApiAdapter
from p3_agent.spec_card import build_spec_card

O200K_BASE = tiktoken.get_encoding("o200k_base")


def operation(operation_id, *tags):
    """An operation with the tags given."""
    return {"operationId": operation_id, "tags": list(tags), "responses": {"200": {"description": "ok"}}}


REGISTRY_NAME = "kennel-registry.json"
REGISTRY_SHA = "5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f"
REGISTRY = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter Kennel Registry", "version": "3.0.0"},
    "servers": [{"url": "https://kennels.shelter.example/api"}],
    "tags": [{"name": "kennels"}, {"name": "adoptions"}],
    "paths": {
        "/kennels": {"get": operation("listKennels", "kennels"), "post": operation("addKennel", "kennels")},
        "/kennels/{id}": {
            "get": operation("getKennel", "kennels"),
            "put": operation("replaceKennel", "kennels"),
            "delete": operation("removeKennel", "kennels"),
        },
        "/adoptions": {"get": operation("listAdoptions", "adoptions"), "post": operation("fileAdoption", "adoptions")},
    },
    "components": {
        "securitySchemes": {
            "apiKey": {"type": "apiKey", "in": "header", "name": "X-Kennel-Key"},
            "oauth2": {
                "type": "oauth2",
                "flows": {"clientCredentials": {"tokenUrl": "https://auth.shelter.example/token", "scopes": {}}},
            },
        }
    },
}


def rare_tag(number):
    """The name of the one-operation tag of archive operation number."""
    return f"rarely-used-shelter-archive-grouping-for-old-paper-records-kept-in-the-basement-{number:02d}"


ARCHIVE_NAME = "shelter-archive.json"
ARCHIVE_SHA = "0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b"
ARCHIVE = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter Archive", "version": "1.0.0"},
    "servers": [{"url": "https://archive.shelter.example/api"}],
    "paths": {
        **{
            f"/archive{number:02d}": {
                "get": operation(f"readArchive{number:02d}", *(["kennels"] if number < 40 else []), rare_tag(number))
            }
            for number in range(60)
        },
        "/adoptions": {"get": operation("listAdoptions", "adoptions"), "post": operation("fileAdoption", "adoptions")},
    },
}


@pytest.fixture(scope="module")
def registry_card():
    """The spec card of the registry document, built through the real OpenAPI adapter."""
    return build_spec_card(OpenApiAdapter().build(copy.deepcopy(REGISTRY), REGISTRY_NAME, REGISTRY_SHA))


@pytest.fixture(scope="module")
def archive_card():
    """The spec card of the archive document, built through the real OpenAPI adapter."""
    return build_spec_card(OpenApiAdapter().build(copy.deepcopy(ARCHIVE), ARCHIVE_NAME, ARCHIVE_SHA))


@pytest.mark.parametrize(
    "fact",
    [
        pytest.param("Shelter Kennel Registry", id="title"),
        pytest.param("3.0.0", id="version"),
        pytest.param("https://kennels.shelter.example/api", id="server"),
        pytest.param("apiKey", id="api-key-auth-scheme"),
        pytest.param("oauth2", id="oauth2-auth-scheme"),
        pytest.param("kennels", id="kennels-tag"),
        pytest.param("adoptions", id="adoptions-tag"),
    ],
)
def test_spec_card_holds_the_specification_fact(fact, registry_card):
    assert fact in registry_card


def test_spec_card_holds_the_operation_count(registry_card):
    assert "7" in re.findall(r"\b\d+\b", registry_card)


@pytest.mark.parametrize(
    ("tag", "count"),
    [
        pytest.param("kennels", 5, id="kennels-on-5"),
        pytest.param("adoptions", 2, id="adoptions-on-2"),
    ],
)
def test_spec_card_holds_each_tag_with_its_operation_count(tag, count, registry_card):
    after = re.findall(rf"\b{tag}\W{{0,12}}(\d+)\b", registry_card)
    before = re.findall(rf"\b(\d+)\W{{0,12}}{tag}\b", registry_card)
    assert str(count) in after + before


def test_spec_card_over_800_tokens_is_cut_to_at_most_800(archive_card):
    assert len(O200K_BASE.encode_ordinary(archive_card)) <= 800


def test_spec_card_cut_keeps_the_tags_with_the_most_operations(archive_card):
    assert ("kennels" in archive_card, "Shelter Archive" in archive_card) == (True, True)


def test_spec_card_cut_removes_single_operation_tags_before_a_two_operation_tag(archive_card):
    kept = [number for number in range(60) if rare_tag(number) in archive_card]
    assert ("adoptions" in archive_card, len(kept) < 60) == (True, True)
