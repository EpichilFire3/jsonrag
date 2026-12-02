"""Shared by the tests that build a retriever from one document: a small valid document per OpenAPI version, the
coercions a retriever recorded, and the real corpus's documents with the class each one is built with.

A test changes the valid document at the places it is about, so every error in it is one the test put there. A location
is given as the keys and indexes that lead to it.

Only the coercions are read from a retriever's diagnostics, because the unit graph's own diagnostics are in the same
list (core-promotion spec, requirement 6).
"""

import copy
import json
import re
from pathlib import Path

import pytest

from jsonrag.openapi import OpenApiAdapter
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.validation import CoercionDiagnostic

INFO = {"title": "Pets", "version": "1.0.0"}
RESPONSES = {"200": {"description": "Every pet."}}
LIMIT = {"name": "limit", "in": "query", "required": False, "schema": {"type": "integer"}}
PET = {"type": "object"}

SWAGGER_2_0 = {
    "swagger": "2.0",
    "info": INFO,
    "paths": {"/pets": {"get": {"responses": RESPONSES}}},
    "definitions": {"Pet": PET},
}
OPENAPI_3 = {
    "info": INFO,
    "paths": {"/pets": {"get": {"parameters": [LIMIT], "responses": RESPONSES}}},
    "components": {"schemas": {"Pet": PET}},
}
DOCUMENTS = {
    "2.0": SWAGGER_2_0,
    "3.0": {"openapi": "3.0.3", **OPENAPI_3},
    "3.1": {"openapi": "3.1.0", **OPENAPI_3},
}

RETRIEVERS = {"2.0": Swagger20Retriever, "3.0": OpenAPI30Retriever, "3.1": OpenAPI31Retriever}

ORIGINAL_SHA = "6b86b273ff34fce19d6b804eff5a3f5747ada4eaa22f1d49c01e52ddb7875b4b"

W_BIG_DOCUMENTS = ("github_api.github.com.json", "kubernetes_swagger.json", "stripe_spec3.json")
YAML_VERSION = re.compile(r"""^["']?(?:swagger|openapi)["']?\s*:\s*["']?(\d+\.\d+)""", re.MULTILINE)


def change_document(version, changes):
    """The valid document of a version with the value of each location in changes set."""
    document = copy.deepcopy(DOCUMENTS[version])
    for (*parents, last), value in changes.items():
        target = document
        for key in parents:
            target = target[key]
        target[last] = value
    return document


@pytest.fixture(name="change_document", scope="session")
def change_document_fixture():
    """change_document, for tests: a valid document of "2.0", "3.0" or "3.1" with the changes given."""
    return change_document


@pytest.fixture(scope="session")
def list_coercions():
    """The (pointer, original, coerced) of each coercion a retriever recorded, sorted by pointer."""

    def read(retriever):
        coercions = [entry for entry in retriever.diagnostics if isinstance(entry, CoercionDiagnostic)]
        return sorted(((entry.pointer, entry.original, entry.coerced) for entry in coercions), key=lambda row: row[0])

    return read


@pytest.fixture(scope="session")
def build_original_graph():
    """The unit graph the experiment records build from a document. It is named "document", as a retriever names one
    passed as text, so an operation is document#<pointer> in both."""

    def build(document):
        return OpenApiAdapter().build(copy.deepcopy(document), "document", ORIGINAL_SHA)

    return build


def list_corpus_documents(corpus):
    """Every W-GURU, W-BIG and W-SOC OpenAPI document, as its path relative to the corpus, largest first, so the slow
    ones do not start last under xdist."""
    paths = [
        *(corpus / "w-guru").glob("*.yaml"),
        *(corpus / "w-big" / name for name in W_BIG_DOCUMENTS),
        *(corpus / "w-soc").glob("*/*/*/openapi.json"),
    ]
    ordered = sorted(paths, key=lambda path: (-path.stat().st_size, path))
    return [path.relative_to(corpus).as_posix() for path in ordered]


def pytest_generate_tests(metafunc):
    """Without a built corpus nothing is parametrized, and the test fails in corpus_root, which says where it looked."""
    if "corpus_document" not in metafunc.fixturenames:
        return
    directory = metafunc.config.getini("corpus_directory")
    if directory and (Path(directory) / "VALIDATION.json").is_file():
        metafunc.parametrize("corpus_document", list_corpus_documents(Path(directory)))


def read_declared_version(path):
    """The major and minor version a corpus document declares, read without the product."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        document = json.loads(text)
        declared = document.get("swagger", document.get("openapi"))
        return ".".join(declared.split(".")[:2])
    return YAML_VERSION.search(text).group(1)


@pytest.fixture(scope="session")
def build_corpus_document(corpus_root, make_hash_embedder, tmp_path_factory):
    """Build a corpus document, given by its path relative to the corpus, with the class of its version. The tests that
    use it are marked realdata, which leaves the real defaults in place, so the hash embedder and an empty cache are
    passed here; a test may pass another embedder."""

    def build(name, embedder=None):
        path = corpus_root / name
        return RETRIEVERS[read_declared_version(path)](
            path,
            embedder=make_hash_embedder() if embedder is None else embedder,
            cache_directory=tmp_path_factory.mktemp("corpus-embedding-cache"),
        )

    return build
