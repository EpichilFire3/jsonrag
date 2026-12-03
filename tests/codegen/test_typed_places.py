"""Every value has its place and the datatypes that place declares, and every argument that takes a key also takes a
place written <owner>.<key> (generalization spec, Behaviour 19 and 20, Failure 43).

The inventory is a small metaschema shaped like a software bill of materials: a component and an external reference
both have a `type`, with different values. Three libraries stand in for 903. A second file of the metaschema defines a
`hash` under the same name as the first file does. Nothing in it is a real format.
"""

import json

import pytest

from jsonrag.search_arguments import SearchRefused

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
OAS_3_1_DIALECT = "https://spec.openapis.org/oas/3.1/dialect/2024-11-10"
STRING = {"type": "string"}

INVENTORY = {
    "$schema": DRAFT_2020_12,
    "type": "object",
    "required": ["components"],
    "properties": {
        "version": STRING,
        "components": {"type": "array", "items": {"$ref": "#/$defs/component"}},
    },
    "$defs": {
        "component": {
            "type": "object",
            "required": ["type", "name"],
            "properties": {
                "type": {"enum": ["library", "application"]},
                "name": STRING,
                "version": STRING,
                "approved": {"const": True},
                "required": {"type": "boolean"},
                "build.tool": STRING,
                "builds": {"type": "array", "items": {"$ref": "#/$defs/build"}},
                "externalReferences": {"type": "array", "items": {"$ref": "#/$defs/externalReference"}},
                "evidence": {
                    "type": "object",
                    "properties": {
                        "identity": {"type": "object", "properties": {"field": {"enum": ["name", "version"]}}}
                    },
                },
                "licenses": {
                    "type": "array",
                    "items": {"type": "object", "properties": {"license": {"$ref": "#/$defs/license"}}},
                },
                "hashes": {"type": "array", "items": {"$ref": "#/$defs/hash"}},
                "rules": {"type": "array", "items": {"$ref": "#/$defs/rule"}},
                "schema": {"type": "object"},
            },
        },
        "build": {"type": "object", "properties": {"tool": {"enum": ["ninja", "make"]}}},
        "externalReference": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": ["vcs", "website"]},
                "url": STRING,
                "field": STRING,
                "hashes": {"type": "array", "items": {"$ref": "extra.schema.json#/$defs/hash"}},
            },
        },
        # Two branches of one object, both declaring url.
        "license": {
            "type": "object",
            "oneOf": [
                {"required": ["id"], "properties": {"id": {"enum": ["MIT"]}, "url": STRING}},
                {"required": ["name"], "properties": {"name": STRING, "url": STRING}},
            ],
        },
        "hash": {"type": "object", "properties": {"alg": {"enum": ["SHA-1", "SHA-256"]}}},
        "rule": {"type": "object", "properties": {"required": {"type": "array", "items": STRING}}},
    },
}
EXTRA = {
    "$schema": DRAFT_2020_12,
    "$defs": {"hash": {"type": "object", "properties": {"alg": {"enum": ["MD5"]}}}},
}

DOCUMENT = {
    "version": "1.6",
    "components": [
        {
            "type": "library",
            "name": "left-pad",
            "version": "1.0.0",
            "approved": True,
            "required": True,
            "build.tool": "make",
            "builds": [{"tool": "ninja"}],
            "externalReferences": [
                {"type": "vcs", "url": "https://vcs.example/left-pad", "field": "comment", "hashes": [{"alg": "MD5"}]}
            ],
            "evidence": {"identity": {"field": "name"}},
            "licenses": [{"license": {"id": "MIT", "url": "https://licenses.example/mit"}}],
            "hashes": [{"alg": "SHA-1"}, {"alg": "SHA-256"}],
            "rules": [{"required": ["name"]}],
            "schema": {"minLength": 2},
            "note": "hand-checked",
        },
        {
            "type": "library",
            "name": "right-pad",
            "externalReferences": [
                {"type": "vcs", "url": "https://vcs.example/right-pad"},
                {"type": "website", "url": "https://right-pad.example"},
            ],
            "licenses": [{"license": {"name": "Custom", "url": "https://licenses.example/custom"}}],
        },
        {"type": "library", "name": "center-pad"},
    ],
}


@pytest.fixture
def inventory(bind_class, inventory_mapping):
    """The inventory built by a class bound to the two-file metaschema, its component schemas under the bundled OAS 3.1
    dialect (a component schema's dialect is the $id of a bundled metaschema)."""
    inventory_mapping["component_schemas"] = {"paths": ["$.components[*].schema"], "dialect": OAS_3_1_DIALECT}
    retriever_class = bind_class(
        {"inventory.schema.json": INVENTORY, "extra.schema.json": EXTRA}, inventory_mapping, "inventory.schema.json"
    )
    return retriever_class(json.dumps(DOCUMENT))


def list_matches(hits):
    return sorted(match for hit in hits for match in hit.matches)


def test_place_lists_only_the_values_of_its_own_place(inventory):
    listed = inventory.list_values("component.type")
    assert (listed.values, listed.distinct, listed.rest) == ((("library", 3),), 1, 0)


def test_bare_key_lists_the_values_of_every_place(inventory):
    listed = inventory.list_values("type")
    assert (sorted(listed.values), listed.distinct, listed.rest) == (
        [("library", 3), ("vcs", 2), ("website", 1)],
        3,
        0,
    )


@pytest.mark.parametrize(
    ("place", "values"),
    [
        pytest.param("component.evidence.identity.field", [("name", 1)], id="key-of-an-unnamed-object"),
        pytest.param("$.version", [("1.6", 1)], id="key-of-the-root"),
        pytest.param(
            "license.url",
            [("https://licenses.example/custom", 1), ("https://licenses.example/mit", 1)],
            id="branches-of-one-object",
        ),
    ],
)
def test_address_selects_exactly_the_values_of_its_place(inventory, place, values):
    assert sorted(inventory.list_values(place).values) == values


def test_definitions_of_one_name_in_two_files_are_addressed_with_the_file_name_in_front(inventory):
    places = inventory.search_options().places["alg"]
    # The spec puts the file's name in front of the address and gives no other form; the stem is read as its first part.
    assert sorted(
        (address.split(".")[0], address.endswith("hash.alg"), count) for address, count in places.items()
    ) == [
        ("extra", True, 1),
        ("inventory", True, 2),
    ]


def test_search_options_list_the_places_of_a_key_with_several(inventory):
    assert inventory.search_options().places["type"] == {"component.type": 1, "externalReference.type": 2}


def test_declared_filter_key_with_several_places_is_listed_with_its_places(bind_class, inventory_mapping):
    inventory_mapping["filter_keys"] = ["type"]
    retriever_class = bind_class(
        {"inventory.schema.json": INVENTORY, "extra.schema.json": EXTRA}, inventory_mapping, "inventory.schema.json"
    )
    places = retriever_class(json.dumps(DOCUMENT)).search_options().places
    assert places["type"] == {"component.type": 1, "externalReference.type": 2}


def test_search_options_list_no_places_for_a_key_with_one(inventory):
    assert "approved" not in inventory.search_options().places


def test_filter_on_a_place_meets_only_the_values_of_that_place(inventory):
    # The bare key `type` would also meet the three component types; the place meets only the external references'.
    hits = inventory.search(filters=[{"key": "externalReference.type", "exists": True}])
    assert list_matches(hits) == [
        "/components/0/externalReferences/0/type",
        "/components/1/externalReferences/0/type",
        "/components/1/externalReferences/1/type",
    ]
    # library is a value of component.type only, so it does not occur for this place.
    with pytest.raises(SearchRefused, match="filters"):
        inventory.search(filters=[{"key": "externalReference.type", "in": ["library"]}])


def test_list_values_tool_takes_a_place(inventory):
    text, is_error = inventory.call_tool("list_values", {"key": "component.type"})
    assert (is_error, "library" in text, "vcs" in text, "website" in text) == (False, True, False, False)


def test_dotted_name_the_document_has_is_read_as_a_key(inventory):
    # build.tool is also the place of the build definition's tool, whose value is ninja.
    assert inventory.list_values("build.tool").values == (("make", 1),)


def test_unknown_place_is_refused(inventory):
    with pytest.raises(SearchRefused, match="key"):
        inventory.list_values("component.colour")


@pytest.mark.parametrize(
    ("condition", "matches"),
    [
        pytest.param(
            {"key": "component.type", "datatype": "string"},
            ["/components/0/type", "/components/1/type", "/components/2/type"],
            id="enum-without-type",
        ),
        pytest.param(
            {"key": "approved", "datatype": "boolean"}, ["/components/0/approved"], id="constant-without-type"
        ),
        pytest.param(
            {"key": "required", "datatype": "boolean"}, ["/components/0/required"], id="boolean-place-of-required"
        ),
        pytest.param(
            {"key": "required", "datatype": "array"}, ["/components/0/rules/0/required"], id="array-place-of-required"
        ),
        pytest.param(
            {"key": "minLength", "datatype": "integer"},
            ["/components/0/schema/minLength"],
            id="inside-a-component-schema",
        ),
    ],
)
def test_value_has_the_datatype_its_place_declares(inventory, condition, matches):
    assert list_matches(inventory.search(filters=[condition])) == matches


def test_value_the_metaschema_does_not_declare_has_no_metaschema_datatype(inventory):
    # note is a string in the document, and no place declares it.
    assert inventory.search(filters=[{"key": "note", "datatype": "string"}]) == []
