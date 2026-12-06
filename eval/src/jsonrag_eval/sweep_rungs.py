"""The three rungs of the retrieval sweep over one scope (the documents one question asks about).

The standard pipeline cuts the documents with a schema-blind chunker; the recipe pipeline takes jsonrag's primary units and
their view texts and ranks them in an ordinary index, with no budgeted rendering, reference resolution or tools; full
jsonrag is the product's own retrieval. Every ranking is the product's `Index`, so a gap between rungs comes from the
cut, never from a second ranker. The standard and recipe rungs assemble a context in rank order until k pieces, or the
first piece that would pass the budget (spec Addendum 1, clarification 4); full jsonrag assembles its own and has no k.
"""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Literal

from pydantic import JsonValue

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.matching import Index
from jsonrag.matching import Ranking as ProductRanking
from jsonrag.pointers import resolve
from jsonrag.protocols import Embedder
from jsonrag.retriever import Retriever
from jsonrag.serialise import write
from jsonrag.tokens import count_tokens
from jsonrag_eval.sweep_chunkers import CHUNKER_FUNCTIONS, Chunker, Piece

Ranking = Literal["keyword", "embedding", "hybrid"]
RANKINGS: tuple[Ranking, ...] = ("keyword", "embedding", "hybrid")
PRODUCT_RANKING: dict[Ranking, ProductRanking] = {"keyword": "lexical", "embedding": "dense", "hybrid": "hybrid"}
# Parsed documents by their name under the corpus root, and the retriever class codegen or derive wrote for one of them.
Documents = Mapping[str, JsonValue]
ClassFor = Callable[[str, JsonValue], type[Retriever]]


class RungUnavailable(Exception):
    """A jsonrag rung that cannot be built for the scope, with the reason: an unseen format whose derive or build failed
    (spec Failure 37) records it in place of a result."""


class Pool:
    """Pieces and the texts each is ranked by, with one index over them made on first use."""

    def __init__(
        self, pieces: list[Piece], views: Sequence[tuple[str, ...]], embedder: Embedder, cache: FileEmbeddingCache
    ):
        self.pieces = pieces
        self._views = views
        self._embedder = embedder
        self._cache = cache
        self._index: Index | None = None

    def rank(self, query: str, ranking: Ranking) -> list[Piece]:
        if self._index is None:
            self._index = Index(self._views, self._embedder, self._cache)
        ranked = self._index.rank(query, PRODUCT_RANKING[ranking], len(self.pieces))
        return [self.pieces[each.position] for each in ranked]

    def view_texts(self) -> list[str]:
        return [text for views in self._views for text in views]


def assemble(ranked: Sequence[Piece], k: int, budget: int) -> list[Piece]:
    """Pieces in rank order, stopping at k pieces or at the first piece that would pass the budget."""
    context: list[Piece] = []
    used = 0
    for piece in ranked:
        if len(context) == k or used + piece.tokens > budget:
            break
        context.append(piece)
        used += piece.tokens
    return context


def standard_pool(
    documents: Documents, chunker: Chunker, size: int, embedder: Embedder, cache: FileEmbeddingCache
) -> Pool:
    pieces = [
        piece for name, document in documents.items() for piece in CHUNKER_FUNCTIONS[chunker](name, document, size)
    ]
    return Pool(pieces, [(piece.text,) for piece in pieces], embedder, cache)


def _split_id(unit_id: str, root: Path) -> tuple[str, str]:
    path, _, pointer = unit_id.partition("#")
    return Path(path).relative_to(root).as_posix(), pointer


def open_retriever(
    documents: Documents,
    root: Path,
    class_for: ClassFor,
    embedder: Embedder | None,
    cache_directory: Path,
    ranking: ProductRanking,
) -> Retriever:
    """The product's retriever over the scope as a set, named by path under the root. A set of one is still a set, so
    every id reads `<path>#<pointer>`. RungUnavailable for a class the format has none of."""
    name, document = next(iter(documents.items()))
    return class_for(name, document)(
        [root / name for name in documents], embedder=embedder, cache_directory=cache_directory, ranking=ranking
    )


def recipe_pool(
    documents: Documents,
    root: Path,
    class_for: ClassFor,
    embedder: Embedder,
    cache: FileEmbeddingCache,
    cache_directory: Path,
) -> Pool:
    """Each primary unit, its raw minified JSON as the piece and its view texts as what is ranked. The lexical retriever
    is built only to read the units and their views: it embeds nothing."""
    retriever = open_retriever(documents, root, class_for, None, cache_directory, "lexical")
    pieces = []
    # The product has no accessor for the primary units' ids and their view texts, which the recipe pipeline ranks by.
    for unit_id in retriever._primary:
        name, pointer = _split_id(unit_id, root)
        text = write(resolve(documents[name], pointer), "minified")
        pieces.append(Piece(document=name, pointers=(pointer,), text=text, tokens=count_tokens(text), kind="unit"))
    return Pool(pieces, retriever._index.views, embedder, cache)


def jsonrag_context(retriever: Retriever, query: str, budget: int, root: Path) -> list[Piece]:
    """The product's context under a budget: a unit it rendered is a unit piece, a stub a stub piece. A budget below the
    card and the first result's stub is a context of nothing, which the caller records."""
    pieces = []
    for match in retriever.retrieve(query, budget).results:
        (unit_id,) = match.pointers
        name, pointer = _split_id(unit_id, root)
        kind = "stub" if match.is_stub else "unit"
        pieces.append(Piece(document=name, pointers=(pointer,), text=match.text, tokens=match.tokens, kind=kind))
    return pieces
