"""A reference in a search hit stays closed, as the `$ref` was written with its sibling keys, when the match is one of
those keys (core-promotion spec, requirement 71)."""

import json

from jsonrag.openapi_retrievers import OpenAPI31Retriever

CLOSED = {"$ref": "#/components/schemas/Address", "description": "Where the bill goes"}


def test_reference_whose_sibling_key_matched_keeps_its_ref(change_document):
    schemas = {
        "Person": {"properties": {"home": CLOSED, "surname": {"type": "string"}}},
        "Address": {"properties": {"street": {"type": "string"}}},
    }
    retriever = OpenAPI31Retriever(json.dumps(change_document("3.1", {("components", "schemas"): schemas})))
    (hit,) = retriever.search("bill")
    assert (hit.pointer, hit.matches, hit.value["properties"]["home"]) == (
        "/components/schemas/Person",
        ("/components/schemas/Person/properties/home/description",),
        CLOSED,
    )
    assert ("#/components/schemas/Address" in hit.text, "Where the bill goes" in hit.text) == (True, True)
