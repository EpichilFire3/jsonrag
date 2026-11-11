"""Each retriever takes the explicit filters, the extracted filters and the candidate set as inputs
and honours them before ranking (.spec/p1-retrieval-build.md, Behaviour 6; ticket, What to build): a
segment the candidate set or a filter excludes is never returned (ticket criterion 7). The retriever
contract returns "the best k candidates meeting every constraint, best first"
(jsonrag.provisional.Retriever). An exact constraint compares type and value, so True is not 1; a
prefix constraint matches whole path segments, so "/pets" admits "/pets" and "/pets/{petId}/refunds"
and not "/petstore" (p1_retrieval.constraints.admits, Bundle round 2).

Every filter entry below holds exactly one query word, a different one and none a stopword, so each
admitted entry has a positive BM25 score and a cosine, and with k above the admitted count every
retriever returns exactly the admitted entries. Entry 2 is the best dense match, so a retriever that
ignores an exclusion of entry 2 returns it. Admitted sets are compared sorted: the order is not this
test's concern.
"""

import pytest

from jsonrag.provisional import Constraint, Entry
from p1_retrieval.retrievers import build_retriever

FILTER_QUERY = "pets invoice refund ledger orders petstore"
FILTER_TEXTS = (
    "list the pets",
    "download an invoice",
    "issue a refund",
    "read the ledger",
    "track the orders",
    "visit the petstore",
)
FILTER_ENTRIES = [
    Entry(
        texts=(FILTER_TEXTS[0],),
        filterable={
            "method": ("GET",),
            "path": ("/pets",),
            "deprecated": (False,),
            "auth": ("bearer",),
            "tag": ("pets", "store"),
        },
    ),
    Entry(
        texts=(FILTER_TEXTS[1],),
        filterable={"method": ("GET",), "path": ("/invoices",), "deprecated": (True,), "version": (True,)},
    ),
    Entry(
        texts=(FILTER_TEXTS[2],),
        filterable={
            "method": ("POST",),
            "path": ("/pets/{petId}/refunds",),
            "deprecated": (False,),
            "auth": ("bearer",),
            "tag": ("refunds",),
        },
    ),
    Entry(
        texts=(FILTER_TEXTS[3],),
        filterable={"method": ("GET",), "path": ("/ledger",), "auth": ("bearer",), "version": (1,)},
    ),
    Entry(texts=(FILTER_TEXTS[4],), filterable={}),
    Entry(texts=(FILTER_TEXTS[5],), filterable={"path": ("/petstore",)}),
]
FILTER_VECTORS = {
    FILTER_QUERY: (1.0, 0.0, 0.0),
    FILTER_TEXTS[0]: (0.0, 1.0, 0.0),
    FILTER_TEXTS[1]: (1.0, 1.0, 0.0),
    FILTER_TEXTS[2]: (1.0, 0.0, 0.0),
    FILTER_TEXTS[3]: (1.0, 2.0, 2.0),
    FILTER_TEXTS[4]: (0.0, 0.0, 1.0),
    FILTER_TEXTS[5]: (0.0, 1.0, 1.0),
}
EVERY_ENTRY = {0, 1, 2, 3, 4, 5}

GET = Constraint(key="method", value="GET", match="exact")
UNDER_PETS = Constraint(key="path", value="/pets", match="prefix")


@pytest.mark.parametrize(
    ("candidates", "explicit", "extracted", "admitted"),
    [
        pytest.param({0, 1, 3, 4, 5}, [], [], [0, 1, 3, 4, 5], id="candidate-set-excludes-one"),
        pytest.param(EVERY_ENTRY, [], [GET], [0, 1, 3], id="extracted-exact-excludes-other-value-and-missing-key"),
        pytest.param(EVERY_ENTRY, [GET], [], [0, 1, 3], id="explicit-exact"),
        pytest.param(EVERY_ENTRY, [], [UNDER_PETS], [0, 2], id="extracted-prefix"),
        pytest.param(EVERY_ENTRY, [UNDER_PETS], [], [0, 2], id="explicit-prefix"),
        pytest.param({0, 5}, [], [UNDER_PETS], [0], id="prefix-matches-whole-path-segments"),
        pytest.param(
            EVERY_ENTRY,
            [],
            [Constraint(key="path", value="/pets", match="exact")],
            [0],
            id="extracted-exact-is-not-a-prefix-match",
        ),
        pytest.param(
            EVERY_ENTRY,
            [],
            [Constraint(key="version", value=1, match="exact")],
            [3],
            id="extracted-exact-is-type-strict",
        ),
        pytest.param(
            EVERY_ENTRY,
            [],
            [Constraint(key="deprecated", value=False, match="exact")],
            [0, 2],
            id="extracted-false-is-a-value",
        ),
        pytest.param(
            EVERY_ENTRY,
            [],
            [Constraint(key="tag", value="store", match="exact")],
            [0],
            id="extracted-one-of-several-values",
        ),
        pytest.param(
            EVERY_ENTRY,
            [GET],
            [Constraint(key="auth", value="bearer", match="exact")],
            [0, 3],
            id="explicit-and-extracted-together",
        ),
        pytest.param({0, 1, 2}, [], [GET], [0, 1], id="candidate-set-and-extracted-together"),
        pytest.param(set(), [], [], [], id="empty-candidate-set"),
        pytest.param([3, 1, 3, 1], [], [], [1, 3], id="candidate-listed-twice"),
    ],
)
def test_retriever_never_returns_a_candidate_its_inputs_exclude(
    retriever_level, table_embedder, candidates, explicit, extracted, admitted
):
    retriever = build_retriever(retriever_level, table_embedder(FILTER_VECTORS))
    retriever.index(FILTER_ENTRIES)
    ranked = retriever.retrieve(FILTER_QUERY, 6, candidates=candidates, explicit=explicit, extracted=extracted)
    assert sorted(hit.position for hit in ranked) == admitted


# ranked_corpus (conftest.py): dense ranks [1, 3, 0, 2], both BM25 levels [2, 3, 1, 0], hybrid
# [1, 3, 2, 0]. Hybrid reads each member to its full admitted depth (orchestrator ruling R11), so its
# best k is the head of its full fused order.
@pytest.mark.parametrize(
    ("retriever_level", "k", "best_first"),
    [
        pytest.param("dense", 0, [], id="dense-k0"),
        pytest.param("dense", 1, [1], id="dense-k1"),
        pytest.param("dense", 2, [1, 3], id="dense-k2"),
        pytest.param("dense", 5, [1, 3, 0, 2], id="dense-k-above-count"),
        pytest.param("bm25-default", 0, [], id="bm25-default-k0"),
        pytest.param("bm25-default", 1, [2], id="bm25-default-k1"),
        pytest.param("bm25-default", 2, [2, 3], id="bm25-default-k2"),
        pytest.param("bm25-default", 5, [2, 3, 1, 0], id="bm25-default-k-above-count"),
        pytest.param("bm25-ident", 0, [], id="bm25-ident-k0"),
        pytest.param("bm25-ident", 1, [2], id="bm25-ident-k1"),
        pytest.param("bm25-ident", 2, [2, 3], id="bm25-ident-k2"),
        pytest.param("bm25-ident", 5, [2, 3, 1, 0], id="bm25-ident-k-above-count"),
        pytest.param("hybrid", 0, [], id="hybrid-k0"),
        pytest.param("hybrid", 1, [1], id="hybrid-k1"),
        pytest.param("hybrid", 2, [1, 3], id="hybrid-k2"),
        pytest.param("hybrid", 5, [1, 3, 2, 0], id="hybrid-k-above-count"),
    ],
)
def test_retriever_returns_the_best_k_candidates_best_first(retriever_level, ranked_corpus, k, best_first):
    retriever = build_retriever(retriever_level, ranked_corpus.embedder)
    retriever.index(ranked_corpus.entries)
    ranked = retriever.retrieve(ranked_corpus.query, k, candidates={0, 1, 2, 3}, explicit=[], extracted=[])
    assert [hit.position for hit in ranked] == best_first
