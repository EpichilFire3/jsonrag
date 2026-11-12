"""Corpus property tests over the built corpus, read-only (.spec/p1-harness-core.md, requirements 1, 8,
30 and 44; ticket criteria 5 and 12).

- Every W-GURU document's graph holds every leaf in exactly one unit, resolves every pointer, covers
  every operation, has every edge target, and carries no error-level diagnostic. One graph is built
  per document and kept only while that document's tests run.
- The W-REST Spotify document's `x-spotify-policy` reference to the absent ../policies.yaml yields no
  edge and no diagnostic, and every `$ref` in its x-spotify-policy content (that one and 30 local
  "#/components/x-spotify-policy/<name>" references) stays an opaque value, unresolved.
- The default byte, depth and unit-count caps are four times the largest value in W-BIG, measured here
  independently of the product: file bytes; nested containers with the root counted (the bundle's
  "Stripe's 26 nested containers"); and units counted by requirement 3's roles with reusable
  parameters and responses only (orchestrator ruling R12a; ledger ruling R21).

conftest.py collects this module only when the corpus is built (its VALIDATION.json exists) and
otherwise names the missing path in the run summary (requirement 44; orchestrator ruling R15).
"""

import json
from collections import Counter
from types import SimpleNamespace

import pytest

from jsonrag.loader import DEFAULT_CAPS, load
from jsonrag.openapi import OpenApiAdapter

METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
W_BIG = ("stripe_spec3.json", "github_api.github.com.json", "kubernetes_swagger.json")
REUSABLE_2_0 = ("definitions", "parameters", "responses")
REUSABLE_3_X = ("schemas", "parameters", "responses")


def build_loaded(path):
    source = load(path)
    return SimpleNamespace(
        document=source.document,
        graph=OpenApiAdapter().build(source.document, source.uri, source.sha256),
    )


def read_w_big(corpus_root, name):
    return json.loads((corpus_root / "w-big" / name).read_text(encoding="utf-8"))


def container_depth(node):
    """The most containers nested along one path, the node itself counted; 0 for a scalar."""
    if isinstance(node, dict):
        return 1 + max((container_depth(value) for value in node.values()), default=0)
    if isinstance(node, list):
        return 1 + max((container_depth(value) for value in node), default=0)
    return 0


def unit_count(document):
    """Units by requirement 3's roles: the spec card, every path item and operation, and every
    component schema (2.0 definitions), reusable parameter and reusable response."""
    path_items = [
        item for key, item in document.get("paths", {}).items() if isinstance(item, dict) and not key.startswith("x-")
    ]
    operations = sum(1 for item in path_items for key in item if key in METHODS)
    sections = (
        [document.get(name, {}) for name in REUSABLE_2_0]
        if "swagger" in document
        else [document.get("components", {}).get(name, {}) for name in REUSABLE_3_X]
    )
    return 1 + len(path_items) + operations + sum(len(section) for section in sections)


@pytest.fixture(scope="module")
def w_guru_built(w_guru_path):
    """One W-GURU document and its graph, shared by that document's property tests only."""
    return build_loaded(w_guru_path)


@pytest.fixture(scope="module")
def spotify_graph(corpus_root):
    return build_loaded(corpus_root / "w-rest" / "spotify_oas.json").graph


def test_built_corpus_holds_the_70_w_guru_documents(corpus_root):
    assert len(sorted((corpus_root / "w-guru").glob("*.yaml"))) == 70


def test_w_guru_graph_holds_every_leaf_in_exactly_one_unit(w_guru_built, graph_properties):
    assert graph_properties.leaves_not_in_exactly_one_unit(w_guru_built.document, w_guru_built.graph) == {
        "in no unit": [],
        "held twice or not a leaf": [],
    }


def test_w_guru_graph_pointers_resolve_in_the_original_document(w_guru_built, graph_properties):
    assert graph_properties.unresolved_pointers(w_guru_built.document, w_guru_built.graph) == []


def test_w_guru_graph_covers_every_operation(w_guru_built, graph_properties):
    assert graph_properties.uncovered_operations(w_guru_built.document, w_guru_built.graph) == []


def test_w_guru_graph_edge_targets_exist(w_guru_built, graph_properties):
    assert graph_properties.missing_edge_targets(w_guru_built.document, w_guru_built.graph) == []


def test_w_guru_graph_has_no_error_level_diagnostic(w_guru_built, graph_properties):
    assert graph_properties.error_diagnostics(w_guru_built.graph) == []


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


def test_default_byte_cap_is_four_times_the_largest_w_big_document(corpus_root):
    largest = max((corpus_root / "w-big" / name).stat().st_size for name in W_BIG)
    assert DEFAULT_CAPS.bytes == 4 * largest


def test_default_depth_cap_is_four_times_the_deepest_w_big_nesting(corpus_root):
    deepest = max(container_depth(read_w_big(corpus_root, name)) for name in W_BIG)
    assert DEFAULT_CAPS.depth == 4 * deepest


def test_default_unit_cap_is_four_times_the_largest_w_big_unit_count(corpus_root):
    largest = max(unit_count(read_w_big(corpus_root, name)) for name in W_BIG)
    assert DEFAULT_CAPS.units == 4 * largest
