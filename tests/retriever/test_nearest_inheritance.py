"""Inherited context in nearest mode: a unit without its own value takes the one of its nearest ancestor that has it, as a
Postman request takes its folder's auth (generalization spec, Behaviour 25), read through the hand-written Postman mapping.

The Postman metaschema is not in the repository, so the retriever is bound to a permissive one. Each auth holds a word
found nowhere else, so a request's text shows whose auth it carries.
"""

import json
from pathlib import Path

import pytest
from linked_fixtures import bind

from jsonrag.mapping import load_mapping

HAND_MAPPING = Path(__file__).resolve().parents[2] / "eval" / "corpus" / "annotations" / "w-pm" / "hand_mapping.json"
PERMISSIVE = {"$schema": "http://json-schema.org/draft-07/schema#", "type": "object"}
COLLECTION_WORD = "collectiontokenwvx"
FOLDER_WORD = "foldertokenhzq"

VAULT = {
    "info": {
        "name": "Vault",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "auth": {"type": "apikey", "apikey": [{"key": "value", "value": COLLECTION_WORD, "type": "string"}]},
    "item": [
        {
            "name": "Secrets",
            "auth": {"type": "bearer", "bearer": [{"key": "token", "value": FOLDER_WORD, "type": "string"}]},
            "item": [
                {
                    "name": "Read secret",
                    "request": {"method": "GET", "url": {"raw": "https://vault.example/secret"}},
                },
                {
                    "name": "Open secret",
                    "request": {
                        "method": "GET",
                        "url": {"raw": "https://vault.example/open"},
                        "auth": {"type": "noauth"},
                    },
                },
            ],
        },
        {"name": "Health", "request": {"method": "GET", "url": {"raw": "https://vault.example/health"}}},
    ],
}


@pytest.fixture(scope="module")
def vault():
    retriever_class = bind("PostmanRetriever", PERMISSIVE, json.loads(HAND_MAPPING.read_text(encoding="utf-8")))
    return retriever_class(json.dumps(VAULT))


def test_hand_postman_mapping_declares_nearest_auth_for_requests():
    declared = [(entry.unit_type, entry.key, entry.mode) for entry in load_mapping(HAND_MAPPING).inherited_context]
    assert ("request", "auth", "nearest") in declared


@pytest.mark.parametrize(
    ("pointer", "word", "is_carried"),
    [
        pytest.param("/item/0/item/0", FOLDER_WORD, True, id="request-under-a-folder-takes-the-folders-auth"),
        pytest.param(
            "/item/0/item/0", COLLECTION_WORD, False, id="request-under-a-folder-does-not-take-the-collections-auth"
        ),
        pytest.param("/item/0/item/1", FOLDER_WORD, False, id="own-noauth-stops-it"),
        pytest.param("/item/1", COLLECTION_WORD, True, id="top-level-request-takes-the-collections-auth"),
    ],
)
def test_request_text_carries_only_the_nearest_auth(vault, pointer, word, is_carried):
    assert (word in vault.get(pointer).text) is is_carried
