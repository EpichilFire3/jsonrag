"""Where the real documents of the four shipped mappings live, and the caller's classes for the two formats whose
metaschema is not bundled (generalization spec, Behaviour 11 and 30; ticket #139 criteria 1, 4 and 6).

Everything real is read by absolute path from the main checkout, eval/corpus/data's root (the `corpus_root` fixture of
tests/conftest.py, `parents[2]`); nothing is copied into the repository or written there. The
Postman 2.1 and SARIF 2.1.0 metaschemas are the caller's files (the probes' meta/postman.json and meta/sarif.json): a
manifest in a temporary project names a copy of each with the mapping file the package ships, and codegen writes the
two classes. CycloneDX 1.5 and Kubernetes CRD v1 are the bundled classes.
"""

import importlib
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from jsonrag import mapping as mapping_contracts
from jsonrag.codegen import write_retrievers

MAPPINGS = Path(mapping_contracts.__file__).parent / "mappings"
PROBE = Path(".epf3/experiment/generalization-probes/probe")
POSTMAN_METASCHEMA = PROBE / "meta" / "postman.json"
SARIF_METASCHEMA = PROBE / "meta" / "sarif.json"
SBOMS = (PROBE / "docs" / "cdx_keycloak.json", PROBE / "docs" / "cdx_juice.json")
SARIF_LOGS = (PROBE / "docs" / "sarif_tslint.json", PROBE / "docs" / "sarif_cwe.json")
POSTMAN_COLLECTIONS = Path("eval/corpus/data/w-pm")
COLLECTION_SUFFIX = ".postman_collection.json"
REFUSED_COLLECTIONS = (
    "Krusty84__Teamcenter_REST_API.postman_collection.json",
    "decodableco__decodable-apis.postman_collection.json",
)
WORKLOAD = Path(".epf3/experiment/crd-units/workload/documents")
WORKLOAD_FILES = ("argocd_install.yaml", "certmanager_install.yaml", "prometheuses_crd.yaml")


def read_file(path):
    if not path.is_file():
        pytest.fail(f"no file at {path}; this test reads it and fails without it")
    return path.read_text(encoding="utf-8")


def read_json(path):
    return json.loads(read_file(path))


def read_stream(path):
    """Every document of a YAML stream, in order, an empty document included as None."""
    return list(yaml.safe_load_all(read_file(path)))


def is_definition(document):
    return isinstance(document, dict) and document.get("kind") == "CustomResourceDefinition"


def count_request_items(items):
    """The request items of a Postman item list, folders walked: the entries that hold `request` (the primary units,
    Behaviour 3's table "Postman 2.1 | request item")."""
    return sum(
        1 if "request" in entry else count_request_items(entry.get("item") or [])
        for entry in items
        if isinstance(entry, dict)
    )


def first_request_position(items, prefix=()):
    """The item indexes, outermost first, of the first request item in document order, or None."""
    for position, entry in enumerate(items):
        if not isinstance(entry, dict):
            continue
        here = (*prefix, position)
        if "request" in entry:
            return here
        found = first_request_position(entry.get("item") or [], here)
        if found is not None:
            return found
    return None


def workload_paths(main_checkout):
    return [main_checkout / WORKLOAD / name for name in WORKLOAD_FILES]


def read_definitions(main_checkout):
    """The CustomResourceDefinition documents of the three workload files, in file order."""
    return [document for path in workload_paths(main_checkout) for document in read_stream(path) if is_definition(document)]


def bind_caller_classes(main_checkout, directory, patch):
    """Codegen's classes for the caller's Postman and SARIF metaschemas with the shipped mappings, as `postman` and
    `sarif`. `patch` holds the import path for as long as the caller keeps it; the module is dropped from sys.modules
    when the caller calls the returned `forget`."""
    (directory / "postman.schema.json").write_text(read_file(main_checkout / POSTMAN_METASCHEMA), encoding="utf-8")
    (directory / "sarif.schema.json").write_text(read_file(main_checkout / SARIF_METASCHEMA), encoding="utf-8")
    shutil.copy(MAPPINGS / "postman_2_1.json", directory / "postman_2_1.json")
    shutil.copy(MAPPINGS / "sarif_2_1_0.json", directory / "sarif_2_1_0.json")
    entries = [
        {"class": "CallerPostmanRetriever", "metaschema": "postman.schema.json", "mapping": "postman_2_1.json"},
        {"class": "CallerSarifRetriever", "metaschema": "sarif.schema.json", "mapping": "sarif_2_1_0.json"},
    ]
    manifest = directory / "caller_retrievers.json"
    manifest.write_text(json.dumps({"schema_version": "0.1.0", "entries": entries}), encoding="utf-8")
    module_path = write_retrievers(manifest)
    patch.syspath_prepend(str(module_path.parent))
    importlib.invalidate_caches()
    module = importlib.import_module(module_path.stem)
    return SimpleNamespace(
        postman=module.CallerPostmanRetriever,
        sarif=module.CallerSarifRetriever,
        forget=lambda: sys.modules.pop(module_path.stem, None),
    )
