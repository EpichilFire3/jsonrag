"""The operation+component partition expands component hits: when the ranked list reaches a component
segment, the operations referencing that component enter the result list in its place, ordered by their own
score and skipping operations already listed, taking rank slots up to k, and their tokens count as injected
tokens (.spec/p1-retrieval-build.md, Behaviour 3; ticket criteria 4, 5 and 6; orchestrator rulings R3 and
R22d).

Only operations inside the candidate set (the query's scope, less what its filters exclude) enter; those the
ranking does not score follow the scored ones in document order; a component never yields a result of its
own, whether or not any operation references it. An operation already listed takes no second slot when its
own rank comes (ruling T4). The result list is positions into the segments, read back here as each listed
segment's units.

The expansion document has three operations referencing Pet (a, b and c), one referencing nothing (e), and
a component no operation references (Orphan). Ranked a .9, Pet .8, c .7, e .6, b .5: a takes rank 1; Pet at
rank 2 brings in c (.7) then b (.5), a being listed already; Pet takes no slot; e follows at rank 4; c and b
are listed when their own ranks come. So the list is a, c, b, e, cut at k.

Injected tokens are counted over each listed segment's hit text, an operation's subtree as minified JSON
with its $refs left as pointers (R22a, project_hits). The expansion document is ASCII with its keys sorted at
every level and no inherited values, so each operation's text is the literal below whatever the minifier's
key order (ruling T13).
"""

import pytest

from jsonrag.provisional import Ranked
from p1_retrieval.partitions import OperationComponentPartition, expand_components, find_referrers, project_hits

INFO = {"title": "Expansion", "version": "1.0.0"}
PET = "#/components/schemas/Pet"
OBJECT = {"type": "object", "properties": {"name": {"type": "string"}}}


def returning(reference, operation_id, description="OK"):
    """An operation whose one response's JSON schema is the given reference, keys sorted at every level."""
    return {
        "operationId": operation_id,
        "responses": {
            "200": {"content": {"application/json": {"schema": {"$ref": reference}}}, "description": description},
        },
    }


EXPANSION = {
    "components": {"schemas": {"Orphan": {"type": "string"}, "Pet": {"title": "Pet", "type": "object"}}},
    "info": INFO,
    "openapi": "3.0.3",
    "paths": {
        "/a": {"get": returning(PET, "getA", "A")},
        "/b": {"get": returning(PET, "getB", "B")},
        "/c": {"get": returning(PET, "getC", "C")},
        "/e": {"get": {"operationId": "getE", "responses": {"200": {"description": "E"}}}},
    },
}
GET_A = "expansion.json#/paths/~1a/get"
GET_B = "expansion.json#/paths/~1b/get"
GET_C = "expansion.json#/paths/~1c/get"
GET_E = "expansion.json#/paths/~1e/get"
PET_SCHEMA = "expansion.json#/components/schemas/Pet"
ORPHAN_SCHEMA = "expansion.json#/components/schemas/Orphan"
RANKING = [(GET_A, 0.9), (PET_SCHEMA, 0.8), (GET_C, 0.7), (GET_E, 0.6), (GET_B, 0.5)]

TEXT_A = '{"operationId":"getA","responses":{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/Pet"}}},"description":"A"}}}'
TEXT_B = '{"operationId":"getB","responses":{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/Pet"}}},"description":"B"}}}'
TEXT_C = '{"operationId":"getC","responses":{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/Pet"}}},"description":"C"}}}'
TEXT_E = '{"operationId":"getE","responses":{"200":{"description":"E"}}}'

# Pet is referenced by a and b, Owner by b and c.
SHARED = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {
        "/a": {"get": returning(PET, "getA")},
        "/b": {
            "get": {
                "operationId": "getB",
                "responses": {
                    "200": {"content": {"application/json": {"schema": {"$ref": PET}}}, "description": "OK"},
                    "404": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Owner"}}},
                        "description": "No owner",
                    },
                },
            },
        },
        "/c": {"get": returning("#/components/schemas/Owner", "getC")},
    },
    "components": {"schemas": {"Pet": OBJECT, "Owner": OBJECT}},
}

# /wrapped/get references Wrapper only, and Wrapper references Pet.
TRANSITIVE = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {
        "/direct": {"get": returning(PET, "getDirect")},
        "/wrapped": {"get": returning("#/components/schemas/Wrapper", "getWrapped")},
    },
    "components": {
        "schemas": {"Wrapper": {"type": "object", "properties": {"pet": {"$ref": PET}}}, "Pet": OBJECT},
    },
}

SCOPE = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {"/inside": {"get": returning(PET, "getInside")}, "/outside": {"get": returning(PET, "getOutside")}},
    "components": {"schemas": {"Pet": OBJECT}},
}

# Document order is neither the order of the ids nor the order of the methods: zebras before apples, and
# post before get within /zebras.
DOCUMENT_ORDER = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {
        "/zebras": {"post": returning(PET, "createZebra"), "get": returning(PET, "listZebras")},
        "/apples": {"get": returning(PET, "listApples")},
        "/kiwis": {"get": returning(PET, "listKiwis")},
    },
    "components": {"schemas": {"Pet": OBJECT}},
}


def positions(segments):
    """Each unit's segment position."""
    return {unit: position for position, segment in enumerate(segments) for unit in segment.units}


def ranked_by(segments, scores):
    """A ranking of the segments holding the given units, in the order given, with the given scores."""
    at = positions(segments)
    return [Ranked(position=at[unit], score=score) for unit, score in scores]


def every_position(segments):
    return set(range(len(segments)))


def listed_units(segments, listed):
    return [tuple(segments[position].units) for position in listed]


def test_operations_referencing_a_component_at_rank_2_follow_at_ranks_2_and_3_in_the_order_of_their_own_scores(
    build_graph,
):
    graph = build_graph(EXPANSION, "expansion.json")
    segments = OperationComponentPartition().partition(graph)
    listed = expand_components(
        ranked_by(segments, RANKING), segments, find_referrers(graph), candidates=every_position(segments), k=3
    )
    assert listed_units(segments, listed) == [(GET_A,), (GET_C,), (GET_B,)]


@pytest.mark.parametrize(
    ("k", "units"),
    [
        pytest.param(0, [], id="k-0-no-slot"),
        pytest.param(1, [(GET_A,)], id="k-1-only-the-operation-above-the-component"),
        pytest.param(2, [(GET_A,), (GET_C,)], id="k-2-room-for-one-referrer"),
        pytest.param(3, [(GET_A,), (GET_C,), (GET_B,)], id="k-3-room-for-both-referrers"),
        pytest.param(4, [(GET_A,), (GET_C,), (GET_B,), (GET_E,)], id="k-4-next-unlisted-operation-follows"),
        pytest.param(10, [(GET_A,), (GET_C,), (GET_B,), (GET_E,)], id="k-10-more-slots-than-operations"),
    ],
)
def test_expansion_takes_rank_slots_up_to_k(k, units, build_graph):
    graph = build_graph(EXPANSION, "expansion.json")
    segments = OperationComponentPartition().partition(graph)
    listed = expand_components(
        ranked_by(segments, RANKING), segments, find_referrers(graph), candidates=every_position(segments), k=k
    )
    assert listed_units(segments, listed) == units


def test_component_without_referrers_yields_no_result_of_its_own(build_graph):
    graph = build_graph(EXPANSION, "expansion.json")
    segments = OperationComponentPartition().partition(graph)
    ranked = ranked_by(segments, [(ORPHAN_SCHEMA, 0.9), (GET_E, 0.4)])
    listed = expand_components(ranked, segments, find_referrers(graph), candidates=every_position(segments), k=10)
    assert listed_units(segments, listed) == [(GET_E,)]


def test_empty_ranking_yields_an_empty_result_list(build_graph):
    graph = build_graph(EXPANSION, "expansion.json")
    segments = OperationComponentPartition().partition(graph)
    listed = expand_components([], segments, find_referrers(graph), candidates=every_position(segments), k=10)
    assert listed == []


def test_expansion_skips_an_operation_another_component_already_brought_in(build_graph):
    # Pet (rank 1) brings in b (.6) then a (.5); Owner (rank 2) brings in c (.4), b being listed already.
    graph = build_graph(SHARED, "shared.json")
    segments = OperationComponentPartition().partition(graph)
    ranked = ranked_by(
        segments,
        [
            ("shared.json#/components/schemas/Pet", 0.9),
            ("shared.json#/components/schemas/Owner", 0.8),
            ("shared.json#/paths/~1b/get", 0.6),
            ("shared.json#/paths/~1a/get", 0.5),
            ("shared.json#/paths/~1c/get", 0.4),
        ],
    )
    listed = expand_components(ranked, segments, find_referrers(graph), candidates=every_position(segments), k=10)
    assert listed_units(segments, listed) == [
        ("shared.json#/paths/~1b/get",),
        ("shared.json#/paths/~1a/get",),
        ("shared.json#/paths/~1c/get",),
    ]


def test_operation_reaching_the_component_only_through_another_component_enters(build_graph):
    # /direct/get is scored, /wrapped/get is not, so it follows.
    graph = build_graph(TRANSITIVE, "transitive.json")
    segments = OperationComponentPartition().partition(graph)
    ranked = ranked_by(
        segments, [("transitive.json#/components/schemas/Pet", 0.9), ("transitive.json#/paths/~1direct/get", 0.3)]
    )
    listed = expand_components(ranked, segments, find_referrers(graph), candidates=every_position(segments), k=10)
    assert listed_units(segments, listed) == [
        ("transitive.json#/paths/~1direct/get",),
        ("transitive.json#/paths/~1wrapped/get",),
    ]


def test_operation_outside_the_candidate_set_does_not_enter(build_graph):
    graph = build_graph(SCOPE, "scope.json")
    segments = OperationComponentPartition().partition(graph)
    candidates = every_position(segments) - {positions(segments)["scope.json#/paths/~1outside/get"]}
    ranked = ranked_by(
        segments, [("scope.json#/components/schemas/Pet", 0.9), ("scope.json#/paths/~1inside/get", 0.3)]
    )
    listed = expand_components(ranked, segments, find_referrers(graph), candidates=candidates, k=10)
    assert listed_units(segments, listed) == [("scope.json#/paths/~1inside/get",)]


def test_operations_without_a_score_follow_in_document_order(build_graph):
    graph = build_graph(DOCUMENT_ORDER, "order.json")
    segments = OperationComponentPartition().partition(graph)
    ranked = ranked_by(
        segments, [("order.json#/components/schemas/Pet", 0.9), ("order.json#/paths/~1kiwis/get", 0.2)]
    )
    listed = expand_components(ranked, segments, find_referrers(graph), candidates=every_position(segments), k=10)
    assert listed_units(segments, listed) == [
        ("order.json#/paths/~1kiwis/get",),
        ("order.json#/paths/~1zebras/post",),
        ("order.json#/paths/~1zebras/get",),
        ("order.json#/paths/~1apples/get",),
    ]


def test_injected_text_at_k_10_holds_every_operation_that_entered_through_expansion(build_graph):
    graph = build_graph(EXPANSION, "expansion.json")
    segments = OperationComponentPartition().partition(graph)
    listed = expand_components(
        ranked_by(segments, RANKING), segments, find_referrers(graph), candidates=every_position(segments), k=10
    )
    hits = project_hits(graph, segments)
    assert sorted(hits[position].text for position in listed) == sorted([TEXT_A, TEXT_B, TEXT_C, TEXT_E])
