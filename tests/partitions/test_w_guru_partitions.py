"""Over every W-GURU document of the built corpus: the operation partition emits one segment per method and
path, every segment's pointer resolves (RFC 6901) in the original document, and the union of the segments
covers every operation; and each of the three graph partitions passes the product package's partition
strategy conformance suite (.spec/p1-retrieval-build.md, Behaviour 3 and 8; ticket criteria 1 and 9).

The corpus is read-only data, read for real through the shared corpus_root fixture. Each W-GURU document is a
YAML file directly under w-guru/, loaded by the loader and built with its workload directory as root and
named by its path under it, as tests/openapi builds the corpus; the graphs are built once for this module.
No other workload is read, so no W-BIG document's leaves are ever projected here.

A document's operations are read from the raw document, not from its graph: /paths/<path>/<method> for the
eight HTTP methods, path keys starting with x- and path items that are not objects skipped (ruling T8). The
union of the segments covers an operation when one of their hit pointers is the operation, lies inside it or
contains it. A test reports, per document name, only the documents with something wrong.
"""

from collections import Counter
from types import SimpleNamespace

import pytest
from build_once import build_once

from jsonrag.conformance import ConformanceError, check_partition
from jsonrag.openapi import OpenApiAdapter
from p1_retrieval.partitions import LeafPartition, OperationComponentPartition, OperationPartition, project_hits

# Reads every real W-GURU document, so it runs in the real-data tier only (--realdata).
pytestmark = pytest.mark.realdata


@pytest.fixture(scope="module")
def w_guru(corpus_root, build_loaded, tmp_path_factory):
    """Every W-GURU document, loaded and built by tests/conftest.py's build_loaded: its name, the parsed
    document and its unit graph. Built once for the session, not once per xdist worker."""
    workload = corpus_root / "w-guru"
    names = sorted(path.name for path in workload.glob("*.yaml"))
    if not names:
        pytest.fail(f"no W-GURU document under {workload}; these tests read them and fail without them")

    def build():
        loaded = [build_loaded(workload, name, OpenApiAdapter(root=workload)) for name in names]
        return [
            SimpleNamespace(name=name, document=built.document, graph=built.graph)
            for name, built in zip(names, loaded, strict=True)
        ]

    return build_once(tmp_path_factory, "partitions-w-guru-documents", build)


def violations(documents, check):
    """What check finds in each document, by name, for the documents where it finds anything."""
    found = {built.name: check(built) for built in documents}
    return {name: problems for name, problems in found.items() if problems}


def operation_hits(built):
    return project_hits(built.graph, OperationPartition().partition(built.graph))


def segment_differences(built, declared_operations):
    """The declared operations no segment names, and the segments that name anything but one declared
    operation, each as many times as it is missing or extra."""
    expected = Counter((f"{built.name}#{pointer}",) for pointer in declared_operations(built.document))
    emitted = Counter(tuple(segment.units) for segment in OperationPartition().partition(built.graph))
    return [
        *(("no segment", units) for units in sorted((expected - emitted).elements())),
        *(("extra segment", units) for units in sorted((emitted - expected).elements())),
    ]


def conformance_failure(strategy, graph):
    """The conformance suite's refusal of the strategy on the graph, as text; empty when it passes."""
    try:
        check_partition(strategy, graph)
    except ConformanceError as refusal:
        return [str(refusal)]
    return []


def test_operation_partition_emits_one_segment_per_method_and_path_of_every_w_guru_document(
    w_guru, declared_operations
):
    assert violations(w_guru, lambda built: segment_differences(built, declared_operations)) == {}


def test_operation_segment_hit_pointers_resolve_in_every_w_guru_document(w_guru, unresolved_pointers):
    assert violations(w_guru, lambda built: unresolved_pointers(operation_hits(built), built.document)) == {}


def test_operation_segment_hits_together_cover_every_operation_of_every_w_guru_document(
    w_guru, uncovered_operations, declared_operations
):
    assert (
        violations(
            w_guru,
            lambda built: uncovered_operations(operation_hits(built), declared_operations(built.document)),
        )
        == {}
    )


@pytest.mark.parametrize(
    "strategy",
    [
        pytest.param(OperationPartition, id="operation"),
        pytest.param(OperationComponentPartition, id="operation-component"),
        pytest.param(LeafPartition, id="leaf"),
    ],
)
def test_partition_conformance_suite_passes_on_every_w_guru_document(strategy, w_guru):
    assert violations(w_guru, lambda built: conformance_failure(strategy(), built.graph)) == {}
