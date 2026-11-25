"""The unit graph properties of requirement 30 (every leaf in exactly one unit, every pointer
resolves, every operation covered, every edge target exists, no error-level diagnostic), run over the
hand-written golden documents whose exact graphs test_openapi_golden.py pins, so a fault in a
property check shows against a known graph before the same checks run over the corpus
(.spec/p1-harness-core.md, requirement 30; ticket criterion 12). The checks live in conftest.py.

A unit without descendant units is sized in o200k_base tokens (tiktoken's encode_ordinary) of its
whole subtree as minified JSON, since it cuts nothing (requirement 5).
"""

import pytest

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


def build(document, uri):
    return OpenApiAdapter().build(document, uri, SHA)


@pytest.mark.parametrize("name", GOLDEN_DOCUMENTS)
def test_the_graph_properties_hold_for_the_golden_document(name, golden_document, graph_properties):
    document = golden_document(name)
    graph = build(document, name)
    sized = [record for record in graph.units if record.type in UNITS_WITHOUT_DESCENDANTS]
    assert {
        "leaves": graph_properties.leaves_not_in_exactly_one_unit(document, graph),
        "unresolved pointers": graph_properties.unresolved_pointers(document, graph),
        "uncovered operations": graph_properties.uncovered_operations(document, graph),
        "missing edge targets": graph_properties.missing_edge_targets(document, graph),
        "error diagnostics": graph_properties.error_diagnostics(graph),
        # A unit without descendant units cuts nothing, so its size is the o200k tokens of its whole subtree.
        "sizes": {record.id: record.size for record in sized},
    } == {
        "leaves": {"in no unit": [], "held twice or not a leaf": []},
        "unresolved pointers": [],
        "uncovered operations": [],
        "missing edge targets": [],
        "error diagnostics": [],
        "sizes": {
            record.id: graph_properties.minified_token_count(
                graph_properties.node_at(document, graph_properties.pointer_of(record.id))
            )
            for record in sized
        },
    }
