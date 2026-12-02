"""The metaschema vocabulary holds the JSON types each OpenAPI version's metaschema declares for a key (core-promotion
spec, requirements 19, 23 and 63).

No component schema here has a boolean or an integer field, so either datatype can only come from the metaschema.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever

READ_PETS = "/paths/~1pets/get"
EVERY_VERSION = pytest.mark.parametrize(
    ("version", "retriever_class"),
    [
        pytest.param("2.0", Swagger20Retriever, id="swagger-2.0"),
        pytest.param("3.0", OpenAPI30Retriever, id="openapi-3.0"),
        pytest.param("3.1", OpenAPI31Retriever, id="openapi-3.1"),
    ],
)
DEPRECATED = {("paths", "/pets", "get", "deprecated"): True}


@EVERY_VERSION
def test_boolean_is_listed_among_the_metaschema_datatypes(change_document, version, retriever_class):
    options = retriever_class(json.dumps(change_document(version, DEPRECATED))).search_options()
    # No source names the two vocabularies' keys; only the metaschema one can hold a boolean here.
    assert ["boolean" in types for types in options.datatypes.values()].count(True) == 1


@EVERY_VERSION
def test_deprecated_operation_meets_a_boolean_datatype_filter(change_document, version, retriever_class):
    retriever = retriever_class(json.dumps(change_document(version, DEPRECATED)))
    hits = retriever.search(filters=[{"key": "deprecated", "datatype": "boolean"}])
    assert [(hit.pointer, hit.matches) for hit in hits] == [(READ_PETS, (f"{READ_PETS}/deprecated",))]


def test_key_declared_in_the_draft_04_schema_has_its_datatype(change_document):
    # The Swagger 2.0 metaschema declares maxLength by a reference to the draft-04 schema, where it is an integer.
    code = {"name": "code", "in": "query", "type": "string", "maxLength": 8}
    document = change_document("2.0", {("paths", "/pets", "get", "parameters"): [code]})
    hits = Swagger20Retriever(json.dumps(document)).search(filters=[{"key": "maxLength", "datatype": "integer"}])
    assert [(hit.pointer, hit.matches) for hit in hits] == [(READ_PETS, (f"{READ_PETS}/parameters/0/maxLength",))]
