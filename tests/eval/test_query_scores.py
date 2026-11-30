"""Scoring one query's ranked hits. An operation is identified by (document file, METHOD, path); a hit
counts for a gold operation when its document is one of the files the gold operation names and its
covered pointers attribute to that method and path. Under a pooled condition a hit from any file other
than the gold operation's never counts. A gold operation counts as retrieved when it, or an equivalent
listed for it, is attributed by a hit, and the full-set measure counts a multi-operation query when
every gold operation, or an equivalent, is attributed in the top k. A pointer under /components credits
no operation but still counts for pointer recall (.spec/p1-harness-core.md, requirements 20 and 21;
ticket criteria 1, 3, 4 and 5). Every hit is hand-built (requirement 31).

Ranks are 1-based positions in the hit list. Recall at k is the share of a query's gold operations
retrieved in the top k, and the reciprocal rank is one over the first rank that retrieves the gold
operation, 0 when none does.
"""

import pytest

from jsonrag.contracts import Hit
from jsonrag_eval.queries import GoldOp, Query
from jsonrag_eval.scoring import score

ALERTS = "alerts.json"


def gold(method, path, files, equivalents=()):
    return GoldOp(method=method, path=path, files=files, equivalents=equivalents)


def hand_built_hit(document, *pointers):
    """A hit from one document covering exactly the pointers given."""
    return Hit(document=document, pointers=pointers, text="hand-built hit")


def query(**fields):
    """A W-GURU query on the alerts document whose one gold operation is GET /alerts; the fields given
    replace the defaults."""
    return Query(
        **{
            "id": "guru-0001",
            "workload": "w-guru",
            "doc": ALERTS,
            "style": "llm",
            "text": "which call lists the alerts",
            "gold": (gold("GET", "/alerts", (ALERTS,)),),
            "gold_pointer": None,
            "author": "annotator-1",
            "scope": (ALERTS,),
            "quartile": 1,
            **fields,
        }
    )


LISTS_ALERTS = hand_built_hit(ALERTS, "/paths/~1alerts/get/summary")
LISTS_ALERTS_AGAIN = hand_built_hit(ALERTS, "/paths/~1alerts/get/responses/200/description")
RAISES_ALERT = hand_built_hit(ALERTS, "/paths/~1alerts/post/summary")
REPLACES_ALERTS = hand_built_hit(ALERTS, "/paths/~1alerts/put/summary")
CHECKS_HEALTH = hand_built_hit(ALERTS, "/paths/~1health/get")
SHOWS_ERROR = hand_built_hit(ALERTS, "/components/schemas/Error")
LISTS_AND_RAISES = hand_built_hit(ALERTS, "/paths/~1alerts/get/responses", "/paths/~1alerts/post/operationId")


def test_hit_under_a_shared_component_retrieves_no_gold_operation():
    result = score(query(), [SHOWS_ERROR], ks=(1,))
    assert result.recall == pytest.approx({1: 0.0})


def test_hit_under_a_shared_component_still_counts_for_pointer_recall():
    result = score(query(gold_pointer="/components/schemas/Error"), [CHECKS_HEALTH, SHOWS_ERROR], ks=(1, 2))
    assert result.pointer == {1: False, 2: True}


def test_query_without_a_gold_pointer_has_no_pointer_measure():
    result = score(query(gold_pointer=None), [SHOWS_ERROR], ks=(1,))
    assert result.pointer is None


# Orchestrator ruling R13c: a covered pointer equal to, an ancestor of, or a descendant of the gold pointer
# counts for pointer recall. Ancestry is by whole reference tokens, not by string prefix.


@pytest.mark.parametrize(
    ("covered", "expected"),
    [
        pytest.param("/components/schemas/Error/properties/code", True, id="the-gold-pointer-itself"),
        pytest.param("/components/schemas/Error", True, id="an-ancestor-of-the-gold-pointer"),
        pytest.param("/components/schemas/Error/properties/code/type", True, id="a-descendant-of-the-gold-pointer"),
        pytest.param("/components/schemas/Error/properties/message", False, id="a-sibling-of-the-gold-pointer"),
        pytest.param("/components/schemas/Err", False, id="a-string-prefix-that-is-no-ancestor"),
        pytest.param(
            "/components/schemas/Error/properties/codes", False, id="a-string-extension-that-is-no-descendant"
        ),
    ],
)
def test_pointer_recall_counts_a_hit_covering_the_gold_pointer_an_ancestor_or_a_descendant(covered, expected):
    gold_code = query(gold_pointer="/components/schemas/Error/properties/code")
    result = score(gold_code, [hand_built_hit(ALERTS, covered)], ks=(1,))
    assert result.pointer == {1: expected}


# W-SOC: one domain directory, siem, whose service files are searched together. Each service has its own
# GET /alerts.

SIEM_ALERTS = "siem/alerts-api.json"
SIEM_CASES = "siem/cases-api.json"
SIEM_RULES = "siem/rules-api.json"


def soc_query(files):
    """A W-SOC query on the siem domain whose gold GET /alerts names the files given."""
    return query(
        id="soc-0001",
        workload="w-soc",
        doc="siem",
        text="list the open alerts",
        gold=(gold("GET", "/alerts", files),),
        scope=(SIEM_ALERTS, SIEM_CASES, SIEM_RULES),
    )


def test_soc_hit_from_another_service_of_the_domain_does_not_retrieve_the_gold_operation():
    hit = hand_built_hit(SIEM_CASES, "/paths/~1alerts/get")
    result = score(soc_query((SIEM_ALERTS,)), [hit], ks=(1,))
    assert result.recall == pytest.approx({1: 0.0})


@pytest.mark.parametrize(
    ("files", "document", "expected"),
    [
        pytest.param((SIEM_ALERTS,), SIEM_ALERTS, 1.0, id="the-one-file-it-names"),
        pytest.param((SIEM_ALERTS, SIEM_CASES), SIEM_CASES, 1.0, id="the-second-of-two-files-it-names"),
        pytest.param((SIEM_ALERTS, SIEM_CASES), SIEM_RULES, 0.0, id="a-file-outside-the-two-it-names"),
    ],
)
def test_soc_hit_counts_only_from_a_file_the_gold_operation_names(files, document, expected):
    hit = hand_built_hit(document, "/paths/~1alerts/get")
    result = score(soc_query(files), [hit], ks=(1,))
    assert result.recall == pytest.approx({1: expected})


KUBERNETES = "kubernetes.json"
LISTS_ALL_PODS = hand_built_hit(KUBERNETES, "/paths/~1api~1v1~1pods/get")


def pods_query(equivalents):
    """A W-BIG query whose gold is GET /api/v1/namespaces/{namespace}/pods, with the equivalents given."""
    return query(
        id="big-0001",
        workload="w-big",
        doc=KUBERNETES,
        text="list the pods in a namespace",
        gold=(gold("GET", "/api/v1/namespaces/{namespace}/pods", (KUBERNETES,), equivalents),),
        scope=(KUBERNETES,),
        quartile=None,
    )


def test_retrieving_only_an_equivalent_retrieves_the_gold_operation():
    result = score(pods_query((("GET", "/api/v1/pods"),)), [LISTS_ALL_PODS], ks=(1,))
    assert result.recall == pytest.approx({1: 1.0})


def test_operation_not_listed_as_an_equivalent_does_not_retrieve_the_gold_operation():
    result = score(pods_query(()), [LISTS_ALL_PODS], ks=(1,))
    assert result.recall == pytest.approx({1: 0.0})


def list_and_raise_query():
    """A multi-operation query: gold GET /alerts, and gold POST /alerts with PUT /alerts as its equivalent."""
    return query(
        id="guru-0002",
        text="list the alerts, then raise one",
        gold=(
            gold("GET", "/alerts", (ALERTS,)),
            gold("POST", "/alerts", (ALERTS,), (("PUT", "/alerts"),)),
        ),
    )


@pytest.mark.parametrize(
    ("hits", "expected"),
    [
        pytest.param([LISTS_AND_RAISES], {1: True, 2: True}, id="one-straddling-hit-retrieves-both"),
        pytest.param([LISTS_ALERTS, RAISES_ALERT], {1: False, 2: True}, id="both-by-rank-two"),
        pytest.param([REPLACES_ALERTS, LISTS_ALERTS], {1: False, 2: True}, id="an-equivalent-stands-in-for-one"),
        pytest.param([LISTS_ALERTS, CHECKS_HEALTH], {1: False, 2: False}, id="one-never-retrieved"),
        pytest.param(
            [LISTS_ALERTS, CHECKS_HEALTH, RAISES_ALERT],
            {1: False, 2: False},
            id="one-ranked-below-every-k",
        ),
        pytest.param([], {1: False, 2: False}, id="no-hits"),
    ],
)
def test_full_set_counts_a_query_only_when_every_gold_operation_or_an_equivalent_is_in_the_top_k(hits, expected):
    result = score(list_and_raise_query(), hits, ks=(1, 2))
    assert result.full_set == expected


def test_recall_of_a_multi_operation_query_is_the_share_of_its_gold_operations_retrieved():
    result = score(list_and_raise_query(), [LISTS_ALERTS, CHECKS_HEALTH], ks=(1, 2))
    assert result.recall == pytest.approx({1: 0.5, 2: 0.5})


def test_pooled_hit_from_a_file_other_than_the_gold_operations_never_counts():
    # The pool replaces the query's scope with three W-GURU documents; billing.json has its own GET /alerts.
    pooled = query(scope=(ALERTS, "billing.json", "users.json"))
    hits = [hand_built_hit("billing.json", "/paths/~1alerts/get"), hand_built_hit(ALERTS, "/paths/~1alerts/get")]
    result = score(pooled, hits, ks=(1, 2))
    assert result.recall == pytest.approx({1: 0.0, 2: 1.0})


def test_gold_operation_counts_from_the_first_k_that_reaches_its_rank():
    result = score(query(), [CHECKS_HEALTH, RAISES_ALERT, LISTS_ALERTS], ks=(1, 2, 3, 5))
    assert result.recall == pytest.approx({1: 0.0, 2: 0.0, 3: 1.0, 5: 1.0})


def test_gold_operation_ranked_below_the_largest_k_is_not_retrieved():
    hits = [CHECKS_HEALTH, RAISES_ALERT, REPLACES_ALERTS, SHOWS_ERROR, CHECKS_HEALTH, LISTS_ALERTS]
    result = score(query(), hits, ks=(1, 5))
    assert result.recall == pytest.approx({1: 0.0, 5: 0.0})


@pytest.mark.parametrize(
    ("hits", "expected"),
    [
        pytest.param([LISTS_ALERTS], 1.0, id="rank-one"),
        pytest.param([CHECKS_HEALTH, LISTS_ALERTS], 0.5, id="rank-two"),
        pytest.param([CHECKS_HEALTH, RAISES_ALERT, SHOWS_ERROR, LISTS_ALERTS], 0.25, id="rank-four"),
        pytest.param([CHECKS_HEALTH, RAISES_ALERT], 0.0, id="never-retrieved"),
        pytest.param([], 0.0, id="no-hits"),
    ],
)
def test_reciprocal_rank_is_one_over_the_first_rank_that_retrieves_the_gold_operation(hits, expected):
    result = score(query(), hits, ks=(5,))
    assert result.reciprocal_rank == pytest.approx(expected)


def test_two_hits_for_one_gold_operation_retrieve_it_once():
    result = score(query(), [LISTS_ALERTS, LISTS_ALERTS_AGAIN], ks=(1, 2))
    assert result.recall == pytest.approx({1: 1.0, 2: 1.0})


def test_empty_ranked_list_retrieves_nothing():
    result = score(query(), [], ks=(1, 5))
    assert result.recall == pytest.approx({1: 0.0, 5: 0.0})
