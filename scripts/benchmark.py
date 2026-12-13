"""The realdata benchmark: the scale budgets, the pruned results per workload and direct
search on W-SOC, written as a markdown report and a JSON file beside it.

    uv run scripts/benchmark.py REPORT.md [--corpus eval/corpus/data]

github_api and stripe are built and queried with bge-base on this machine's CPU, each in a process of its own, so the
peak memory it reports is that document's. The cold-cache build embeds into a temporary cache directory, the warm-cache
build reads that directory once filled; the shared cache is only read, and by the parts that read cached vectors, never
written. Nothing is embedded for the pruned counts or the W-SOC figures: a vector the cache lacks is reported, not
fetched. Run it alone: the measured run, with its duration, build times and peak memory, is in
docs/research/jsonrag/core-benchmark.md.
"""

import argparse
import gc
import json
import logging
import math
import os
import platform
import re
import resource
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean

import numpy as np

from jsonrag import local_embedder, provisional
from jsonrag.context import assemble
from jsonrag.contracts import Hit, Segment
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.loader import load
from jsonrag.matching import Index, fuse, order_best_first
from jsonrag.openapi import OpenApiAdapter
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.protocols import Embedder
from jsonrag.provisional import Entry
from jsonrag.render import Renderer
from jsonrag.retriever import DEFAULT_CACHE_DIRECTORY, Retriever, load_default_embedder
from jsonrag.views import write_views
from jsonrag_eval.queries import CORPUS, Query, load_queries
from jsonrag_eval.scoring import score
from p1_retrieval.retrievers import Bm25Retriever, tokenize_default
from p1_retrieval.run import is_decisive
from p1_retrieval.texts import UnitText

TOP = 10  # the results of the P1 operating point that the benchmark ranks and counts
MINUTE = 60
GIGABYTE = 1024**3
BUDGETS = (
    ("Build, cold cache", "at most 15 minutes", 15 * MINUTE),
    ("Build, warm cache", "at most 3 minutes", 3 * MINUTE),
    ("Ranking p95", "at most 250 ms", 0.25),
    ("retrieve p95, cold memo", "at most 1 s", 1.0),
    ("Peak memory", "at most 3 GB", 3 * GIGABYTE),
)
LOAD_TARGET = 5.0  # seconds, the embedder's load included
BIG_DOCUMENTS = ("github_api.github.com.json", "stripe_spec3.json")
DECLARED_VERSION = re.compile(r"""^["']?(?:swagger|openapi)["']?\s*:\s*["']?(\d+\.\d+)""", re.MULTILINE)
RETRIEVERS = {"2.0": Swagger20Retriever, "3.0": OpenAPI30Retriever, "3.1": OpenAPI31Retriever}
EQUAL_WEIGHT = 0.5


@dataclass(frozen=True)
class Identity:
    model: str
    revision: str


BGE_BASE = Identity(local_embedder.BGE_BASE, local_embedder.BGE_BASE_REVISION)
BGE_SMALL = Identity(local_embedder.BGE_SMALL, local_embedder.BGE_SMALL_REVISION)


class MissingVectors(Exception):
    """The cache lacks vectors the figure needs."""


class CachedVectorsOnly(Embedder):
    """The identity of a model, which is all a cached vector needs. It never embeds, so nothing reaches a network."""

    def __init__(self, identity: Identity) -> None:
        self._identity = identity

    @property
    def model(self) -> str:
        return self._identity.model

    @property
    def revision(self) -> str:
        return self._identity.revision

    @property
    def input_limit(self) -> int:
        return 512

    def count_tokens(self, texts, mode):
        raise MissingVectors(f"{self.model} was asked to count {len(texts)} {mode} texts")

    def embed(self, texts, mode):
        raise MissingVectors(f"{self.model}: the cache at {DEFAULT_CACHE_DIRECTORY} lacks {len(texts)} {mode} texts")


DURATION_FORMAT = re.compile(r" in %(\.\d+)?f s$")  # the format of a duration line, before its arguments


@dataclass(frozen=True)
class Phase:
    name: str
    seconds: float


class PhaseLog(logging.Handler):
    """Collects the duration lines a build logs at DEBUG: "<phase> in <seconds> s", the seconds being the last argument.
    Every other record, such as the WARNING and INFO progress of a long embed, is no phase and is left out."""

    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.phases: list[Phase] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno != logging.DEBUG or not DURATION_FORMAT.search(str(record.msg)):
            return
        assert isinstance(record.args, tuple)
        self.phases.append(Phase(record.getMessage().rsplit(" in ", 1)[0], float(record.args[-1])))


@dataclass(frozen=True)
class Build:
    seconds: float
    phases: tuple[Phase, ...]


@dataclass(frozen=True)
class Measured:
    """One document, from its own process: a cold build, a warm build, the timed queries, then a save and a load of the
    file. `peak_bytes` is the process's ru_maxrss before the save and the load."""

    document: str
    operations: int
    cold: Build
    warm: Build
    ranking_queries: int
    ranking_p95_seconds: float
    retrieve_queries: int
    retrieve_p95_seconds: float
    peak_bytes: int
    loaded: Build
    save_seconds: float
    saved_bytes: int


@dataclass(frozen=True)
class Failed:
    document: str
    reason: str


def read_retriever_class(path: Path) -> type[Retriever]:
    """The retriever class of the version the file declares."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        document = json.loads(text)
        return RETRIEVERS[".".join(document.get("swagger", document.get("openapi")).split(".")[:2])]
    return RETRIEVERS[DECLARED_VERSION.search(text).group(1)]


def compute_p95(seconds: Sequence[float]) -> float:
    """Nearest rank."""
    return sorted(seconds)[math.ceil(0.95 * len(seconds)) - 1]


def measure_document(path: Path, corpus: Path) -> Measured:
    """In this process: the model loaded, a cold build, a warm build, then the timed queries on the warm retriever, then
    its save and a load of the file. The cold, the warm and the load figure each carry the model's load, which a process
    of its own pays once. Peak memory is read before the save and the load, so it stays the build's and the queries'."""
    log = PhaseLog()
    logger = logging.getLogger("jsonrag")
    logger.addHandler(log)
    logger.setLevel(logging.DEBUG)
    queries = [query.text for query in load_queries("w-big", root=corpus) if query.doc == path.name]
    retriever_class = read_retriever_class(path)
    started = time.perf_counter()
    embedder = load_default_embedder()
    load = Phase("loaded the embedder", time.perf_counter() - started)
    with tempfile.TemporaryDirectory(prefix="jsonrag-benchmark-cache-") as directory:
        builds = []
        for _ in ("cold", "warm"):
            log.phases.clear()
            started = time.perf_counter()
            retriever = retriever_class(path, embedder=embedder, cache_directory=Path(directory))
            seconds = time.perf_counter() - started + load.seconds
            builds.append(Build(seconds, (load, *log.phases)))
            if len(builds) == 1:
                del retriever
                gc.collect()  # the cold retriever must not be alive in the warm build's peak
        # Disjoint halves, so a timed query's vector is never in the cache already: the ranking includes the embedding.
        ranking_queries, retrieve_queries = queries[0::2], queries[1::2]
        ranking = []
        for query in ranking_queries:
            started = time.perf_counter()
            retriever._index.rank(query, "hybrid", TOP)
            ranking.append(time.perf_counter() - started)
        renderer = retriever._renderer
        eager = {key: result for key, result in renderer.memo.items() if key[1] == "default"}
        retrieval = []
        for query in retrieve_queries:
            renderer.memo, renderer.stub_memo, renderer.unexpanded = dict(eager), {}, {}
            started = time.perf_counter()
            retriever.retrieve(query)
            retrieval.append(time.perf_counter() - started)
        peak_bytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        target = Path(directory) / "saved-build.zip"
        started = time.perf_counter()
        retriever.save(target)
        save_seconds = time.perf_counter() - started
        saved_bytes = target.stat().st_size
        operations = len(retriever._primary)
        del retriever, renderer, eager
        gc.collect()
        log.phases.clear()
        started = time.perf_counter()
        retriever_class.load(target, embedder=embedder, cache_directory=Path(directory))
        loaded = Build(time.perf_counter() - started + load.seconds, (load, *log.phases))
    return Measured(
        path.name,
        operations,
        builds[0],
        builds[1],
        len(ranking),
        compute_p95(ranking),
        len(retrieval),
        compute_p95(retrieval),
        peak_bytes,
        loaded,
        save_seconds,
        saved_bytes,
    )


def run_worker(path: Path, corpus: Path) -> Measured | Failed:
    """One document in a process of its own. A crash, a timeout or a result nobody wrote is a Failed, never a pass."""
    with tempfile.TemporaryDirectory(prefix="jsonrag-benchmark-result-") as directory:
        result = Path(directory) / "result.json"
        command = [sys.executable, __file__, "--measure", str(path), "--result", str(result), "--corpus", str(corpus)]
        try:
            finished = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=2 * 60 * MINUTE,
                check=False,
                env={**os.environ, "HF_HUB_OFFLINE": "1"},  # bge-base is on disk; nothing may be downloaded
            )
        except subprocess.TimeoutExpired:
            return Failed(path.name, "the process did not finish in 2 hours")
        if finished.returncode != 0 or not result.is_file():
            return Failed(path.name, f"the process exited {finished.returncode}: {finished.stderr.strip()[-600:]}")
        data = json.loads(result.read_text(encoding="utf-8"))
    builds = {
        key: Build(data[key]["seconds"], tuple(Phase(**phase) for phase in data[key]["phases"]))
        for key in ("cold", "warm", "loaded")
    }
    return Measured(**{**data, **builds})


@dataclass(frozen=True)
class Operation:
    file: str
    pointer: str
    texts: tuple[str, ...]


@dataclass
class Scope:
    """A query scope: the retrievers of its files, each with a renderer of its own for the lists, and the operations of
    all of them in file order."""

    directory: Path
    files: tuple[str, ...]
    retrievers: dict[str, Retriever]
    renderers: dict[str, Renderer]
    operations: list[Operation]


class StandInEmbedder(Embedder):
    """Names no model, so a retriever built with it reads no cache and embeds its view texts as ones: the retrievers of
    the pruned counts and of direct search need the document, its graph, its renders and its leaf table, and the
    lists are ranked by an Index over cached vectors. The manifest of the shared cache holds tens of thousands of
    lines, which a retriever per file would parse each time."""

    model = ""
    revision = ""
    input_limit = 512

    def count_tokens(self, texts, mode):
        return [1] * len(texts)

    def embed(self, texts, mode):
        return np.ones((len(texts), 1), dtype=np.float32)


def open_scope(files: tuple[str, ...], workload_directory: Path) -> Scope:
    retrievers = {}
    for file in files:
        path = workload_directory / file
        retrievers[file] = read_retriever_class(path)(path, embedder=StandInEmbedder())
    renderers = {
        file: Renderer(retriever.document, retriever.graph, retriever.adapter.mapping)
        for file, retriever in retrievers.items()
    }
    operations = [
        Operation(file, pointer, write_views(renderers[file], pointer))
        for file in files
        for pointer in renderers[file].list_primary()
    ]
    return Scope(workload_directory, files, retrievers, renderers, operations)


def is_recorded(query: Query, operations: int) -> bool:
    """Whether a query is one of the recorded figures' queries: W-SOC's all, W-BIG's first 100 by the number in its id,
    W-GURU's decision set."""
    if query.workload == "w-big":
        return int(query.id.rpartition("-")[2]) <= 100
    return query.workload == "w-soc" or is_decisive(query, "own", operations)


Ranked = list[tuple[int, float]]


def rank_all(index: Index, query: str) -> tuple[Ranked, Ranked, Ranked]:
    """The first TOP of dense, of the default hybrid, and of the hybrid at equal weight, as (position, score)."""
    dense, lexical = index.score_dense(query), index.score_lexical(query)
    dense_first, hybrid_first, equal_first = (
        [(position, float(scores[position])) for position in order_best_first(scores)[:TOP]]
        for scores in (dense, fuse(dense, lexical), fuse(dense, lexical, EQUAL_WEIGHT))
    )
    return dense_first, hybrid_first, equal_first


@dataclass
class Pruned:
    """What the lists of one workload under one ranking held."""

    lists: int = 0
    results: int = 0
    pruned_results: int = 0
    lists_with_one: int = 0


def count_pruned(scope: Scope, ranked: Ranked) -> int:
    """The results of the list for this ranking that are pruned to their cap. A scope of one file goes through the
    product's list builder, with no budget; a scope of several files has no one renderer, so a result counts when its
    unit's own default render is pruned, which is an upper bound (the builder can send such a unit as a stub)."""
    if len(scope.files) == 1:
        (file,) = scope.files
        context = assemble(
            scope.renderers[file],
            scope.retrievers[file].card,
            [provisional.Ranked(position, value) for position, value in ranked],
            [operation.pointer for operation in scope.operations],
            None,
            size=len(scope.operations),
            cap=TOP,
        )
        return sum(match.is_pruned for match in context.results)
    return sum(
        scope.renderers[scope.operations[position].file].get(scope.operations[position].pointer).is_pruned
        for position, _ in ranked
    )


def recall_of(query: Query, scope: Scope, positions: Sequence[int]) -> float:
    hits = [
        Hit(
            document=scope.operations[p].file, pointers=(scope.operations[p].pointer,), text=scope.operations[p].pointer
        )
        for p in positions
    ]
    return score(query, hits, ks=(TOP,)).recall[TOP]


def list_direct_operations(scope: Scope, text: str) -> list[int]:
    """The positions of the first TOP operations direct search finds for a keyword over keys and values: each file is
    searched with a limit past every unit it has, the hits of all files are walked by relevance (a tie keeps file order,
    then each file's own order), a hit in an operation counts it, a hit outside every operation counts the operations
    that reach it in document order, and an operation counts once, at its first place."""
    where = {(operation.file, operation.pointer): place for place, operation in enumerate(scope.operations)}
    hits = [
        (file, hit)
        for file in scope.files
        for hit in scope.retrievers[file].search(text, limit=len(scope.retrievers[file].graph.units))
    ]
    hits.sort(key=lambda found: -(found[1].score or 0.0))
    walked: dict[int, None] = {}
    for file, hit in hits:
        for pointer in (hit.pointer,) if hit.reached_by is None else hit.reached_by:
            walked.setdefault(where[(file, pointer)], None)
    return list(walked)[:TOP]


@dataclass
class Counted:
    """A workload's pruned counts, by ranking, and for W-SOC the recall@10 of each figure, by name."""

    workload: str
    queries: int = 0
    pruned: dict[str, Pruned] = field(default_factory=lambda: {"dense": Pruned(), "hybrid": Pruned()})
    recalls: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    unmeasured: dict[str, str] = field(default_factory=dict)


def write_terse_long(scope: Scope) -> list[tuple[str, ...]]:
    """The text of each operation that P1's bm25-default cell indexed (terse, long breadcrumb), from P1's own builder
    over the unit graph the experiment record builds, from the file read by the legacy loader."""
    builder = UnitText("terse", "long")
    texts = {}
    for file in scope.files:
        source = load(scope.directory, file)
        graph = OpenApiAdapter().build(source.document, file, source.sha256)
        for unit in graph.units:
            if unit.type == "operation":
                texts[file, unit.id.partition("#")[2]] = builder.build(Segment(units=(unit.id,), leaf=None), graph)
    return [texts[operation.file, operation.pointer] for operation in scope.operations]


def count_workload(workload: str, corpus: Path) -> Counted:
    """Every scope of the workload, ranked over cached bge-base vectors only. The first vector the cache lacks stops the
    workload with that said; one that bge-small lacks only drops the bge-small figures."""
    counted = Counted(workload)
    directory = corpus / workload
    scopes = defaultdict(list)
    for query in load_queries(workload, root=corpus):
        scopes[query.scope].append(query)
    base = CachedVectorsOnly(BGE_BASE)
    cache = FileEmbeddingCache(DEFAULT_CACHE_DIRECTORY)
    for files, asked in scopes.items():
        scope = open_scope(files, directory)
        queries = [query for query in asked if is_recorded(query, len(scope.operations))]
        if not queries:
            continue
        views = [operation.texts for operation in scope.operations]
        index = Index(views, base, cache)
        counted.queries += len(queries)
        for query in queries:
            dense, hybrid, _ = rank_all(index, query.text)
            for name, ranked in (("dense", dense), ("hybrid", hybrid)):
                tally = counted.pruned[name]
                pruned = count_pruned(scope, ranked)
                tally.lists += 1
                tally.results += len(ranked)
                tally.pruned_results += pruned
                tally.lists_with_one += pruned > 0
        if workload == "w-soc":
            count_soc_figures(counted, scope, queries, index, cache)
    return counted


def count_soc_figures(
    counted: Counted, scope: Scope, queries: Sequence[Query], base_index: Index, cache: FileEmbeddingCache
) -> None:
    """Adds this scope's queries to each W-SOC figure, every one over the same queries."""
    small_index = None
    if "small-dense" not in counted.unmeasured:
        try:
            small_index = Index(
                [operation.texts for operation in scope.operations], CachedVectorsOnly(BGE_SMALL), cache
            )
        except MissingVectors as error:
            counted.unmeasured["small-hybrid"] = counted.unmeasured["small-dense"] = str(error)
    lexical = Bm25Retriever(tokenize_default)
    lexical.index([Entry(texts=texts) for texts in write_terse_long(scope)])
    for query in queries:
        base_dense, base_hybrid, _ = rank_all(base_index, query.text)
        figures = {
            "direct": list_direct_operations(scope, query.text),
            "base-hybrid": [position for position, _ in base_hybrid],
            "base-dense": [position for position, _ in base_dense],
            "bm25-default": [
                found.position
                for found in lexical.retrieve(
                    query.text, TOP, candidates=range(len(scope.operations)), explicit=(), extracted=()
                )
            ],
        }
        if small_index is not None:
            try:
                small_dense, _, small_equal = rank_all(small_index, query.text)
            except MissingVectors as error:
                counted.unmeasured["small-hybrid"] = counted.unmeasured["small-dense"] = str(error)
                small_index = None
            else:
                figures["small-hybrid"] = [position for position, _ in small_equal]
                figures["small-dense"] = [position for position, _ in small_dense]
        for name, positions in figures.items():
            counted.recalls[name].append(recall_of(query, scope, positions))


def read_values(result: Measured) -> tuple[float, ...]:
    """The measured value of each of BUDGETS, in its order."""
    return (
        result.cold.seconds,
        result.warm.seconds,
        result.ranking_p95_seconds,
        result.retrieve_p95_seconds,
        result.peak_bytes,
    )


def list_missed(results: Sequence[Measured | Failed]) -> list[str]:
    """Each budget a document missed or did not measure, for the exit status."""
    return [
        f"{result.document}: {label}"
        for result in results
        for place, (label, _, budget) in enumerate(BUDGETS)
        if isinstance(result, Failed) or read_values(result)[place] > budget
    ]


def write_budget_table(results: Sequence[Measured | Failed]) -> list[str]:
    lines = [
        "| Budget | Limit | " + " | ".join(result.document for result in results) + " |",
        "|---|---|" + "---|" * len(results),
    ]
    for place, (label, limit, budget) in enumerate(BUDGETS):
        cells = []
        for result in results:
            if isinstance(result, Failed):
                cells.append("not measured")
                continue
            value = read_values(result)[place]
            if place == len(BUDGETS) - 1:
                shown = f"{value / GIGABYTE:.2f} GB"
            else:
                shown = f"{value:.1f} s" if value >= 1 else f"{value * 1000:.0f} ms"
            cells.append(f"{shown} ({'pass' if value <= budget else 'FAIL'})")
        lines.append(f"| {label} | {limit} | " + " | ".join(cells) + " |")
    return lines


def write_load_table(results: Sequence[Measured | Failed]) -> list[str]:
    def cells(show: Callable[[Measured], str]) -> str:
        return " | ".join("not measured" if isinstance(result, Failed) else show(result) for result in results)

    lines = [
        "| Saved build | Target | " + " | ".join(result.document for result in results) + " |",
        "|---|---|" + "---|" * len(results),
        f"| Load, the embedder's load included | at most {LOAD_TARGET:.0f} s | "
        + cells(lambda r: f"{r.loaded.seconds:.1f} s ({'within' if r.loaded.seconds <= LOAD_TARGET else 'OVER'})")
        + " |",
        "| Build with cached vectors, measured again | | " + cells(lambda r: f"{r.warm.seconds:.1f} s") + " |",
        "| Save | | " + cells(lambda r: f"{r.save_seconds:.1f} s") + " |",
        "| File | | " + cells(lambda r: f"{r.saved_bytes / 1024**2:.1f} MiB") + " |",
        "",
        (
            "Load is the time `Class.load(path)` takes in the document's process after its warm build, with bge-base "
            "already loaded by the script (its load time, the first phase row, is added). The build with cached "
            "vectors is the warm build of the budgets above, from this run. Reported, not gated: no test asserts a time."
        ),
        "",
    ]
    return lines


def write_phase_tables(results: Sequence[Measured | Failed]) -> list[str]:
    lines = []
    for result in results:
        if isinstance(result, Failed):
            continue
        lines += [
            f"### {result.document}, {result.operations} operations",
            "",
            "| Phase | Cold | Warm |",
            "|---|---|---|",
        ]
        cold, warm = ({phase.name: phase.seconds for phase in build.phases} for build in (result.cold, result.warm))
        for name in cold:
            lines.append(f"| {name} | {cold[name]:.2f} s | {warm.get(name, float('nan')):.2f} s |")
        lines += [f"| the build in all | {result.cold.seconds:.2f} s | {result.warm.seconds:.2f} s |", ""]
    return lines


BUDGET_NOTES = (
    "- Each document is measured in a process of its own: a cold build, a warm build, the timed queries, then a save "
    "and a load of the file. Peak memory is that process's ru_maxrss up to the end of the timed queries, before the "
    "save and the load, in GB of 1024^3 bytes.\n"
    "- Cold cache: the build embeds into a fresh temporary cache directory. Warm cache: the same build over that "
    "directory once the cold build filled it. The shared cache under ~/.cache/jsonrag is not used.\n"
    "- Both builds are timed from the constructor call and each adds the time the process took to load bge-base (the "
    "first line of each phase table), which a process of its own pays once.\n"
)
RANKING_NOTES = (
    "- Ranking p95 times the ranking step alone: the hybrid ranking of a query over the document's index, the query's "
    "embedding included, with no assembly.\n"
    "- retrieve p95 times `retrieve(query)` with no budget over a memo that holds only the eager default renders the "
    "build wrote: each query starts with no share render and no stub, so the list's own renders are in the time.\n"
)
PRUNED_NOTES = (
    "Lists are the top 10 of the recorded queries, no budget, over cached bge-base vectors. dense is the ranking of "
    "the recall parity test; hybrid is the default (0.75 dense, 0.25 bm25-ident). The W-GURU decision set, W-BIG's "
    "first 100 queries per document and all of W-SOC are counted.\n\n"
    "W-GURU and W-BIG scopes are one document, whose lists come from the product's list builder. A W-SOC scope is a "
    "domain's service files, which no one retriever holds: there a result counts as pruned when its unit's own default "
    "render is pruned, an upper bound.\n"
)
SOC_NOTES = (
    "recall@10 of the gold operations over the same queries. Direct search: a keyword search with each query's text "
    "over keys and values, each service file searched on its own with a limit past all its units, the hits of the "
    "files walked by relevance (the leaf table's bm25 score), a hit in an operation counting it, a hit outside every "
    "operation counting its `reached_by` operations in document order, a path match counting the operations under it, "
    "each operation once, recall over the first 10.\n"
)
# Per figure: its label, its embedder and weight, the recorded figure it is read against.
SOC_FIGURES = {
    "direct": ("direct search", "none", "no figure"),
    "base-hybrid": ("default hybrid", "bge-base, 0.75 dense / 0.25 bm25-ident", "0.755"),
    "base-dense": ("dense", "bge-base", "0.708"),
    "small-hybrid": ("hybrid", "bge-small, equal weight 0.5 / 0.5", "0.806"),
    "small-dense": ("dense", "bge-small", "0.691"),
    "bm25-default": ("bm25-default alone", "no model; terse text, long breadcrumb (P1's cell)", "0.831"),
}


def write_report(
    results: Sequence[Measured | Failed], counted: Sequence[Counted | Failed], corpus: Path, started: datetime
) -> str:
    halves = [(result.ranking_queries, result.retrieve_queries) for result in results if isinstance(result, Measured)]
    lines = [
        "# Realdata benchmark: scale budgets, pruned results and direct search on W-SOC",
        "",
        (
            f"Run {started:%Y-%m-%d %H:%M} UTC ({platform.machine()}, Python {platform.python_version()}), "
            f"corpus {corpus}. Embedder for the budgets: {BGE_BASE.model} at {BGE_BASE.revision}, on the CPU."
        ),
        "",
        "## Scale budgets",
        "",
        *write_budget_table(results),
        "",
        *(f"- {result.document} was not measured: {result.reason}" for result in results if isinstance(result, Failed)),
        BUDGET_NOTES
        + "- Queries: each document's own rows of W-BIG's queries.jsonl, split into two disjoint halves by position (even "
        "to ranking, odd to retrieve), so no timed query's vector is in the cache and the query's embedding is in "
        f"each time. Queries per document, ranking and retrieve: {'; '.join(f'{a} and {b}' for a, b in halves)}. p95 is "
        "the nearest rank.\n" + RANKING_NOTES,
        "## Saved build load",
        "",
        *write_load_table(results),
        "## Where a build's time goes",
        "",
        (
            "One line per phase a build logs at DEBUG through the standard library logging module, read by a handler. "
            "The first row, loaded the embedder, is the script's own timing beside the logged phases: it loads the "
            "model itself, outside the constructor, to time it, and passes it in."
        ),
        "",
        *write_phase_tables(results),
        "## Results pruned to their cap",
        "",
        PRUNED_NOTES,
        "| Workload | Ranking | Queries | Results pruned | Lists holding one |",
        "|---|---|---|---|---|",
    ]
    soc = None
    for item in counted:
        if isinstance(item, Failed):
            lines.append(f"| {item.document} | not measured: {item.reason} | | | |")
            continue
        soc = item if item.workload == "w-soc" else soc
        for name, tally in item.pruned.items():
            lines.append(
                f"| {item.workload} | {name} | {item.queries} | {tally.pruned_results} of {tally.results} "
                f"| {tally.lists_with_one} of {tally.lists} |"
            )
    lines += ["", "## W-SOC: direct search beside default matching (reported, not gated)", ""]
    if soc is None:
        lines.append("Not measured: see the pruned table.")
        return "\n".join(lines) + "\n"
    lines += [SOC_NOTES, "| Figure | Embedder and weight | Measured | Recorded |", "|---|---|---|---|"]
    for key, (label, embedder, recorded) in SOC_FIGURES.items():
        measured = (
            f"{fmean(soc.recalls[key]):.3f} over {len(soc.recalls[key])} queries"
            if soc.recalls[key] and key not in soc.unmeasured
            else f"not measured: {soc.unmeasured.get(key, 'no queries')}"
        )
        lines.append(f"| {label} | {embedder} | {measured} | {recorded} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("report", nargs="?", type=Path)
    parser.add_argument("--corpus", type=Path, default=CORPUS)
    parser.add_argument("--measure", type=Path, help="internal: measure one document and write --result")
    parser.add_argument("--result", type=Path, help="internal")
    arguments = parser.parse_args()
    if not arguments.measure and arguments.report is None:
        parser.error("the report path is required: it is written after all of the run")
    if arguments.measure:
        arguments.result.write_text(json.dumps(asdict(measure_document(arguments.measure, arguments.corpus))))
        return
    started = datetime.now(UTC)
    results = [run_worker(arguments.corpus / "w-big" / name, arguments.corpus) for name in BIG_DOCUMENTS]
    counted = []
    for workload in ("w-guru", "w-big", "w-soc"):
        try:
            counted.append(count_workload(workload, arguments.corpus))
        except MissingVectors as error:
            counted.append(Failed(workload, str(error)))
    arguments.report.write_text(write_report(results, counted, arguments.corpus, started), encoding="utf-8")
    arguments.report.with_suffix(".json").write_text(
        json.dumps({"budgets": [asdict(r) for r in results], "counted": [asdict(c) for c in counted]}, indent=1)
    )
    missed = list_missed(results)
    print(f"report written to {arguments.report}; budgets missed or not measured: {missed or 'none'}")
    sys.exit(1 if missed else 0)


if __name__ == "__main__":
    main()
