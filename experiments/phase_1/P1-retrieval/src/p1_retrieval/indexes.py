"""What a card run indexes and searches: one document cut under one index build (partition, embedded text,
breadcrumb), a query scope's index over the cuts of its documents, and one embedding model's vectors, held in memory
and filled through the embedding cache."""

from bisect import bisect_left
from collections.abc import Callable, Iterable, Sequence
from itertools import pairwise
from typing import NamedTuple

import numpy as np

from jsonrag.contracts import InputMode, NodeId, Segment, UnitGraph
from jsonrag.embedding_cache import flag_truncated, make_cache_key
from jsonrag.protocols import Embedder, EmbeddingCache, Vectors
from jsonrag.provisional import Entry
from jsonrag_eval.queries import Operation
from jsonrag_eval.scoring import operation_root, overlaps
from p1_retrieval.chunkers import count_o200k_tokens, count_oversized, cut_windows, split_recursive_json
from p1_retrieval.contracts import Cell, PartitionLevel
from p1_retrieval.filters import RuleFilter
from p1_retrieval.partitions import (
    LeafPartition,
    OperationComponentPartition,
    OperationPartition,
    find_referrers,
    project_hits,
)
from p1_retrieval.retrievers import RetrieverLevel, Timed, build_retriever
from p1_retrieval.texts import BreadcrumbLevel, EmbeddedTextLevel, LeafText, UnitText, compose_chunk_text

_PARTITIONS = {
    "operation": OperationPartition(),
    "operation+component": OperationComponentPartition(),
    "leaf": LeafPartition(),
}
# A batch the model is sent and the cache is written with: small enough that a crash hours into a fill loses little,
# and under OpenAI's per-request limits (2,048 inputs, 300,000 tokens) for the re-check's endpoint.
_BATCH_TEXTS = 256
_BATCH_TOKENS = 100_000
# A local model pads a call to its longest text: one call of 32 texts at bge-small's 512 tokens peaked 1.1 GB over its
# base, 16 x 512 peaked 0.5 GB (measured, CPU arena off); the vectors do not change.
LOCAL_CALL_TOKENS = 16 * 512


class Build(NamedTuple):
    """One of the card's index builds; the cells sharing one differ only in retriever and filter."""

    partition: PartitionLevel
    embedded_text: EmbeddedTextLevel | None
    breadcrumb: BreadcrumbLevel

    @classmethod
    def of(cls, cell: Cell) -> "Build":
        return cls(cell.partition, cell.embedded_text, cell.breadcrumb)

    @property
    def id(self) -> str:
        return ".".join(level for level in self if level is not None)


class Tally(NamedTuple):
    """One correctness check over what was cut: how many items failed, of how many, and the first that did."""

    failed: int
    total: int
    example: str


class Piece:
    """One document cut under one build: the hits retrieval returns and the scorer reads, the texts each entry is
    indexed by (several for multi-view; the dense and the BM25 index read the same ones), the segments and component
    referrers operation+component expands through, the o200k_base tokens of each hit (what injection counts), and
    the card's correctness checks on the cut."""

    def __init__(self, build: Build, graph: UnitGraph, window: int) -> None:
        self.graph = graph
        self.build = build
        self.window = window
        self.segments: list[Segment] = []
        self.referrers: dict[NodeId, tuple[NodeId, ...]] = {}
        self.oversized: int | None = None
        name, document = graph.document, graph.resolve("")
        if build.partition in ("window-512", "recursive-json"):
            if build.partition == "window-512":
                self.hits = cut_windows(name, document, window)
            else:
                self.hits = split_recursive_json(name, document, window)
                self.oversized = count_oversized(self.hits, window)
            self.texts = [(compose_chunk_text(hit, graph, build.breadcrumb),) for hit in self.hits]
        else:
            self.segments = list(_PARTITIONS[build.partition].partition(graph))
            self.hits = project_hits(graph, self.segments)
            builder = (
                LeafText(build.breadcrumb)
                if build.embedded_text is None
                else UnitText(build.embedded_text, build.breadcrumb)
            )
            self.texts = [tuple(builder.build(segment, graph)) for segment in self.segments]
            if build.partition == "operation+component":
                self.referrers = find_referrers(graph)
        self.tokens = [count_o200k_tokens(hit.text) for hit in self.hits]
        self.operations = [unit.id.partition("#")[2] for unit in graph.units if unit.type == "operation"]
        located = sorted((pointer, position) for position, hit in enumerate(self.hits) for pointer in hit.pointers)
        self._located = [pointer for pointer, _ in located]
        self._positions = [position for _, position in located]
        self.checks = self._check()
        self._truncated: dict[str, tuple[int, int]] = {}

    def find(self, root: str) -> set[int]:
        """The positions of the hits that count for the operation rooted at root: the scorer's overlap rule, narrowed
        by the sorted pointer index to the candidates it can hold (a covered pointer equal to the root, above it, or
        under it: "0" follows "/", so those under it sort between root/ and root0) and decided by the scorer's own
        function."""
        tokens = root.split("/")
        candidates: set[int] = set()
        for pointer in ("/".join(tokens[:end]) for end in range(1, len(tokens) + 1)):
            at = bisect_left(self._located, pointer)
            while at < len(self._located) and self._located[at] == pointer:
                candidates.add(self._positions[at])
                at += 1
        under = slice(bisect_left(self._located, root + "/"), bisect_left(self._located, root + "0"))
        candidates.update(self._positions[under])
        return {
            position
            for position in candidates
            if any(overlaps(pointer, root) for pointer in self.hits[position].pointers)
        }

    def _check(self) -> dict[str, Tally]:
        """The card's checks on the cut: every covered pointer resolves (RFC 6901); the hits cover every operation; a
        chunk's pointers are minimal, none inside another; under the long breadcrumb, each text's breadcrumb ends with
        its segment's pointer, or for a chunk with a pointer holding every covered pointer."""
        unresolved = []
        for hit in self.hits:
            for pointer in hit.pointers:
                try:
                    self.graph.resolve(pointer)
                except LookupError:
                    unresolved.append(pointer)
        uncovered = [root for root in self.operations if not self.find(root)]
        checks = {
            "pointers resolve": _tally(unresolved, sum(len(hit.pointers) for hit in self.hits)),
            "every operation covered": _tally(uncovered, len(self.operations)),
        }
        if not self.segments:
            nested = [hit.pointers for hit in self.hits if _is_nested(hit.pointers)]
            checks["chunk pointers minimal"] = _tally([str(pointers) for pointers in nested], len(self.hits))
        if self.build.breadcrumb == "long":
            checks["breadcrumb matches the pointer"] = _tally(self._list_crumb_mismatches(), len(self.hits))
        return checks

    def _list_crumb_mismatches(self) -> list[str]:
        mismatched = []
        for position, texts in enumerate(self.texts):
            if self.segments:
                segment = self.segments[position]
                pointer = segment.units[0].partition("#")[2] + (segment.leaf or "")
                if not all(text.startswith(f"{pointer}\n") or f" > {pointer}\n" in text for text in texts):
                    mismatched.append(pointer)
                continue
            hit = self.hits[position]
            crumb = texts[0].removesuffix(hit.text).removesuffix("\n").rpartition(" > ")[2]
            holds = all(p == crumb or p.startswith(crumb + "/") for p in hit.pointers)
            if crumb.startswith("/") and not holds:
                mismatched.append(crumb)
        return mismatched

    def count_truncated(self, embedder: Embedder) -> tuple[int, int]:
        """Of the piece's embedded texts, how many the model truncates, in its own tokens, and how many there are."""
        if embedder.model not in self._truncated:
            texts = [text for entry in self.texts for text in entry]
            self._truncated[embedder.model] = (sum(flag_truncated(embedder, texts, "document")), len(texts))
        return self._truncated[embedder.model]


def _tally(failures: list[str], total: int) -> Tally:
    return Tally(len(failures), total, failures[0] if failures else "")


def _is_nested(pointers: Sequence[str]) -> bool:
    """Whether a sorted, distinct set of pointers holds one inside another; an ancestor sorts just before its
    descendants, so neighbours suffice."""
    return any(b.startswith(a + "/") for a, b in pairwise(pointers))


class Scope:
    """The index of one query scope: the pieces of its files in one list, entry i being candidate i, with one indexed
    retriever per level and the scope's filter, each made on first use."""

    def __init__(self, pieces: Sequence[Piece]) -> None:
        self.pieces = pieces
        self.starts = list(np.cumsum([0, *(len(piece.hits) for piece in pieces)])[:-1])
        self.hits = [hit for piece in pieces for hit in piece.hits]
        self.tokens = [count for piece in pieces for count in piece.tokens]
        self.segments = [segment for piece in pieces for segment in piece.segments]
        self.referrers = {unit: refs for piece in pieces for unit, refs in piece.referrers.items()}
        self._entries = [Entry(texts=texts) for piece in pieces for texts in piece.texts]
        self._retrievers: dict[RetrieverLevel, Timed] = {}
        self._filter: RuleFilter | None = None

    def search(self, level: RetrieverLevel, embedder: Embedder) -> Timed:
        if level not in self._retrievers:
            retriever = Timed(build_retriever(level, embedder))
            retriever.index(self._entries)
            self._retrievers[level] = retriever
        return self._retrievers[level]

    def filter(self) -> RuleFilter:
        if self._filter is None:
            self._filter = RuleFilter([piece.graph for piece in self.pieces], self.hits)
        return self._filter

    def find(self, operation: Operation) -> set[int]:
        """The positions in the scope of the hits counting for the operation; none when its file is outside."""
        root = operation_root(operation)
        return {
            start + position
            for start, piece in zip(self.starts, self.pieces, strict=True)
            if piece.graph.document == operation.file
            for position in piece.find(root)
        }


class Embeddings:
    """One embedding model's vectors for the texts a run needs, in memory by (mode, text). Filling sends only what the
    cache lacks, shortest first so a batch pads little, and writes each batch to the cache as it returns, so a crash
    hours into a fill keeps what was embedded. clip shortens a text the endpoint would refuse as too long; the cache
    key is of the text sent. call_tokens bounds one model call: its texts times the longest one's tokens (the model
    pads a call to it), cut at the input limit."""

    def __init__(
        self,
        embedder: Embedder,
        cache: EmbeddingCache,
        clip: Callable[[str], str] | None = None,
        call_tokens: int = _BATCH_TOKENS,
    ) -> None:
        self.embedder = embedder
        self._cache = cache
        self._clip = clip
        self._call_tokens = call_tokens
        self._memo: dict[tuple[InputMode, str], np.ndarray] = {}
        self.sent_tokens = 0

    def _find_missing(self, texts: Iterable[str], mode: InputMode) -> tuple[list[str], list[str], list[int]]:
        """The texts not yet in memory, the text each sends, and the indexes of those the cache lacks."""
        wanted = [text for text in dict.fromkeys(texts) if (mode, text) not in self._memo]
        sent = [self._clip(text) for text in wanted] if self._clip else wanted
        found = self._cache.get([make_cache_key(self.embedder, mode, text) for text in sent])
        for text, vector in zip(wanted, found, strict=True):
            if vector is not None:
                self._memo[mode, text] = vector
        return wanted, sent, [i for i, vector in enumerate(found) if vector is None]

    def count_uncached(self, texts: Iterable[str], mode: InputMode) -> int:
        """Tokens the model would be sent to fill these texts."""
        _, sent, missing = self._find_missing(texts, mode)
        unique = list(dict.fromkeys(sent[i] for i in missing))
        return sum(self.embedder.count_tokens(unique, mode))

    def fill(self, texts: Iterable[str], mode: InputMode) -> None:
        wanted, sent, missing = self._find_missing(texts, mode)
        by_text: dict[str, list[int]] = {}
        for i in missing:
            by_text.setdefault(sent[i], []).append(i)
        unique = sorted(by_text, key=len)
        counts = self.embedder.count_tokens(unique, mode)
        batch: list[str] = []
        sizes: list[int] = []
        for text, count in [*zip(unique, counts, strict=True), (None, 0)]:
            if batch and (text is None or len(batch) == _BATCH_TEXTS or sum(sizes) + count > _BATCH_TOKENS):
                vectors = self._embed(batch, sizes, mode)
                self._cache.put([make_cache_key(self.embedder, mode, t) for t in batch], vectors)
                self.sent_tokens += sum(sizes)
                for sent_text, vector in zip(batch, vectors, strict=True):
                    for i in by_text[sent_text]:
                        self._memo[mode, wanted[i]] = vector
                batch, sizes = [], []
            if text is not None:
                batch.append(text)
                sizes.append(count)

    def _embed(self, texts: list[str], sizes: list[int], mode: InputMode) -> Vectors:
        """One cache batch in calls of at most call_tokens padded tokens."""
        calls: list[Vectors] = []
        start = 0
        while start < len(texts):
            end, longest = start + 1, min(sizes[start], self.embedder.input_limit)
            while end < len(texts):
                longest = max(longest, min(sizes[end], self.embedder.input_limit))
                if (end + 1 - start) * longest > self._call_tokens:
                    break
                end += 1
            calls.append(self.embedder.embed(texts[start:end], mode))
            start = end
        return np.concatenate(calls)

    def forget(self, mode: InputMode) -> None:
        self._memo = {key: vector for key, vector in self._memo.items() if key[0] != mode}

    def view(self, live: Embedder | None) -> Embedder:
        return _Remembered(self, live)

    def lookup(self, texts: Sequence[str], mode: InputMode) -> Vectors:
        return np.stack([self._memo[mode, text] for text in texts], dtype=np.float32)


class _Remembered(Embedder):
    """The embedder a retriever is given: vectors come from memory, so two runs over the same cached vectors rank
    alike. With live set, a query is also embedded by it and the result dropped, so the query latency the card
    measures includes embedding the query uncached (ruling R11d)."""

    def __init__(self, vectors: "Embeddings", live: Embedder | None) -> None:
        self._vectors = vectors
        self._live = live

    @property
    def model(self) -> str:
        return self._vectors.embedder.model

    @property
    def revision(self) -> str:
        return self._vectors.embedder.revision

    @property
    def input_limit(self) -> int:
        return self._vectors.embedder.input_limit

    def count_tokens(self, texts: Sequence[str], mode: InputMode) -> list[int]:
        return self._vectors.embedder.count_tokens(texts, mode)

    def embed(self, texts: Sequence[str], mode: InputMode) -> Vectors:
        if mode == "query" and self._live is not None:
            self._live.embed(texts, mode)
        return self._vectors.lookup(texts, mode)
