"""Hand-built data contract payloads shared by the contract tests.

Every value is a literal in the shape .spec/p1-harness-core.md gives: a unit id is a document URI
plus an RFC 6901 JSON Pointer, values are keyed by path relative to the unit root, and inherited
values by (source unit id, path relative to the source unit's root) with their leaf class
(requirements 4 and 5). The Postman Collection v2.1 payloads follow the worked mapping of
requirement 32. Payloads are JSON-shaped and carry the schema_version of their own contract, so a
test can serialise one as an artifact and compare what a contract reads back with what was written.

Each builder takes `read_version`, the shared fixture of tests/conftest.py, from the fixture that
calls it. The `data_contract` parametrization and the `data_contracts` fixture live there too.
"""

from types import SimpleNamespace

import pytest

from jsonrag.contracts import (
    Diagnostic,
    Edge,
    EmbeddingCacheEntry,
    Hit,
    Segment,
    UnitGraph,
    UnitRecord,
)
from jsonrag_eval.contracts import RunManifest


def move_version_part(version, part, step):
    """The version with one dotted part moved by step: the input of a refusal case."""
    parts = version.split(".")
    parts[part] = str(int(parts[part]) + step)
    return ".".join(parts)


def _edge(read_version, kind, source, target, *, path=None, reference=None):
    return {
        "schema_version": read_version(Edge),
        "type": kind,
        "source": source,
        "path": path,
        "reference": reference,
        "target": target,
        "cycle": None,
    }


# An OpenAPI 3.0 document: the root, one path item declaring a parameter, the operation under it,
# and the schema the operation references.

PETSTORE = "file:///corpus/openapi/petstore.json"
PETSTORE_SHA256 = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
PETSTORE_ROOT = f"{PETSTORE}#"
PETS_PATH = f"{PETSTORE}#/paths/~1pets"
LIST_PETS = f"{PETSTORE}#/paths/~1pets/get"
PET_SCHEMA = f"{PETSTORE}#/components/schemas/Pet"
LIST_PETS_REF_PATH = "/responses/200/content/application~1json/schema/items"


def _petstore_root_record(read_version):
    return {
        "schema_version": read_version(UnitRecord),
        "id": PETSTORE_ROOT,
        "type": "document",
        "display_name": "Swagger Petstore",
        "version": "3.0.3",
        "parent": None,
        "children": [PETS_PATH, PET_SCHEMA],
        "filterable": {},
        "text": {"/info/title": "Swagger Petstore"},
        "other": {"/openapi": "3.0.3"},
        "inherited": [],
        "edges": [
            _edge(read_version, "child", PETSTORE_ROOT, PETS_PATH),
            _edge(read_version, "child", PETSTORE_ROOT, PET_SCHEMA),
        ],
        "size": 18,
        "position": {"line": 1, "column": 1},
    }


def _pets_path_record(read_version):
    return {
        "schema_version": read_version(UnitRecord),
        "id": PETS_PATH,
        "type": "path_item",
        "display_name": "/pets",
        "version": "3.0.3",
        "parent": PETSTORE_ROOT,
        "children": [LIST_PETS],
        "filterable": {},
        "text": {},
        "other": {"/parameters/0/name": "limit", "/parameters/0/in": "query"},
        "inherited": [],
        "edges": [
            _edge(read_version, "parent", PETS_PATH, PETSTORE_ROOT),
            _edge(read_version, "child", PETS_PATH, LIST_PETS),
        ],
        "size": 31,
        "position": {"line": 9, "column": 5},
    }


def _list_pets_record(read_version):
    return {
        "schema_version": read_version(UnitRecord),
        "id": LIST_PETS,
        "type": "operation",
        "display_name": "GET /pets",
        "version": "3.0.3",
        "parent": PETS_PATH,
        "children": [],
        "filterable": {"/tags/0": "pets", "/deprecated": False},
        "text": {"/summary": "List all pets"},
        "other": {
            "/operationId": "listPets",
            "/security": [],
            "/responses/200/description": "A paged array of pets",
        },
        "inherited": [
            {"source": PETS_PATH, "path": "/parameters/0/name", "leaf_class": "V", "value": "limit"},
            {"source": PETS_PATH, "path": "/parameters/0/in", "leaf_class": "V", "value": "query"},
        ],
        "edges": [
            _edge(read_version, "parent", LIST_PETS, PETS_PATH),
            _edge(
                read_version,
                "ref",
                LIST_PETS,
                PET_SCHEMA,
                path=LIST_PETS_REF_PATH,
                reference="#/components/schemas/Pet",
            ),
        ],
        "size": 87,
        "position": {"line": 12, "column": 7},
    }


def _pet_schema_record(read_version):
    return {
        "schema_version": read_version(UnitRecord),
        "id": PET_SCHEMA,
        "type": "schema",
        "display_name": "schema:Pet",
        "version": "3.0.3",
        "parent": PETSTORE_ROOT,
        "children": [],
        "filterable": {},
        "text": {"/description": "A pet in the store."},
        "other": {"/type": "object", "/required/0": "id", "/properties/id/type": "integer"},
        "inherited": [],
        "edges": [_edge(read_version, "parent", PET_SCHEMA, PETSTORE_ROOT)],
        "size": 26,
        "position": {"line": 40, "column": 7},
    }


def _openapi_graph(read_version):
    return {
        "schema_version": read_version(UnitGraph),
        "document": PETSTORE,
        "sha256": PETSTORE_SHA256,
        "units": [
            _petstore_root_record(read_version),
            _pets_path_record(read_version),
            _list_pets_record(read_version),
            _pet_schema_record(read_version),
        ],
        "diagnostics": [],
    }


# A Postman Collection v2.1 file after requirement 32's worked mapping: the collection root in the
# spec card role, two folders three levels deep with one overriding the collection's apikey auth
# with bearer, a request inheriting that auth and the collection's and folder's scripts, a request
# set to noauth, and name-based variable edges, one of them unresolved because an environment
# outside the collection supplies the variable.

COLLECTION = "file:///corpus/postman/acme.postman_collection.json"
COLLECTION_SHA256 = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
COLLECTION_ROOT = f"{COLLECTION}#"
PAYMENTS_FOLDER = f"{COLLECTION}#/item/0"
CANCELS_FOLDER = f"{COLLECTION}#/item/0/item/0"
CANCEL_REQUEST = f"{COLLECTION}#/item/0/item/0/item/0"
HEALTH_REQUEST = f"{COLLECTION}#/item/1"

ROOT_SCRIPT = "pm.request.headers.add({key: 'X-Trace-Id', value: pm.variables.replaceIn('{{$guid}}')});"
PAYMENTS_SCRIPT = 'pm.test("status is 2xx", () => pm.response.to.be.success);'
CANCEL_SCRIPT = 'pm.collectionVariables.set("lastCancel", pm.response.json().pspReference);'
CANCEL_BODY = '{\n  "paymentPspReference": "{{pspReference}}",\n  "reference": "O\'Brien <b>refund</b>"\n}'


def _postman_collection():
    return {
        "info": {
            "_postman_id": "6f1c2d3e-4a5b-4c6d-8e7f-90a1b2c3d4e5",
            "name": "Acme Payments",
            "description": "Card payments for the Acme checkout.",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "auth": {
            "type": "apikey",
            "apikey": [
                {"key": "key", "value": "X-API-Key", "type": "string"},
                {"key": "value", "value": "{{apiKey}}", "type": "string"},
            ],
        },
        "event": [
            {"listen": "prerequest", "script": {"type": "text/javascript", "exec": [ROOT_SCRIPT]}},
        ],
        "variable": [{"key": "baseUrl", "value": "https://checkout.acme.test/v72"}],
        "item": [
            {
                "name": "Payments",
                "description": "Authorise and cancel payments.",
                "auth": {
                    "type": "bearer",
                    "bearer": [{"key": "token", "value": "{{token}}", "type": "string"}],
                },
                "event": [
                    {"listen": "test", "script": {"type": "text/javascript", "exec": [PAYMENTS_SCRIPT]}},
                ],
                "item": [
                    {
                        "name": "Cancels",
                        "item": [
                            {
                                "name": "Cancel a payment",
                                "event": [
                                    {
                                        "listen": "test",
                                        "script": {"type": "text/javascript", "exec": [CANCEL_SCRIPT]},
                                    },
                                ],
                                "request": {
                                    "method": "POST",
                                    "header": [{"key": "Content-Type", "value": "application/json"}],
                                    "body": {"mode": "raw", "raw": CANCEL_BODY},
                                    "url": {
                                        "raw": "{{baseUrl}}/cancels",
                                        "host": ["{{baseUrl}}"],
                                        "path": ["cancels"],
                                    },
                                    "description": "Cancels an authorised payment.",
                                },
                                "response": [
                                    {
                                        "name": "Cancelled",
                                        "originalRequest": {
                                            "method": "POST",
                                            "url": {"raw": "{{baseUrl}}/cancels"},
                                        },
                                        "code": 201,
                                        "body": '{"status": "received"}',
                                    },
                                ],
                            },
                        ],
                    },
                ],
            },
            {
                "name": "Health check",
                "request": {
                    "auth": {"type": "noauth"},
                    "method": "GET",
                    "url": {"raw": "{{baseUrl}}/health", "host": ["{{baseUrl}}"], "path": ["health"]},
                },
            },
        ],
    }


def _postman_graph(read_version):
    return {
        "schema_version": read_version(UnitGraph),
        "document": COLLECTION,
        "sha256": COLLECTION_SHA256,
        "units": [
            {
                "schema_version": read_version(UnitRecord),
                "id": COLLECTION_ROOT,
                "type": "collection",
                "display_name": "Acme Payments",
                "version": "2.1.0",
                "parent": None,
                "children": [PAYMENTS_FOLDER, HEALTH_REQUEST],
                "filterable": {"/auth/type": "apikey"},
                "text": {
                    "/info/name": "Acme Payments",
                    "/info/description": "Card payments for the Acme checkout.",
                },
                "other": {"/event/0/script/exec/0": ROOT_SCRIPT, "/variable/0/key": "baseUrl"},
                "inherited": [],
                "edges": [
                    _edge(read_version, "child", COLLECTION_ROOT, PAYMENTS_FOLDER),
                    _edge(read_version, "child", COLLECTION_ROOT, HEALTH_REQUEST),
                ],
                "size": 212,
                "position": {"line": 1, "column": 1},
            },
            {
                "schema_version": read_version(UnitRecord),
                "id": PAYMENTS_FOLDER,
                "type": "folder",
                "display_name": "folder:Payments",
                "version": "2.1.0",
                "parent": COLLECTION_ROOT,
                "children": [CANCELS_FOLDER],
                "filterable": {"/auth/type": "bearer"},
                "text": {"/name": "Payments", "/description": "Authorise and cancel payments."},
                "other": {"/event/0/script/exec/0": PAYMENTS_SCRIPT},
                "inherited": [],
                "edges": [
                    _edge(read_version, "parent", PAYMENTS_FOLDER, COLLECTION_ROOT),
                    _edge(read_version, "child", PAYMENTS_FOLDER, CANCELS_FOLDER),
                ],
                "size": 96,
                "position": {"line": 22, "column": 5},
            },
            {
                "schema_version": read_version(UnitRecord),
                "id": CANCELS_FOLDER,
                "type": "folder",
                "display_name": "folder:Cancels",
                "version": "2.1.0",
                "parent": PAYMENTS_FOLDER,
                "children": [CANCEL_REQUEST],
                "filterable": {},
                "text": {"/name": "Cancels"},
                "other": {},
                "inherited": [],
                "edges": [
                    _edge(read_version, "parent", CANCELS_FOLDER, PAYMENTS_FOLDER),
                    _edge(read_version, "child", CANCELS_FOLDER, CANCEL_REQUEST),
                ],
                "size": 71,
                "position": {"line": 41, "column": 9},
            },
            {
                "schema_version": read_version(UnitRecord),
                "id": CANCEL_REQUEST,
                "type": "request",
                "display_name": "POST {{baseUrl}}/cancels",
                "version": "2.1.0",
                "parent": CANCELS_FOLDER,
                "children": [],
                "filterable": {
                    "/request/method": "POST",
                    "/request/body/mode": "raw",
                    "/request/url/path/0": "cancels",
                },
                "text": {
                    "/name": "Cancel a payment",
                    "/request/description": "Cancels an authorised payment.",
                    "/response/0/name": "Cancelled",
                },
                "other": {
                    "/request/url/raw": "{{baseUrl}}/cancels",
                    "/request/header/0/key": "Content-Type",
                    "/request/header/0/value": "application/json",
                    "/request/body/raw": CANCEL_BODY,
                    "/event/0/script/exec/0": CANCEL_SCRIPT,
                },
                "inherited": [
                    {"source": PAYMENTS_FOLDER, "path": "/auth/type", "leaf_class": "F", "value": "bearer"},
                    {
                        "source": COLLECTION_ROOT,
                        "path": "/event/0/script/exec/0",
                        "leaf_class": "V",
                        "value": ROOT_SCRIPT,
                    },
                    {
                        "source": PAYMENTS_FOLDER,
                        "path": "/event/0/script/exec/0",
                        "leaf_class": "V",
                        "value": PAYMENTS_SCRIPT,
                    },
                ],
                "edges": [
                    _edge(read_version, "parent", CANCEL_REQUEST, CANCELS_FOLDER),
                    _edge(
                        read_version,
                        "name",
                        CANCEL_REQUEST,
                        COLLECTION_ROOT,
                        path="/request/url/raw",
                        reference="baseUrl",
                    ),
                    _edge(
                        read_version,
                        "name",
                        CANCEL_REQUEST,
                        None,
                        path="/request/body/raw",
                        reference="pspReference",
                    ),
                ],
                "size": 158,
                "position": {"line": 44, "column": 13},
            },
            {
                "schema_version": read_version(UnitRecord),
                "id": HEALTH_REQUEST,
                "type": "request",
                "display_name": "GET {{baseUrl}}/health",
                "version": "2.1.0",
                "parent": COLLECTION_ROOT,
                "children": [],
                "filterable": {
                    "/request/auth/type": "noauth",
                    "/request/method": "GET",
                    "/request/url/path/0": "health",
                },
                "text": {"/name": "Health check"},
                "other": {"/request/url/raw": "{{baseUrl}}/health"},
                "inherited": [
                    {
                        "source": COLLECTION_ROOT,
                        "path": "/event/0/script/exec/0",
                        "leaf_class": "V",
                        "value": ROOT_SCRIPT,
                    },
                ],
                "edges": [
                    _edge(read_version, "parent", HEALTH_REQUEST, COLLECTION_ROOT),
                    _edge(
                        read_version,
                        "name",
                        HEALTH_REQUEST,
                        COLLECTION_ROOT,
                        path="/request/url/raw",
                        reference="baseUrl",
                    ),
                ],
                "size": 33,
                "position": {"line": 88, "column": 5},
            },
        ],
        "diagnostics": [],
    }


@pytest.fixture
def contract_payloads(read_version):
    """One valid JSON-shaped payload per data contract, keyed by the contract class."""
    return {
        Diagnostic: {
            "schema_version": read_version(Diagnostic),
            "code": "version.unknown",
            "severity": "warning",
            "document": "file:///corpus/openapi/legacy.json",
            "pointer": "/swagger",
            "message": "swagger 1.2 is not a version this adapter reads",
        },
        Edge: _edge(
            read_version,
            "ref",
            LIST_PETS,
            PET_SCHEMA,
            path=LIST_PETS_REF_PATH,
            reference="#/components/schemas/Pet",
        ),
        UnitRecord: _list_pets_record(read_version),
        UnitGraph: _openapi_graph(read_version),
        Segment: {"schema_version": read_version(Segment), "units": [LIST_PETS], "leaf": None},
        Hit: {
            "schema_version": read_version(Hit),
            "document": PETSTORE,
            "pointers": ["/paths/~1pets/get"],
            "text": "GET /pets\nList all pets",
        },
        EmbeddingCacheEntry: {
            "schema_version": read_version(EmbeddingCacheEntry),
            "model": "BAAI/bge-small-en-v1.5",
            "revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
            "input_mode": "document",
            "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "shard": "shard-00000.npy",
            "row": 0,
        },
        RunManifest: {
            "schema_version": read_version(RunManifest),
            "commit": "626879883ec21bdc3dfbbbe1b81ff281c1fe719d",
            "schema_versions": {"UnitRecord": "1.0.0", "EmbeddingCacheEntry": "1.0.0"},
            "corpus_digest": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
            "model_revisions": {"BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"},
            "config": "experiments/p1-screen/config.toml",
            "cost_usd": 0.25,
            "credit_before": 10.0,
            "credit_after": 9.75,
            "diagnostics": {"petstore.json": {"error": 0, "warning": 1}},
            "status": "complete",
            "failed_cells": [],
        },
    }


@pytest.fixture(name="move_version_part")
def move_version_part_fixture():
    """move_version_part, for tests: a version with one dotted part moved."""
    return move_version_part


@pytest.fixture
def unit_record_after_bump(read_version):
    """The unit record contract after a major version bump, the bump a breaking change needs once the
    contract is frozen at 1.0, declared the way every contract declares its version: as the
    schema_version default of its class."""

    class UnitRecordAfterBump(UnitRecord):
        schema_version: str = move_version_part(read_version(UnitRecord), 0, 1)

    return UnitRecordAfterBump


@pytest.fixture
def unit_record_after_minor_bump(read_version):
    """The unit record contract after a minor version bump, the additive change that stays at the same
    major version, declared as the schema_version default of its class."""

    class UnitRecordAfterMinorBump(UnitRecord):
        schema_version: str = move_version_part(read_version(UnitRecord), 1, 1)

    return UnitRecordAfterMinorBump


@pytest.fixture
def postman_ids():
    """The Postman collection's URI and the unit ids the conformance tests build segments from."""
    return SimpleNamespace(document=COLLECTION, cancels_folder=CANCELS_FOLDER, cancel_request=CANCEL_REQUEST)


@pytest.fixture
def openapi_graph_payload(read_version):
    """A unit graph of a small OpenAPI 3.0 document."""
    return _openapi_graph(read_version)


@pytest.fixture
def postman_collection():
    """The parsed Postman Collection v2.1 file the Postman graph describes."""
    return _postman_collection()


@pytest.fixture
def postman_graph_payload(read_version):
    """The unit graph of the Postman collection, built by hand from the worked mapping."""
    return _postman_graph(read_version)


@pytest.fixture
def postman_artifacts(read_version):
    """Every data contract a Postman adapter's output reaches, each with a hand-built payload."""
    return {
        "unit-graph": (UnitGraph, _postman_graph(read_version)),
        "segment": (Segment, {"schema_version": read_version(Segment), "units": [CANCEL_REQUEST], "leaf": None}),
        "hit": (
            Hit,
            {
                "schema_version": read_version(Hit),
                "document": COLLECTION,
                "pointers": ["/item/0/item/0/item/0"],
                "text": "POST {{baseUrl}}/cancels\nCancel a payment",
            },
        ),
        "diagnostic": (
            Diagnostic,
            {
                "schema_version": read_version(Diagnostic),
                "code": "version.unknown",
                "severity": "warning",
                "document": "file:///corpus/postman/legacy.postman_collection.json",
                "pointer": "/info/schema",
                "message": "info.schema https://schema.getpostman.com/json/collection/v2.0.0/collection.json "
                "does not end in v2.1.0/collection.json",
            },
        ),
    }
