"""Every variant passes the product package's conformance suite for its contract
(.spec/p1-retrieval-build.md, Behaviour 8): each of the four retrievers passes the retriever suite
(ticket criterion 9), over segments and over chunk hits.

The suite indexes the sample entries, some holding a filterable value the others lack, and ranks
them for each query over all, some and no candidates and under that value as each kind of filter
(jsonrag.conformance.check_retriever). It returns None on a pass and raises ConformanceError
otherwise. The dense side reads the hash embedder, which embeds any text the suite ranks.
"""

import pytest
from pairing import paired

from jsonrag.conformance import check_retriever
from jsonrag.provisional import Entry
from p1_retrieval.retrievers import build_retriever

SEGMENT_ENTRIES = [
    Entry(texts=("list all pets", "GET /pets"), filterable={"method": ("GET",), "path": ("/pets",)}),
    Entry(
        texts=("cancel an authorised payment", "POST /payments/{paymentId}/cancels"),
        filterable={"method": ("POST",), "auth": ("bearer",)},
    ),
    Entry(texts=("health check", "GET /health"), filterable={"method": ("GET",)}),
    Entry(
        texts=("getUserById returns one user", "GET /users/{id}", "user_id path parameter"),
        filterable={"method": ("GET",), "path": ("/users/{id}",)},
    ),
]
SEGMENT_QUERIES = ["list the pets", "cancel a payment", "getUserById"]

CHUNK_ENTRIES = [
    Entry(
        texts=('{"/pets": {"get": {"summary": "List all pets", "operationId": "listPets"}}}',),
        filterable={"path": ("/pets",)},
    ),
    Entry(texts=('{"responses": {"200": {"description": "A paged array of pets"}}}',), filterable={}),
    Entry(
        texts=('{"post": {"summary": "Cancel an authorised payment", "operationId": "cancelPayment"}}',),
        filterable={"path": ("/payments/{paymentId}/cancels",)},
    ),
]
CHUNK_QUERIES = ["listPets", "cancel a payment"]


@pytest.mark.parametrize(
    ("retriever_level", "entries", "queries"),
    paired(
        ["dense", "bm25-default", "bm25-ident", "hybrid"],
        [
            pytest.param(SEGMENT_ENTRIES, SEGMENT_QUERIES, id="segments"),
            pytest.param(CHUNK_ENTRIES, CHUNK_QUERIES, id="chunk-hits"),
        ],
    ),
)
def test_retriever_passes_the_product_retriever_conformance_suite(retriever_level, hash_embedder, entries, queries):
    assert check_retriever(build_retriever(retriever_level, hash_embedder), entries, queries) is None
