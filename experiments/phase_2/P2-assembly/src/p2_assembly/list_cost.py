"""Stage 2a's list cost (the P2-assembly spec, requirement 10 with Addendum 1, requirement 78): the total rendered
tokens of the top 5, 10 and 20 results of each query, for both configurations P1 carried, under each 2b cell's render.

Retrieval ranks only the operations of the query's own document, on bge-small vectors read through P1's embedding
cache (a vector the cache lacks is computed locally; nothing here calls a paid endpoint). The lead runs with the long
breadcrumb as P1 measured it."""

import tomllib
from collections import defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple, Protocol

import numpy as np

from jsonrag.contracts import UnitGraph
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.local_embedder import LocalEmbedder
from jsonrag_eval.queries import Query, Workload
from p1_retrieval.contracts import Cell as Configuration
from p1_retrieval.indexes import LOCAL_CALL_TOKENS, Build, Embeddings, Piece, Scope
from p1_retrieval.measures import KS
from p1_retrieval.run import CARD, Config
from p2_assembly.operation import Policy, ratio_defects, render_operation
from p2_assembly.plan_2b import CANDIDATES, FIXED_CELLS, Cell, PlanNames
from p2_assembly.serialisations import Serialisation
from p2_assembly.tsv import format_tsv

CARRIED = (
    Configuration(partition="operation", embedded_text="terse", breadcrumb="long", retriever="hybrid", filter="off"),
    Configuration(
        partition="operation", embedded_text="multi-view", breadcrumb="none", retriever="dense", filter="off"
    ),
)
THRESHOLDS = (4_000, 8_000)


class ListSum(NamedTuple):
    """One query's list at one k under one cell: its o200k_base tokens, None when it holds a render with no count,
    whether it is shorter than k, and whether every render it lacks a count for was left unwritten as over the line
    (requirement 79) rather than being over the node cap or a library failure."""

    tokens: int | None
    is_short: bool
    is_unwritten: bool = False


class DocumentLists(Protocol):
    """What list cost needs of one document: its name, its graph and the decision queries asked of it."""

    @property
    def name(self) -> str: ...
    @property
    def graph(self) -> UnitGraph: ...
    @property
    def queries(self) -> Sequence[Query]: ...


def read_embedding_cache() -> Path:
    """The embedding cache directory P1's configuration names."""
    config = Config.model_validate(tomllib.loads((CARD / "card.toml").read_text()))
    return Path(config.cache).expanduser()


def choose_cells(plan: PlanNames | None) -> tuple[Cell, ...]:
    """The five fixed 2b cells and the sixth, which is the plan's; a scratch run with no plan renders under each
    candidate, which prices the same policies."""
    sixths = CANDIDATES if plan is None else (plan.sixth,) if plan.sixth else ()
    return (*FIXED_CELLS, *(Cell("inline-stub", name) for name in sixths))


def summarise_lists(lists: Sequence[ListSum]) -> list[str]:
    """Mean, p95 and the share above each threshold, empty fields when there is no list. A list with no text fits no
    budget, so the shares count it above every threshold; it is no token count, so the mean and p95 leave it out."""
    if not lists:
        return [""] * (2 + len(THRESHOLDS))
    sizes = [item.tokens for item in lists if item.tokens is not None]
    shares = [
        f"{sum(item.tokens is None or item.tokens > limit for item in lists) / len(lists):.4f}" for limit in THRESHOLDS
    ]
    tokens = [f"{np.mean(sizes):.0f}", f"{np.percentile(sizes, 95):.0f}"] if sizes else ["", ""]
    return [*tokens, *shares]


class ListCost:
    """Ranks each query's own document under both carried configurations and sums the rendered tokens of its top
    results, a document's index built when its first query arrives."""

    def __init__(self, cells: Sequence[Cell], cache: Path | None = None) -> None:
        self.cells = cells
        self.embedder = LocalEmbedder()
        self.vectors = Embeddings(
            self.embedder,
            FileEmbeddingCache((cache or read_embedding_cache()).expanduser()),
            call_tokens=LOCAL_CALL_TOKENS,
        )
        self.lists: dict[tuple[Workload, str, Cell, int], list[ListSum]] = defaultdict(list)
        self._scopes: dict[tuple[str, str], Scope] = {}
        self._tokens: dict[tuple[str, str, Policy], dict[Serialisation, tuple[int | None, bool]]] = {}
        self.ratio_defects: list[str] = []  # requirement 80: listed operations' renders under their ratio bound

    def find_scope(self, document: DocumentLists, configuration: Configuration) -> Scope:
        key = document.name, configuration.id
        if key not in self._scopes:
            piece = Piece(Build.of(configuration), document.graph, 0)
            self.vectors.fill([text for entry in piece.texts for text in entry], "document")
            self.vectors.fill([query.text for query in document.queries], "query")
            self._scopes[key] = Scope([piece])
        return self._scopes[key]

    def prepare(self, document: DocumentLists) -> None:
        """Builds the document's index under both configurations, filling their vectors."""
        for configuration in CARRIED:
            self.find_scope(document, configuration)

    def _count(
        self, document: DocumentLists, operation: str, policy: Policy, serialisation: Serialisation
    ) -> tuple[int | None, bool]:
        """The render's o200k_base tokens and whether it was left unwritten as over the line."""
        key = document.name, operation, policy
        if key not in self._tokens:
            renders = render_operation(document.graph, operation, policy)
            self.ratio_defects += ratio_defects(operation, policy, renders)
            self._tokens[key] = {
                name: (render.tokens, render.outcome == "over the line") for name, render in renders.items()
            }
        return self._tokens[key][serialisation]

    def measure(
        self, workload: Workload, document: DocumentLists, query: Query, progress: Callable[[str], None]
    ) -> None:
        for configuration in CARRIED:
            progress(f"2a {workload}/{document.name} {query.id} list cost {configuration.id}")
            scope = self.find_scope(document, configuration)
            ranked = scope.search(configuration.retriever, self.vectors.view(None)).retrieve(
                query.text, max(KS), candidates=range(len(scope.hits)), explicit=(), extracted=()
            )
            listed = [scope.segments[hit.position].units[0] for hit in ranked]
            for cell in self.cells:
                sizes = [self._count(document, operation, cell.policy, cell.serialisation) for operation in listed]
                for k in KS:
                    top = sizes[:k]
                    missing = [is_unwritten for tokens, is_unwritten in top if tokens is None]
                    total = None if missing else sum(tokens for tokens, _ in top if tokens is not None)
                    self.lists[workload, configuration.id, cell, k].append(
                        ListSum(total, len(top) < k, bool(missing) and all(missing))
                    )

    def release(self, document: DocumentLists) -> None:
        """Drops what the document's queries needed, so one document's index is held at a time."""
        self._scopes = {key: scope for key, scope in self._scopes.items() if key[0] != document.name}
        self._tokens = {key: tokens for key, tokens in self._tokens.items() if key[0] != document.name}
        self.vectors.forget("document")
        self.vectors.forget("query")

    def table(self) -> str:
        """One row per workload, configuration, 2b cell and k. A list holding a render with no text is counted in
        `over_cap_lists`, counts as fitting no budget in the shares and is left out of the mean and p95 (requirement
        31); one whose missing renders were all left unwritten as over the line is counted in `unwritten_lists`
        instead, and is otherwise treated the same (requirement 84a). A list of renders over the line that were
        counted is summed as it is. The statistics run over every list, a short one summed as it is (requirement 78), and again over the
        full-length lists alone."""
        header = ["workload", "configuration", "policy", "serialisation", "k", "lists", "over_cap_lists", "short_lists"]
        stats = ["mean", "p95", *(f"share_above_{limit}" for limit in THRESHOLDS)]
        header += stats + [f"full_{name}" for name in stats] + ["unwritten_lists"]
        rows: list[list[object]] = []
        for (workload, configuration, cell, k), lists in sorted(self.lists.items()):
            unwritten = sum(item.is_unwritten for item in lists)
            over_cap = sum(item.tokens is None for item in lists) - unwritten
            row: list[object] = [workload, configuration, cell.policy, cell.serialisation, k, len(lists)]
            row += [over_cap, sum(item.is_short for item in lists)]
            row += summarise_lists(lists) + summarise_lists([item for item in lists if not item.is_short])
            row.append(unwritten)
            rows.append(row)
        return format_tsv(header, rows)
