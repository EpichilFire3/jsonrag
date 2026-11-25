"""Corpus property tests over the built corpus, read-only, in the real-data tier (.spec/p1-harness-core.md, requirements 1,
8 and 30; ticket criteria 5 and 12). They run only with --realdata.

Every OpenAPI document of the built corpus (W-GURU, W-REST, W-BIG and every W-SOC service file, 350 documents at the time of
writing) builds a graph that holds every leaf in exactly one unit, resolves every pointer, covers every operation, has every
edge target, and carries no error-level diagnostic. Each document is loaded and built with its workload directory as root and
named by its path under it; one graph is built per document and kept only while that document's test runs. This is the one
check that real documents show what hand-written ones do not: the golden documents of test_openapi_golden.py cover the same
property functions, and the YAML integer keys, unquoted dates and keyless parameters real documents once showed are hand
cases of test_openapi_loading.py and test_openapi_units.py.

What the census of the corpus is (70, 2, 3 and 275 documents), the Spotify policy references and SignalR's
properties-named-properties edges that real documents hold, and the default caps being four times the largest W-BIG value are
data facts that eval/corpus/SHA256SUMS, eval/corpus/verify.py and the recorded run hold, not code behaviour, and are not
checked here.

The module is collected only when the corpus is built; otherwise the run's summary names the missing
file and this module (requirement 44).
"""

import pytest

from jsonrag.openapi import OpenApiAdapter

pytestmark = pytest.mark.realdata


@pytest.fixture(scope="module")
def corpus_built(corpus_document, corpus_root, build_loaded):
    """One corpus document and its graph, shared by that document's property test only."""
    workload, document = corpus_document
    return build_loaded(corpus_root / workload, document, OpenApiAdapter(root=corpus_root / workload))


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
