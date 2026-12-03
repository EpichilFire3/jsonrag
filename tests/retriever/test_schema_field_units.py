"""The fields of a component schema that nothing else uses are units (generalization spec, Behaviour 22), observed through
the CRD mapping the package ships and a retriever's public calls.

A field is a schema reached from the component schema's root, the root left out, through properties, items and
additionalProperties. It is a unit when it has a description; when no field above it and none below it has one; or when
it is a property in the first two levels and no field above it has one. A field result in a `retrieve` list shows the
field's own keywords and its children's names; `get` on its pointer gives the whole subtree. The one view a field
unit is ranked by holds the same; it is read at the Embedder boundary, from the texts a recording hash embedder gets.

The CRDs here are written by hand, a few fields each, and the retriever class is bound to a minimal metaschema written
here (ledger ruling). The described schema has exactly ten field units, so a top 10 restricted to the field type holds all
of them; the schema without descriptions has seven fields.
"""

import json
from pathlib import Path

import pytest

from jsonrag import mapping as mapping_contracts
from jsonrag.adapter import Adapter
from jsonrag.mapping import load_mapping
from jsonrag.retriever import Retriever

MAPPINGS = Path(mapping_contracts.__file__).parent / "mappings"

CRD_METASCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://example.invalid/custom-resource-definition/1",
    "type": "object",
}

ROOT = "/spec/versions/0/schema/openAPIV3Schema"
SPEC = f"{ROOT}/properties/spec"
REPLICAS = f"{SPEC}/properties/replicas"
PAUSED = f"{SPEC}/properties/paused"
PORTS = f"{SPEC}/properties/ports"
PORT_ITEM = f"{PORTS}/items"
PORT = f"{PORT_ITEM}/properties/port"
PROTOCOL = f"{PORT_ITEM}/properties/protocol"
LABELS = f"{SPEC}/properties/labels"
LABEL_VALUE = f"{LABELS}/additionalProperties"
STATUS = f"{ROOT}/properties/status"
HEALTH = f"{STATUS}/properties/health"
PROBE = f"{HEALTH}/properties/probe"
NOTE = f"{PROBE}/properties/note"
EXTRA = f"{ROOT}/properties/extra"
DEEP = f"{EXTRA}/properties/deep"
DEEPER = f"{DEEP}/properties/deeper"

WIDGET_SCHEMA = {
    "type": "object",
    "description": "A widget.",
    "properties": {
        "spec": {
            "type": "object",
            "description": "The desired widget.",
            "properties": {
                "replicas": {"type": "integer", "description": "Number of replicas."},
                "paused": {"type": "boolean"},
                "ports": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "port": {"type": "integer", "description": "Port number."},
                            "protocol": {"type": "string"},
                        },
                    },
                },
                "labels": {
                    "type": "object",
                    "additionalProperties": {"type": "string", "description": "A label value."},
                },
            },
        },
        "status": {
            "type": "object",
            "properties": {
                "health": {
                    "type": "object",
                    "properties": {
                        "probe": {
                            "type": "object",
                            "properties": {"note": {"type": "string", "description": "What the probe saw."}},
                        }
                    },
                }
            },
        },
        "extra": {
            "type": "object",
            "properties": {"deep": {"type": "object", "properties": {"deeper": {"type": "string"}}}},
        },
    },
}

WIDGET_FIELD_UNITS = {SPEC, REPLICAS, PORT, LABEL_VALUE, STATUS, HEALTH, NOTE, EXTRA, DEEP, DEEPER}

GENERATORS = f"{ROOT}/properties/spec/properties/generators"
TEMPLATE = f"{ROOT}/properties/spec/properties/template"

BARE_SCHEMA = {
    "type": "object",
    "properties": {
        "spec": {
            "type": "object",
            "properties": {
                "generators": {
                    "type": "array",
                    "items": {"type": "object", "properties": {"list": {"type": "object"}}},
                },
                "template": {"type": "object", "additionalProperties": {"type": "string"}},
            },
        },
        "status": {"type": "object"},
    },
}

BARE_FIELD_UNITS = {
    f"{ROOT}/properties/spec",
    GENERATORS,
    f"{GENERATORS}/items",
    f"{GENERATORS}/items/properties/list",
    TEMPLATE,
    f"{TEMPLATE}/additionalProperties",
    f"{ROOT}/properties/status",
}


def write_crd(plural, kind, schema):
    """A CustomResourceDefinition of one version whose schema is the one given, as JSON text."""
    return json.dumps(
        {
            "apiVersion": "apiextensions.k8s.io/v1",
            "kind": "CustomResourceDefinition",
            "metadata": {"name": f"{plural}.example.com"},
            "spec": {
                "group": "example.com",
                "names": {"kind": kind, "listKind": f"{kind}List", "plural": plural, "singular": kind.lower()},
                "scope": "Namespaced",
                "versions": [{"name": "v1", "served": True, "storage": True, "schema": {"openAPIV3Schema": schema}}],
            },
        }
    )


@pytest.fixture(scope="module")
def crd_mapping():
    return load_mapping(MAPPINGS / "kubernetes_crd_v1.json")


@pytest.fixture(scope="module")
def crd_retriever_class(crd_mapping):
    attributes = {"metaschema": CRD_METASCHEMA, "adapter": Adapter(crd_mapping)}
    return type("WidgetDefinitionRetriever", (Retriever,), attributes)


@pytest.fixture(scope="module")
def widget(crd_retriever_class):
    return crd_retriever_class(write_crd("widgets", "Widget", WIDGET_SCHEMA))


@pytest.fixture(scope="module")
def widget_fields(widget, crd_mapping):
    """The field results of one ranked list, by unit pointer."""
    context = widget.retrieve("how many replicas", types=[crd_mapping.field_unit_type])
    return {match.pointers[0]: match for match in context.results}


def test_field_units_are_exactly_the_fields_the_rule_selects(widget_fields):
    assert set(widget_fields) == WIDGET_FIELD_UNITS


@pytest.mark.parametrize(
    ("pointer", "is_unit"),
    [
        pytest.param(REPLICAS, True, id="described"),
        pytest.param(PORT, True, id="described-under-items"),
        pytest.param(LABEL_VALUE, True, id="described-additional-properties"),
        pytest.param(STATUS, True, id="first-level-nothing-described-above"),
        pytest.param(HEALTH, True, id="second-level-nothing-described-above"),
        pytest.param(DEEPER, True, id="third-level-nothing-described-above-or-below"),
        pytest.param(ROOT, False, id="root-left-out"),
        pytest.param(PAUSED, False, id="second-level-under-a-described-field"),
        pytest.param(PORT_ITEM, False, id="items-under-a-described-field"),
        pytest.param(PROTOCOL, False, id="undescribed-under-items-under-a-described-field"),
        pytest.param(PROBE, False, id="third-level-described-below"),
    ],
)
def test_field_is_a_unit_by_the_rule_it_meets(widget_fields, pointer, is_unit):
    assert (pointer in widget_fields) is is_unit


def test_every_field_of_a_schema_without_descriptions_is_a_unit(crd_retriever_class, crd_mapping):
    retriever = crd_retriever_class(write_crd("generators", "Generator", BARE_SCHEMA))
    context = retriever.retrieve("which generators", types=[crd_mapping.field_unit_type])
    assert {match.pointers[0] for match in context.results} == BARE_FIELD_UNITS


def test_field_result_is_named_by_the_enclosing_unit_and_its_field_path(widget_fields):
    name = widget_fields[REPLICAS].display_name
    assert (name.endswith("spec.replicas"), name.removesuffix("spec.replicas").strip() != "") == (True, True)


@pytest.mark.parametrize(
    ("pointer", "marker", "field"),
    [
        pytest.param(PORT, "[]", "port", id="items"),
        pytest.param(LABEL_VALUE, "{}", "labels", id="additional-properties"),
    ],
)
def test_field_name_marks_items_and_additional_properties(widget_fields, pointer, marker, field):
    name = widget_fields[pointer].display_name
    assert (marker in name, field in name) == (True, True)


def test_field_result_shows_its_type_and_description(widget_fields):
    text = widget_fields[REPLICAS].text
    assert ("integer" in text, "Number of replicas." in text) == (True, True)


def test_field_result_leaves_out_its_neighbours(widget_fields):
    text = widget_fields[REPLICAS].text
    assert [neighbour for neighbour in ("paused", "Port number.", "The desired widget.") if neighbour in text] == []


def test_field_result_lists_its_children_by_name(widget_fields):
    text = widget_fields[SPEC].text
    assert [child for child in ("replicas", "paused", "ports", "labels") if child not in text] == []


def test_field_result_leaves_out_its_childrens_subtrees(widget_fields):
    text = widget_fields[SPEC].text
    inside = ("Number of replicas.", "Port number.", "A label value.", "boolean")
    assert [keyword for keyword in inside if keyword in text] == []


SPEC_CHILDREN = ("replicas", "paused", "ports", "labels")
# Below spec's children: a name further down (ports, its items, protocol) and keywords of the children's subtrees.
SPEC_SUBTREE = ("protocol", "Number of replicas.", "Port number.", "A label value.", "boolean")


def test_field_unit_view_holds_its_own_keywords_and_its_childrens_names_only(
    crd_retriever_class, crd_mapping, make_hash_embedder, tmp_path
):
    embedded = []

    class RecordingEmbedder(make_hash_embedder):
        """The hash embedder, noting every document text it is given: each unit's view text."""

        def embed(self, texts, mode):
            if mode == "document":
                embedded.extend(texts)
            return super().embed(texts, mode)

    retriever = crd_retriever_class(
        write_crd("widgets", "Widget", WIDGET_SCHEMA), embedder=RecordingEmbedder(), cache_directory=tmp_path
    )
    retriever.retrieve("how many replicas", types=[crd_mapping.field_unit_type])
    views = {
        text
        for text in embedded
        if "The desired widget." in text
        and all(child in text for child in SPEC_CHILDREN)
        and not any(below in text for below in SPEC_SUBTREE)
    }
    assert len(views) == 1


def test_get_on_a_field_pointer_gives_its_whole_subtree(widget):
    text = widget.get(SPEC).text
    inside = ("Number of replicas.", "Port number.", "A label value.", "boolean")
    assert [keyword for keyword in inside if keyword not in text] == []


def test_crd_mapping_gives_its_field_units_a_type_with_no_path(crd_mapping):
    assert crd_mapping.unit_types[crd_mapping.field_unit_type].path is None


@pytest.mark.parametrize("file", ["swagger_2_0.json", "openapi_3_0.json", "openapi_3_1.json"])
def test_openapi_mappings_state_no_field_units_and_no_further_primary_types(file):
    mapping = load_mapping(MAPPINGS / file)
    assert (mapping.field_unit_type, mapping.further_primary_unit_types) == (None, ())
