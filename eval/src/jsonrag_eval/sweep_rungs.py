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
from unittest import mock

from pydantic import JsonValue

import jsonrag.retriever
from jsonrag.context import Context
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.matching import Index
from jsonrag.matching import Ranking as ProductRanking
from jsonrag.pointers import escape, follow_references, resolve
from jsonrag.protocols import Embedder
from jsonrag.retriever import Retriever
from jsonrag.serialise import write
from jsonrag.tokens import count_tokens
from jsonrag_eval.question_gold import Gold
from jsonrag_eval.rerun_product import RetrieverOptions
from jsonrag_eval.scoring import overlaps
from jsonrag_eval.sweep_chunkers import CHUNKER_FUNCTIONS, Chunker, Piece, split_stored_text
from jsonrag_eval.sweep_scoring import retrieval_places

Ranking = Literal["keyword", "embedding", "hybrid"]
# Top-k of a standard context: a number of pieces, or pieces until the budget is full (run 1's fourth value).
UNTIL_FULL: Literal["until_full"] = "until_full"
TopK = int | Literal["until_full"]
RANKINGS: tuple[Ranking, ...] = ("keyword", "embedding", "hybrid")
PRODUCT_RANKING: dict[Ranking, ProductRanking] = {"keyword": "lexical", "embedding": "dense", "hybrid": "hybrid"}
SWEEP_RANKING: dict[ProductRanking, Ranking] = {product: ours for ours, product in PRODUCT_RANKING.items()}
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


def assemble(ranked: Sequence[Piece], k: TopK, budget: int) -> list[Piece]:
    """Pieces in rank order, stopping at k pieces (never, until full) or at the first piece that would pass the budget."""
    context: list[Piece] = []
    used = 0
    for piece in ranked:
        if (k != UNTIL_FULL and len(context) == k) or used + piece.tokens > budget:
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


def stored_pool(names: Sequence[str], root: Path, embedder: Embedder, cache: FileEmbeddingCache) -> Pool:
    """The stored-text splitter's chunks of each file as it lies under the root."""
    pieces = [piece for name in names for piece in split_stored_text(name, (root / name).read_text(encoding="utf-8"))]
    return Pool(pieces, [(piece.text,) for piece in pieces], embedder, cache)


def _split_id(unit_id: str, root: Path) -> tuple[str, str]:
    path, _, pointer = unit_id.partition("#")
    return Path(path).relative_to(root).as_posix(), pointer


_SHARED_CACHES: dict[Path, FileEmbeddingCache] = {}


def shared_cache(directory: Path) -> FileEmbeddingCache:
    """One vector cache object per directory for the whole process. A FileEmbeddingCache reads its whole manifest into
    memory on first use (about 600k entries in the attended run), and the product opens one per retriever it builds:
    one per scope and ranking ran a 12 GB machine out of memory. The sweep's pools and every retriever it opens share
    this one instead; the product's code is not changed."""
    key = Path(directory).resolve()
    if key not in _SHARED_CACHES:
        _SHARED_CACHES[key] = FileEmbeddingCache(key)
    return _SHARED_CACHES[key]


def open_retriever(
    documents: Documents,
    root: Path,
    class_for: ClassFor,
    embedder: Embedder | None,
    cache_directory: Path,
    ranking: ProductRanking,
    options: RetrieverOptions | None = None,
) -> Retriever:
    """The product's retriever over the scope as a set, named by path under the root, `options` its other run-time
    settings (`rerun_product.retriever_options`). A set of one is still a set, so every id reads `<path>#<pointer>`.
    RungUnavailable for a class the format has none of, or one the product fails to build over the scope."""
    name, document = next(iter(documents.items()))
    retriever_class = class_for(name, document)
    try:
        # The product builds its cache inside the constructor; it gets the process's shared one for this directory.
        with mock.patch.object(jsonrag.retriever, "FileEmbeddingCache", shared_cache):
            return retriever_class(
                [root / name for name in documents],
                embedder=embedder,
                cache_directory=cache_directory,
                ranking=ranking,
                **(options or RetrieverOptions()),
            )
    except Exception as error:  # any failure of the product's own build is the rung's result, with its message
        raise RungUnavailable(f"{type(error).__name__}: {error}") from error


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
    # The index also ranks the rest-of-document unit after the primary units; the recipe pipeline has no piece for it.
    return Pool(pieces, retriever._index.views[: len(pieces)], embedder, cache)


class BudgetRefused(ValueError):
    """The product's refusal of a budget below the card, a separator and the first result's stub."""


_MARKER_KEYS = ("$ref", "$circular", "$seen", "$omitted", "$elided")


def _through_references(document: JsonValue, pointer: str) -> str:
    """The pointer after following the `$ref` a node is, as the render inlines it; the pointer itself for a node that is
    no reference or whose chain does not resolve or cycles."""
    followed = follow_references(document, resolve(document, pointer))
    return pointer if followed is None or followed[0] is None else followed[0]


def _child(document: JsonValue, pointer: str, key: str) -> str | None:
    """Where the document holds the member a render shows under `key` at `pointer`: at the node itself, or at the
    definition its `$ref` was inlined from."""
    node = resolve(document, pointer)
    if isinstance(node, dict) and key in node:
        return f"{pointer}/{escape(key)}"
    followed = follow_references(document, node)
    if followed is None or followed[0] is None:
        return None
    end, target = followed
    return f"{end}/{escape(key)}" if isinstance(target, dict) and key in target else None


def held_pointers(value: JsonValue, document: JsonValue, pointer: str) -> list[str]:
    """The document pointers of the leaves a render holds: a `$ref` the render inlined lies at its definition, and what a
    marker or a `$elided` count stands for is not held."""
    if isinstance(value, dict) and value:
        held = []
        for key, item in value.items():
            child = None if key in _MARKER_KEYS else _child(document, pointer, key)
            if child is not None:
                held += held_pointers(item, document, child)
        return held
    if isinstance(value, list) and value:
        base = _through_references(document, pointer)
        node = resolve(document, base)
        # A render can hold more items than the document's list at this place (an OpenAPI operation's parameters with
        # the path's own merged in); an item past the document's list has no place here and is not counted as held.
        present = len(node) if isinstance(node, list) else 0
        return [
            each
            for index, item in enumerate(value)
            if index < present and not (isinstance(item, dict) and set(item) <= {"$elided"})
            for each in held_pointers(item, document, f"{base}/{index}")
        ]
    return [_through_references(document, pointer)]


def retrieve_within(retriever: Retriever, query: str, budget: int) -> Context:
    """The product's context under a budget. BudgetRefused for a budget below the card and the first result's stub, a
    context of nothing the caller records."""
    try:
        return retriever.retrieve(query, budget)
    except ValueError as refused:
        if not str(refused).startswith(f"budget {budget} is below"):
            raise
        raise BudgetRefused(str(refused)) from refused


def ranked_units(retriever: Retriever, query: str, root: Path, gold: Gold) -> list[Piece]:
    """Every unit the retriever's ranking orders for the query, best first, whatever the result cap, the budget or a
    whole-document Context leaves out: a primary unit is a `unit` piece at its pointer; the rest-of-document unit (at the
    document's root, which would cover every place) holds the gold places no primary unit overlaps."""
    # The product has no accessor for the ranking before the cap; this is the call `retrieve` makes, without one.
    ranked = retriever._index.rank(
        query, retriever._ranking, len(retriever._ranked_ids), None, retriever._fusion_weight
    )
    primaries = [_split_id(unit_id, root) for unit_id in retriever._primary]
    places = retrieval_places(gold) or ()
    pieces = []
    for each in ranked:
        name, pointer = _split_id(retriever._ranked_ids[each.position], root)
        if each.position < len(primaries):
            pieces.append(Piece(document=name, pointers=(pointer,), text="", tokens=0, kind="unit"))
            continue
        outside = tuple(
            place.pointer
            for place in places
            if place.document == name and not any(d == name and overlaps(p, place.pointer) for d, p in primaries)
        )
        pieces.append(Piece(document=name, pointers=outside, text="", tokens=0))
    return pieces


def jsonrag_context(retriever: Retriever, query: str, budget: int, root: Path, documents: Documents) -> list[Piece]:
    """The product's context under a budget: a stub names its unit and holds no value; a unit it rendered covers what the
    render holds (inlined references at their definitions, a pruned tree's kept nodes only); a whole document is a unit
    at its root, which covers everything under it."""
    context = retrieve_within(retriever, query, budget)
    pieces = []
    for match in context.results or context.whole:
        (unit_id,) = match.pointers
        name, pointer = _split_id(unit_id, root)
        if match.is_stub or context.whole:
            pointers = (pointer,)
        else:
            pointers = tuple(held_pointers(match.value, documents[name], pointer))
        pieces.append(
            Piece(
                document=name,
                pointers=pointers,
                text=match.text,
                tokens=match.tokens,
                kind="stub" if match.is_stub else "unit",
            )
        )
    return pieces
