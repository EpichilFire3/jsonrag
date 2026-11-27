"""The agent task sets drawn from a corpus (.epf3/spec/p3-agent-card.md, requirements 4, 15 and 16, Addendum 4 item 73;
ticket #100 criteria 2 to 6).

A query is eligible as an agent task when it is not one of phase 0's 40 or P2's 116, every one of its gold operations
has a required non-path parameter or a request body, its kind is not field, and every gold operation has a sendable
render (an operation whose unexpanded render is over 131,072 o200k_base tokens makes its task ineligible). There is no
other token limit on the gold operation. A recorded seed draws the eligible tasks, before any LLM call, into two disjoint
sets: screen, 75 W-GURU and 75 W-BIG, and converge, 100 W-GURU and 100 W-BIG. No W-REST set is drawn. A workload with
fewer eligible tasks than its sets need is an error: the sets are not drawn short.

The draw runs over the hand task corpus (tests/p3_agent/conftest.py), which holds exactly 175 eligible queries in W-GURU
and in W-BIG, so every eligible query lands in a set and every ineligible one is in none. Each row of a set records the
task's id, workload, style and operation count. The shortfall cases draw from corpora of fillers only, one workload 174.
"""

from collections import Counter

import pytest

from p3_agent.task_sets import draw

SET_NAMES = ("screen", "converge")


def list_rows(drawn):
    """Every row of both drawn sets, screen first."""
    return [row for name in SET_NAMES for row in drawn["sets"][name]]


def list_set_ids(drawn):
    """The ids of each drawn set, in the set's order, by set name."""
    return {name: [row["id"] for row in drawn["sets"][name]] for name in SET_NAMES}


@pytest.fixture(scope="module")
def drawn(task_corpus):
    """The sets drawn from the hand task corpus."""
    return draw(task_corpus.root)


def test_draw_makes_only_the_screen_and_converge_sets(drawn):
    assert sorted(drawn["sets"]) == ["converge", "screen"]


def test_draw_fills_each_set_with_its_count_per_workload(drawn):
    counts = Counter((name, row["workload"]) for name in SET_NAMES for row in drawn["sets"][name])
    assert counts == {
        ("screen", "w-guru"): 75,
        ("screen", "w-big"): 75,
        ("converge", "w-guru"): 100,
        ("converge", "w-big"): 100,
    }


def test_draw_puts_no_task_in_both_screen_and_converge(drawn):
    ids = list_set_ids(drawn)
    assert set(ids["screen"]) & set(ids["converge"]) == set()


def test_draw_takes_every_eligible_query_once_when_a_workload_has_exactly_as_many_as_the_sets_need(drawn):
    ids = [row["id"] for row in list_rows(drawn)]
    assert (len(ids), len(set(ids))) == (350, 350)


def test_draw_records_the_eligible_count_of_each_workload(drawn):
    assert drawn["eligible"] == {"w-guru": 175, "w-big": 175}


@pytest.mark.parametrize(
    "earlier_phase",
    [pytest.param("phase_0_id", id="phase-0"), pytest.param("p2_id", id="p2")],
)
def test_query_of_an_earlier_phase_is_in_no_set(earlier_phase, task_corpus, drawn):
    query_id = getattr(task_corpus, earlier_phase)
    assert query_id not in {row["id"] for row in list_rows(drawn)}


@pytest.mark.parametrize(
    "query_id",
    [
        pytest.param("guru-hand-path-only", id="path-parameter-only"),
        pytest.param("guru-hand-optional-only", id="optional-query-parameter-only"),
        pytest.param("guru-hand-two-op-one-path-only", id="two-op-one-path-only"),
        pytest.param("big-hand-three-op-one-path-only", id="three-op-one-path-only"),
        pytest.param("big-hand-path-only", id="w-big-path-parameter-only"),
        pytest.param("guru-hand-field", id="w-guru-field"),
        pytest.param("big-hand-field", id="w-big-field"),
        pytest.param("big-hand-over-the-line", id="over-the-line"),
        pytest.param("big-hand-three-op-one-over-the-line", id="three-op-one-over-the-line"),
        pytest.param("rest-hand-0001", id="w-rest"),
    ],
)
def test_ineligible_query_is_in_no_set(query_id, drawn):
    assert query_id not in {row["id"] for row in list_rows(drawn)}


@pytest.mark.parametrize(
    "query_id",
    [
        pytest.param("guru-hand-body", id="request-body"),
        pytest.param("guru-hand-ref-query", id="required-query-parameter-by-ref"),
        pytest.param("guru-hand-header", id="required-header-parameter"),
        pytest.param("guru-hand-path-level", id="required-path-level-parameter"),
        pytest.param("guru-hand-no-size-limit", id="no-size-limit-under-the-line"),
        pytest.param("guru-hand-two-op", id="two-op-both-qualify"),
        pytest.param("big-hand-path-and-body", id="path-parameter-and-request-body"),
        pytest.param("big-hand-two-op", id="w-big-two-op"),
        pytest.param("big-hand-three-op", id="w-big-three-op"),
    ],
)
def test_eligible_query_is_drawn(query_id, drawn):
    assert query_id in {row["id"] for row in list_rows(drawn)}


@pytest.mark.parametrize(
    ("query_id", "recorded"),
    [
        pytest.param("guru-hand-ref-query", ("w-guru", "human", 1), id="w-guru-human-one-operation"),
        pytest.param("guru-hand-two-op", ("w-guru", "llm", 2), id="w-guru-llm-two-operations"),
        pytest.param("big-hand-three-op", ("w-big", "human", 3), id="w-big-human-three-operations"),
    ],
)
def test_drawn_row_records_the_workload_style_and_operation_count_of_its_query(query_id, recorded, drawn):
    rows = {row["id"]: row for row in list_rows(drawn)}
    row = rows[query_id]
    assert (row["workload"], row["style"], row["operations"]) == recorded


def test_drawing_twice_from_the_recorded_seed_gives_the_same_ids_in_the_same_sets(
    task_corpus, drawn, no_hosted_endpoint
):
    again = draw(task_corpus.root)
    assert list_set_ids(again) == list_set_ids(drawn)


@pytest.mark.parametrize(
    ("guru_fillers", "big_fillers"),
    [pytest.param(174, 175, id="w-guru-short"), pytest.param(175, 174, id="w-big-short")],
)
def test_draw_from_a_workload_one_short_of_its_sets_is_an_error(guru_fillers, big_fillers, build_task_corpus, tmp_path):
    corpus = build_task_corpus(tmp_path, guru_fillers, big_fillers, named=False)
    with pytest.raises(ValueError):
        draw(corpus.root)
