"""One JSONPath may read a reference more than once: in a filter and then on the way, as a match and then for what is
behind it, or twice in one filter (core-promotion spec, requirements 8, 18 and 65).

The 200 response answers Kennel, whose items are a reference to Litter, which has items of its own. The 201 response
answers Dog in one media type and Cat in another.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever


def reference(name):
    return {"$ref": f"#/components/schemas/{name}"}


KENNELS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennels", "version": "1.0.0"},
    "paths": {
        "/kennels": {
            "get": {
                "responses": {
                    "200": {"description": "Done", "content": {"application/json": {"schema": reference("Kennel")}}},
                    "201": {
                        "description": "Done",
                        "content": {
                            "application/json": {"schema": reference("Dog")},
                            "application/xml": {"schema": reference("Cat")},
                        },
                    },
                }
            }
        }
    },
    "components": {
        "schemas": {
            "Kennel": {
                "properties": {"name": {"type": "string", "format": "date-time"}},
                "items": reference("Litter"),
            },
            "Litter": {"type": "array", "items": {"type": "string"}},
            "Dog": {"type": "object", "title": "Dog"},
            "Cat": {"type": "object", "title": "Cat"},
        }
    },
}

READ_KENNELS = "$.paths['/kennels'].get"
LITTER = "/components/schemas/Litter"


@pytest.fixture(scope="module")
def kennels():
    return OpenAPI30Retriever(json.dumps(KENNELS))


def test_path_goes_on_through_the_reference_its_filter_read(kennels):
    path = (
        f"{READ_KENNELS}.responses['200'].content"
        "[?@.schema.properties.name.format == 'date-time'].schema.properties.name"
    )
    assert kennels.find_pointers(path) == ["/components/schemas/Kennel/properties/name"]


@pytest.mark.parametrize(
    ("segment", "pointers"),
    [
        pytest.param("..items", [f"{LITTER}/items"], id="name"),
        pytest.param("..*", [f"{LITTER}/items", f"{LITTER}/items/type", f"{LITTER}/type"], id="wildcard"),
    ],
)
def test_descendant_path_reaches_the_nodes_behind_a_matched_reference(kennels, segment, pointers):
    # Kennel's items match both paths and are a reference to Litter; each node inside Litter is found once.
    found = kennels.find_pointers(f"{READ_KENNELS}{segment}")
    assert sorted(pointer for pointer in found if pointer.startswith(f"{LITTER}/")) == pointers


def test_filter_compares_two_members_behind_one_reference(kennels):
    path = f"{READ_KENNELS}.responses['201'].content[?@.schema.type == 'object' && @.schema.title == 'Dog']"
    assert kennels.find_pointers(path) == ["/paths/~1kennels/get/responses/201/content/application~1json"]
