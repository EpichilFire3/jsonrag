"""Over every operation of every W-GURU document of the built corpus: the pointers + minified render equals P1's
hit text for the same operation plus its method and path, pretty, minified and unquoted pass round-trip, and
each render carries all six serialisations (.spec/p2-assembly-card.md, Behaviour 1 and 5; technical
constraints on pointers + minified and on meeting the worst-case inputs before the recorded run; ticket #56
criteria 3 and 4).

The corpus is read-only data, read for real through the shared corpus_root fixture, each W-GURU document loaded
and built as tests/partitions/test_w_guru_partitions.py builds it. The operations are P1's operation segments,
one per method and path, so P1's hit for each is at hand; the method and path line is the operation unit's
display name. Every operation is rendered once, for the session (across the xdist workers), and a test reports, per
document name, only the documents with something wrong.
"""

from types import SimpleNamespace

import pytest
from build_once import build_once

from jsonrag.openapi import OpenApiAdapter
from p1_retrieval.partitions import OperationPartition, project_hits
from p2_assembly.operation import render_operation

# Renders every operation of every real W-GURU document, so it runs in the real-data tier only (--realdata).
pytestmark = pytest.mark.realdata

SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
LOSSLESS = ["pretty", "minified", "unquoted"]


def render_document(graph):
    """Each operation of the graph: its id, P1's hit text under its display name, and its renders."""
    segments = OperationPartition().partition(graph)
    display_names = {unit.id: unit.display_name for unit in graph.units}
    return [
        SimpleNamespace(
            id=segment.units[0],
            p1_text=f"{display_names[segment.units[0]]}\n{hit.text}",
            renders={
                serialisation: SimpleNamespace(text=render.text, is_round_trip=render.is_round_trip)
                for serialisation, render in render_operation(graph, segment.units[0]).items()
            },
        )
        for segment, hit in zip(segments, project_hits(graph, segments), strict=True)
    ]


@pytest.fixture(scope="module")
def w_guru_renders(corpus_root, build_loaded, tmp_path_factory):
    """Every W-GURU document, by name, with every operation it declares rendered, each render reduced to the text and
    the round-trip flag the tests read so that it pickles; made once across the xdist workers."""
    workload = corpus_root / "w-guru"
    names = sorted(path.name for path in workload.glob("*.yaml"))
    if not names:
        pytest.fail(f"no W-GURU document under {workload}; these tests read them and fail without them")
    return build_once(
        tmp_path_factory,
        "p2-w-guru-renders",
        lambda: {
            name: render_document(build_loaded(workload, name, OpenApiAdapter(root=workload)).graph) for name in names
        },
    )


def violations(documents, check):
    """What check finds in each document's operations, by name, for the documents where it finds anything."""
    found = {name: check(operations) for name, operations in documents.items()}
    return {name: problems for name, problems in found.items() if problems}


def test_pointers_minified_render_is_the_p1_hit_text_for_every_w_guru_operation(w_guru_renders):
    assert (
        violations(
            w_guru_renders,
            lambda operations: [
                operation.id for operation in operations if operation.renders["minified"].text != operation.p1_text
            ],
        )
        == {}
    )


def test_lossless_renders_pass_round_trip_for_every_w_guru_operation(w_guru_renders):
    assert (
        violations(
            w_guru_renders,
            lambda operations: [
                (operation.id, serialisation)
                for operation in operations
                for serialisation in LOSSLESS
                if operation.renders[serialisation].is_round_trip is not True
            ],
        )
        == {}
    )


def test_every_w_guru_render_carries_the_six_serialisations(w_guru_renders):
    assert (
        violations(
            w_guru_renders,
            lambda operations: [operation.id for operation in operations if sorted(operation.renders) != SIX],
        )
        == {}
    )
