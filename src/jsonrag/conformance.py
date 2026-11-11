"""Conformance suites, one per behaviour contract, runnable against any implementation, experiment
variants included. Each check_ function raises ConformanceError naming the property that failed."""
import asyncio
import hashlib
import re
import secrets
from collections import Counter
from collections.abc import Callable, Sequence
from typing import get_args

import numpy as np
from pydantic import JsonValue

from jsonrag.contracts import InputMode, Segment, UnitGraph
from jsonrag.protocols import Adapter, CacheKey, Embedder, EmbeddingCache, Vectors
from jsonrag.provisional import Constraint, Entry, Filter, PartitionStrategy, Retriever, TextBuilder


class ConformanceError(AssertionError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ConformanceError(message)


def _resolves(document: JsonValue, pointer: str) -> bool:
    node = document
    for token in pointer.split("/")[1:]:
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and re.fullmatch(r"0|[1-9][0-9]*", token) and int(token) < len(node):
            node = node[int(token)]
        else:
            return False
    return True


def check_adapter(adapter: Adapter, document: JsonValue, uri: str) -> None:
    """Build one parsed document of the adapter's family and check the graph against the document."""
    sha256 = hashlib.sha256(uri.encode()).hexdigest()  # a stand-in: the adapter records the digest it is given
    graph = adapter.build(document, uri, sha256)
    _require(graph.document == uri and graph.sha256 == sha256, "the graph names another document or digest")
    version = adapter.detect(document)
    if version is None:
        _require(not graph.units and bool(graph.diagnostics), "an unreadable version yields units, or no diagnostic")
    units = {unit.id: unit for unit in graph.units}
    _require(len(units) == len(graph.units), "two units share an id")
    leaves = []
    for unit in graph.units:
        document_uri, _, root = unit.id.partition("#")
        _require(document_uri == uri and _resolves(document, root), f"{unit.id}: not a pointer into {uri}")
        _require(unit.version == version, f"{unit.id}: version {unit.version} is not the detected {version}")
        for child in unit.children:
            _require(child in units and units[child].parent == unit.id, f"{unit.id}: {child} names another parent")
        if unit.parent is not None:
            parent = units.get(unit.parent)
            _require(parent is not None and unit.id in parent.children, f"{unit.id}: its parent does not list it")
        for path in (*unit.filterable, *unit.text, *unit.other):
            _require(_resolves(document, root + path), f"{unit.id}: value at {path} is not in the document")
            leaves.append(root + path)
        for value in unit.inherited:
            source_root = value.source.partition("#")[2]
            _require(
                value.source in units and _resolves(document, source_root + value.path),
                f"{unit.id}: inherited value {value.source} {value.path} is not in the document",
            )
        for edge in unit.edges:
            _require(edge.source == unit.id, f"{unit.id}: holds an edge leaving {edge.source}")
            _require(edge.path is None or _resolves(document, root + edge.path), f"{unit.id}: no edge at {edge.path}")
            target_uri, _, target = (edge.target or "").partition("#")
            _require(target_uri != uri or _resolves(document, target), f"{unit.id}: no target {edge.target}")
    repeated = [leaf for leaf, count in Counter(leaves).items() if count > 1]
    _require(not repeated, f"leaves held twice: {repeated[:5]}")
    _require(adapter.build(document, uri, sha256) == graph, "a second build of the document differs")
    _require(UnitGraph.model_validate_json(graph.model_dump_json()) == graph, "the graph does not survive JSON")


def _agree(a: Vectors, b: Vectors) -> bool:
    """Per-text cosine of at least 0.999, the bound phase 0 set between two runs of one model."""
    if a.shape != b.shape:
        return False
    cosine = (a * b).sum(axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
    return bool((cosine >= 0.999).all())


def check_embedder(embedder: Embedder, texts: Sequence[str]) -> None:
    """Embed two or more sample texts in every input mode. Call it from synchronous code: it runs aembed."""
    _require(bool(embedder.model and embedder.revision), "the model id or revision is empty")
    _require(embedder.input_limit > 0, "the input limit is not positive")
    long_text = "word " * (2 * embedder.input_limit)
    for mode in get_args(InputMode):
        vectors = embedder.embed(texts, mode)
        _require(
            vectors.dtype == np.float32 and vectors.ndim == 2 and vectors.shape[0] == len(texts)
            and vectors.shape[1] > 0 and bool(np.isfinite(vectors).all()),
            f"{mode}: not one finite float32 row per text",
        )
        _require(_agree(embedder.embed(texts, mode), vectors), f"{mode}: a second embed differs")
        alone = embedder.embed(texts[-1:], mode)
        _require(_agree(alone, vectors[-1:]), f"{mode}: a text embedded alone differs from its row in a batch")
        _require(_agree(asyncio.run(embedder.aembed(texts, mode)), vectors), f"{mode}: aembed differs from embed")
        counts = embedder.count_tokens(texts, mode)
        _require(len(counts) == len(texts) and min(counts, default=1) > 0, f"{mode}: not one positive count per text")
        _require(
            embedder.count_tokens([long_text], mode)[0] > embedder.input_limit
            and embedder.embed([long_text], mode).shape[0] == 1,
            f"{mode}: a text past the input limit is not counted past it and embedded as one vector",
        )


def check_cache(open_cache: Callable[[], EmbeddingCache]) -> None:
    """open_cache opens the same store on every call; the suite writes fresh random keys into it."""
    key = CacheKey("conformance/model", "revision-a", "document", secrets.token_hex(32))
    keys = [key, key._replace(sha256=secrets.token_hex(32))]
    vectors = np.random.default_rng().random((2, 4), dtype=np.float32)
    cache = open_cache()
    _require(all(found is None for found in cache.get(keys)), "a key never put is found")
    cache.put(keys, vectors)
    for name, store in (("the cache", cache), ("a reopened cache", open_cache())):
        found = store.get(keys)
        _require(
            len(found) == len(keys)
            and all(v is not None and np.array_equal(v, row) for v, row in zip(found, vectors, strict=True)),
            f"{name} does not return the vectors put under their keys",
        )
    others = [key._replace(revision="revision-b"), key._replace(input_mode="query")]
    _require(all(found is None for found in cache.get(others)), "an entry is reused under another revision or mode")


def check_partition(strategy: PartitionStrategy, graph: UnitGraph) -> None:
    units = {unit.id: unit for unit in graph.units}
    segments = strategy.partition(graph)
    for segment in segments:
        _require(all(unit in units for unit in segment.units), f"segment {segment.units} names a unit not in the graph")
        if segment.leaf is not None:
            unit = units[segment.units[0]]
            paths = {*unit.filterable, *unit.text, *unit.other, *(edge.path for edge in unit.edges)}
            _require(segment.leaf in paths, f"segment leaf {segment.leaf} is not a leaf of {unit.id}")
    _require(list(strategy.partition(graph)) == list(segments), "a second partition of the graph differs")


def check_text_builder(builder: TextBuilder, graph: UnitGraph, segments: Sequence[Segment]) -> None:
    for segment in segments:
        texts = builder.build(segment, graph)
        _require(len(texts) > 0 and all(texts), f"segment {segment.units}: no embedded text, or an empty one")
        _require(list(builder.build(segment, graph)) == list(texts), f"segment {segment.units}: a second build differs")


def _split(entries: Sequence[Entry]) -> tuple[Constraint, set[int]]:
    """An exact-match constraint some entries meet and some do not, and the positions that meet it."""
    for entry in entries:
        for key, values in entry.filterable.items():
            for value in values:
                if isinstance(value, str | int | float | bool):
                    meeting = {i for i, other in enumerate(entries) if value in other.filterable.get(key, ())}
                    if len(meeting) < len(entries):
                        return Constraint(key=key, value=value), meeting
    raise ConformanceError("no filterable value that some sample entries hold and others do not")


def check_retriever(retriever: Retriever, entries: Sequence[Entry], queries: Sequence[str]) -> None:
    """Index two or more sample entries, some holding a filterable value the others lack, then rank them
    for each query over all, some and no candidates, and under that value as each kind of filter."""
    retriever.index(entries)
    for query in queries:
        for candidates in (range(len(entries)), range(0, len(entries), 2), range(0)):
            for k in (1, len(entries)):
                ranked = retriever.retrieve(query, k, candidates=candidates, explicit=(), extracted=())
                positions = [result.position for result in ranked]
                scores = [result.score for result in ranked]
                _require(
                    len(ranked) == min(k, len(candidates)) and len(set(positions)) == len(positions)
                    and set(positions) <= set(candidates),
                    f"{query!r}, k={k}: not min(k, candidates) distinct candidates",
                )
                _require(scores == sorted(scores, reverse=True), f"{query!r}, k={k}: not ranked best first")
    constraint, meeting = _split(entries)
    for query in queries:
        for explicit, extracted in (((constraint,), ()), ((), (constraint,))):
            ranked = retriever.retrieve(
                query, len(entries), candidates=range(len(entries)), explicit=explicit, extracted=extracted
            )
            positions = [result.position for result in ranked]
            _require(
                len(positions) == len(meeting) and set(positions) == meeting,
                f"{query!r} under {constraint}: ranks an entry it excludes, or drops one it keeps",
            )


def check_filter(filter_: Filter, queries: Sequence[str], entries: Sequence[Entry]) -> None:
    """Sample entries as for check_retriever: some hold a filterable value the others lack."""
    for query in queries:
        constraints = filter_.extract(query)
        _require(all(isinstance(c, Constraint) for c in constraints), f"{query!r}: extracted a non-constraint")
        _require(list(filter_.extract(query)) == list(constraints), f"{query!r}: a second extraction differs")
    _require(all(filter_.admits(entry.filterable, ()) for entry in entries), "an entry is refused under no constraints")
    constraint, meeting = _split(entries)
    _require(
        all(filter_.admits(entry.filterable, (constraint,)) == (i in meeting) for i, entry in enumerate(entries)),
        f"under {constraint}: admits an entry without the value, or refuses one with it",
    )
