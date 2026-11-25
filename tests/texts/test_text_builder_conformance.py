"""Every text builder variant passes the product package's text builder conformance suite, and building texts
leaves the unit graph's records as they were: the embedded text and the breadcrumb are composed at index
time and never stored in a unit record (.spec/p1-retrieval-build.md, Behaviour 4, 5 and 8; ticket criteria 9
and 10).

The variants are the twelve unit text builders, four embedded text levels by three breadcrumb levels, and
the three leaf text builders, one per breadcrumb level. The chunk text composition takes a hit, not a
segment, so it is outside the text builder contract; it is held to the unchanged-records criterion with the
builders. The levels are the ones p1_retrieval.texts exports. The segments are hand-built from the documents
of conftest.py: every operation and component schema unit for the operation and operation+component
partitions (only schemas become component segments, orchestrator ruling R22b), and leaves of every kind for
the leaf partition.
"""

import pytest
from pairing import paired

from jsonrag.conformance import check_text_builder
from jsonrag.contracts import Hit, Segment
from p1_retrieval.texts import BREADCRUMB_LEVELS, EMBEDDED_TEXT_LEVELS, LeafText, UnitText, compose_chunk_text

UNIT_BUILDERS = [
    pytest.param(level, breadcrumb, id=f"{level}-{breadcrumb}")
    for level in EMBEDDED_TEXT_LEVELS
    for breadcrumb in BREADCRUMB_LEVELS
]
BREADCRUMBS = [pytest.param(breadcrumb, id=breadcrumb) for breadcrumb in BREADCRUMB_LEVELS]

ALERTS_UNIT_SEGMENTS = [
    Segment(units=(unit_id,), leaf=None)
    for unit_id in (
        "alerts.json#/paths/~1alerts/get",
        "alerts.json#/paths/~1alerts/post",
        "alerts.json#/paths/~1alerts~1{id}/get",
        "alerts.json#/paths/~1alerts~1{id}/patch",
        "alerts.json#/paths/~1~0user~1files~1{path}/put",
        "alerts.json#/components/schemas/Alert",
        "alerts.json#/components/schemas/Level",
        "alerts.json#/components/schemas/Page",
    )
]

SWAGGER_UNIT_SEGMENTS = [
    Segment(units=(unit_id,), leaf=None)
    for unit_id in (
        "petstore-2.0.json#/paths/~1pets/get",
        "petstore-2.0.json#/definitions/Pet",
    )
]

# (holding unit, leaf pointer relative to that unit's root): inside an operation, deep in one, false and an
# empty array, a path-level parameter, a component, the spec card and the root, and a key needing an escape.
ALERTS_LEAVES = [
    ("alerts.json#/paths/~1alerts/get", "/summary"),
    ("alerts.json#/paths/~1alerts/get", "/parameters/0/name"),
    ("alerts.json#/paths/~1alerts~1{id}/patch", "/deprecated"),
    ("alerts.json#/paths/~1alerts~1{id}/patch", "/security"),
    ("alerts.json#/paths/~1alerts~1{id}", "/parameters/1/name"),
    ("alerts.json#/components/schemas/Alert", "/type"),
    ("alerts.json#", "/info/title"),
    ("alerts.json#", "/openapi"),
    ("alerts.json#", "/info/x-o'brien"),
]

ALERTS_CHUNKS = [
    Hit(document="alerts.json", pointers=("/paths/~1alerts/get/summary",), text="a chunk"),
    Hit(
        document="alerts.json",
        pointers=("/paths/~1alerts/post/summary", "/paths/~1alerts~1{id}/get/operationId"),
        text="a chunk",
    ),
    Hit(document="alerts.json", pointers=("/info", "/openapi"), text="a chunk"),
]


@pytest.mark.parametrize(
    ("level", "breadcrumb", "graph", "segments"),
    paired(
        UNIT_BUILDERS,
        [
            pytest.param("alerts_graph", ALERTS_UNIT_SEGMENTS, id="openapi-3-operations-and-components"),
            pytest.param("swagger_graph", SWAGGER_UNIT_SEGMENTS, id="swagger-2-operation-and-components"),
        ],
    ),
)
def test_unit_text_builder_passes_the_text_builder_conformance_suite(level, breadcrumb, graph, segments, request):
    assert check_text_builder(UnitText(level, breadcrumb), request.getfixturevalue(graph), segments) is None


@pytest.mark.parametrize("breadcrumb", BREADCRUMBS)
def test_leaf_text_builder_passes_the_text_builder_conformance_suite(breadcrumb, alerts_graph, leaf_segment):
    segments = [leaf_segment(holder, leaf) for holder, leaf in ALERTS_LEAVES]
    assert check_text_builder(LeafText(breadcrumb), alerts_graph, segments) is None


@pytest.mark.parametrize(("level", "breadcrumb"), UNIT_BUILDERS)
def test_unit_text_building_leaves_every_unit_record_unchanged(level, breadcrumb, alerts_graph):
    before = alerts_graph.model_dump(mode="json")
    builder = UnitText(level, breadcrumb)
    for segment in ALERTS_UNIT_SEGMENTS:
        builder.build(segment, alerts_graph)
    assert alerts_graph.model_dump(mode="json") == before


@pytest.mark.parametrize("breadcrumb", BREADCRUMBS)
def test_leaf_text_building_leaves_every_unit_record_unchanged(breadcrumb, alerts_graph, leaf_segment):
    before = alerts_graph.model_dump(mode="json")
    builder = LeafText(breadcrumb)
    for holder, leaf in ALERTS_LEAVES:
        builder.build(leaf_segment(holder, leaf), alerts_graph)
    assert alerts_graph.model_dump(mode="json") == before


@pytest.mark.parametrize("breadcrumb", BREADCRUMBS)
def test_chunk_text_composition_leaves_every_unit_record_unchanged(breadcrumb, alerts_graph):
    before = alerts_graph.model_dump(mode="json")
    for hit in ALERTS_CHUNKS:
        compose_chunk_text(hit, alerts_graph, breadcrumb)
    assert alerts_graph.model_dump(mode="json") == before
