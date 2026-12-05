"""A JSONPath is evaluated over the reference-transparent view, and its matches are pointers into the document. A path
that leads back into a reference target it is already inside selects nothing there, so a reference cycle ends.

Dog references Owner, and Owner references Dog. Two responses of one operation reference Dog.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.search import find_pointers
from jsonrag.search_arguments import SearchRefused


def reference(name):
    return {"$ref": f"#/components/schemas/{name}"}


def answer(name):
    return {"description": "Done", "content": {"application/json": {"schema": reference(name)}}}


KENNEL = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel", "version": "1.0.0"},
    "paths": {
        "/dogs": {
            "get": {
                "x-link": reference("Dog"),
                "responses": {"200": answer("Dog"), "201": answer("Dog"), "404": answer("Missing")},
            }
        }
    },
    "components": {
        "schemas": {
            "Dog": {"properties": {"name": {"type": "string"}, "owner": reference("Owner")}},
            "Owner": {"properties": {"email": {"type": "string"}, "pet": reference("Dog")}},
        }
    },
}

READ_DOGS = "/paths/~1dogs/get"
NAME = "/components/schemas/Dog/properties/name"
EMAIL = "/components/schemas/Owner/properties/email"


def write_path(status, rest):
    """A JSONPath that goes on from the schema of a response of the operation."""
    return f"$.paths['/dogs'].get.responses['{status}'].content['application/json'].schema{rest}"


@pytest.fixture(scope="module")
def kennel():
    return OpenAPI30Retriever(json.dumps(KENNEL))


@pytest.mark.parametrize(
    ("path", "pointer"),
    [
        pytest.param(write_path("200", ".properties.name"), NAME, id="one-reference"),
        pytest.param(write_path("200", ".properties.owner.properties.email"), EMAIL, id="two-references"),
        pytest.param(
            "$.paths['/dogs'].get.responses['200'].description",
            f"{READ_DOGS}/responses/200/description",
            id="no-reference",
        ),
    ],
)
def test_path_through_a_reference_reports_the_targets_own_pointer(kennel, path, pointer):
    assert kennel.find_pointers(path) == [pointer]


def test_descendant_path_over_a_reference_cycle_finds_each_target_once(kennel):
    assert kennel.find_pointers("$.paths..email") == [EMAIL]


def test_path_back_into_a_target_on_the_way_down_selects_nothing(kennel):
    assert kennel.find_pointers(write_path("200", ".properties.owner.properties.pet.properties.name")) == []


@pytest.mark.parametrize(
    ("path", "pointers"),
    [
        pytest.param("$.paths['/dogs'].get['x-link'].properties", [], id="extension-value-is-not-followed"),
        pytest.param("$.paths['/dogs'].get['x-link']['$ref']", [f"{READ_DOGS}/x-link/$ref"], id="extension-value"),
        pytest.param(
            write_path("404", "['$ref']"),
            [f"{READ_DOGS}/responses/404/content/application~1json/schema/$ref"],
            id="reference-that-does-not-resolve",
        ),
    ],
)
def test_reference_that_is_not_followed_is_navigated_as_written(kennel, path, pointers):
    assert kennel.find_pointers(path) == pointers


@pytest.mark.parametrize(
    ("path", "pointers"),
    [
        pytest.param("$.site.size", ["/target/size"], id="target"),
        pytest.param("$.site.note", ["/site/note"], id="sibling-key"),
    ],
)
def test_reference_navigates_as_its_target_with_its_sibling_keys(path, pointers):
    document = {"site": {"$ref": "#/target", "note": "Beside it"}, "target": {"size": 3}}
    assert find_pointers(document, path) == pointers


def test_search_path_through_a_second_reference_reaches_the_property(kennel):
    hits = kennel.search(jsonpath=write_path("201", ".properties.name"))
    assert [(hit.pointer, hit.matches, hit.reached_by) for hit in hits] == [
        ("/components/schemas/Dog", (NAME,), (READ_DOGS,))
    ]


def test_path_over_the_node_limit_is_refused():
    with pytest.raises(SearchRefused, match="path") as refusal:
        find_pointers([0] * 2_000_001, "$[*]")
    assert "2000000" in str(refusal.value).replace(",", "").replace("_", "")
