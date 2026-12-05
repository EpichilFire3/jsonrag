"""The FHIR R4 metaschema is downloaded and checked against its pinned sha256, as the other downloaded metaschemas are:
importing FHIRR4Retriever with its file missing or changed raises the error they raise, naming the metaschema and the
download command, and once the command has run the class imports without a connection.

Every case runs in a child process whose user has a home directory of its own, a copy of this machine's filled directory
with the FHIR file taken away or changed, as in test_missing_metaschemas.py. What the error names matters and its wording
does not: the metaschema may be named by its $id or its file name, both of which say FHIR.
"""

import pytest
from metaschema_homes import COMMAND_MODULE, make_home, run_python

from jsonrag.metaschema_files import FILES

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

IMPORT_FHIR_CLASS_OFFLINE = """
import socket
def refuse(*arguments, **options):
    raise SystemExit("the import opened a connection")
socket.socket.connect = socket.socket.connect_ex = socket.getaddrinfo = refuse
from jsonrag.known_retrievers import FHIRR4Retriever
print("imported")
"""


def find_fhir_file():
    """The name in the metaschema directory of the one downloadable file whose $id is HL7's FHIR schema."""
    (entry,) = [entry for entry in FILES if "hl7.org/fhir" in entry.id]
    return entry.name


def take_away(path):
    path.unlink()


def add_a_space(path):
    """Still the same JSON, and another sha256."""
    path.write_bytes(path.read_bytes() + b" ")


@pytest.mark.parametrize(
    "spoil",
    [pytest.param(take_away, id="file-missing"), pytest.param(add_a_space, id="file-changed")],
)
def test_import_of_the_fhir_class_names_the_metaschema_and_the_command(tmp_path, spoil):
    spoil(make_home(tmp_path / "home") / find_fhir_file())
    completed = run_python(tmp_path / "home", "-c", IMPORT_CLASS, "jsonrag.known_retrievers", "FHIRR4Retriever")
    raised = completed.stdout
    assert (raised.startswith("MetaschemaError"), COMMAND_MODULE in raised, "fhir" in raised.lower()) == (
        True,
        True,
        True,
    ), raised + completed.stderr


def test_fhir_class_imports_without_a_connection_once_the_command_has_run(tmp_path):
    make_home(tmp_path / "home")
    completed = run_python(tmp_path / "home", "-c", IMPORT_FHIR_CLASS_OFFLINE)
    assert completed.stdout.strip() == "imported", completed.stderr
