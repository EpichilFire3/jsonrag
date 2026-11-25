"""The text builders on W-GURU, the workload the grid runs them on: each of the twelve unit text builders
passes the product package's text builder conformance suite on every operation and component schema segment of
every W-GURU document, and each of the three leaf text builders on every leaf segment of the Conjur
document (.spec/p1-retrieval-build.md, Behaviour 8 and data flow step 3; ticket criterion 10).

The built corpus is read-only data, read for real through the shared corpus_root fixture, in the real-data tier: a
test here runs only with --realdata and fails without the corpus. Each W-GURU document is loaded with the W-GURU directory as root and named by its file name, as
the OpenAPI corpus tests load it, and its unit graph is built once for this module. A leaf segment is made for every value
a unit holds, its filterable, text and other values, each keyed by its path relative to the unit's root,
which is what a leaf segment's leaf is (the Segment contract).
"""

import pytest
from build_once import build_once

from jsonrag.conformance import ConformanceError, check_text_builder
from jsonrag.contracts import Segment
from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from p1_retrieval.texts import BREADCRUMB_LEVELS, EMBEDDED_TEXT_LEVELS, LeafText, UnitText

CONJUR = "conjur.local__5.3.0__openapi.yaml"
SEGMENT_UNIT_TYPES = frozenset({"operation", "schema"})

UNIT_BUILDERS = [
    pytest.param(level, breadcrumb, id=f"{level}-{breadcrumb}")
    for level in EMBEDDED_TEXT_LEVELS
    for breadcrumb in BREADCRUMB_LEVELS
]
BREADCRUMBS = [pytest.param(breadcrumb, id=breadcrumb) for breadcrumb in BREADCRUMB_LEVELS]

# Reads every real W-GURU document, so it runs in the real-data tier only (--realdata).
pytestmark = pytest.mark.realdata


def build_w_guru_graph(w_guru, name):
    """The unit graph of one W-GURU document, loaded with the W-GURU directory as root."""
    source = load(w_guru, name)
    return OpenApiAdapter(root=w_guru).build(source.document, source.uri, source.sha256)


@pytest.fixture(scope="module")
def w_guru_graphs(corpus_root, tmp_path_factory):
    """Every W-GURU document's unit graph, by file name. Built once for the session, not once per xdist
    worker: the build is about 100 s."""
    w_guru = corpus_root / "w-guru"
    return build_once(
        tmp_path_factory,
        "texts-w-guru-graphs",
        lambda: {path.name: build_w_guru_graph(w_guru, path.name) for path in sorted(w_guru.glob("*.yaml"))},
    )


def unit_segments(graph):
    """One segment per operation and component schema unit of the graph (only schemas become component
    segments, orchestrator ruling R22b)."""
    return [Segment(units=(unit.id,), leaf=None) for unit in graph.units if unit.type in SEGMENT_UNIT_TYPES]


def held_leaf_segments(graph, leaf_segment):
    """One leaf segment per value a unit of the graph holds, at the value's path relative to the unit's
    root."""
    return [
        leaf_segment(unit.id, path) for unit in graph.units for path in (*unit.filterable, *unit.text, *unit.other)
    ]


def nonconforming(builder, documents):
    """The (document, message) pairs on which the builder fails the conformance suite, for each
    (document, graph, segments) given."""
    failures = []
    for name, graph, segments in documents:
        try:
            check_text_builder(builder, graph, segments)
        except ConformanceError as error:
            failures.append((name, str(error)))
    return failures


@pytest.mark.parametrize(("level", "breadcrumb"), UNIT_BUILDERS)
def test_unit_text_builder_passes_conformance_on_every_w_guru_document(level, breadcrumb, w_guru_graphs):
    documents = [(name, graph, unit_segments(graph)) for name, graph in w_guru_graphs.items()]
    assert (documents != [], nonconforming(UnitText(level, breadcrumb), documents)) == (True, [])


@pytest.mark.parametrize("breadcrumb", BREADCRUMBS)
def test_leaf_text_builder_passes_conformance_on_the_conjur_document(breadcrumb, w_guru_graphs, leaf_segment):
    graph = w_guru_graphs[CONJUR]
    documents = [(CONJUR, graph, held_leaf_segments(graph, leaf_segment))]
    assert nonconforming(LeafText(breadcrumb), documents) == []
