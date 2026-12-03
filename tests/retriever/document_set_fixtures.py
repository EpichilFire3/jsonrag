"""Small OpenAPI 3.0 documents for the document-set tests, the files that hold them, and a class whose mapping
recognises its documents (generalization spec, Behaviour 13 and 14).

A test makes the test's directory its working directory, so a file written here is given as `specs/<name>`, which is
also the name the spec gives it: its path as the caller gave it.

The recognising class is the OpenAPI 3.0 class with the OpenAPI 3.0 mapping file plus a recognition, `x-kind` being
`Pets`, so nothing in it names another format. A document of another kind is not an OpenAPI document at all, as a
Service in an install file is not a CRD.
"""

import json
from pathlib import Path

from jsonrag import codegen
from jsonrag.adapter import Adapter
from jsonrag.mapping import load_mapping
from jsonrag.openapi_retrievers import OpenAPI30Retriever

OPENAPI_3_0_MAPPING = Path(codegen.__file__).parent / "mappings" / "openapi_3_0.json"
RECOGNITION = {"path": "$['x-kind']", "pattern": "Pets"}
SPECS = Path("specs")


def enter_specs(tmp_path, monkeypatch):
    """Make the test's directory the working directory, with an empty specs/ in it."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "specs").mkdir()


def describe(title, path, summary):
    """A valid OpenAPI 3.0 document with one GET operation at path."""
    operation = {"summary": summary, "responses": {"200": {"description": "ok"}}}
    return {"openapi": "3.0.3", "info": {"title": title, "version": "1.0.0"}, "paths": {path: {"get": operation}}}


def describe_kind(kind, title, path, summary):
    """The same document, saying which kind it is where the recognising mapping looks."""
    return {"x-kind": kind, **describe(title, path, summary)}


def write_document(name, document):
    """Write a document as a JSON file under specs/ and return its path as a caller gives it."""
    return write_bytes(name, json.dumps(document).encode())


def write_stream(name, *documents):
    """Write documents as one YAML stream under specs/; each JSON text is a YAML document."""
    return write_bytes(name, "\n---\n".join(json.dumps(document) for document in documents).encode() + b"\n")


def write_bytes(name, content):
    path = SPECS / name
    path.write_bytes(content)
    return path


def build_recognising_class(directory):
    """The OpenAPI 3.0 class with a mapping that recognises a document by `x-kind` being `Pets`."""
    mapping = json.loads(OPENAPI_3_0_MAPPING.read_text(encoding="utf-8"))
    mapping["recognition"] = RECOGNITION
    path = directory / "recognising.mapping.json"
    path.write_text(json.dumps(mapping), encoding="utf-8")
    return type("PetsRetriever", (OpenAPI30Retriever,), {"adapter": Adapter(load_mapping(path))})
