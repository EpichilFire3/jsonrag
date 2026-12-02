"""The forms a document arrives in, and the documents that build as written (core-promotion spec, requirements 4, 61, 68
and 73).

A path names a JSON or YAML file; a str or bytes is the document's own text and never a path.
"""

import json

import pytest

from jsonrag.loader import LoadError
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.validation import DocumentRefused

BASE_DIALECT = "https://spec.openapis.org/oas/3.1/dialect/base"
DATED_DIALECT = "https://spec.openapis.org/oas/3.1/dialect/2024-11-10"

YAML_TEXT = "openapi: 3.0.3\ninfo: {title: Pets, version: 1.0.0}\npaths: {}\n"
UNQUOTED_VERSION = "swagger: 2.0\ninfo: {title: Pets, version: 1.0.0}\npaths: {}\n"


@pytest.mark.parametrize(
    ("version", "retriever_class", "strict"),
    [
        pytest.param("2.0", Swagger20Retriever, False, id="swagger-2.0"),
        pytest.param("3.0", OpenAPI30Retriever, False, id="oas-3.0"),
        pytest.param("3.1", OpenAPI31Retriever, False, id="oas-3.1"),
        pytest.param("3.0", OpenAPI30Retriever, True, id="strict"),
    ],
)
def test_valid_document_builds_without_a_coercion(
    change_document, list_coercions, no_hosted_endpoint, version, retriever_class, strict
):
    document = change_document(version, {})
    retriever = retriever_class(json.dumps(document), strict=strict)
    assert (retriever.document, list_coercions(retriever)) == (document, [])


@pytest.mark.parametrize(
    ("location", "dialect"),
    [
        pytest.param(("jsonSchemaDialect",), BASE_DIALECT, id="document-base"),
        pytest.param(("jsonSchemaDialect",), DATED_DIALECT, id="document-2024-11-10"),
        pytest.param(("components", "schemas", "Pet", "$schema"), BASE_DIALECT, id="component-schema-base"),
        pytest.param(("components", "schemas", "Pet", "$schema"), DATED_DIALECT, id="component-schema-2024-11-10"),
    ],
)
def test_document_that_states_an_accepted_dialect_builds(
    change_document, list_coercions, no_hosted_endpoint, location, dialect
):
    document = change_document("3.1", {location: dialect})
    retriever = OpenAPI31Retriever(json.dumps(document))
    assert (retriever.document, list_coercions(retriever)) == (document, [])


@pytest.mark.parametrize("text", [pytest.param(YAML_TEXT, id="str"), pytest.param(YAML_TEXT.encode(), id="bytes")])
def test_text_builds_as_str_or_bytes(text):
    assert OpenAPI30Retriever(text).document["info"] == {"title": "Pets", "version": "1.0.0"}


def test_str_that_names_a_file_is_not_read_as_a_path(tmp_path):
    path = tmp_path / "pets.yaml"
    path.write_text(YAML_TEXT, encoding="utf-8")
    # As a document the file's name is one YAML string. The spec does not say whether the loader or the version check
    # refuses that.
    with pytest.raises((LoadError, DocumentRefused)):
        OpenAPI30Retriever(str(path))


def test_path_and_text_differ_only_in_the_document_named(tmp_path):
    path = tmp_path / "pets.yaml"
    path.write_text(UNQUOTED_VERSION, encoding="utf-8")
    from_path = Swagger20Retriever(path).diagnostics
    from_text = Swagger20Retriever(UNQUOTED_VERSION).diagnostics
    assert ({entry.document for entry in from_path}, {entry.document for entry in from_text}) == (
        {"pets.yaml"},
        {"document"},
    )
    assert [entry.model_dump(exclude={"document"}) for entry in from_path] == [
        entry.model_dump(exclude={"document"}) for entry in from_text
    ]


def test_json_file_holding_yaml_is_refused_as_a_path(tmp_path):
    path = tmp_path / "pets.json"
    path.write_text(YAML_TEXT, encoding="utf-8")
    with pytest.raises(LoadError, match=r"pets\.json"):
        OpenAPI30Retriever(path)


def test_yaml_text_builds_though_it_is_not_json():
    assert OpenAPI30Retriever(YAML_TEXT).document["openapi"] == "3.0.3"


def test_parsed_dictionary_raises_type_error_naming_the_accepted_forms():
    parsed = {"swagger": 2.0, "info": {"title": "Pets", "version": "1.0.0"}, "paths": {}}
    with pytest.raises(TypeError) as refusal:
        Swagger20Retriever(parsed)
    message = str(refusal.value).lower()
    # The last is what a parsed object has lost: the author's text.
    assert [word for word in ("path", "str", "bytes", "text") if word not in message] == []


def test_path_that_cannot_be_read_raises_the_operating_systems_error(tmp_path):
    with pytest.raises(FileNotFoundError, match=r"absent\.yaml"):
        OpenAPI30Retriever(tmp_path / "absent.yaml")
