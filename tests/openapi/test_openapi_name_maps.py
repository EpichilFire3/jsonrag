"""Name maps and references: inside a mapping keyed by names (a schema's properties,
patternProperties or $defs, or the components' schemas), a key is a name, not a keyword
(.spec/p1-harness-core.md, requirements 7 and 8).

- A property whose name is itself a name-map keyword (properties, schemas, definitions, $defs) is a
  schema like any other, so a `$ref` inside it is a reference: a ref edge, held in no value map.
- A property named "$ref" directly inside a properties map is a name, so what it holds is a plain
  value: no edge and no diagnostic.
- An x- key directly inside a name map is a name, so a `$ref` inside it is followed; an x- key
  directly in a schema is an extension, whose content stays opaque.
"""

import pytest

from jsonrag.openapi import OpenApiAdapter

SHA = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
URI = "name-maps.json"
SCHEMAS = URI + "#/components/schemas/"


def build(schemas):
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Name maps", "version": "1.0.0"},
        "paths": {},
        "components": {"schemas": schemas},
    }
    return OpenApiAdapter().build(document, URI, SHA)


def record_of(graph, name):
    return {record.id: record for record in graph.units}[SCHEMAS + name]


def ref_edges(record):
    return [(edge.path, edge.reference, edge.target) for edge in record.edges if edge.type == "ref"]


NAME_MAP_KEYWORDS = [
    pytest.param("properties", id="properties"),
    pytest.param("schemas", id="schemas"),
    pytest.param("definitions", id="definitions"),
    pytest.param("$defs", id="defs"),
]


def operation_with_property(name):
    return {
        "Operation": {
            "type": "object",
            "properties": {name: {"$ref": "#/components/schemas/OperationProperties"}},
        },
        "OperationProperties": {"type": "object"},
    }


@pytest.mark.parametrize("name", NAME_MAP_KEYWORDS)
def test_property_named_like_a_name_map_keyword_holding_a_reference_gives_a_ref_edge(name):
    record = record_of(build(operation_with_property(name)), "Operation")
    assert ref_edges(record) == [
        ("/properties/" + name + "/$ref", "#/components/schemas/OperationProperties", SCHEMAS + "OperationProperties")
    ]


@pytest.mark.parametrize("name", NAME_MAP_KEYWORDS)
def test_property_named_like_a_name_map_keyword_holding_a_reference_holds_no_plain_value(name):
    record = record_of(build(operation_with_property(name)), "Operation")
    assert (record.filterable, record.text, record.other) == ({"/type": "object"}, {}, {})


DOLLAR_REF_PROPERTIES = [
    pytest.param(
        {"type": "string"},
        {"/type": "object", "/properties/$ref/type": "string"},
        {},
        id="schema-valued",
    ),
    pytest.param(
        "#/components/schemas/Other",
        {"/type": "object"},
        {"/properties/$ref": "#/components/schemas/Other"},
        id="string-valued",
    ),
]


def schema_with_dollar_ref_property(value):
    return {
        "Named": {"type": "object", "properties": {"$ref": value}},
        "Other": {"type": "string"},
    }


@pytest.mark.parametrize(("value", "filterable", "other"), DOLLAR_REF_PROPERTIES)
def test_property_named_dollar_ref_inside_a_properties_map_is_a_plain_value(value, filterable, other):
    record = record_of(build(schema_with_dollar_ref_property(value)), "Named")
    assert (record.filterable, record.other, ref_edges(record)) == (filterable, other, [])


@pytest.mark.parametrize(("value", "filterable", "other"), DOLLAR_REF_PROPERTIES)
def test_property_named_dollar_ref_inside_a_properties_map_gets_no_diagnostic(value, filterable, other):
    graph = build(schema_with_dollar_ref_property(value))
    assert [(diagnostic.code, diagnostic.pointer) for diagnostic in graph.diagnostics] == []


@pytest.mark.parametrize(
    ("keyword", "key"),
    [
        pytest.param("properties", "x-ms-client-flatten", id="properties"),
        pytest.param("patternProperties", "x-pattern", id="pattern-properties"),
        pytest.param("$defs", "x-alias", id="defs"),
    ],
)
def test_extension_like_key_inside_a_name_map_is_a_name_whose_reference_is_followed(keyword, key):
    schemas = {
        "Holder": {"type": "object", keyword: {key: {"$ref": "#/components/schemas/Target"}}},
        "Target": {"type": "string"},
    }
    record = record_of(build(schemas), "Holder")
    assert ref_edges(record) == [
        ("/" + keyword + "/" + key + "/$ref", "#/components/schemas/Target", SCHEMAS + "Target")
    ]


def test_extension_key_directly_in_a_schema_keeps_its_reference_opaque():
    schemas = {
        "Holder": {"type": "object", "x-ms-extension": {"$ref": "#/components/schemas/Target"}},
        "Target": {"type": "string"},
    }
    graph = build(schemas)
    record = record_of(graph, "Holder")
    assert (record.other, ref_edges(record), [diagnostic.code for diagnostic in graph.diagnostics]) == (
        {"/x-ms-extension/$ref": "#/components/schemas/Target"},
        [],
        [],
    )
