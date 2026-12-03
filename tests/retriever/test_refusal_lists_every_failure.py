"""A refusal for the metaschema holds every failure left after the two coercions of today, which still run without
approval (generalization spec, behaviour 15; one of the four OpenAPI results that change on purpose).
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.validation import DocumentRefused

OPERATION = ("paths", "/pets", "get")
REQUIRED = (*OPERATION, "parameters", 0, "required")


def test_refusal_holds_every_failure_left_after_the_coercions(change_document):
    # "false" converts losslessly and cache is a stray key; the title and deprecated fit no coercion.
    changes = {
        REQUIRED: "false",
        (*OPERATION, "cache"): {"ttl": 60},
        ("info", "title"): None,
        (*OPERATION, "deprecated"): 0,
    }
    text = json.dumps(change_document("3.0", changes))
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(text)
    # As JSON text, because 0 equals False in Python.
    found = sorted((tuple(failure.pointers), json.dumps(failure.value)) for failure in refusal.value.failures)
    assert found == [(("/info/title",), "null"), (("/paths/~1pets/get/deprecated",), "0")]
