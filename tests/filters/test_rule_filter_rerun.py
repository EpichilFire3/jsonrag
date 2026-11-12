"""When the extracted filter leaves zero candidates, the query is rerun over every candidate without it
and its record flags the rerun (.spec/p1-retrieval-build.md, Behaviour 7 and Failure 16; ticket
criterion 7). The record still says what was extracted, so the runner can count the query toward the
filter false-negative rate as the card defines it (ticket, What to build).

Three scopes over the pets document (conftest.py) leave zero candidates, none of them holding a
candidate that attributes to no operation:

- operation segments only, and a query naming DELETE and the tag store: both are held in the document
  and no operation is both, and a candidate must meet every constraint
  (p1_retrieval.constraints.admits);
- the segments of every operation except DELETE /pets/{petId}, and a query naming DELETE: extraction
  reads the scope's documents, so DELETE is extracted, and no candidate attributes to the one DELETE
  operation;
- one window-512 chunk attributing to DELETE /pets/{petId} (tag pets) and GET /store/orders (tag store),
  and the query naming DELETE and store: a chunk passes when one of its operations passes the whole
  filter (orchestrator ruling R2), and neither does.

Orchestrator ruling R20a: zero counts only the candidates the filter judges, those attributing to an
operation, so the full segment scope, which holds three candidates attributing to none, still reruns
when no judged candidate passes.
"""

import pytest

DELETE_FROM_THE_STORE = "DELETE an order from the store"

OPERATION_SEGMENTS = (
    ("/paths/~1pets/get",),
    ("/paths/~1pets/post",),
    ("/paths/~1pets~1{petId}/get", "/paths/~1pets~1{petId}/parameters"),
    ("/paths/~1pets~1{petId}/delete", "/paths/~1pets~1{petId}/parameters"),
    ("/paths/~1store~1orders/get", "/paths/~1store~1orders/parameters"),
    ("/paths/~1store~1orders/post", "/paths/~1store~1orders/parameters"),
)

SEGMENTS_BUT_DELETE = (
    ("/paths/~1pets/get",),
    ("/paths/~1pets/post",),
    ("/paths/~1pets~1{petId}/get", "/paths/~1pets~1{petId}/parameters"),
    ("/paths/~1store~1orders/get", "/paths/~1store~1orders/parameters"),
    ("/paths/~1store~1orders/post", "/paths/~1store~1orders/parameters"),
)

DELETE_AND_STORE_WINDOW = (
    (
        "/paths/~1pets~1{petId}/delete/responses",
        "/paths/~1store~1orders/parameters",
        "/paths/~1store~1orders/get/operationId",
    ),
)

ZERO_CANDIDATE_SCOPES = [
    pytest.param(
        OPERATION_SEGMENTS,
        DELETE_FROM_THE_STORE,
        [0, 1, 2, 3, 4, 5],
        ["delete", "store"],
        id="method-and-tag-no-operation-holds-together",
    ),
    pytest.param(
        SEGMENTS_BUT_DELETE,
        "remove it with DELETE",
        [0, 1, 2, 3, 4],
        ["delete"],
        id="method-of-an-operation-no-candidate-covers",
    ),
    pytest.param(
        DELETE_AND_STORE_WINDOW,
        DELETE_FROM_THE_STORE,
        [0],
        ["delete", "store"],
        id="window-whose-operations-each-meet-one-constraint",
    ),
]


@pytest.mark.parametrize(("pointer_sets", "query", "every", "extracted"), ZERO_CANDIDATE_SCOPES)
def test_filter_leaving_zero_candidates_reruns_the_query_over_every_candidate(
    pets_filter, pointer_sets, query, every, extracted
):
    assert sorted(pets_filter(pointer_sets).select(query).candidates) == every


@pytest.mark.parametrize(("pointer_sets", "query", "every", "extracted"), ZERO_CANDIDATE_SCOPES)
def test_filter_leaving_zero_candidates_flags_the_rerun(pets_filter, pointer_sets, query, every, extracted):
    assert pets_filter(pointer_sets).select(query).is_rerun is True


@pytest.mark.parametrize(("pointer_sets", "query", "every", "extracted"), ZERO_CANDIDATE_SCOPES)
def test_rerun_record_still_says_what_was_extracted(
    pets_filter, extracted_values, pointer_sets, query, every, extracted
):
    assert extracted_values(pets_filter(pointer_sets).select(query)) == extracted


@pytest.mark.parametrize(
    "query",
    [
        pytest.param("which operations answer a DELETE request", id="method"),
        pytest.param("anything about the store", id="tag"),
        pytest.param("which ones are sold", id="enum"),
        pytest.param("what lives under /store/orders", id="path"),
    ],
)
def test_filter_leaving_candidates_flags_no_rerun(segment_filter, query):
    assert segment_filter.select(query).is_rerun is False


def test_candidate_attributing_to_no_operation_does_not_stop_the_rerun(segment_filter):
    assert segment_filter.select(DELETE_FROM_THE_STORE).is_rerun is True


def test_rerun_beside_unjudged_candidates_ranks_every_candidate(segment_filter):
    assert sorted(segment_filter.select(DELETE_FROM_THE_STORE).candidates) == [0, 1, 2, 3, 4, 5, 6, 7, 8]
