"""What a build refuses, and with which error (core-promotion spec, requirements 4, 5, 31, 32, 34, 45, 61 and 73).

A refusal names the pointer and the message of the first error that stops the build; the messages are jsonschema's.
A document over a cap also lacks its info, which no coercion adds, so a build that validated it before applying the cap
would raise the other error.
"""

import json

import pytest

from jsonrag.loader import DEFAULT_CAPS, CapError, LoadError
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.validation import DocumentRefused

OPERATION = ("paths", "/pets", "get")
REQUIRED = (*OPERATION, "parameters", 0, "required")
PET = ("components", "schemas", "Pet")

DEPRECATED = (*OPERATION, "deprecated")
MAX_LENGTH = ("definitions", "Pet", "maxLength")
MAXIMUM = ("definitions", "Pet", "maximum")

BASE_DIALECT = "https://spec.openapis.org/oas/3.1/dialect/base"
DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"

UNQUOTED_VERSION = "swagger: VALUE\ninfo: {title: Pets, version: 1.0.0}\npaths: {}\n"


def list_missing(message, *parts):
    """The parts a refusal's message leaves out."""
    return [part for part in parts if part not in message]


@pytest.mark.parametrize(
    ("location", "written", "pointer", "message"),
    [
        pytest.param(DEPRECATED, "True", "/paths/~1pets/get/deprecated", "'True' is not of type 'boolean'", id="True"),
        pytest.param(DEPRECATED, "yes", "/paths/~1pets/get/deprecated", "'yes' is not of type 'boolean'", id="yes"),
        pytest.param(DEPRECATED, "0", "/paths/~1pets/get/deprecated", "'0' is not of type 'boolean'", id="zero"),
        pytest.param(DEPRECATED, "", "/paths/~1pets/get/deprecated", "'' is not of type 'boolean'", id="empty"),
        pytest.param(MAX_LENGTH, "012", "/definitions/Pet/maxLength", "'012' is not of type 'integer'", id="012"),
        pytest.param(MAX_LENGTH, "12 ", "/definitions/Pet/maxLength", "'12 ' is not of type 'integer'", id="space"),
        pytest.param(MAX_LENGTH, "1_2", "/definitions/Pet/maxLength", "'1_2' is not of type 'integer'", id="grouped"),
        pytest.param(MAX_LENGTH, "12.5", "/definitions/Pet/maxLength", "'12.5' is not of type 'integer'", id="decimal"),
        pytest.param(MAXIMUM, "1.50", "/definitions/Pet/maximum", "'1.50' is not of type 'number'", id="trailing-zero"),
        # It has no JSON form, though Python's json module writes it.
        pytest.param(MAXIMUM, "NaN", "/definitions/Pet/maximum", "'NaN' is not of type 'number'", id="not-a-number"),
    ],
)
def test_string_whose_conversion_is_not_lossless_is_refused(change_document, location, written, pointer, message):
    text = json.dumps(change_document("2.0", {location: written}))
    with pytest.raises(DocumentRefused) as refusal:
        Swagger20Retriever(text)
    assert list_missing(str(refusal.value), pointer, message) == []


def test_strict_refuses_the_first_coercible_error(change_document):
    text = json.dumps(change_document("3.0", {REQUIRED: "false", (*OPERATION, "cache"): {"ttl": 60}}))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(text, strict=True)
    pointer = "/paths/~1pets/get/parameters/0/required"
    assert list_missing(str(refusal.value), pointer, "'false' is not of type 'boolean'") == []


def test_strict_refuses_a_stray_key(change_document):
    text = json.dumps(change_document("3.0", {(*OPERATION, "cache"): {"ttl": 60}}))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(text, strict=True)
    assert list_missing(str(refusal.value), "/paths/~1pets/get", "'cache'") == []


def test_strict_refuses_an_unquoted_swagger_version():
    with pytest.raises(DocumentRefused) as refusal:
        Swagger20Retriever(UNQUOTED_VERSION.replace("VALUE", "2.0"), strict=True)
    assert list_missing(str(refusal.value), "/swagger", "2.0 is not of type 'string'") == []


def test_version_number_written_otherwise_is_refused():
    with pytest.raises(DocumentRefused, match=r"2\.00"):
        Swagger20Retriever(UNQUOTED_VERSION.replace("VALUE", "2.00"))


def test_document_of_another_version_is_refused_naming_both_versions(change_document):
    text = json.dumps(change_document("3.0", {}))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI31Retriever(text)
    # The accepted versions are a pattern in the mapping, whose dots may be escaped.
    assert list_missing(str(refusal.value).replace("\\", ""), "3.0.3", "3.1") == []


def test_document_without_a_version_is_refused_naming_the_accepted_one():
    text = json.dumps({"info": {"title": "Pets", "version": "1.0.0"}, "paths": {}})
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI31Retriever(text)
    assert list_missing(str(refusal.value).replace("\\", ""), "3.1") == []


@pytest.mark.parametrize(
    ("schema", "pointer", "message"),
    [
        pytest.param({"type": "strnig"}, "/components/schemas/Pet/type", "'strnig' is not", id="json-schema-keyword"),
        pytest.param(
            {"discriminator": "species"},
            "/components/schemas/Pet/discriminator",
            "'species' is not of type 'object'",
            id="openapi-keyword",
        ),
        pytest.param(
            {"$schema": BASE_DIALECT, "discriminator": "species"},
            "/components/schemas/Pet/discriminator",
            "'species' is not of type 'object'",
            id="schema-that-states-its-dialect",
        ),
    ],
)
def test_component_schema_that_breaks_the_dialect_is_refused(change_document, schema, pointer, message):
    text = json.dumps(change_document("3.1", {PET: schema}))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI31Retriever(text)
    assert list_missing(str(refusal.value), pointer, message) == []


@pytest.mark.parametrize(
    ("location", "pointer"),
    [
        pytest.param(("jsonSchemaDialect",), "/jsonSchemaDialect", id="document"),
        pytest.param((*PET, "$schema"), "/components/schemas/Pet/$schema", id="component-schema"),
    ],
)
def test_other_dialect_is_refused_at_its_own_field(change_document, location, pointer):
    text = json.dumps(change_document("3.1", {location: DRAFT_2020_12}))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI31Retriever(text)
    assert list_missing(str(refusal.value), pointer) == []


@pytest.mark.parametrize(
    ("location", "written", "pointer", "message"),
    [
        pytest.param(OPERATION, {}, "/paths/~1pets/get", "'responses' is a required property", id="missing-key"),
        pytest.param(("info", "title"), None, "/info/title", "None is not of type 'string'", id="null"),
        pytest.param(("info", "title"), ["Pets"], "/info/title", "['Pets'] is not of type 'string'", id="list"),
        pytest.param(DEPRECATED, 0, "/paths/~1pets/get/deprecated", "0 is not of type 'boolean'", id="zero"),
    ],
)
def test_error_that_no_coercion_fits_is_refused(change_document, location, written, pointer, message):
    text = json.dumps(change_document("3.0", {location: written}))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(text)
    assert list_missing(str(refusal.value), pointer, message) == []


def test_first_error_is_the_one_named(change_document):
    text = json.dumps(change_document("3.0", {("info",): {"title": "Pets"}, OPERATION: {}}))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(text)
    # The metaschema lists info before paths, so the operation's missing responses are the later error.
    named = ("/info", "'version' is a required property", "'responses'")
    assert list_missing(str(refusal.value), *named) == ["'responses'"]


def test_error_after_a_coercible_one_is_the_one_named(change_document):
    text = json.dumps(change_document("3.0", {("info", "version"): 1.5, OPERATION: {}}))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(text)
    assert list_missing(str(refusal.value), "/paths/~1pets/get", "'responses' is a required property") == []


def test_conversion_that_leaves_its_location_invalid_is_refused(change_document):
    # "-1" converts losslessly, and a maxLength is at least 0.
    text = json.dumps(change_document("2.0", {MAX_LENGTH: "-1"}))
    with pytest.raises(DocumentRefused) as refusal:
        Swagger20Retriever(text)
    assert list_missing(str(refusal.value), "/definitions/Pet/maxLength") == []


def test_coercions_that_break_the_rest_of_the_document_are_refused(change_document):
    # The number becomes "1", which is valid where it stands; Swagger 2.0 wants an operation's tags unique.
    text = json.dumps(change_document("2.0", {(*OPERATION, "tags"): ["1", 1]}))
    with pytest.raises(DocumentRefused) as refusal:
        Swagger20Retriever(text)
    assert list_missing(str(refusal.value), "/paths/~1pets/get/tags", "non-unique") == []


def write_file(path, content):
    path.write_bytes(content)
    return path


@pytest.mark.parametrize(
    "give",
    [
        pytest.param(write_file, id="path"),
        pytest.param(lambda path, content: content, id="text"),
    ],
)
def test_document_over_the_byte_cap_raises_the_loaders_error(tmp_path, give):
    # Spaces after a JSON value are allowed, so the size is the only thing the parser could refuse.
    content = b'{"openapi": "3.0.3", "paths": {}}'.ljust(DEFAULT_CAPS.bytes + 1)
    document = give(tmp_path / "large.json", content)
    with pytest.raises(CapError) as refusal:
        OpenAPI30Retriever(document)
    assert (refusal.value.cap, refusal.value.limit) == ("bytes", DEFAULT_CAPS.bytes)


def write_deep():
    nested = "[" * (DEFAULT_CAPS.depth + 1) + "]" * (DEFAULT_CAPS.depth + 1)
    return '{"openapi": "3.0.3", "paths": {}, "x-deep": ' + nested + "}"


def write_many_operations():
    operation = {"get": {"responses": {"200": {"description": "Pets"}}}}
    return json.dumps({"openapi": "3.0.3", "paths": {f"/{n}": operation for n in range(DEFAULT_CAPS.units + 1)}})


def write_many_aliases():
    aliases = "  - *shared\n" * (DEFAULT_CAPS.aliases + 1)
    return "openapi: 3.0.3\npaths: {}\nx-shared: &shared {owner: pets-team}\nx-all:\n" + aliases


@pytest.mark.parametrize(
    ("write", "cap"),
    [
        pytest.param(write_deep, "depth", id="depth"),
        pytest.param(write_many_operations, "units", id="unit-count"),
        pytest.param(write_many_aliases, "aliases", id="aliases"),
    ],
)
def test_document_over_a_structural_cap_raises_the_loaders_error(write, cap):
    text = write()
    with pytest.raises(CapError) as refusal:
        OpenAPI30Retriever(text)
    assert (refusal.value.cap, refusal.value.limit) == (cap, getattr(DEFAULT_CAPS, cap))


@pytest.mark.parametrize(
    ("name", "content"),
    [
        pytest.param("truncated.json", b'{"openapi": "3.0.3", "info": {', id="json"),
        pytest.param("unclosed.yaml", b"openapi: 3.0.3\npaths: {/pets: [\n", id="yaml"),
    ],
)
def test_document_that_does_not_parse_raises_the_loaders_error(tmp_path, name, content):
    path = write_file(tmp_path / name, content)
    with pytest.raises(LoadError) as refusal:
        OpenAPI30Retriever(path)
    assert list_missing(str(refusal.value), name) == []
