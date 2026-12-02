"""Codegen reads an adapter manifest and writes one retriever class per entry, bound to the entry's metaschema and
adapter, without the network (core-promotion spec, requirements 1 to 3, 43, 72 and 74)."""

import subprocess
import sys

import pytest

from jsonrag.adapter import dump_adapter
from jsonrag.codegen import write_retrievers

OAS_3_1 = "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23"
OAS_3_1_DIALECT = "https://spec.openapis.org/oas/3.1/dialect/2024-11-10"
DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
DRAFT_2019_09 = "https://json-schema.org/draft/2019-09/schema"
DRAFT_07 = "http://json-schema.org/draft-07/schema#"
DRAFT_06 = "http://json-schema.org/draft-06/schema#"
DRAFT_04 = "http://json-schema.org/draft-04/schema#"

LENIENT_ADAPTER = """
from jsonrag.adapter import Adapter


class LenientAdapter(Adapter):
    def accepts_version(self, declared):
        return True
"""


def read_id(metaschema):
    """A metaschema's own identifier: `$id`, or `id` in the draft-04 metaschemas, without an empty fragment."""
    return metaschema.get("$id", metaschema.get("id")).rstrip("#")


@pytest.mark.parametrize(
    ("class_name", "metaschema_id"),
    [
        pytest.param("Swagger20Retriever", "http://swagger.io/v2/schema.json", id="swagger-2.0"),
        pytest.param("OpenAPI30Retriever", "https://spec.openapis.org/oas/3.0/schema/2024-10-18", id="oas-3.0"),
        pytest.param("OpenAPI31Retriever", OAS_3_1, id="oas-3.1"),
    ],
)
def test_product_class_is_bound_to_its_own_bundled_metaschema(
    class_name, metaschema_id, product_manifest_copy, import_file
):
    module = import_file(write_retrievers(product_manifest_copy))
    assert read_id(getattr(module, class_name).metaschema) == metaschema_id


@pytest.mark.parametrize(
    ("class_name", "accepted"),
    [
        pytest.param("Swagger20Retriever", ["2.0"], id="swagger-2.0"),
        pytest.param("OpenAPI30Retriever", ["3.0.3"], id="oas-3.0"),
        pytest.param("OpenAPI31Retriever", ["3.1.0"], id="oas-3.1"),
    ],
)
def test_product_class_is_bound_to_the_mapping_for_its_version(
    class_name, accepted, product_manifest_copy, import_file
):
    module = import_file(write_retrievers(product_manifest_copy))
    adapter = getattr(module, class_name).adapter
    assert [version for version in ("2.0", "3.0.3", "3.1.0") if adapter.accepts_version(version)] == accepted


def test_codegen_writes_one_class_per_entry_beside_the_manifest(project, import_file):
    manifest = project.list_entries({"class": "KitchenRetriever"}, {"class": "PantryRetriever"})
    written = write_retrievers(manifest)
    module = import_file(written)
    assert (written, module.KitchenRetriever.__name__, module.PantryRetriever.__name__) == (
        project.root / "kitchen_retrievers.py",
        "KitchenRetriever",
        "PantryRetriever",
    )


def test_class_is_bound_to_a_metaschema_in_a_local_file(project, import_file, kitchen_metaschema):
    manifest = project.list_entries({"metaschema": "kitchen.schema.json"})
    module = import_file(write_retrievers(manifest))
    assert module.KitchenRetriever.metaschema == kitchen_metaschema


@pytest.mark.parametrize(
    "metaschema",
    [
        # A boolean here is valid in draft 4 and not in draft 2020-12, where exclusiveMinimum is a number.
        pytest.param({"$schema": DRAFT_04, "minimum": 1, "exclusiveMinimum": True}, id="valid-in-draft-4-alone"),
        pytest.param(
            {
                "$schema": DRAFT_2020_12,
                "$id": "https://kitchen.example/recipe-book/2",
                "properties": {"shelf": {"$ref": "#/$defs/shelf"}},
                "$defs": {"shelf": {"type": "string"}},
            },
            id="reference-within-the-file",
        ),
        # A value of dependencies is a schema or a list of property names.
        pytest.param(
            {"$schema": DRAFT_07, "dependencies": {"shelf": {"required": ["room"]}, "room": ["book"]}},
            id="draft-7-dependencies-of-both-kinds",
        ),
        # No $ref here is a reference: the first is a property's name, the others are data.
        pytest.param({"$schema": DRAFT_2020_12, "properties": {"$ref": {"type": "string"}}}, id="property-named-ref"),
        pytest.param({"$schema": DRAFT_2020_12, "const": {"$ref": "absent.schema.json"}}, id="constant-holding-ref"),
        pytest.param({"$schema": DRAFT_2020_12, "enum": [{"$ref": "absent.schema.json"}]}, id="enum-holding-ref"),
        pytest.param({"$schema": DRAFT_2020_12, "default": {"$ref": "absent.schema.json"}}, id="default-holding-ref"),
        pytest.param(
            {"$schema": DRAFT_2020_12, "examples": [{"$ref": "absent.schema.json"}]}, id="examples-holding-ref"
        ),
    ],
)
def test_class_is_bound_to_a_valid_local_metaschema_with_no_outside_reference(project, import_file, metaschema):
    project.write("valid.schema.json", metaschema)
    module = import_file(write_retrievers(project.list_entries({"metaschema": "valid.schema.json"})))
    assert module.KitchenRetriever.metaschema == metaschema


@pytest.mark.parametrize(
    "metaschema",
    [
        # A list under items is not valid in draft 2020-12, and a number under exclusiveMinimum is not in draft 4.
        pytest.param(
            {"$schema": DRAFT_06, "items": [{"type": "string"}], "exclusiveMinimum": 0},
            id="draft-6",
        ),
        pytest.param(
            {"$schema": DRAFT_2019_09, "items": [{"type": "string"}], "exclusiveMinimum": 0},
            id="draft-2019-09",
        ),
        pytest.param(
            {"$schema": OAS_3_1_DIALECT, "properties": {"shelf": {"type": "string"}}},
            id="bundled-oas-3.1-dialect",
        ),
    ],
)
def test_class_is_bound_to_a_local_metaschema_in_another_accepted_dialect(project, import_file, metaschema):
    project.write("accepted.schema.json", metaschema)
    module = import_file(write_retrievers(project.list_entries({"metaschema": "accepted.schema.json"})))
    assert module.KitchenRetriever.metaschema == metaschema


@pytest.mark.parametrize(
    "reference",
    [
        pytest.param(OAS_3_1, id="bundled-id"),
        pytest.param("shapes.schema.json#/$defs/shelf", id="local-file"),
    ],
)
def test_reference_in_a_local_metaschema_resolves_without_the_network(
    project, import_file, no_hosted_endpoint, reference
):
    project.write("shapes.schema.json", {"$schema": DRAFT_2020_12, "$defs": {"shelf": {"type": "string"}}})
    metaschema = {"$schema": DRAFT_2020_12, "title": "Recipe shelf", "properties": {"shelf": {"$ref": reference}}}
    project.write("referring.schema.json", metaschema)
    module = import_file(write_retrievers(project.list_entries({"metaschema": "referring.schema.json"})))
    assert module.KitchenRetriever.metaschema["title"] == "Recipe shelf"


def test_reference_in_a_subdirectory_metaschema_resolves_to_the_file_beside_it(project, import_file):
    (project.root / "schemas").mkdir()
    project.write("schemas/shapes.schema.json", {"$schema": DRAFT_2020_12, "type": "string"})
    reference = {"$ref": "shapes.schema.json"}
    metaschema = {"$schema": DRAFT_2020_12, "title": "Recipe shelf", "properties": {"shelf": reference}}
    project.write("schemas/kitchen.schema.json", metaschema)
    module = import_file(write_retrievers(project.list_entries({"metaschema": "schemas/kitchen.schema.json"})))
    assert module.KitchenRetriever.metaschema["title"] == "Recipe shelf"


def test_class_is_bound_to_a_local_metaschema_that_declares_no_dialect(project, import_file):
    # A number here is valid in draft 2020-12 and not in draft 4, where exclusiveMinimum is a boolean.
    metaschema = {
        "properties": {"servings": {"exclusiveMinimum": 0}, "shelf": {"$ref": "#/$defs/shelf"}},
        "$defs": {"shelf": {"type": "string"}},
    }
    project.write("undeclared.schema.json", metaschema)
    module = import_file(write_retrievers(project.list_entries({"metaschema": "undeclared.schema.json"})))
    assert module.KitchenRetriever.metaschema == metaschema


def test_local_metaschema_may_refer_to_a_file_that_declares_no_dialect(project, import_file):
    project.write("shapes.schema.json", {"$defs": {"shelf": {"type": "string"}}})
    reference = {"$ref": "shapes.schema.json#/$defs/shelf"}
    metaschema = {"$schema": DRAFT_2020_12, "title": "Recipe shelf", "properties": {"shelf": reference}}
    project.write("referring.schema.json", metaschema)
    module = import_file(write_retrievers(project.list_entries({"metaschema": "referring.schema.json"})))
    assert module.KitchenRetriever.metaschema["title"] == "Recipe shelf"


def test_class_is_bound_to_the_adapter_subclass_its_entry_names(project, import_file, add_adapter_module):
    add_adapter_module("kitchen_adapters", LENIENT_ADAPTER)
    manifest = project.list_entries({"adapter": "kitchen_adapters:LenientAdapter"})
    module = import_file(write_retrievers(manifest))
    assert dump_adapter(module.KitchenRetriever.adapter).overrides == ("accepts_version",)


def test_codegen_reads_a_bundled_metaschema_without_the_network(project, import_file, no_hosted_endpoint):
    manifest = project.list_entries({"metaschema": OAS_3_1})
    module = import_file(write_retrievers(manifest))
    assert read_id(module.KitchenRetriever.metaschema) == OAS_3_1


def test_codegen_command_writes_the_module_beside_the_manifest(project, import_file, kitchen_metaschema):
    manifest = project.list_entries({})
    completed = subprocess.run(
        [sys.executable, "-m", "jsonrag.codegen", str(manifest)], capture_output=True, text=True, check=False
    )
    assert completed.returncode == 0, completed.stderr
    assert import_file(project.root / "kitchen_retrievers.py").KitchenRetriever.metaschema == kitchen_metaschema
