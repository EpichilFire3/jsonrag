"""The product's context as the sweep reads it (jsonrag_eval.sweep_rungs.jsonrag_context), for a document small enough
to fit beside its card.

Spec items (#182): Behaviour 3 (a document whose card plus whole text fits the budget is the Context as it is) and the
coordinator's ruling that a whole-document Context reaches the sweep as the whole document, not as an empty result
list. The reader's contract: a whole document is a unit at its root, which covers everything under it. The root of a
document is the empty JSON pointer (RFC 6901), and a piece names its document as the corpus does (sweep_fixtures.py).
"""

from sweep_fixtures import CERTS, DOCUMENTS, write_documents

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag_eval.sweep_rungs import jsonrag_context

QUESTION = "which call rotates a certificate"
BUDGET = 8_000


def test_whole_document_context_is_one_unit_piece_at_the_documents_root(tmp_path, hash_embedder, no_hosted_endpoint):
    root = write_documents(tmp_path / "corpus")
    # The sweep builds over a list of documents, so its ids carry the document part (`<path>#<pointer>`).
    retriever = OpenAPI30Retriever([root / CERTS], embedder=hash_embedder, cache_directory=tmp_path / "cache")
    # Arrangement: the two-operation document fits beside its card, so the Context is whole and ranks nothing.
    context = retriever.retrieve(QUESTION, BUDGET)
    assert (len(context.whole), context.results) == (1, ())
    pieces = jsonrag_context(retriever, QUESTION, BUDGET, root, DOCUMENTS)
    assert [(piece.kind, piece.document, piece.pointers) for piece in pieces] == [("unit", CERTS, ("",))]
