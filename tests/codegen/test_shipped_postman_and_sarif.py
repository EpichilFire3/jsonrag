"""The product ships classes for Postman 2.1 and SARIF 2.1.0 beside CycloneDX 1.5, and the $id of their downloaded
metaschemas is accepted in a manifest and by the derive command (generalization spec, Addendum 2, Behaviour 53 and 54, with
the primary unit types of the table of Behaviour 3; ticket criterion 5).

The documents are written here, a few fields each. Every build has every network connection refused and passes the hash
embedder of tests/conftest.py as its default, which needs no download. The classes' metaschemas are read from this machine's
directory, as the download command left it.
"""

import json

import pytest

from jsonrag.codegen import write_retrievers
from jsonrag.derive import write_mapping
from jsonrag.known_retrievers import CycloneDX15Retriever, Postman21Retriever, SARIF210Retriever
from jsonrag.mapping import load_mapping

COLLECTION = {
    "info": {"name": "Shop", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
    "item": [
        {
            "name": "List orders",
            "request": {
                "method": "GET",
                "url": "https://shop.example/orders",
                "description": "Every order of the shop, the newest order first.",
            },
        },
        {
            "name": "Add order",
            "request": {
                "method": "POST",
                "url": "https://shop.example/orders",
                "description": "Places one order for the customer who is signed in.",
            },
        },
    ],
}
SARIF_LOG = {
    "version": "2.1.0",
    "runs": [
        {
            "tool": {"driver": {"name": "lint", "rules": [{"id": "L1", "shortDescription": {"text": "Unused name"}}]}},
            "results": [{"ruleId": "L1", "message": {"text": "The name total is never read."}}],
        }
    ],
}
SBOM = {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "version": 1,
    "components": [{"type": "library", "name": "zlib", "version": "1.3.1"}],
}


def read_id(retriever_class):
    """The $id of the class's metaschema (id in draft 4), an empty fragment left off."""
    metaschema = retriever_class.metaschema
    return metaschema.get("$id", metaschema.get("id")).rstrip("#")


@pytest.mark.parametrize(
    ("retriever_class", "document", "units"),
    [
        pytest.param(Postman21Retriever, COLLECTION, {"/item/0", "/item/1"}, id="postman-request-items"),
        pytest.param(
            SARIF210Retriever,
            SARIF_LOG,
            {"/runs/0/results/0", "/runs/0/tool/driver/rules/0"},
            id="sarif-results-and-rule-definitions",
        ),
        pytest.param(CycloneDX15Retriever, SBOM, {"/components/0"}, id="cyclonedx-components"),
    ],
)
def test_shipped_class_ranks_the_primary_units_of_its_format_offline(
    no_hosted_endpoint, retriever_class, document, units
):
    context = retriever_class(json.dumps(document)).retrieve("what is listed here")
    assert {result.pointers[0] for result in context.results} == units


@pytest.mark.parametrize(
    "shipped", [pytest.param(Postman21Retriever, id="postman-2.1"), pytest.param(SARIF210Retriever, id="sarif-2.1.0")]
)
def test_id_of_a_downloaded_metaschema_is_accepted_in_a_manifest(project, import_file, no_hosted_endpoint, shipped):
    manifest = project.list_entries({"metaschema": read_id(shipped)})
    bound = import_file(write_retrievers(manifest)).KitchenRetriever
    assert bound.metaschema == shipped.metaschema


def test_id_of_a_downloaded_metaschema_is_accepted_by_the_derive_command(project, no_hosted_endpoint):
    sample = project.write("shop.postman_collection.json", COLLECTION)
    output = write_mapping(read_id(Postman21Retriever), [sample], project.root / "derived.mapping.json")
    assert load_mapping(output).primary_unit_types == ("item",)
