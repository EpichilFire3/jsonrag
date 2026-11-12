"""Version detection and the document-level diagnostics: swagger 2.0, openapi 3.0.x and 3.1.x at any
patch level are read natively; an unknown minor of a known major (openapi 3.2.0) is read under the
nearest known version's rules with one `version.unknown` warning; an unknown major or no version
field yields a graph holding only that diagnostic; a missing paths object gives
`structure.missing_paths`, a warning for 2.0 and 3.0 and info for 3.1. None of them raises
(.spec/p1-harness-core.md, requirements 2, 9 and 38; ticket criterion 8).
"""

import pytest

from jsonrag.openapi import OpenApiAdapter

SHA = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
INFO = {"title": "Pets", "version": "1.0.0"}
PATHS = {"/pets": {"get": {"operationId": "listPets", "responses": {"200": {"description": "Pets"}}}}}

U32 = "pets-3.2.json"
PETS_32 = U32 + "#/paths/~1pets"
DOCUMENT_3_2 = {
    "openapi": "3.2.0",
    "info": INFO,
    "paths": {
        "/pets": {
            "get": {"operationId": "listPets", "responses": {"200": {"description": "Pets"}}},
            "post": {"operationId": "createPet", "responses": {"201": {"description": "Created"}}},
            "query": {"summary": "Search pets", "responses": {"200": {"description": "Matches"}}},
        }
    },
}


def build(document, uri):
    return OpenApiAdapter().build(document, uri, SHA)


def diagnosed(graph):
    return [(diagnostic.code, diagnostic.severity, diagnostic.document) for diagnostic in graph.diagnostics]


KNOWN_VERSIONS = [
    pytest.param("swagger", "2.0", id="swagger-2.0"),
    pytest.param("openapi", "3.0.0", id="openapi-3.0.0"),
    pytest.param("openapi", "3.0.4", id="openapi-3.0.4"),
    pytest.param("openapi", "3.1.0", id="openapi-3.1.0"),
    pytest.param("openapi", "3.1.2", id="openapi-3.1.2"),
]


@pytest.mark.parametrize(("key", "version"), KNOWN_VERSIONS)
def test_known_version_at_any_patch_level_gets_no_diagnostic(key, version):
    graph = build({key: version, "info": INFO, "paths": PATHS}, "pets.json")
    assert diagnosed(graph) == []


@pytest.mark.parametrize(("key", "version"), KNOWN_VERSIONS)
def test_known_version_units_carry_the_declared_version(key, version):
    graph = build({key: version, "info": INFO, "paths": PATHS}, "pets.json")
    assert {record.version for record in graph.units} == {version}


def test_unknown_minor_version_keeps_its_operations_as_units():
    graph = build(DOCUMENT_3_2, U32)
    assert sorted(record.id for record in graph.units if record.type == "operation") == [
        PETS_32 + "/get",
        PETS_32 + "/post",
    ]


def test_unknown_minor_version_gets_one_version_unknown_warning():
    graph = build(DOCUMENT_3_2, U32)
    assert diagnosed(graph) == [("version.unknown", "warning", U32)]


def test_unknown_minor_version_units_carry_the_declared_version():
    graph = build(DOCUMENT_3_2, U32)
    assert {record.version for record in graph.units} == {"3.2.0"}


def test_unknown_minor_version_reads_new_features_as_plain_content():
    graph = build(DOCUMENT_3_2, U32)
    path_item = {record.id: record for record in graph.units}[PETS_32]
    assert path_item.text == {"/query/summary": "Search pets", "/query/responses/200/description": "Matches"}


@pytest.mark.parametrize(
    "version_field",
    [
        pytest.param({"openapi": "4.0.0"}, id="openapi-4.0.0"),
        pytest.param({"swagger": "1.2"}, id="swagger-1.2"),
        pytest.param({}, id="no-version-field"),
    ],
)
def test_unknown_major_or_missing_version_yields_only_the_diagnostic(version_field):
    graph = build({**version_field, "info": INFO, "paths": PATHS}, "legacy.json")
    assert (list(graph.units), diagnosed(graph)) == ([], [("version.unknown", "warning", "legacy.json")])


MISSING_PATHS = [
    pytest.param(
        {"swagger": "2.0", "info": INFO, "definitions": {"Pet": {"type": "object"}}},
        "warning",
        "pets.json#/definitions/Pet",
        id="2.0-warning",
    ),
    pytest.param(
        {"openapi": "3.0.3", "info": INFO, "components": {"schemas": {"Pet": {"type": "object"}}}},
        "warning",
        "pets.json#/components/schemas/Pet",
        id="3.0-warning",
    ),
    pytest.param(
        {"openapi": "3.1.0", "info": INFO, "components": {"schemas": {"Pet": {"type": "object"}}}},
        "info",
        "pets.json#/components/schemas/Pet",
        id="3.1-info",
    ),
]


@pytest.mark.parametrize(("document", "severity", "schema_unit"), MISSING_PATHS)
def test_missing_paths_object_gets_structure_missing_paths(document, severity, schema_unit):
    graph = build(document, "pets.json")
    assert diagnosed(graph) == [("structure.missing_paths", severity, "pets.json")]


@pytest.mark.parametrize(("document", "severity", "schema_unit"), MISSING_PATHS)
def test_document_without_paths_keeps_its_other_units(document, severity, schema_unit):
    graph = build(document, "pets.json")
    assert sorted(record.id for record in graph.units) == ["pets.json#", schema_unit]


@pytest.mark.parametrize(
    "version_field",
    [
        pytest.param({"swagger": "2.0"}, id="2.0"),
        pytest.param({"openapi": "3.0.3"}, id="3.0"),
        pytest.param({"openapi": "3.1.0"}, id="3.1"),
    ],
)
def test_empty_paths_object_gets_no_diagnostic(version_field):
    graph = build({**version_field, "info": INFO, "paths": {}}, "pets.json")
    assert diagnosed(graph) == []
