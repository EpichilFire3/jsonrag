"""The unit graph properties of requirement 30 (every leaf in exactly one unit, every pointer
resolves, every operation covered, every edge target exists, no error-level diagnostic), run over the
hand-written golden documents whose exact graphs test_openapi_golden.py pins, so a fault in a
property check shows against a known graph before the same checks run over the corpus
(.spec/p1-harness-core.md, requirement 30; ticket criterion 12). The checks live in conftest.py.

A unit without descendant units is sized in o200k_base tokens of its subtree as minified JSON
(requirement 5; the build docstring). The golden documents are ASCII and those units cut nothing,
so the minified text has one form (ledger ruling R20).
"""

import json
from functools import cache

import pytest
import tiktoken

from jsonrag.openapi import OpenApiAdapter

SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
UNITS_WITHOUT_DESCENDANTS = frozenset({"operation", "schema", "parameter", "response"})

GOLDEN_DOCUMENTS = [
    pytest.param("petstore-2.0.json", id="petstore-2.0"),
    pytest.param("petstore-3.0.json", id="petstore-3.0"),
    pytest.param("pets-3.1.json", id="pets-3.1"),
    pytest.param("stripe-cyclic.json", id="stripe-cyclic"),
    pytest.param("dangling-ref.json", id="dangling-ref"),
]


@cache
def o200k_base():
    return tiktoken.get_encoding("o200k_base")


def minified_token_count(node):
    return len(o200k_base().encode(json.dumps(node, separators=(",", ":"), ensure_ascii=False)))


def node_at(document, pointer, unescape):
    node = document
    for token in pointer.split("/")[1:]:
        key = unescape(token)
        node = node[int(key)] if isinstance(node, list) else node[key]
    return node


def build(document, uri):
    return OpenApiAdapter().build(document, uri, SHA)


@pytest.mark.parametrize("name", GOLDEN_DOCUMENTS)
def test_every_leaf_is_in_exactly_one_unit(name, golden_document, graph_properties):
    graph = build(golden_document(name), name)
    assert graph_properties.leaves_not_in_exactly_one_unit(golden_document(name), graph) == {
        "in no unit": [],
        "held twice or not a leaf": [],
    }


@pytest.mark.parametrize("name", GOLDEN_DOCUMENTS)
def test_every_pointer_resolves_in_the_original_document(name, golden_document, graph_properties):
    graph = build(golden_document(name), name)
    assert graph_properties.unresolved_pointers(golden_document(name), graph) == []


@pytest.mark.parametrize("name", GOLDEN_DOCUMENTS)
def test_every_operation_is_covered_by_a_unit(name, golden_document, graph_properties):
    graph = build(golden_document(name), name)
    assert graph_properties.uncovered_operations(golden_document(name), graph) == []


@pytest.mark.parametrize("name", GOLDEN_DOCUMENTS)
def test_every_edge_target_exists(name, golden_document, graph_properties):
    graph = build(golden_document(name), name)
    assert graph_properties.missing_edge_targets(golden_document(name), graph) == []


@pytest.mark.parametrize("name", GOLDEN_DOCUMENTS)
def test_no_diagnostic_has_severity_error(name, golden_document, graph_properties):
    graph = build(golden_document(name), name)
    assert graph_properties.error_diagnostics(graph) == []


@pytest.mark.parametrize("name", GOLDEN_DOCUMENTS)
def test_unit_without_descendant_units_is_sized_in_o200k_tokens_of_its_minified_subtree(
    name, golden_document, graph_properties
):
    graph = build(golden_document(name), name)
    document = golden_document(name)
    sized = [record for record in graph.units if record.type in UNITS_WITHOUT_DESCENDANTS]
    assert {record.id: record.size for record in sized} == {
        record.id: minified_token_count(
            node_at(document, graph_properties.pointer_of(record.id), graph_properties.unescape)
        )
        for record in sized
    }
