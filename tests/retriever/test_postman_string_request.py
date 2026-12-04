"""A Postman request item whose `request` is a plain URL string keeps that string in its renders while the shipped
Postman mapping gives requests their nearest ancestor's auth (generalization spec, Behaviour 25: "a unit without its own
value takes the one of its nearest ancestor that has it. The Postman mapping uses nearest for `auth`"; Postman 2.1
allows `request` to be a plain URL string). Regression test for ticket #139's fix of the render of such an item.

The Postman metaschema is not in the repository, so the retriever is bound to a permissive one with the mapping file the
package ships. The collection's auth holds a word found nowhere else, so a request's text shows that it carries it.
"""

import json

import pytest
from linked_fixtures import bind
from shipped_fixtures import MAPPINGS

PERMISSIVE = {"$schema": "http://json-schema.org/draft-07/schema#", "type": "object"}
COLLECTION_WORD = "collectiontokenqzj"
PLAIN_URL = "https://example.com/a"
PLAIN_ITEM = "/item/0"
SHAPED_ITEM = "/item/1"

COLLECTION = {
    "info": {
        "name": "Shop",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "auth": {"type": "apikey", "apikey": [{"key": "value", "value": COLLECTION_WORD, "type": "string"}]},
    "item": [
        {"name": "Plain", "request": PLAIN_URL},
        {"name": "Shaped", "request": {"method": "GET", "url": {"raw": "https://example.com/b"}}},
    ],
}


@pytest.fixture(scope="module")
def shop():
    mapping = json.loads((MAPPINGS / "postman_2_1.json").read_text(encoding="utf-8"))
    return bind("ShopRetriever", PERMISSIVE, mapping)(json.dumps(COLLECTION))


def test_string_request_keeps_its_url_in_get_and_retrieve_while_an_object_request_takes_the_collection_auth(shop):
    ranked = {
        pointer: match.text for match in shop.retrieve("plain shaped request").results for pointer in match.pointers
    }
    assert PLAIN_URL in shop.get(PLAIN_ITEM).text
    assert PLAIN_URL in ranked.get(PLAIN_ITEM, "")
    assert COLLECTION_WORD in shop.get(SHAPED_ITEM).text
