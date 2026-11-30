"""The P1-retrieval card's one run entry point (spec requirement 9). One TOML configuration; every stage of the card
in one run, the pre-registered decision rule applied between stages with no person choosing: the grid on W-GURU and
its conditional short-breadcrumb cells, the confirmation, and the embedding re-check through the client factory. A
recorded run (the default) writes the result tables, the cost log and the manifest in the card's directory, runs the
R analysis and writes VERDICT.md; a scratch run writes none of them and is never a fallback. Run:
    python -m p1_retrieval.run <configuration.toml> [--scratch]
"""

import argparse
import json
import random
import re
import resource
import subprocess
import tempfile
import time
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal, NamedTuple, TypedDict

import tiktoken
from pydantic import Field

from jsonrag.contracts import Diagnostic, Frozen, UnitGraph
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.loader import load
from jsonrag.local_embedder import LocalEmbedder
from jsonrag.openapi import OpenApiAdapter
from jsonrag.protocols import Embedder
from jsonrag.remote import BACKOFF_SECONDS, ProviderError, ProviderPreferences
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.contracts import FailedCell
from jsonrag_eval.queries import Query, Workload, load_queries
from jsonrag_eval.routing import Provider
from jsonrag_eval.runs import RunEnd, RunPermit, RunRefused, check_recordable, finish_run
from jsonrag_eval.scoring import Strata, stratify
from jsonrag_eval.spend import CostLog, SpendCapReached
from p1_retrieval.analysis import DEFAULT_SEED, DEFAULT_TIMEOUT, find_missing_r, read_r_versions, run_analysis
from p1_retrieval.chunkers import calibrate_window
from p1_retrieval.contracts import CONTRACTS, Cell, CellSummary, FilterLevel, PartitionLevel, PerQueryRow, Stage
from p1_retrieval.decision import COMPARATOR, CONTROL, GridDecision, decide
from p1_retrieval.indexes import LOCAL_CALL_TOKENS, Build, Embeddings, Piece, Scope
from p1_retrieval.measures import Answer, answer, summarize, write_rows
from p1_retrieval.retrievers import RETRIEVER_LEVELS, RetrieverLevel
from p1_retrieval.texts import EMBEDDED_TEXT_LEVELS, BreadcrumbLevel
from p1_retrieval.verdict import SUMMARIES, Ruling, write_verdict

CARD = Path(__file__).parents[2]
REPO = CARD.parents[2]
_SCHEMA_BLIND_OR_LEAF: tuple[PartitionLevel, ...] = ("window-512", "recursive-json", "leaf")
_UNIT_PARTITIONS: tuple[PartitionLevel, ...] = ("operation", "operation+component")
_GRID_BREADCRUMBS: tuple[BreadcrumbLevel, ...] = ("none", "long")
_FILTER_LEVELS: tuple[FilterLevel, ...] = ("off", "on")
_RECHECK_WORKLOADS: tuple[Workload, ...] = ("w-guru", "w-rest", "w-big")
QUERY_CONFIGURATIONS: tuple[tuple[RetrieverLevel, FilterLevel], ...] = (
    ("bm25-default", "off"),
    *((r, f) for r in RETRIEVER_LEVELS[1:] for f in _FILTER_LEVELS),
)
POOL_SIZES = (1, 10, 30)
CORPUS = "eval/corpus/data"
# Conditions are named in the per-query table and the summaries; "own" is the query's own scope.
CONFIRMATION: tuple[tuple[Workload, str], ...] = (
    ("w-rest", "own"),
    ("w-soc", "own"),
    ("w-big", "own"),
    ("w-guru", "w-guru-all"),
    ("w-big", "w-big-all"),
    *(("w-guru", f"pool-{size}") for size in POOL_SIZES),
)
# OpenAI's embedding models read cl100k_base tokens and refuse an input over their limit instead of truncating it.
_RECHECK_ENCODING = tiktoken.get_encoding("cl100k_base")


class RecheckConfig(Frozen):
    """The embedding re-check's endpoint, read from the configuration's [recheck] table."""

    provider: Provider
    base_url: str | None = None
    model: str
    revision: str
    input_limit: int
    data_collection: Literal["allow", "deny"] | None = None
    cap_usd: float
    price_per_token: float
    backoff_seconds: float = BACKOFF_SECONDS
    keys: str
    key: str


class ScratchSlice(Frozen):
    """A scratch run's subset, read from the configuration's [scratch] table: only these documents' queries (doc as
    queries.jsonl names it, by workload; a workload left out keeps all, an empty list runs none), the first queries
    of each document by id, and these grid cells by id. A recorded run refuses it."""

    documents: dict[Workload, tuple[str, ...]] = Field(default_factory=dict)
    queries: int | None = None
    cells: tuple[str, ...] = ()


class Config(Frozen):
    """The run configuration. The corpus, the orchestrator's rulings files and the implement ledgers VERDICT.md lists
    rulings from are found relative to the main checkout, directory relative to this checkout; ~ is the home
    directory."""

    directory: str = str(CARD.relative_to(REPO))
    cache: str
    budget_minutes: float = 240
    rulings: tuple[str, ...] = ()
    ledgers: tuple[str, ...] = ()
    recheck: RecheckConfig
    scratch: ScratchSlice | None = None


class Corpus(NamedTuple):
    """One workload as a run reads it."""

    queries: list[Query]
    graphs: dict[str, UnitGraph]
    operations: dict[str, int]
    strata: dict[str, Strata]


class Measured(TypedDict, total=False):
    """What a run computed, for the [measured] table of the configuration as run."""

    window: int
    window_exceeding_share: float
    recursive_json_chunks: int
    recursive_json_over_window: int
    recheck_projected_usd: float
    recheck_projected_usd_no_w_big: float
    recheck_w_big: str
    R: str
    lme4: str
    emmeans: str


class Outcome(NamedTuple):
    status: Literal["complete", "partial", "stopped"]
    summaries: list[CellSummary]
    rows: dict[Stage, list[PerQueryRow]]
    failed: list[FailedCell]
    measured: Measured


def find_main_checkout() -> Path:
    """The main checkout, the parent of git's common directory: the corpus and the ledgers live there, outside any
    worktree."""
    done = subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return Path(done.stdout.strip()).parent


def read_key(path: Path, name: str) -> str:
    """One key from a KEY=value file, without touching the environment."""
    for line in path.read_text().splitlines():
        key, _, value = line.partition("=")
        if key.strip() == name:
            return value.strip().strip("\"'")
    raise KeyError(f"{path} holds no {name}")


_ORCHESTRATOR_RULING = re.compile(r"^(R\d+) (.+)$")
_LEDGER_RULING = re.compile(r"^\s*(?:- )?Ruling: (.+)$")


def read_rulings(path: Path) -> list[Ruling]:
    """The orchestrator's rulings file: a ruling opens with "R<n> <title>" at the start of a line and runs to the next
    one; it is flagged when its text says FLAG FOR GATE 2 (ruling R25d)."""
    blocks: list[tuple[str, str, list[str]]] = []
    for line in path.read_text().splitlines():
        if found := _ORCHESTRATOR_RULING.match(line):
            blocks.append((found[1], found[2], []))
        elif blocks:
            blocks[-1][2].append(line.strip())
    texts = ["\n".join(lines).strip() for _, _, lines in blocks]
    return [
        Ruling(key=key, title=title, text=text, is_flagged="FLAG FOR GATE 2" in f"{title} {text}")
        for (key, title, _), text in zip(blocks, texts, strict=True)
    ]


def read_ledger_rulings(path: Path) -> list[Ruling]:
    """An implement ledger's rulings, "Ruling: <what> - <why> - <cost if wrong>" continued by indented lines, keyed
    "#<ledger> implementer <i>" and titled by what they rule."""
    blocks: list[list[str]] = []
    is_open = False
    for line in path.read_text().splitlines():
        if found := _LEDGER_RULING.match(line):
            blocks.append([found[1]])
            is_open = True
        elif is_open and line[:1].isspace() and line.strip():
            blocks[-1].append(line.strip())
        else:
            is_open = False
    return [
        Ruling(key=f"#{path.stem} implementer {i}", title=lines[0].partition(" - ")[0], text=" ".join(lines))
        for i, lines in enumerate(blocks, 1)
    ]


def expand_grid() -> list[Cell]:
    """The card's 154 cells: 22 index builds, each under the 7 query configurations."""
    builds = [Build(p, None, h) for p in _SCHEMA_BLIND_OR_LEAF for h in _GRID_BREADCRUMBS]
    builds += [Build(p, e, h) for p in _UNIT_PARTITIONS for e in EMBEDDED_TEXT_LEVELS for h in _GRID_BREADCRUMBS]
    return [
        Cell(partition=p, embedded_text=e, breadcrumb=h, retriever=r, filter=f)
        for p, e, h in builds
        for r, f in QUERY_CONFIGURATIONS
    ]


def list_confirmation(decision: GridDecision) -> list[Cell]:
    """The carried configurations, the control cell, operation + full + dense, and each carried configuration's
    H = none twin where its H is not none, so the breadcrumb fallback can be judged (ruling R25b)."""
    twins = [cell.model_copy(update={"breadcrumb": "none"}) for cell in decision.carried if cell.breadcrumb != "none"]
    return list(dict.fromkeys([*decision.carried, CONTROL, COMPARATOR, *twins]))


def list_recheck(decision: GridDecision) -> list[Cell]:
    """The carried configurations, then the best E = full and the best H = long cell."""
    named = (decision.best_full, decision.best_long)
    return list(dict.fromkeys([*decision.carried, *(cell for cell in named if cell is not None)]))


def is_decisive(query: Query, condition: str, operations: int) -> bool:
    """The card's decision set: own-scope W-GURU queries on documents with more than 10 operations, and own-scope
    W-REST and W-SOC (Addendum 1 D)."""
    if condition != "own":
        return False
    return query.workload in ("w-rest", "w-soc") or (query.workload == "w-guru" and operations > 10)


def write_table(rows: Sequence[PerQueryRow]) -> str:
    """A per-query table: tab-separated, headed by the contract's field names, null as an empty field."""
    header = list(PerQueryRow.model_fields)
    lines = ["\t".join(header)]
    for row in rows:
        values = row.model_dump(mode="json")
        lines.append("\t".join("" if values[name] is None else str(values[name]) for name in header))
    return "\n".join(lines) + "\n"


class CardRun:
    """One run of the card. report receives a line for each stage, index build and decision as the run goes."""

    def __init__(self, config: Config, cost_log: CostLog, report: Callable[[str], None]) -> None:
        self.config = config
        self.report = report
        self.main = find_main_checkout()
        self.cost_log = cost_log
        self.local = LocalEmbedder()
        self.cache = FileEmbeddingCache(Path(config.cache).expanduser())
        self.vectors = Embeddings(self.local, self.cache, call_tokens=LOCAL_CALL_TOKENS)
        self.diagnostics: dict[str, tuple[Diagnostic, ...]] = {}
        self.summaries: list[CellSummary] = []
        self.rows: dict[Stage, list[PerQueryRow]] = {}
        self.failed: list[FailedCell] = []
        self.measured: Measured = {}
        self._corpora: dict[Workload, Corpus] = {}
        self.window = 0
        recheck = config.recheck
        self.key = read_key(Path(recheck.keys).expanduser(), recheck.key)
        # Every re-check client is built now, before any embedding: the routing guard refuses W-REST content to an
        # endpoint it forbids at construction, so a bad configuration stops the run before the endpoint sees a request.
        self.remote: dict[Workload, Embeddings] = {workload: self._connect(workload) for workload in _RECHECK_WORKLOADS}

    def _connect(self, workload: Workload) -> Embeddings:
        recheck = self.config.recheck
        routing = {} if recheck.data_collection is None else {"data_collection": recheck.data_collection}
        embedder = ClientFactory(workload, self.cost_log).embedder(
            provider=recheck.provider,
            api_key=self.key,
            model=recheck.model,
            revision=recheck.revision,
            input_limit=recheck.input_limit,
            prefixes={"document": "", "query": ""},
            token_counter=lambda text: len(_RECHECK_ENCODING.encode(text, disallowed_special=())),
            routing=ProviderPreferences.model_validate(routing),
            base_url=recheck.base_url,
            price_per_token=recheck.price_per_token,
            backoff=recheck.backoff_seconds,
        )
        return Embeddings(embedder, self.cache, clip=self._clip)

    def _clip(self, text: str) -> str:
        """The text cut to the re-check model's input limit in its own tokens, as the model would truncate it."""
        limit = self.config.recheck.input_limit
        ids = _RECHECK_ENCODING.encode(text, disallowed_special=())
        # A decoded cut can re-encode longer than the cut (a character split across tokens): the cut backs off, the
        # bound stays the limit, or a clean cut of exactly limit tokens is never accepted (#43).
        clipped, cut = text, limit
        while len(_RECHECK_ENCODING.encode(clipped, disallowed_special=())) > limit:
            clipped, cut = _RECHECK_ENCODING.decode(ids[:cut]), max(cut - 8, 0)
        return clipped

    def read_balance(self) -> float:
        """The OpenRouter credit balance; 0 for another provider, which has none."""
        recheck = self.config.recheck
        if recheck.provider != "openrouter":
            return 0.0
        return ClientFactory("w-guru", self.cost_log).credit(self.key, recheck.base_url)

    def read(self, workload: Workload) -> Corpus:
        if workload not in self._corpora:
            self._corpora[workload] = self._load(workload)
        return self._corpora[workload]

    def _load(self, workload: Workload) -> Corpus:
        root = (self.main / Path(CORPUS)) / workload
        queries = load_queries(workload, root.parent)
        chosen = self.config.scratch
        if chosen is not None:
            if workload in chosen.documents:
                queries = [q for q in queries if q.doc in chosen.documents[workload]]
            if chosen.queries is not None:
                by_document: dict[str, list[Query]] = {}
                for query in sorted(queries, key=lambda q: q.id):
                    by_document.setdefault(query.doc, []).append(query)
                queries = [q for group in by_document.values() for q in group[: chosen.queries]]
        graphs = {}
        for file in sorted({file for query in queries for file in query.scope}):
            source = load(root, file)
            graphs[file] = OpenApiAdapter(root).build(source.document, source.uri, source.sha256)
            self.diagnostics[f"{workload}/{file}"] = graphs[file].diagnostics
        counts = {file: sum(unit.type == "operation" for unit in graph.units) for file, graph in graphs.items()}
        operations = {q.doc: sum(counts[file] for file in q.scope) for q in queries}
        documents = {file: graph.resolve("") for file, graph in graphs.items()}
        strata = {q.id: stratify(q, documents) for q in queries}
        self.report(f"loaded {workload}: {len(queries)} queries, {len(graphs)} files")
        return Corpus(queries, graphs, operations, strata)

    def calibrate(self) -> None:
        """W for window-512 and recursive-json, from W-GURU in the embedding model's own tokens (card, Held fixed)."""
        graphs = self.read("w-guru").graphs.values()
        calibration = calibrate_window((graph.resolve("") for graph in graphs), self.local)
        self.window = calibration.size
        self.measured.update(window=calibration.size, window_exceeding_share=calibration.exceeding_share)
        self.report(f"W = {calibration.size} ({calibration.exceeding_share:.2%} of W-GURU windows over the limit)")

    def _scope(self, workload: Workload, condition: str) -> dict[tuple[str, ...], list[Query]]:
        """The queries of a condition grouped by the files each searches."""
        corpus = self.read(workload)
        files = tuple(sorted(corpus.graphs))
        scopes: dict[tuple[str, ...], list[Query]] = {}
        for query in corpus.queries:
            if condition == "own":
                scope = query.scope
            elif condition.startswith("pool-"):
                size = int(condition.removeprefix("pool-"))
                others = [file for file in files if file != query.doc]
                pool = random.Random(f"{DEFAULT_SEED}:{query.doc}:{size}")
                drawn = pool.sample(others, min(size - 1, len(others)))
                scope = tuple(sorted({query.doc, *drawn}))
            else:
                scope = files
            scopes.setdefault(scope, []).append(query.model_copy(update={"scope": scope}))
        return scopes

    def run_cells(
        self,
        stage: Stage,
        cells: Sequence[Cell],
        conditions: Sequence[tuple[Workload, str]],
        remote: dict[Workload, Embeddings] | None = None,
    ) -> None:
        """Run the cells under each (workload, condition), one workload and one index build at a time, local
        embedding unless remote gives a workload's re-check vectors. A build's cuts and vectors are released before the
        next and a workload's graphs after its builds, read again when a later stage needs them (W-GURU's graphs hold
        0.45 GB resident, measured; reading them again takes about a minute). A provider error while one build's texts
        are embedded fails the build's dense and hybrid cells on that workload, the only ones that use the remote
        embedding; its BM25 cells and the other builds go on. The spend cap propagates."""
        builds: dict[Build, list[Cell]] = {}
        for cell in cells:
            builds.setdefault(Build.of(cell), []).append(cell)
        workloads: list[Workload] = list(dict.fromkeys(workload for workload, _ in conditions))
        for workload in workloads:
            if not self.read(workload).queries:
                continue
            vectors = remote[workload] if remote else self.vectors
            for build, members in builds.items():
                started = time.monotonic()
                try:
                    count, ran = self._run_build(stage, build, members, workload, conditions, vectors, remote is None)
                finally:
                    vectors.forget("document")
                elapsed = time.monotonic() - started
                peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
                self.report(
                    f"{stage} {build.id} on {workload}: {len(ran)} cells, {count} texts, {elapsed:.1f} s, peak RSS "
                    f"{peak} MB ({', '.join(c.id for c in ran)})"
                )
            del self._corpora[workload]

    def _run_build(
        self,
        stage: Stage,
        build: Build,
        cells: Sequence[Cell],
        workload: Workload,
        conditions: Sequence[tuple[Workload, str]],
        vectors: Embeddings,
        is_local: bool,
    ) -> tuple[int, list[Cell]]:
        """The build's text count and the cells that ran: a provider error filling the vectors fails the dense and
        hybrid cells, recorded as failed, and the others run."""
        corpus = self.read(workload)
        pieces = {file: Piece(build, graph, self.window) for file, graph in corpus.graphs.items()}
        texts = [text for piece in pieces.values() for entry in piece.texts for text in entry]
        embeds = [cell for cell in cells if cell.retriever in ("dense", "hybrid")]
        if embeds:
            try:
                vectors.fill(texts, "document")
                vectors.fill([query.text for query in corpus.queries], "query")
            except ProviderError as error:
                self.failed += [FailedCell(cell=f"{stage} {workload} {cell.id}", error=str(error)) for cell in embeds]
                self.report(f"{stage} {build.id} on {workload}: FAILED {len(embeds)} embedding cells, {error}")
                cells = [cell for cell in cells if cell not in embeds]
        embedder = vectors.view(self.local if is_local else None)
        for condition in (condition for w, condition in conditions if w == workload):
            answers: dict[Cell, list[Answer]] = {cell: [] for cell in cells}
            for files, queries in self._scope(workload, condition).items():
                scope = Scope([pieces[file] for file in files])
                for cell in cells:
                    answers[cell] += answer(cell, scope, queries, embedder)
            for cell, answered in answers.items():
                self._record(stage, cell, answered, workload, condition, pieces, vectors.embedder)
        if build.partition == "recursive-json" and stage == "grid" and workload == "w-guru":
            self.measured.update(
                recursive_json_chunks=sum(len(piece.hits) for piece in pieces.values()),
                recursive_json_over_window=sum(piece.oversized or 0 for piece in pieces.values()),
            )
        return len(texts), list(cells)

    def _record(
        self,
        stage: Stage,
        cell: Cell,
        answers: list[Answer],
        workload: Workload,
        condition: str,
        pieces: dict[str, Piece],
        embedder: Embedder,
    ) -> None:
        corpus = self.read(workload)
        self.rows.setdefault(stage, []).extend(
            write_rows(cell, answers, model=embedder.model, condition=condition, operations=corpus.operations)
        )
        groups: dict[bool, list[Answer]] = {}
        for a in answers:
            groups.setdefault(is_decisive(a.query, condition, corpus.operations[a.query.doc]), []).append(a)
        for decisive, group in sorted(groups.items()):
            searched = sorted({file for a in group for file in a.query.scope})
            self.summaries.append(
                summarize(
                    cell,
                    group,
                    [pieces[file] for file in searched],
                    embedder=embedder,
                    stage=stage,
                    workload=workload,
                    condition=condition,
                    is_decisive=decisive,
                    strata=corpus.strata,
                )
            )

    def run(self) -> Outcome:
        self.calibrate()
        chosen = self.config.scratch
        grid = [cell for cell in expand_grid() if chosen is None or not chosen.cells or cell.id in chosen.cells]
        self.report(f"stage grid: {len(grid)} cells, {len({Build.of(c) for c in grid})} index builds")
        self.run_cells("grid", grid, [("w-guru", "own")])
        decision = decide(self.summaries)
        if decision.conditional:
            self.report(f"stage grid, conditional H = short: {', '.join(c.id for c in decision.conditional)}")
            self.run_cells("grid", decision.conditional, [("w-guru", "own")])
            decision = decide(self.summaries)
        self._report_decision(decision)
        if self.failed:
            return self._end("partial")
        confirmation = list_confirmation(decision)
        self.report(f"stage confirmation: {', '.join(c.id for c in confirmation)}")
        self.run_cells("confirmation", confirmation, CONFIRMATION)
        if self.failed:
            return self._end("partial")
        try:
            self.recheck(decision)
        except SpendCapReached as stop:
            self.report(f"stopped by the spend cap of USD {stop.cap:.2f}; logged total USD {stop.logged:.4f}")
            return self._end("stopped")
        return self._end("partial" if self.failed else "complete")

    def recheck(self, decision: GridDecision) -> None:
        """The embedding re-check (card, Decision rule and Spend; Addendum 1 D). The first configuration that embeds
        (dense or hybrid; a BM25 configuration sends nothing) runs first, on W-GURU and W-REST, as the dry run: its
        logged cost per token sent, or the configured price when the cache left it nothing to send, projects the rest.
        W-BIG is re-checked for the carried configurations only when the projected total stays under the cap; the run
        stops when even the total without W-BIG does not."""
        cells = list_recheck(decision)
        if not cells:
            self.report("stage recheck: no configuration carried, nothing to re-check")
            return
        cap = self.cost_log.hard_cap
        decisive: list[tuple[Workload, str]] = [("w-guru", "own"), ("w-rest", "own")]
        dry = [cell for cell in cells if cell.retriever in ("dense", "hybrid")][:1]
        rest = [cell for cell in cells if cell not in dry]
        self.report(f"stage recheck under {self.config.recheck.model}: dry run on {dry[0].id if dry else 'nothing'}")
        self.run_cells("recheck", dry, decisive, self.remote)
        sent = sum(vectors.sent_tokens for vectors in self.remote.values())
        rate = self.cost_log.total / sent if sent else self.config.recheck.price_per_token
        remaining = self._count_uncached(rest, ("w-guru", "w-rest"))
        big = self._count_uncached(list(decision.carried), ("w-big",))
        without_big = self.cost_log.total + rate * remaining
        with_big = without_big + rate * big
        self.measured.update(
            recheck_projected_usd=round(with_big, 6), recheck_projected_usd_no_w_big=round(without_big, 6)
        )
        self.report(
            f"dry run: logged USD {self.cost_log.total:.4f} for {sent} tokens; projected total USD {with_big:.4f} with "
            f"W-BIG, USD {without_big:.4f} without; cap USD {cap:.2f}"
        )
        if without_big >= cap:
            self.report("the projection without W-BIG is over the cap: the re-check stops before its next request")
            raise SpendCapReached(cap, self.cost_log.total)
        self.run_cells("recheck", rest, decisive, self.remote)
        if with_big < cap:
            self.measured["recheck_w_big"] = "included"
            self.run_cells("recheck", decision.carried, [("w-big", "own")], self.remote)
        else:
            self.measured["recheck_w_big"] = "skipped: projected over the cap"
            self.report("W-BIG part of the re-check dropped: the projection with it is over the cap")

    def _count_uncached(self, cells: Sequence[Cell], workloads: Sequence[Workload]) -> int:
        """Tokens the re-check would still send for these cells' dense texts and the workloads' queries."""
        builds = {Build.of(cell) for cell in cells if cell.retriever in ("dense", "hybrid")}
        tokens = 0
        for workload in workloads:
            corpus = self.read(workload)
            if not builds or not corpus.queries:
                continue
            vectors = self.remote[workload]
            tokens += vectors.count_uncached([q.text for q in corpus.queries], "query")
            texts = (
                text
                for build in builds
                for graph in corpus.graphs.values()
                for entry in Piece(build, graph, self.window).texts
                for text in entry
            )
            tokens += vectors.count_uncached(texts, "document")
        return tokens

    def _report_decision(self, decision: GridDecision) -> None:
        self.report(f"grid decision: carried {', '.join(c.id for c in decision.carried) or 'none'}")
        self.report(
            f"  best E = full {decision.best_full.id if decision.best_full else 'none'}; "
            f"best H = long {decision.best_long.id if decision.best_long else 'none'}"
        )
        for entry in decision.disqualified:
            self.report(f"  disqualified {entry.cell.id}: {'; '.join(entry.reasons)}")

    def _end(self, status: Literal["complete", "partial", "stopped"]) -> Outcome:
        for failed in self.failed:
            self.report(f"failed cell {failed.cell}: {failed.error}")
        self.report(f"run {status}; logged spend USD {self.cost_log.total:.4f}")
        return Outcome(status, self.summaries, self.rows, self.failed, self.measured)


def write_measured(text: str, measured: Measured) -> str:
    """The configuration as run: the file verbatim, then a [measured] table of what the run computed (W, its exceeding
    share and recursive-json's chunks over W, ruling R18c; the R versions; the re-check's projection)."""
    lines = [f"{key} = {json.dumps(value)}" for key, value in measured.items()]
    return f"{text.rstrip()}\n\n[measured]\n" + "\n".join(lines) + "\n"


def run_card(path: Path, *, is_scratch: bool, report: Callable[[str], None]) -> Outcome:
    """Run the card from the configuration file. A recorded run first passes the recording gate (clean tree, HEAD
    reachable from development, every frozen-tier and member contract at 1.0 or later) and the R check, before any
    embedding or paid call; either refusal raises RunRefused naming what failed."""
    started = time.monotonic()
    text = path.read_text()
    config = Config.model_validate(tomllib.loads(text))
    permit: RunPermit | None = None
    measured: Measured = {}
    if not is_scratch:
        if config.scratch is not None:
            raise RunRefused("recorded run refused: the configuration holds a [scratch] slice")
        permit = check_recordable(REPO, CONTRACTS)
        if missing := find_missing_r():
            raise RunRefused(f"recorded run refused: missing {', '.join(missing)}")
        measured.update(**read_r_versions())
    directory = REPO / config.directory
    with tempfile.TemporaryDirectory() as scratch:
        cost_log = CostLog((Path(scratch) if is_scratch else directory) / "costs.tsv", config.recheck.cap_usd)
        run = CardRun(config, cost_log, report)
        credit_before = run.read_balance()
        outcome = run.run()
        try:
            credit_after = run.read_balance()
        except ProviderError as error:
            credit_after = credit_before - cost_log.total
            report(f"closing balance read failed ({error}); credit_after taken as credit_before less the logged cost")
    outcome.measured.update(measured)
    if permit is None:
        report("scratch run: nothing written")
        return outcome
    end = RunEnd(
        config=write_measured(text, outcome.measured),
        model_revisions={run.local.model: run.local.revision, config.recheck.model: config.recheck.revision},
        cost_usd=cost_log.total,
        credit_before=credit_before,
        credit_after=credit_after,
        diagnostics=tuple(d for found in run.diagnostics.values() for d in found),
        tables={f"per_query_{stage}": write_table(rows) for stage, rows in outcome.rows.items()},
        failed_cells=tuple(outcome.failed),
        stopped=outcome.status == "stopped",
    )
    timeout = min(DEFAULT_TIMEOUT, config.budget_minutes * 60 - (time.monotonic() - started))
    return record(run, outcome, end, permit, directory, timeout)


def record(run: CardRun, outcome: Outcome, end: RunEnd, permit: RunPermit, directory: Path, timeout: float) -> Outcome:
    """Write what a recorded run owes in directory: the tables and the manifest through finish_run, the per-cell
    summaries beside the tables, then for a complete run the analysis, given timeout seconds, and VERDICT.md with every
    ruling the configuration's files hold. An analysis that fails or outlasts its time fails whole and the manifest
    is rewritten as stopped (ruling R19b)."""
    finish_run(REPO, directory, end, permit)
    results = directory / "results"
    (results / SUMMARIES).write_text("".join(row.model_dump_json() + "\n" for row in outcome.summaries))
    if outcome.status != "complete":
        run.report(f"manifest status {outcome.status}: no analysis and no VERDICT.md")
        return outcome
    try:
        if timeout <= 0:
            raise subprocess.TimeoutExpired("Rscript", 0)
        run_analysis(results, DEFAULT_SEED, timeout)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        run.report(f"analysis did not finish ({error}); manifest status stopped, no VERDICT.md")
        finish_run(REPO, directory, end.model_copy(update={"stopped": True}), permit)
        return outcome._replace(status="stopped")
    rulings = [ruling for p in run.config.rulings for ruling in read_rulings(run.main / Path(p).expanduser())]
    rulings += [ruling for p in run.config.ledgers for ruling in read_ledger_rulings(run.main / Path(p).expanduser())]
    run.report(f"wrote {write_verdict(directory, rulings)}")
    return outcome


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m p1_retrieval.run", description="Run the P1-retrieval card.")
    parser.add_argument("configuration", type=Path, help="the run's TOML configuration")
    parser.add_argument("--scratch", action="store_true", help="write no result, manifest, analysis or VERDICT.md")
    arguments = parser.parse_args(argv)
    run_card(arguments.configuration, is_scratch=arguments.scratch, report=lambda line: print(line, flush=True))


if __name__ == "__main__":
    main()
