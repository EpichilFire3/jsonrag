"""A document whose only errors are coercible is built, and each coercion is a diagnostic (core-promotion spec,
requirements 4, 5, 6, 40, 44 and 45).

The two coercions are a lossless conversion to the type the metaschema expects and the omission of a key it does not
allow. Pointers address the document as its author wrote it.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever

OPERATION = ("paths", "/pets", "get")
REQUIRED = (*OPERATION, "parameters", 0, "required")
CACHE = {"ttl": 60}

YAML_INFO = "openapi: 3.0.3\ninfo:\n  title: Pets\n  version: VALUE\npaths: {}\n"
JSON_INFO = '{"openapi": "3.0.3", "info": {"title": "Pets", "version": VALUE}, "paths": {}}'


def test_coercion_changes_only_the_converted_value_and_the_stray_key(change_document):
    written = change_document("3.0", {REQUIRED: "false", (*OPERATION, "cache"): CACHE})
    retriever = OpenAPI30Retriever(json.dumps(written))
    # Compared as JSON text, because 0 equals False in Python.
    assert json.dumps(retriever.document, sort_keys=True) == json.dumps(
        change_document("3.0", {REQUIRED: False}), sort_keys=True
    )


def test_diagnostics_list_the_conversion_beside_the_omission(change_document, list_coercions):
    written = change_document("3.0", {REQUIRED: "false", (*OPERATION, "cache"): CACHE})
    retriever = OpenAPI30Retriever(json.dumps(written))
    assert list_coercions(retriever) == [
        ("/paths/~1pets/get/cache", {"ttl": 60}, "omitted"),
        ("/paths/~1pets/get/parameters/0/required", "false", False),
    ]


@pytest.mark.parametrize(
    ("location", "written", "converted"),
    [
        pytest.param((*OPERATION, "deprecated"), "false", "false", id="false"),
        pytest.param((*OPERATION, "deprecated"), "true", "true", id="true"),
        pytest.param(("definitions", "Pet", "maxLength"), "12", "12", id="integer"),
        pytest.param(("definitions", "Pet", "maxLength"), "0", "0", id="zero"),
        pytest.param(("definitions", "Pet", "maximum"), "-1.5", "-1.5", id="negative-decimal"),
    ],
)
def test_string_that_converts_losslessly_becomes_the_expected_type(change_document, location, written, converted):
    retriever = Swagger20Retriever(json.dumps(change_document("2.0", {location: written})))
    value = retriever.document
    for key in location:
        value = value[key]
    # As JSON text, where a string that was kept has quotes and 0 is not false.
    assert json.dumps(value) == converted


def test_yaml_number_where_a_string_belongs_is_recorded_with_its_text(list_coercions):
    retriever = OpenAPI30Retriever(YAML_INFO.replace("VALUE", "1.0"))
    assert list_coercions(retriever) == [("/info/version", 1.0, "1.0")]


@pytest.mark.parametrize(
    ("text", "written", "converted"),
    [
        pytest.param(YAML_INFO, "1.0", "1.0", id="yaml-decimal"),
        pytest.param(YAML_INFO, "1.10", "1.10", id="yaml-trailing-zero"),
        pytest.param(YAML_INFO, "3", "3", id="yaml-integer"),
        pytest.param(YAML_INFO, "0x1F", "0x1F", id="yaml-hexadecimal"),
        pytest.param(YAML_INFO, "True", "True", id="yaml-capitalised-boolean"),
        pytest.param(YAML_INFO, "1.0  # the first", "1.0", id="yaml-before-a-comment"),
        pytest.param(JSON_INFO, "1.10", "1.10", id="json-trailing-zero"),
        pytest.param(JSON_INFO, "1e2", "1e2", id="json-exponent"),
        pytest.param(JSON_INFO, "3", "3", id="json-integer"),
        pytest.param(JSON_INFO, "true", "true", id="json-boolean"),
    ],
)
def test_number_or_boolean_where_a_string_belongs_becomes_the_text_written(text, written, converted):
    retriever = OpenAPI30Retriever(text.replace("VALUE", written))
    assert retriever.document["info"]["version"] == converted


@pytest.mark.parametrize(
    ("version", "retriever_class"),
    [
        pytest.param("3.0", OpenAPI30Retriever, id="oas-3.0"),
        pytest.param("3.1", OpenAPI31Retriever, id="oas-3.1"),
    ],
)
def test_every_stray_key_of_an_object_is_omitted_with_its_own_diagnostic(
    change_document, list_coercions, version, retriever_class
):
    written = change_document(version, {(*OPERATION, "cache"): CACHE, (*OPERATION, "owner"): "pets-team"})
    retriever = retriever_class(json.dumps(written))
    assert (list_coercions(retriever), retriever.document) == (
        [
            ("/paths/~1pets/get/cache", {"ttl": 60}, "omitted"),
            ("/paths/~1pets/get/owner", "pets-team", "omitted"),
        ],
        change_document(version, {}),
    )


def test_omission_pointer_escapes_the_key(change_document, list_coercions):
    written = change_document("3.0", {(*OPERATION, "cache/ttl~s"): 60})
    retriever = OpenAPI30Retriever(json.dumps(written))
    assert list_coercions(retriever) == [("/paths/~1pets/get/cache~1ttl~0s", 60, "omitted")]


def test_extension_key_is_kept(change_document, list_coercions):
    written = change_document("3.0", {(*OPERATION, "x-cache"): CACHE})
    retriever = OpenAPI30Retriever(json.dumps(written))
    assert (retriever.document, list_coercions(retriever)) == (written, [])


def test_coercible_error_in_a_component_schema_is_coerced_once(change_document, list_coercions):
    written = change_document("3.1", {("components", "schemas", "Pet", "maxLength"): "12"})
    retriever = OpenAPI31Retriever(json.dumps(written))
    assert list_coercions(retriever) == [("/components/schemas/Pet/maxLength", "12", 12)]


REFERENCES = {
    ("responses",): {"NotFound": {"description": "Not found."}},
    ("parameters",): {"P": {"name": "p", "in": "query", "type": "string"}},
}


@pytest.mark.parametrize(
    ("location", "reference", "sibling", "pointer"),
    [
        pytest.param(
            (*OPERATION, "responses", "404"),
            "#/responses/NotFound",
            "missing",
            "/paths/~1pets/get/responses/404/description",
            id="response",
        ),
        pytest.param(
            (*OPERATION, "parameters", 0),
            "#/parameters/P",
            "more",
            "/paths/~1pets/get/parameters/0/description",
            id="parameter",
        ),
    ],
)
def test_reference_key_is_kept_and_the_keys_beside_it_are_omitted(
    change_document, list_coercions, location, reference, sibling, pointer
):
    def swagger(value):
        # The parameter is the only entry of a list, so it is set as that list.
        place = {(*OPERATION, "parameters"): [value]} if location[-1] == 0 else {location: value}
        return change_document("2.0", {**REFERENCES, **place})

    retriever = Swagger20Retriever(json.dumps(swagger({"$ref": reference, "description": sibling})))
    assert (list_coercions(retriever), retriever.document) == (
        [(pointer, sibling, "omitted")],
        swagger({"$ref": reference}),
    )


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("swagger: 2.0\ninfo: {title: Pets, version: 1.0.0}\npaths: {}\n", id="yaml"),
        pytest.param('{"swagger": 2.0, "info": {"title": "Pets", "version": "1.0.0"}, "paths": {}}', id="json"),
    ],
)
def test_unquoted_swagger_version_becomes_the_string(list_coercions, text):
    retriever = Swagger20Retriever(text)
    assert (retriever.document["swagger"], list_coercions(retriever)) == ("2.0", [("/swagger", 2.0, "2.0")])
