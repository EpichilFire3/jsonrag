"""Where the real documents of the four shipped mappings live, and the caller's classes for the two formats whose
metaschema is not bundled.

Every fetched document is read by absolute path from the main checkout, eval/corpus/data's root (the `corpus_root`
fixture of tests/conftest.py, `parents[2]`); nothing is copied into the repository or written there. A file that is
absent makes the test skip, with `skip_unless_present` of tests/missing_file_skip.py, naming it and the command that
fills it. The annotations committed under eval/corpus/annotations are read from the checkout under test, CHECKOUT. The
Postman 2.1 and SARIF 2.1.0 metaschemas are the files the download command leaves in the metaschema directory, so the
SARIF mapping is tested on the file a caller gets: a manifest in a temporary project names a copy of each with the mapping
file the package ships, and codegen writes the two classes. CycloneDX 1.5 and Kubernetes CRD v1 are the shipped classes.
"""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import yaml
from missing_file_skip import skip_unless_present

from jsonrag import mapping as mapping_contracts
from jsonrag.codegen import write_retrievers
from jsonrag.metaschema_files import metaschema_directory

MAPPINGS = Path(mapping_contracts.__file__).parent / "mappings"
# The checkout the tests run in: the committed files of eval/corpus/annotations are read from it, not from the main
# checkout.
CHECKOUT = Path(__file__).resolve().parents[2]
# No fetch lock fills the SARIF logs: a test that reads one skips, naming it.
PROBE = Path("eval/corpus/data/downloads/probe")
# Absolute paths, the files `python -m jsonrag.download_metaschemas` leaves: joined to the main checkout they stay as
# they are.
POSTMAN_METASCHEMA = metaschema_directory() / "postman-2.1.0-collection.json"
SARIF_METASCHEMA = metaschema_directory() / "sarif-schema-2.1.0.json"
# Filled by `uv run eval/corpus/fetch_unseen.py crd_cyclonedx_sources.lock.json`.
SBOMS = (
    Path("eval/corpus/data/downloads/cyclonedx/cdx_keycloak.json"),
    Path("eval/corpus/data/downloads/cyclonedx/cdx_juice.json"),
)
SARIF_LOGS = (PROBE / "docs" / "sarif_tslint.json", PROBE / "docs" / "sarif_cwe.json")
POSTMAN_COLLECTIONS = Path("eval/corpus/data/w-pm")
COLLECTION_SUFFIX = ".postman_collection.json"
REFUSED_COLLECTIONS = (
    "Krusty84__Teamcenter_REST_API.postman_collection.json",
    "decodableco__decodable-apis.postman_collection.json",
)
# The three CRD documents the fetch leaves.
WORKLOAD = Path("eval/corpus/data/downloads/crd")
WORKLOAD_FILES = ("argocd_install.yaml", "certmanager_install.yaml", "prometheuses_crd.yaml")


def read_file(path):
    return skip_unless_present(path).read_text(encoding="utf-8")


def read_json(path):
    return json.loads(read_file(path))


def read_stream(path):
    """Every document of a YAML stream, in order, an empty document included as None."""
    return list(yaml.safe_load_all(read_file(path)))


def is_definition(document):
    return isinstance(document, dict) and document.get("kind") == "CustomResourceDefinition"


def count_request_items(items):
    """The request items of a Postman item list, folders walked: the entries that hold `request`, which are a
    collection's primary units."""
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
    """The three CRD files, each checked present: a missing one skips, naming it, before any path reaches a class."""
    return [skip_unless_present(main_checkout / WORKLOAD / name) for name in WORKLOAD_FILES]


def read_definitions(main_checkout):
    """The CustomResourceDefinition documents of the three workload files, in file order."""
    return [
        document for path in workload_paths(main_checkout) for document in read_stream(path) if is_definition(document)
    ]


def bind_caller_classes(main_checkout, directory, load):
    """Codegen's classes for the caller's Postman and SARIF metaschemas with the shipped mappings, as `postman` and
    `sarif`. `load` imports the module codegen writes: the function of the shared `importing_files` (tests/conftest.py),
    which drops it from sys.modules when its block ends."""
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
    module = load(write_retrievers(manifest))
    return SimpleNamespace(postman=module.CallerPostmanRetriever, sarif=module.CallerSarifRetriever)
