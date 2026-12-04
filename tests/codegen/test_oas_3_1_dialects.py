"""Which JSON Schema dialects an OAS 3.1 document may state, for itself and for one of its schemas, under the product's
modified schema-base (core-promotion spec, requirements 61 and 73; generalization spec, Behaviour 51 and 52).

An error is identified by its location in the document, as the keys and indexes that lead to it. The registry holds
the downloaded files alone, so a reference to anything else raises instead of being fetched.
"""

import copy
import json

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry

from jsonrag.metaschema import load_metaschema
from jsonrag.metaschema_files import metaschema_directory

OAS_3_1_BASE = "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23"
REFERENCED_FILES = ("oas-3.1-schema.json", "oas-3.1-dialect.json", "oas-3.1-meta.json")

BASE_DIALECT = "https://spec.openapis.org/oas/3.1/dialect/base"
DATED_DIALECT = "https://spec.openapis.org/oas/3.1/dialect/2024-11-10"
OTHER_DATE_DIALECT = "https://spec.openapis.org/oas/3.1/dialect/2020-01-01"
DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"

PET = ("components", "schemas", "Pet")
DOCUMENT_DIALECT = ("jsonSchemaDialect",)
COMPONENT_DIALECT = (*PET, "$schema")
PARAMETER_DIALECT = ("paths", "/pets", "get", "parameters", 0, "schema", "$schema")

# It states no dialect anywhere.
DOCUMENT = {
    "openapi": "3.1.0",
    "info": {"title": "Pets", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "get": {
                "parameters": [{"name": "limit", "in": "query", "schema": {"type": "integer"}}],
                "responses": {"200": {"description": "Every pet."}},
            }
        }
    },
    "components": {"schemas": {"Pet": {"type": "object"}}},
}


def state_at(location, value):
    """The document with value at a location, given as the keys and indexes that lead to it."""
    document = copy.deepcopy(DOCUMENT)
    *parents, last = location
    target = document
    for key in parents:
        target = target[key]
    target[last] = value
    return document


@pytest.fixture
def locate_errors(tmp_path):
    """The locations of a document's errors under the downloaded schema-base."""
    directory = metaschema_directory()
    referenced = [json.loads((directory / name).read_text(encoding="utf-8")) for name in REFERENCED_FILES]
    registry = Registry().with_contents((schema["$id"], schema) for schema in referenced)
    validator = Draft202012Validator(load_metaschema(OAS_3_1_BASE, tmp_path), registry=registry)

    def locate(document):
        return {tuple(error.absolute_path) for error in validator.iter_errors(document)}

    return locate


def test_document_that_states_no_dialect_is_valid(locate_errors):
    assert locate_errors(DOCUMENT) == set()


@pytest.mark.parametrize(
    ("location", "dialect"),
    [
        pytest.param(DOCUMENT_DIALECT, BASE_DIALECT, id="document-base"),
        pytest.param(DOCUMENT_DIALECT, DATED_DIALECT, id="document-2024-11-10"),
        pytest.param(COMPONENT_DIALECT, BASE_DIALECT, id="component-schema-base"),
        pytest.param(COMPONENT_DIALECT, DATED_DIALECT, id="component-schema-2024-11-10"),
        pytest.param(PARAMETER_DIALECT, BASE_DIALECT, id="parameter-schema-base"),
    ],
)
def test_document_may_state_either_dialect(locate_errors, location, dialect):
    assert locate_errors(state_at(location, dialect)) == set()


@pytest.mark.parametrize(
    ("location", "dialect"),
    [
        pytest.param(DOCUMENT_DIALECT, DRAFT_2020_12, id="document-draft-2020-12"),
        pytest.param(DOCUMENT_DIALECT, OTHER_DATE_DIALECT, id="document-dialect-of-another-date"),
        pytest.param(COMPONENT_DIALECT, DRAFT_2020_12, id="component-schema-draft-2020-12"),
        pytest.param(PARAMETER_DIALECT, DRAFT_2020_12, id="parameter-schema-draft-2020-12"),
    ],
)
def test_any_other_dialect_is_refused_at_its_own_field(locate_errors, location, dialect):
    assert locate_errors(state_at(location, dialect)) == {location}


@pytest.mark.parametrize(
    "dialect", [pytest.param(BASE_DIALECT, id="base"), pytest.param(DATED_DIALECT, id="2024-11-10")]
)
def test_other_errors_of_a_schema_that_states_its_dialect_are_reported(locate_errors, dialect):
    # The type breaks JSON Schema itself; a discriminator that is no object breaks the OpenAPI dialect alone.
    document = state_at(PET, {"$schema": dialect, "type": "strnig", "discriminator": "species"})
    assert locate_errors(document) == {(*PET, "type"), (*PET, "discriminator")}
