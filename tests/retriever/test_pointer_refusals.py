"""get and expand refuse a pointer that names no node and a negative depth, naming the argument (core-promotion spec,
requirements 41 and 75). An empty result would read as "nothing there".
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever, Swagger20Retriever
from jsonrag.validation import CoercionDiagnostic

STRAY_KEY = ("paths", "/pets", "get", "cache")

both_methods = pytest.mark.parametrize("method", ["get", "expand"])


def read_omission(retriever):
    """The message of the one coercion a retriever recorded."""
    (coercion,) = [entry for entry in retriever.diagnostics if isinstance(entry, CoercionDiagnostic)]
    return coercion.message


@pytest.mark.parametrize(
    ("method", "pointer"),
    [
        pytest.param("get", "/components/schemas/Missing", id="get-missing-key"),
        pytest.param("expand", "/components/schemas/Missing", id="expand-missing-key"),
        pytest.param("get", "/paths/~1pets/get/parameters/1", id="get-index-past-the-end"),
        pytest.param("expand", "/paths/~1pets/get/parameters/1", id="expand-index-past-the-end"),
        pytest.param("get", "/paths/~1pets/get/parameters/-1", id="get-negative-index"),
        pytest.param("get", "/paths/~1pets/get/parameters/00", id="get-index-with-a-leading-zero"),
        pytest.param("get", "/info/title/0", id="get-below-a-string"),
        pytest.param("get", "components/schemas/Pet", id="get-no-leading-slash"),
    ],
)
def test_pointer_that_names_no_node_is_refused(change_document, method, pointer):
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", {})))
    with pytest.raises(ValueError, match="pointer"):
        getattr(retriever, method)(pointer)


@both_methods
def test_pointer_at_an_omitted_key_is_refused_quoting_its_diagnostic(change_document, method):
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", {STRAY_KEY: {"ttl": 60}})))
    with pytest.raises(ValueError, match="pointer") as refusal:
        getattr(retriever, method)("/paths/~1pets/get/cache")
    assert read_omission(retriever) in str(refusal.value)


def test_pointer_at_a_key_omitted_beside_a_reference_is_refused(change_document):
    # The reference's target has a description of its own, which this pointer does not name.
    changes = {
        ("responses",): {"NotFound": {"description": "Not found."}},
        ("paths", "/pets", "get", "responses", "404"): {"$ref": "#/responses/NotFound", "description": "missing"},
    }
    retriever = Swagger20Retriever(json.dumps(change_document("2.0", changes)))
    with pytest.raises(ValueError, match="pointer") as refusal:
        retriever.get("/paths/~1pets/get/responses/404/description")
    assert read_omission(retriever) in str(refusal.value)


def test_negative_depth_is_refused(change_document):
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", {})))
    with pytest.raises(ValueError, match="depth"):
        retriever.expand("/components/schemas/Pet", depth=-1)
