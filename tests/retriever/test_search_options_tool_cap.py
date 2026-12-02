"""The search_options tool's answer is at most 4,000 o200k_base tokens whichever part of it is long (core-promotion spec,
requirement 70), and the sorts are still in it. A long list of ordinary keys is in test_schema_tool_options.py.

Each word "hello" is one token, so either list written whole is over 5,000.
"""

import json

import pytest
from matching_fixtures import count, hello

from jsonrag.openapi_retrievers import OpenAPI30Retriever

FORMATS = [f"{hello(10)} {number}" for number in range(500)]
LONG_TAGS = [f"{hello(300)} {number}" for number in range(20)]


def describe(tags, formats):
    fields = {f"field{number}": {"type": "string", "format": name} for number, name in enumerate(formats)}
    return {
        "openapi": "3.0.3",
        "info": {"title": "Items", "version": "1.0.0"},
        "paths": {"/items": {"get": {"tags": tags, "responses": {"200": {"description": "Done"}}}}},
        "components": {"schemas": {"Item": {"properties": fields}}},
    }


@pytest.mark.parametrize(
    "document",
    [
        pytest.param(describe(["items"], FORMATS), id="500-payload-formats"),
        pytest.param(describe(LONG_TAGS, []), id="20-tags-of-300-tokens"),
    ],
)
def test_answer_keeps_to_the_cap_and_names_the_sorts(document):
    text, is_error = OpenAPI30Retriever(json.dumps(document)).call_tool("search_options", {})
    missing = [sort for sort in ("relevance", "document", "name") if sort not in text]
    assert (count(text) <= 4000, missing, is_error) == (True, [], False)
