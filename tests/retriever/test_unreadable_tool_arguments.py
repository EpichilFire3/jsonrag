"""Arguments past what a parser or a 64-bit number can hold are answered with an error, never an exception (core-promotion
spec, requirement 25, and the contract of call_tool). Other arguments that cannot be read are in
test_schema_tool_calls.py and test_measured_tool_parity.py.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever

NESTED = "[" * 100_000 + "]" * 100_000
BEYOND_64_BITS = {"filters": [{"key": "x-weight", "equals": 99999999999999999999}]}
SCALES = {
    "openapi": "3.0.3",
    "info": {"title": "Scales", "version": "1.0.0"},
    "paths": {"/scales": {"get": {"x-weight": [5, 10], "responses": {"200": {"description": "Done"}}}}},
}


@pytest.fixture(scope="module")
def scales():
    return OpenAPI30Retriever(json.dumps(SCALES))


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("get", f'{{"pointer": {NESTED}}}', id="schema-tool-nested-too-deep"),
        pytest.param("get_operation", f'{{"id": {NESTED}}}', id="measured-tool-nested-too-deep"),
        pytest.param("search", BEYOND_64_BITS, id="number-beyond-64-bits"),
        pytest.param("search", json.dumps(BEYOND_64_BITS), id="number-beyond-64-bits-as-json-text"),
    ],
)
def test_arguments_no_parser_can_hold_are_answered_with_an_error(scales, name, arguments):
    text, is_error = scales.call_tool(name, arguments)
    assert (text.strip() != "", is_error) == (True, True)
