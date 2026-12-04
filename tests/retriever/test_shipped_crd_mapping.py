"""The Kubernetes CRD v1 mapping the package ships and its bundled class (generalization spec, Behaviour 11, with
requirements 14 and 36 it leans on; ticket #139 criterion 3).

Criterion 3: `openAPIV3Schema` is a component schema of the OAS 3.0 Schema Object dialect, the field is the only primary
unit type, and the CRD version is a non-primary one. Each is observed through the mapping file loaded by load_mapping and
through find_pointers on a CRD of two versions built by the bundled class, so a path that selects the wrong place fails
however it is written. The CRDs are written here by hand, a few fields each; the default embedder is the hash embedder of
tests/conftest.py.
"""

import json
from pathlib import Path

import pytest
from document_set_fixtures import enter_specs, write_stream

from jsonrag import mapping as mapping_contracts
from jsonrag.known_retrievers import KubernetesCRDV1Retriever
from jsonrag.mapping import load_mapping
from jsonrag.metaschema import load_known
from jsonrag.validation import DocumentRefused, SkippedDocument

MAPPINGS = Path(mapping_contracts.__file__).parent / "mappings"
# The $id prefix of the OAS 3.0 document metaschema (tests/codegen/test_derive_real_samples.py names it); the
# Schema Object dialect is a different known metaschema (load_known: the product's own and the downloaded files).
OAS_3_0_SCHEMA = "https://spec.openapis.org/oas/3.0/schema/"

FIRST_ROOT = "/spec/versions/0/schema/openAPIV3Schema"
SECOND_ROOT = "/spec/versions/1/schema/openAPIV3Schema"

WIDGET_SCHEMA = {
    "type": "object",
    "properties": {
        "spec": {
            "type": "object",
            "required": ["replicas"],
            "properties": {"replicas": {"type": "integer", "description": "Number of replicas."}},
        }
    },
}

CONFIG_MAP = {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "settings"}, "data": {"mode": "fast"}}
SECRET = {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "token"}, "data": {"key": "c2VjcmV0"}}


def describe_crd(*version_names):
    """A CustomResourceDefinition with one version per name, each with the widget schema."""
    versions = [
        {"name": name, "served": True, "storage": position == 0, "schema": {"openAPIV3Schema": WIDGET_SCHEMA}}
        for position, name in enumerate(version_names)
    ]
    return {
        "apiVersion": "apiextensions.k8s.io/v1",
        "kind": "CustomResourceDefinition",
        "metadata": {"name": "widgets.example.com"},
        "spec": {
            "group": "example.com",
            "names": {"kind": "Widget", "listKind": "WidgetList", "plural": "widgets", "singular": "widget"},
            "scope": "Namespaced",
            "versions": versions,
        },
    }


@pytest.fixture(scope="module")
def crd_mapping():
    return load_mapping(MAPPINGS / "kubernetes_crd_v1.json")


@pytest.fixture(scope="module")
def two_versions():
    """The bundled class over a CRD of two versions, given as its text."""
    return KubernetesCRDV1Retriever(json.dumps(describe_crd("v1", "v2")))


def test_component_schemas_of_the_crd_mapping_are_each_versions_open_api_v3_schema(crd_mapping, two_versions):
    selected = {pointer for path in crd_mapping.component_schemas.paths for pointer in two_versions.find_pointers(path)}
    assert selected == {FIRST_ROOT, SECOND_ROOT}


def resolve_in_bundled(bundled, base, schema):
    """The schema a bundled metaschema stands for, each `$ref` followed (an absolute one by the $id it names, a
    fragment-only one within the current metaschema) until a schema without one; at most 10 hops."""
    for _ in range(10):
        if not isinstance(schema, dict) or "$ref" not in schema:
            return schema
        target, _, fragment = schema["$ref"].partition("#")
        if target:
            base = target
        schema = bundled[base]
        for token in [part for part in fragment.split("/") if part]:
            schema = schema[token.replace("~1", "/").replace("~0", "~")]
    raise AssertionError(f"more than 10 $ref hops from the dialect's metaschema, last at {base}")


def test_component_schemas_of_the_crd_mapping_are_read_under_the_oas_3_0_schema_dialect(crd_mapping):
    # Ruling: the spec does not say which URI names the dialect; ComponentSchemas.dialect is the $id a schema is
    # validated against, so it must be the $id of a bundled metaschema that is the Schema Object, not the OpenAPI
    # document's metaschema (a key starting with OAS_3_0_SCHEMA). The Schema Object is recognised by two fields only
    # it declares in OAS 3.0, `nullable` and `discriminator`, read on the schema the dialect's metaschema resolves to.
    dialect = crd_mapping.component_schemas.dialect
    bundled = load_known()
    assert dialect in bundled
    assert not dialect.startswith(OAS_3_0_SCHEMA)
    schema_object = resolve_in_bundled(bundled, dialect, bundled[dialect])
    schema_object_fields = schema_object.get("properties", {})
    assert "nullable" in schema_object_fields
    assert "discriminator" in schema_object_fields


def test_field_is_the_only_primary_unit_type_of_the_crd_mapping(crd_mapping):
    assert list(crd_mapping.primary_unit_types) == [crd_mapping.field_unit_type]


def test_crd_version_is_a_unit_type_that_is_not_primary(crd_mapping, two_versions):
    selecting_versions = [
        name
        for name, unit_type in crd_mapping.unit_types.items()
        if unit_type.path is not None
        and set(two_versions.find_pointers(unit_type.path)) == {"/spec/versions/0", "/spec/versions/1"}
    ]
    assert (len(selecting_versions), set(selecting_versions) & set(crd_mapping.primary_unit_types)) == (1, set())


@pytest.fixture
def specs(tmp_path, monkeypatch):
    enter_specs(tmp_path, monkeypatch)


def test_crd_class_lists_a_document_of_another_kind_in_a_stream_as_skipped(specs):
    # Requirement 14: a document that is not recognised is skipped and listed with its name and the value found.
    stream = write_stream("install.yaml", describe_crd("v1"), CONFIG_MAP)
    retriever = KubernetesCRDV1Retriever(stream)
    # A stream's document is named by its position; whether counting starts at 0 or 1 the spec does not say.
    assert set(retriever.skipped) in (
        {SkippedDocument(name="specs/install.yaml[1]", found="ConfigMap")},
        {SkippedDocument(name="specs/install.yaml[2]", found="ConfigMap")},
    )


def test_crd_class_holds_the_crd_of_a_stream_with_another_kind(specs):
    stream = write_stream("install.yaml", CONFIG_MAP, describe_crd("v1"))
    retriever = KubernetesCRDV1Retriever(stream)
    inner = sorted(pointer.rpartition("#")[2] for pointer in retriever.find_pointers("$.spec.names.kind"))
    assert inner == ["/spec/names/kind"]


def test_crd_class_refuses_one_document_of_another_kind_passed_alone():
    # Requirement 36: "One document passed alone that is not recognised is refused."
    with pytest.raises(DocumentRefused):
        KubernetesCRDV1Retriever(json.dumps(CONFIG_MAP))


def test_crd_class_refuses_a_set_with_no_crd_naming_the_value_found_in_each(specs):
    # Requirement 36: "A set with no recognised document is refused, with the value found in each."
    stream = write_stream("install.yaml", CONFIG_MAP, SECRET)
    with pytest.raises(DocumentRefused) as refusal:
        KubernetesCRDV1Retriever(stream)
    assert ("ConfigMap" in str(refusal.value), "Secret" in str(refusal.value)) == (True, True)
