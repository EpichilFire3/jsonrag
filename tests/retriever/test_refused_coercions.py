"""A refusal quotes the value the author wrote, and a string that only looks like the type expected is not converted
(core-promotion spec, requirements 83 and 87). The messages are jsonschema's.
"""

import json
from typing import ClassVar

import pytest

from jsonrag import OpenAPI30Retriever, Swagger20Retriever
from jsonrag.validation import DocumentRefused

MAX_LENGTH = ("definitions", "Pet", "maxLength")


class NullableRetriever(OpenAPI30Retriever):
    """The OAS 3.0 class with one more root key, whose only type is null; no key of a bundled metaschema has that type."""

    metaschema: ClassVar[dict] = {
        **OpenAPI30Retriever.metaschema,
        "properties": {**OpenAPI30Retriever.metaschema["properties"], "x-none": {"type": "null"}},
    }


def list_held(message, *parts):
    """Which of the parts a refusal's message holds."""
    return [part for part in parts if part in message]


@pytest.mark.parametrize(
    ("location", "written", "original", "tried"),
    [
        # "-1" is tried as -1, and a maxLength is at least 0.
        pytest.param(
            MAX_LENGTH, "-1", "'-1' is not of type 'integer'", "less than the minimum", id="string-to-integer"
        ),
        # 1.5 is tried as "1.5", and a base path starts with a slash.
        pytest.param(("basePath",), 1.5, "1.5 is not of type 'string'", "does not match", id="number-to-string"),
    ],
)
def test_refusal_quotes_the_value_as_written_not_the_tried_one(change_document, location, written, original, tried):
    text = json.dumps(change_document("2.0", {location: written}))
    with pytest.raises(DocumentRefused) as refusal:
        Swagger20Retriever(text)
    pointer = "/" + "/".join(location)
    assert list_held(str(refusal.value), pointer, original, tried) == [pointer, original]


def test_refusal_around_a_tried_value_quotes_it_as_written(change_document):
    # 5 is tried as "5", which is no type of a security scheme, so the scheme that holds it is still refused.
    schemes = {"key": {"type": 5, "name": "x", "in": "header"}}
    text = json.dumps(change_document("3.0", {("components", "securitySchemes"): schemes}))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(text)
    assert list_held(str(refusal.value), "5", "'5'") == ["5"]


@pytest.mark.parametrize(
    ("retriever_class", "version", "location", "written", "message"),
    [
        pytest.param(
            Swagger20Retriever,
            "2.0",
            MAX_LENGTH,
            "12.0",
            "'12.0' is not of type 'integer'",
            id="decimal-for-an-integer",
        ),
        pytest.param(
            NullableRetriever, "3.0", ("x-none",), "null", "'null' is not of type 'null'", id="the-word-null-for-null"
        ),
    ],
)
def test_string_that_only_looks_like_the_type_is_refused(
    change_document, retriever_class, version, location, written, message
):
    text = json.dumps(change_document(version, {location: written}))
    with pytest.raises(DocumentRefused) as refusal:
        retriever_class(text)
    pointer = "/" + "/".join(location)
    assert list_held(str(refusal.value), pointer, message) == [pointer, message]
