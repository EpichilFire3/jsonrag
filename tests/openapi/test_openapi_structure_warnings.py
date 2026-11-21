"""Structural defects are diagnosed, never passed silently as plain leaves: a `$ref` whose value is not
a string, a path item that is not a mapping and an operation entry that is not a mapping each get a
structure warning at their own pointer; each defective value stays in the content of the unit that
encloses it and is no unit and no edge (.spec/p1-harness-core.md, requirements 3 and 9).

A non-string `$ref` scalar is one leaf at its own path, classed by its key like any value, except
that a boolean is filterable; a mapping under `$ref` is walked like any content.
"""

from jsonrag.openapi import OpenApiAdapter

SHA = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
URI = "structure.json"
ODD = URI + "#/components/schemas/Odd"
PETS = URI + "#/paths/~1pets"

DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Pets", "version": "1.0.0"},
    "paths": {
        "/bad": 7,
        "/pets": {
            "get": {"operationId": "listPets", "responses": {"200": {"description": "Pets"}}},
            "put": None,
        },
    },
    "components": {
        "schemas": {
            "Odd": {
                "type": "object",
                "properties": {
                    "r1": {"$ref": 5},
                    "r2": {"$ref": None},
                    "r3": {"$ref": True},
                    "r4": {"$ref": {"a": "b"}},
                },
            }
        }
    },
}


def build():
    return OpenApiAdapter().build(DOCUMENT, URI, SHA)


def records_by_id(graph):
    return {record.id: record for record in graph.units}


def test_each_structural_defect_gets_a_structure_warning_at_its_pointer():
    graph = build()
    assert sorted((diagnostic.code, diagnostic.severity, diagnostic.pointer) for diagnostic in graph.diagnostics) == [
        ("structure.operation_not_mapping", "warning", "/paths/~1pets/put"),
        ("structure.path_item_not_mapping", "warning", "/paths/~1bad"),
        ("structure.ref_not_string", "warning", "/components/schemas/Odd/properties/r1/$ref"),
        ("structure.ref_not_string", "warning", "/components/schemas/Odd/properties/r2/$ref"),
        ("structure.ref_not_string", "warning", "/components/schemas/Odd/properties/r3/$ref"),
        ("structure.ref_not_string", "warning", "/components/schemas/Odd/properties/r4/$ref"),
    ]


def test_defective_path_item_and_operation_are_no_units():
    graph = build()
    assert sorted(record.id for record in graph.units) == [
        URI + "#",
        ODD,
        PETS,
        PETS + "/get",
    ]


def test_path_item_that_is_not_a_mapping_stays_in_the_spec_card_content():
    record = records_by_id(build())[URI + "#"]
    assert record.other == {"/openapi": "3.0.3", "/info/version": "1.0.0", "/paths/~1bad": 7}


def test_operation_that_is_not_a_mapping_stays_in_its_path_item_content():
    record = records_by_id(build())[PETS]
    assert (record.filterable, record.text, record.other) == ({}, {}, {"/put": None})


def test_non_string_reference_is_held_as_plain_content_with_no_edge():
    record = records_by_id(build())[ODD]
    assert (record.filterable, record.other, [edge.type for edge in record.edges]) == (
        {"/type": "object", "/properties/r3/$ref": True},
        {"/properties/r1/$ref": 5, "/properties/r2/$ref": None, "/properties/r4/$ref/a": "b"},
        ["parent"],
    )
