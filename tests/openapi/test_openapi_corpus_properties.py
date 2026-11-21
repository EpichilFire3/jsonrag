"""Corpus property tests over the built corpus, read-only (.spec/p1-harness-core.md, requirements 1, 8,
30 and 44; ticket criteria 5 and 12).

- Every OpenAPI document of the built corpus (W-GURU, W-REST, W-BIG and every W-SOC service file, 350
  documents) builds a graph that holds every leaf in exactly one unit, resolves every pointer, covers
  every operation, has every edge target, and carries no error-level diagnostic. Each document is
  loaded and built with its workload directory as root and named by its path under it; one graph is
  built per document and kept only while that document's tests run.
- The W-REST Spotify document: every `$ref` in its x-spotify-policy content (the reference to the
  absent ../policies.yaml and 30 local "#/components/x-spotify-policy/<name>" references) stays an
  opaque value and yields no edge and no diagnostic.
- The W-GURU SignalR document's schemas that declare a property named "properties" holding a `$ref`
  give three resolved ref edges from "/properties/properties/$ref", among them Operation ->
  OperationProperties.
- The default byte, depth and unit-count caps are four times the largest value in W-BIG, measured here
  independently of the product: file bytes; containers nested along one path, the root counted; and
  units counted by requirement 3's roles, with only reusable parameters and responses as units.

The module is collected only when the corpus is built; otherwise the run's summary names the missing
file and this module (requirement 44).
"""

import json
from collections import Counter

import pytest

from jsonrag.loader import DEFAULT_CAPS
from jsonrag.openapi import OpenApiAdapter

pytestmark = pytest.mark.slow

REUSABLE_2_0 = ("definitions", "parameters", "responses")
REUSABLE_3_X = ("schemas", "parameters", "responses")


def container_depth(node):
    """The most containers nested along one path, the node itself counted; 0 for a scalar."""
    if isinstance(node, dict):
        return 1 + max((container_depth(value) for value in node.values()), default=0)
    if isinstance(node, list):
        return 1 + max((container_depth(value) for value in node), default=0)
    return 0


def unit_count(document, methods):
    """Units by requirement 3's roles: the spec card, every path item and operation, and every
    component schema (2.0 definitions), reusable parameter and reusable response."""
    path_items = [
        item for key, item in document.get("paths", {}).items() if isinstance(item, dict) and not key.startswith("x-")
    ]
    operations = sum(1 for item in path_items for key in item if key in methods)
    sections = (
        [document.get(name, {}) for name in REUSABLE_2_0]
        if "swagger" in document
        else [document.get("components", {}).get(name, {}) for name in REUSABLE_3_X]
    )
    return 1 + len(path_items) + operations + sum(len(section) for section in sections)


def w_big_paths(corpus_root, corpus_documents):
    return [corpus_root / workload / document for workload, document in corpus_documents if workload == "w-big"]


@pytest.fixture(scope="module")
def w_big_documents(corpus_root, corpus_documents):
    """The three W-BIG documents parsed once for the module's depth and unit-count caps tests, read-only."""
    return [json.loads(path.read_text(encoding="utf-8")) for path in w_big_paths(corpus_root, corpus_documents)]


@pytest.fixture(scope="module")
def corpus_built(corpus_document, corpus_root, build_loaded):
    """One corpus document and its graph, shared by that document's property tests only."""
    workload, document = corpus_document
    return build_loaded(corpus_root / workload, document, OpenApiAdapter(root=corpus_root / workload))


@pytest.fixture(scope="module")
def spotify_graph(corpus_root, build_loaded):
    w_rest = corpus_root / "w-rest"
    return build_loaded(w_rest, "spotify_oas.json", OpenApiAdapter(root=w_rest)).graph


def test_built_corpus_lists_its_350_openapi_documents(corpus_documents):
    assert Counter(workload for workload, _ in corpus_documents) == Counter(
        {"w-guru": 70, "w-rest": 2, "w-big": 3, "w-soc": 275}
    )


def test_corpus_graph_holds_every_property(corpus_built, graph_properties):
    """One test per document, not one per property: the five checks share the document's one load and
    build, and a failure names each property it breaks."""
    document, graph = corpus_built.document, corpus_built.graph
    assert {
        "every leaf in exactly one unit": graph_properties.leaves_not_in_exactly_one_unit(document, graph),
        "pointers resolve in the original document": graph_properties.unresolved_pointers(document, graph),
        "covers every operation": graph_properties.uncovered_operations(document, graph),
        "edge targets exist": graph_properties.missing_edge_targets(document, graph),
        "no error-level diagnostic": graph_properties.error_diagnostics(graph),
    } == {
        "every leaf in exactly one unit": {"in no unit": [], "held twice or not a leaf": []},
        "pointers resolve in the original document": [],
        "covers every operation": [],
        "edge targets exist": [],
        "no error-level diagnostic": [],
    }


def test_spotify_policy_reference_yields_no_edge(spotify_graph):
    assert [
        (edge.source, edge.reference)
        for record in spotify_graph.units
        for edge in record.edges
        if "policies.yaml" in (edge.reference or "")
    ] == []


def test_spotify_policy_reference_yields_no_diagnostic(spotify_graph):
    assert [
        (diagnostic.code, diagnostic.pointer)
        for diagnostic in spotify_graph.diagnostics
        if "x-spotify-policy" in diagnostic.pointer or "policies.yaml" in diagnostic.message
    ] == []


def policy_reference_kind(value):
    """A reference held under x-spotify-policy, with the policy name of a local one blanked."""
    local = "#/components/x-spotify-policy/"
    return local + "<name>" if value.startswith(local) else value


def test_every_spotify_policy_reference_is_kept_as_an_opaque_value(spotify_graph):
    kinds = Counter(
        policy_reference_kind(value)
        for record in spotify_graph.units
        for path, value in record.other.items()
        if "x-spotify-policy" in path and path.endswith("/$ref")
    )
    resolved = [
        (edge.source, edge.reference)
        for record in spotify_graph.units
        for edge in record.edges
        if "x-spotify-policy" in (edge.path or "")
    ]
    diagnosed = [
        (diagnostic.code, diagnostic.pointer)
        for diagnostic in spotify_graph.diagnostics
        if "x-spotify-policy" in diagnostic.pointer
    ]
    assert (kinds, resolved, diagnosed) == (
        Counter({"../policies.yaml": 1, "#/components/x-spotify-policy/<name>": 30}),
        [],
        [],
    )


SIGNALR = "azure.com__signalr__2018-10-01__swagger.yaml"


def test_signalr_properties_named_properties_give_resolved_ref_edges(corpus_root, build_loaded):
    w_guru = corpus_root / "w-guru"
    graph = build_loaded(w_guru, SIGNALR, OpenApiAdapter(root=w_guru)).graph
    edges = [
        (edge.source, edge.target)
        for record in graph.units
        for edge in record.edges
        if edge.type == "ref" and edge.path == "/properties/properties/$ref"
    ]
    known = (SIGNALR + "#/definitions/Operation", SIGNALR + "#/definitions/OperationProperties")
    assert (len(edges), [source for source, target in edges if target is None], known in edges) == (3, [], True)


def test_default_byte_cap_is_four_times_the_largest_w_big_document(corpus_root, corpus_documents):
    largest = max(path.stat().st_size for path in w_big_paths(corpus_root, corpus_documents))
    assert DEFAULT_CAPS.bytes == 4 * largest


def test_default_depth_cap_is_four_times_the_deepest_w_big_nesting(w_big_documents):
    deepest = max(container_depth(document) for document in w_big_documents)
    assert DEFAULT_CAPS.depth == 4 * deepest


def test_default_unit_cap_is_four_times_the_largest_w_big_unit_count(w_big_documents, graph_properties):
    largest = max(unit_count(document, graph_properties.methods) for document in w_big_documents)
    assert DEFAULT_CAPS.units == 4 * largest
