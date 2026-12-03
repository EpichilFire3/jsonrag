"""`aggregate` is one more tool of the schema set, with the argument schema of the Python call, and search takes the link
arguments there too (generalization spec, Behaviour 24 and 28).
"""

import json

import pytest
from linked_fixtures import build_sbom

from jsonrag.openapi_retrievers import OpenAPI30Retriever

AGGREGATE_ARGUMENTS = {
    "keyword",
    "scope",
    "jsonpath",
    "filters",
    "links_to",
    "linked_from",
    "within",
    "value",
    "group",
    "percentiles",
}


@pytest.fixture(scope="module")
def pets(change_document):
    return OpenAPI30Retriever(json.dumps(change_document("3.0", {})))


def find_schema_tool(retriever, name):
    (spec,) = [spec for spec in retriever.tool_specs(measured=False).schema if spec.name == name]
    return spec


def test_schema_set_holds_aggregate_with_the_arguments_of_the_python_call(pets):
    assert set(find_schema_tool(pets, "aggregate").parameters["properties"]) == AGGREGATE_ARGUMENTS


def test_schema_search_tool_takes_the_link_arguments(pets):
    assert {"links_to", "linked_from"} <= set(find_schema_tool(pets, "search").parameters["properties"])


def test_aggregate_tool_refusal_is_an_error_answer():
    answer = build_sbom().call_tool("aggregate", {"percentiles": [50]}, measured=False)
    assert (answer.is_error, "percentile" in answer.text) == (True, True)
