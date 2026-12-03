"""A pass over the node cap ends the passes, and the last pass that fitted is returned (core-promotion spec, requirement 83).
What is returned when no pass fitted is in test_default_renders.py.
"""

import json

from jsonrag import OpenAPI30Retriever

BREED = "#/components/schemas/Breed"


def test_expansion_stops_at_the_last_pass_before_the_node_cap(change_document, monkeypatch):
    # Pet is a few nodes and Breed, one hop further, is over 200; both together are well under 4,000 tokens.
    monkeypatch.setattr("jsonrag.render.NODE_CAP", 50)
    document = change_document(
        "3.0",
        {
            ("paths", "/pets", "get", "responses"): {
                "200": {
                    "description": "Done",
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Pet"}}},
                }
            },
            ("components", "schemas"): {
                "Pet": {"description": "One small dog", "properties": {"breed": {"$ref": BREED}}},
                "Breed": {"type": "string", "enum": [f"breed-{number}" for number in range(200)]},
            },
        },
    )
    result = OpenAPI30Retriever(json.dumps(document)).expand("/paths/~1pets/get")
    assert ("One small dog" in result.text, "breed-" in result.text, result.stubs, result.is_pruned) == (
        True,
        False,
        (BREED,),
        False,
    )
