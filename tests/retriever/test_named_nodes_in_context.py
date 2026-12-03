"""A name is never read as a keyword: get and expand at a `properties` object that has a property called `$ref` or
`x-...`, or at a value inside an extension, read the node as it is read within its parent (generalization spec,
Failure 44).

Within its parent a property named like an extension or like a reference has its reference inlined, and a reference
inside an extension is left as written (tests/retriever/test_reference_expansion.py). Each case holds one reference, so
the revisit rule never marks it.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever

DOG = {"$ref": "#/components/schemas/Dog"}
INLINED_DOG = {"type": "object", "properties": {"name": {"type": "string"}}}

NAMED_LIKE_AN_EXTENSION = "/components/schemas/Badge/properties"
NAMED_LIKE_A_REFERENCE = "/components/schemas/Label/properties"
INSIDE_AN_EXTENSION = "/paths/~1pets/get/x-sample"

NODES = {
    NAMED_LIKE_AN_EXTENSION: {"x-dog": INLINED_DOG},
    NAMED_LIKE_A_REFERENCE: {"$ref": INLINED_DOG},
    INSIDE_AN_EXTENSION: {"example": DOG},
}


@pytest.fixture(scope="module")
def kennel(change_document):
    changes = {
        ("paths", "/pets", "get", "x-sample"): {"example": DOG},
        ("components", "schemas"): {
            "Dog": INLINED_DOG,
            "Badge": {"type": "object", "properties": {"x-dog": DOG}},
            "Label": {"type": "object", "properties": {"$ref": DOG}},
        },
    }
    return OpenAPI30Retriever(json.dumps(change_document("3.0", changes)))


@pytest.mark.parametrize(
    ("method", "pointer"),
    [
        pytest.param("get", NAMED_LIKE_AN_EXTENSION, id="get-properties-with-an-x-name"),
        pytest.param("get", NAMED_LIKE_A_REFERENCE, id="get-properties-with-a-ref-name"),
        pytest.param("get", INSIDE_AN_EXTENSION, id="get-value-inside-an-extension"),
        pytest.param("expand", NAMED_LIKE_AN_EXTENSION, id="expand-properties-with-an-x-name"),
        pytest.param("expand", NAMED_LIKE_A_REFERENCE, id="expand-properties-with-a-ref-name"),
        pytest.param("expand", INSIDE_AN_EXTENSION, id="expand-value-inside-an-extension"),
    ],
)
def test_named_node_is_read_as_within_its_parent(kennel, method, pointer):
    assert getattr(kennel, method)(pointer).value == NODES[pointer]
