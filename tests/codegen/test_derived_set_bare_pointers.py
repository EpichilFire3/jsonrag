"""A bare pointer in a set of two GeoJSON documents (spec item 10): a tool given a pointer without its document resolves
it when exactly one document of the set has a node at it, and a bare pointer that two or more documents have, or none, is
a miss, an answer with is_error set.

The class is the one codegen binds for the GeoJSON-shaped metaschema of geojson_cases.py with the mapping the derive
command writes, unedited. The set holds RIVERS (three features, the Mekong at /features/1) and SINGLE (one feature, the
Nile at /features/0): /features/1 is in RIVERS only, /features/0 in both, /features/7 in neither. The tool is the schema
set's get.
"""

import re

import pytest
from geojson_cases import RIVERS, SINGLE, bind_geojson, collection, feature

# Two documents that both have /features/0 and /features/1, each feature holding the word "features" in a value, so the
# text search of the string "/features/0" lists all four units and no other.
MARKED_UPSTREAM = collection(
    feature("m0", {"name": "features gauge Danube"}, [[8.2, 48.0], [29.7, 45.2]]),
    feature("m1", {"name": "features gauge Mekong"}, [[94.7, 33.6], [106.6, 9.9]]),
)
MARKED_DOWNSTREAM = collection(
    feature("n0", {"name": "features gauge Nile"}, [[33.0, -2.3], [31.2, 31.5]]),
    feature("n1", {"name": "features gauge Volga"}, [[32.5, 57.2], [47.9, 46.4]]),
)
MARKED_UNITS = {
    ("upstream.json", "/features/0"),
    ("upstream.json", "/features/1"),
    ("downstream.json", "/features/0"),
    ("downstream.json", "/features/1"),
}


def list_unit_ids(text):
    """The (document file name, pointer) of every document-qualified feature id in a tool answer's text."""
    ids = re.findall(r"[^\s,;\"'()\[\]]*#/features/\d+", text)
    split = [unit_id.partition("#") for unit_id in ids]
    return {(document.replace("\\", "/").rsplit("/", 1)[-1], pointer) for document, _, pointer in split}


@pytest.fixture
def river_set(project, import_file, no_hosted_endpoint):
    """A retriever of the set of RIVERS and SINGLE, written as files of the project."""
    retriever_class = bind_geojson(project, import_file)
    documents = [project.write("upstream.json", RIVERS), project.write("downstream.json", SINGLE)]
    return retriever_class(documents, ranking="lexical")


def test_bare_pointer_only_one_document_of_the_set_has_returns_its_feature(river_set):
    text, is_error = river_set.call_tool("get", {"pointer": "/features/1"}, measured=False, schema=True)
    returned = ("Mekong" in text, "Danube" in text, "Nile" in text, is_error)
    assert returned == (True, False, False, False), text


@pytest.mark.parametrize(
    "pointer",
    [
        pytest.param("/features/0", id="both-documents"),
        pytest.param("/features/7", id="no-document"),
    ],
)
def test_bare_pointer_no_single_document_of_the_set_has_is_a_miss(river_set, pointer):
    answer = river_set.call_tool("get", {"pointer": pointer}, measured=False, schema=True)
    assert answer.is_error is True, answer.text


def call_measured(retriever, prefix, argument_value):
    """The measured tool whose name starts with the prefix, called with its one argument."""
    (spec,) = [spec for spec in retriever.tool_specs(schema=False).measured if spec.name.startswith(prefix)]
    (argument,) = spec.parameters["properties"]
    return retriever.call_tool(spec.name, {argument: argument_value})


def test_measured_get_of_a_pointer_both_documents_have_is_a_miss_listing_the_ids_the_text_search_lists(
    project, import_file, no_hosted_endpoint
):
    retriever_class = bind_geojson(project, import_file)
    documents = [project.write("upstream.json", MARKED_UPSTREAM), project.write("downstream.json", MARKED_DOWNSTREAM)]
    marked_set = retriever_class(documents, ranking="lexical")
    sent = "/features/0"
    searched = call_measured(marked_set, "search_", sent)
    # The arrangement: the text search of the string sent lists the set's four units, so the miss has ids to list.
    assert (searched.is_error, list_unit_ids(searched.text)) == (False, MARKED_UNITS), searched.text
    answer = call_measured(marked_set, "get_", sent)
    assert (answer.is_error, list_unit_ids(answer.text)) == (True, MARKED_UNITS), answer.text
