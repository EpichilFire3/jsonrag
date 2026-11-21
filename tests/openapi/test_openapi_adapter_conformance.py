"""The OpenAPI adapter passes the adapter conformance suite PHC-01 ships, on a document of each version
it reads natively (.spec/p1-harness-core.md, requirement 28 through PHC-01; ticket criterion 13)."""

import pytest

from jsonrag.conformance import check_adapter
from jsonrag.openapi import OpenApiAdapter


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("petstore-2.0.json", id="petstore-2.0"),
        pytest.param("petstore-3.0.json", id="petstore-3.0"),
        pytest.param("pets-3.1.json", id="pets-3.1"),
    ],
)
def test_adapter_conformance_suite_passes_the_openapi_adapter(name, golden_document):
    assert check_adapter(OpenApiAdapter(), golden_document(name), name) is None
