"""Where the one-held-unit rule does not apply, a JSONPath match answers as before it: at the document's root, with the
exact place in `matches`, and aggregate counts what it counted before, the root's own unit. In OpenAPI 3.0 the document
root is itself a unit (spec_card), so aggregate over such a match counts it once.

Two carve-outs, ruled for #172 item 2(b): a node that holds exactly one outermost unit which is not a primary unit is not
claimed by it, and the document root is never claimed, even when it holds exactly one primary unit (spec requirement 59,
"search keeps showing such a match at the root").

ONE_PATH is an OpenAPI 3.0 document with one path, /x, whose path item (a unit that is not primary) holds one operation,
GET (a primary unit). ONE_COMPONENT is an SBOM under the linked_fixtures.py mapping with one component, a primary unit.
"""

import json

import pytest
from linked_fixtures import build_sbom

from jsonrag.openapi_retrievers import OpenAPI30Retriever

PATH_ITEM = "/paths/~1x"
OPERATION = "/paths/~1x/get"
ONE_PATH = {
    "openapi": "3.0.3",
    "info": {"title": "One path", "version": "1.0.0"},
    "paths": {
        "/x": {
            "parameters": [{"name": "tenant", "in": "header", "schema": {"type": "string"}}],
            "get": {"operationId": "readX", "responses": {"200": {"description": "Done"}}},
        }
    },
}
ONE_COMPONENT = {
    "bomFormat": "CycloneDX",
    "components": [
        {"bom-ref": "pkg:jq", "name": "jq", "licence": "MIT", "size": 3, "released": "2021-06-01"},
    ],
}


@pytest.fixture(scope="module")
def one_path():
    return OpenAPI30Retriever(json.dumps(ONE_PATH))


@pytest.fixture(scope="module")
def one_component():
    return build_sbom(ONE_COMPONENT)


def map_unit_types(retriever, prefix):
    """The type of each unit whose pointer starts with the prefix, by pointer."""
    units = ((unit.id.partition("#")[2], unit.type) for unit in retriever.graph.units)
    return {pointer: unit_type for pointer, unit_type in units if pointer.startswith(prefix)}


def check_one_path_arrangement(retriever):
    """/paths holds one outermost unit, the path item, which is not primary, and the path item holds one operation.

    The document root is a unit too (spec_card in OpenAPI 3.0); it sits above /paths and is not among these pointers.
    """
    types = map_unit_types(retriever, "/paths")
    assert sorted(types) == [PATH_ITEM, OPERATION]
    assert types[OPERATION] == "operation"
    assert types[PATH_ITEM] != "operation"


def test_path_to_a_node_holding_one_non_primary_unit_is_answered_at_the_root(one_path):
    check_one_path_arrangement(one_path)
    hits = one_path.search(jsonpath="$.paths")
    assert [(hit.pointer, hit.matches) for hit in hits] == [("", ("/paths",))]


def test_aggregate_over_a_node_holding_one_non_primary_unit_counts_the_root_unit_only(one_path):
    check_one_path_arrangement(one_path)
    assert one_path.aggregate(jsonpath="$.paths").units == 1


def test_path_to_the_non_primary_unit_itself_is_answered_by_its_operation(one_path):
    check_one_path_arrangement(one_path)
    hits = one_path.search(jsonpath="$.paths['/x']")
    assert [hit.pointer for hit in hits] == [OPERATION]


def test_document_root_holding_one_primary_unit_is_answered_at_the_root(one_component):
    assert map_unit_types(one_component, "/") == {"/components/0": "component"}
    hits = one_component.search(jsonpath="$")
    assert [(hit.pointer, hit.matches) for hit in hits] == [("", ("",))]
