"""A shipped class or a known $id whose metaschema is missing or changed raises an error that names the metaschema and the
download command, at import, and a manifest of local files only needs no download.

Every case runs in a child process whose user has a home directory of its own, a copy of this machine's filled directory
with one file taken away or changed. What an error names matters and its wording does not, so a metaschema named by its
$id or by its file name is accepted. Where the file that is missing is one the class only refers to, the error may name
either metaschema.
"""

import json
import re

import pytest
from metaschema_homes import COMMAND_MODULE, find_entry, make_home, run_python

from jsonrag.metaschema_files import FILES, metaschema_directory

OAS_3_1 = "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23"
OAS_3_0 = "https://spec.openapis.org/oas/3.0/schema/2024-10-18"
OAS_3_1_OWN_FILE = "oas-3.1-schema-base.json"
OAS_3_1_REFERRED_FILE = "oas-3.1-meta.json"
# The one downloadable file whose $id is HL7's FHIR schema, which FHIRR4Retriever uses.
(FHIR_R4_FILE,) = [entry.name for entry in FILES if "hl7.org/fhir" in entry.id]

# Prints what the import raised. The error's own text is read, since a traceback would quote the class's source lines.
IMPORT_CLASS = """
import importlib, sys
try:
    getattr(importlib.import_module(sys.argv[1]), sys.argv[2])
except ValueError as error:
    print(type(error).__name__, error)
else:
    print("imported")
"""

IMPORT_EVERY_CLASS_OFFLINE = """
import socket
def refuse(*arguments, **options):
    raise SystemExit("the import opened a connection")
socket.socket.connect = socket.socket.connect_ex = socket.getaddrinfo = refuse
from jsonrag.known_retrievers import (
    CycloneDX15Retriever, FHIRR4Retriever, KubernetesCRDV1Retriever, Postman21Retriever, SARIF210Retriever
)
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
print("imported")
"""

# Imports the class, puts the file back when the import has failed, and imports it again in the same process. Prints
# what each import raised, or "imported", as one JSON list.
IMPORT_CLASS_BEFORE_AND_AFTER_THE_FILE_IS_BACK = """
import importlib, json, shutil, sys
module, class_name, source, destination = sys.argv[1:]
def attempt():
    try:
        getattr(importlib.import_module(module), class_name)
    except ValueError as error:
        return type(error).__name__ + " " + str(error)
    return "imported"
first = attempt()
shutil.copyfile(source, destination)
print(json.dumps([first, attempt()]))
"""

INVENTORY_METASCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {"components": {"type": "array", "items": {"type": "object"}}},
}

# Builds a document with the class codegen wrote, with an embedder that needs no file and no connection.
BUILD_LOCAL_CLASS = """
import numpy as np
from pathlib import Path
from jsonrag.protocols import Embedder

class FlatEmbedder(Embedder):
    model = "toy/flat"
    revision = "1111111111111111111111111111111111111111"
    input_limit = 512
    def count_tokens(self, texts, mode):
        return [1 for _ in texts]
    def embed(self, texts, mode):
        return np.full((len(texts), 4), 0.5, dtype=np.float32)

from kitchen_retrievers import KitchenRetriever
text = '{"components": [{"name": "valve"}, {"name": "gasket"}]}'
retriever = KitchenRetriever(text, embedder=FlatEmbedder(), cache_directory=Path("vectors").resolve())
print(retriever.aggregate().units)
"""


def take_away(path):
    path.unlink()


def add_a_space(path):
    """Still the same JSON, and another sha256."""
    path.write_bytes(path.read_bytes() + b" ")


@pytest.mark.parametrize(
    ("module", "class_name", "file", "spoil", "metaschema"),
    [
        pytest.param(
            "jsonrag.openapi_retrievers",
            "OpenAPI31Retriever",
            OAS_3_1_OWN_FILE,
            take_away,
            r"oas[-/]3\.1",
            id="own-file-missing",
        ),
        pytest.param(
            "jsonrag.openapi_retrievers",
            "OpenAPI31Retriever",
            OAS_3_1_OWN_FILE,
            add_a_space,
            r"oas[-/]3\.1",
            id="own-file-changed",
        ),
        pytest.param(
            "jsonrag.openapi_retrievers",
            "OpenAPI31Retriever",
            OAS_3_1_REFERRED_FILE,
            take_away,
            r"oas[-/]3\.1",
            id="referred-file-missing",
        ),
        pytest.param(
            "jsonrag.openapi_retrievers",
            "OpenAPI31Retriever",
            OAS_3_1_REFERRED_FILE,
            add_a_space,
            r"oas[-/]3\.1",
            id="referred-file-changed",
        ),
        pytest.param(
            "jsonrag.known_retrievers",
            "KubernetesCRDV1Retriever",
            find_entry(OAS_3_0).name,
            take_away,
            r"oas[-/]3\.0|crd|customresourcedefinition",
            id="dialect-of-the-component-schemas-missing",
        ),
        pytest.param(
            "jsonrag.known_retrievers",
            "FHIRR4Retriever",
            FHIR_R4_FILE,
            take_away,
            r"fhir",
            id="fhir-r4-file-missing",
        ),
        pytest.param(
            "jsonrag.known_retrievers",
            "FHIRR4Retriever",
            FHIR_R4_FILE,
            add_a_space,
            r"fhir",
            id="fhir-r4-file-changed",
        ),
    ],
)
def test_import_of_a_class_names_the_metaschema_and_the_command(tmp_path, module, class_name, file, spoil, metaschema):
    spoil(make_home(tmp_path / "home") / file)
    completed = run_python(tmp_path / "home", "-c", IMPORT_CLASS, module, class_name)
    raised = completed.stdout
    assert (
        raised.startswith("MetaschemaError"),
        COMMAND_MODULE in raised,
        bool(re.search(metaschema, raised, re.IGNORECASE)),
    ) == (True, True, True), raised + completed.stderr


@pytest.mark.parametrize("file", [OAS_3_1_OWN_FILE, OAS_3_1_REFERRED_FILE])
def test_import_that_failed_for_a_missing_file_works_in_the_same_process_once_the_file_is_there(tmp_path, file):
    # The import fails while the file is missing, and the same process imports the class once the file is in the
    # directory, so a failed import leaves nothing behind that needs a restart.
    directory = make_home(tmp_path / "home", file)
    completed = run_python(
        tmp_path / "home",
        "-c",
        IMPORT_CLASS_BEFORE_AND_AFTER_THE_FILE_IS_BACK,
        "jsonrag.openapi_retrievers",
        "OpenAPI31Retriever",
        metaschema_directory() / file,
        directory / file,
    )
    first, second = json.loads(completed.stdout)
    assert (first.startswith("MetaschemaError"), second) == (True, "imported"), completed.stdout + completed.stderr


def test_import_without_any_download_names_the_command(tmp_path):
    # The home directory is empty, as for a user who never ran the command.
    home = tmp_path / "home"
    home.mkdir()
    completed = run_python(home, "-c", IMPORT_CLASS, "jsonrag.known_retrievers", "Postman21Retriever")
    raised = completed.stdout
    assert (raised.startswith("MetaschemaError"), COMMAND_MODULE in raised) == (True, True), raised + completed.stderr


def test_every_shipped_class_imports_without_a_connection_once_the_command_has_run(tmp_path):
    make_home(tmp_path / "home")
    completed = run_python(tmp_path / "home", "-c", IMPORT_EVERY_CLASS_OFFLINE)
    assert completed.stdout.strip() == "imported", completed.stderr


def test_codegen_of_a_known_id_not_downloaded_names_it_and_the_command(tmp_path, project):
    home = tmp_path / "home"
    home.mkdir()
    manifest = project.list_entries({"metaschema": OAS_3_1})
    before = project.read_files()
    completed = run_python(home, "-m", "jsonrag.codegen", manifest)
    missing = [part for part in (OAS_3_1, COMMAND_MODULE) if part not in completed.stderr]
    assert (completed.returncode != 0, missing, project.read_files()) == (True, [], before), completed.stderr


def test_derive_under_a_known_id_not_downloaded_names_it_and_the_command(tmp_path, project):
    home = tmp_path / "home"
    home.mkdir()
    sample = project.write("sample.json", {"openapi": "3.1.0", "info": {"title": "Pets", "version": "1"}, "paths": {}})
    before = project.read_files()
    completed = run_python(home, "-m", "jsonrag.derive", OAS_3_1, project.root / "derived.mapping.json", sample)
    missing = [part for part in (OAS_3_1, COMMAND_MODULE) if part not in completed.stderr]
    assert (completed.returncode != 0, missing, project.read_files()) == (True, [], before), completed.stderr


def test_manifest_of_local_files_binds_and_builds_without_any_download(tmp_path, project, inventory_mapping):
    home = tmp_path / "home"
    home.mkdir()
    project.write("kitchen.schema.json", INVENTORY_METASCHEMA)
    project.write("kitchen.mapping.json", inventory_mapping)
    written = run_python(home, "-m", "jsonrag.codegen", project.list_entries({}))
    assert written.returncode == 0, written.stderr
    built = run_python(home, "-c", BUILD_LOCAL_CLASS, cwd=project.root)
    assert built.stdout.strip() == "2", built.stderr
