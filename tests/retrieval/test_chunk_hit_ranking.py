"""All four retrievers rank chunk hits as they rank segments: 6 of the card's 22 index builds are
chunks (.spec/p1-retrieval-build.md, Behaviour 6; ticket criterion 6).

A chunk reaches a retriever as an entry with one embedded text, its filterable values supplied by
its producer (jsonrag.provisional.Entry), here none. The window-512 chunks are consecutive windows of
raw document text cut mid-object; the recursive-json chunks are whole JSON subtrees. Only the target
chunk holds the query identifier cancelPayment, as one default-tokenizer word run (cancelpayment) and
as the identifier parts cancel and payment, and only it lies near the query vector. The target is
never at position 0, so a ranking that falls back to position order cannot put it first by accident.
"""

import pytest
from pairing import paired

from jsonrag.provisional import Entry
from p1_retrieval.retrievers import build_retriever

QUERY = "cancelPayment"

WINDOW_512_CHUNKS = (
    (
        '{"openapi": "3.0.3", "info": {"title": "Swagger Petstore", "version": "1.0.0"}, "paths": '
        '{"/pets": {"get": {"summary": "List all pets", "operationId": "listPets", "responses": '
        '{"200": {"description": "A paged array of pets"}}}}, '
    ),
    (
        '"/payments/{paymentId}/cancels": {"post": {"summary": "Cancel an authorised payment", '
        '"operationId": "cancelPayment", "requestBody": {"content": {"application/json": {"schema": '
        '{"$ref": "#/components/schemas/CancelRequest"}}}}, '
    ),
    (
        '"responses": {"201": {"description": "Request received"}}}}}, "components": {"schemas": '
        '{"Pet": {"type": "object", "required": ["id", "name"]}}}}'
    ),
)

RECURSIVE_JSON_CHUNKS = (
    '{"get": {"summary": "List all pets", "operationId": "listPets"}}',
    '{"responses": {"200": {"description": "A paged array of pets"}}}',
    '{"post": {"summary": "Cancel an authorised payment", "operationId": "cancelPayment"}}',
)

# Cosine to the query vector (1, 0, 0): each target 0.894, the others 0 and 0.316.
CHUNK_VECTORS = {
    QUERY: (1.0, 0.0, 0.0),
    WINDOW_512_CHUNKS[0]: (0.0, 1.0, 0.0),
    WINDOW_512_CHUNKS[1]: (2.0, 1.0, 0.0),
    WINDOW_512_CHUNKS[2]: (1.0, 0.0, 3.0),
    RECURSIVE_JSON_CHUNKS[0]: (0.0, 1.0, 0.0),
    RECURSIVE_JSON_CHUNKS[1]: (1.0, 0.0, 3.0),
    RECURSIVE_JSON_CHUNKS[2]: (2.0, 1.0, 0.0),
}


@pytest.mark.parametrize(
    ("retriever_level", "chunks", "target"),
    paired(
        ["dense", "bm25-default", "bm25-ident", "hybrid"],
        [
            pytest.param(WINDOW_512_CHUNKS, 1, id="window-512"),
            pytest.param(RECURSIVE_JSON_CHUNKS, 2, id="recursive-json"),
        ],
    ),
)
def test_retriever_ranks_first_the_chunk_hit_holding_the_query_identifier(
    retriever_level, table_embedder, chunks, target
):
    retriever = build_retriever(retriever_level, table_embedder(CHUNK_VECTORS))
    retriever.index([Entry(texts=(chunk,), filterable={}) for chunk in chunks])
    ranked = retriever.retrieve(QUERY, 3, candidates={0, 1, 2}, explicit=[], extracted=[])
    assert ranked[0].position == target
