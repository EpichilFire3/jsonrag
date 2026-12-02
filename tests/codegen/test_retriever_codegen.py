"""Codegen reads an adapter manifest and writes one retriever class per entry, bound to the entry's metaschema and
adapter, without the network (core-promotion spec, requirements 1 to 3)."""

import subprocess
import sys

import pytest

from jsonrag.adapter import dump_adapter
from jsonrag.codegen import write_retrievers

OAS_3_1 = "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23"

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
