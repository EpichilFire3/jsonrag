"""Stage 2a's list cost (the P2-assembly spec, requirement 10 with Addendum 1, requirement 78): the total rendered
tokens of the top 5, 10 and 20 results of each query, for both configurations P1 carried, under each 2b cell's render.

Retrieval ranks only the operations of the query's own document, on bge-small vectors read through P1's embedding
cache (a vector the cache lacks is computed locally; nothing here calls a paid endpoint). The lead runs with the long
breadcrumb as P1 measured it."""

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
from p2_assembly.operation import Policy, render_operation
from p2_assembly.plan_2b import CANDIDATES, FIXED_CELLS, Cell, PlanNames
from p2_assembly.serialisations import Serialisation

EMBEDDING_CACHE = Path("~/.cache/json-rag/embeddings")  # P1's card.toml cache
CARRIED = (
    Configuration(partition="operation", embedded_text="terse", breadcrumb="long", retriever="hybrid", filter="off"),
    Configuration(
        partition="operation", embedded_text="multi-view", breadcrumb="none", retriever="dense", filter="off"
    ),
)
THRESHOLDS = (4_000, 8_000)


class ListSum(NamedTuple):
    """One query's list at one k under one cell: its o200k_base tokens, None when it holds a render with no text
    (over the node cap or a library failure), and whether it is shorter than k."""

    tokens: int | None
    is_short: bool


class DocumentLists(Protocol):
    """What list cost needs of one document: its name, its graph and the decision queries asked of it."""

    @property
    def name(self) -> str: ...
    @property
    def graph(self) -> UnitGraph: ...
    @property
    def queries(self) -> Sequence[Query]: ...


def cells_for(plan: PlanNames | None) -> tuple[Cell, ...]:
    """The five fixed 2b cells and the sixth, which is the plan's; a scratch run with no plan renders under each
    candidate, which prices the same policies."""
    sixths = CANDIDATES if plan is None else (plan.sixth,) if plan.sixth else ()
    return (*FIXED_CELLS, *(Cell("inline-stub", name) for name in sixths))


def _statistics(sizes: Sequence[int]) -> list[str]:
    """Mean, p95 and the share above each threshold, empty fields when there is no list."""
    if not sizes:
        return [""] * (2 + len(THRESHOLDS))
    shares = [f"{sum(size > limit for size in sizes) / len(sizes):.4f}" for limit in THRESHOLDS]
    return [f"{np.mean(sizes):.0f}", f"{np.percentile(sizes, 95):.0f}", *shares]


class ListCost:
    """Ranks each query's own document under both carried configurations and sums the rendered tokens of its top
    results, a document's index built when its first query arrives."""

    def __init__(self, cells: Sequence[Cell], cache: Path = EMBEDDING_CACHE) -> None:
        self.cells = cells
        self.embedder = LocalEmbedder()
        self.vectors = Embeddings(self.embedder, FileEmbeddingCache(cache.expanduser()), call_tokens=LOCAL_CALL_TOKENS)
        self.lists: dict[tuple[Workload, str, Cell, int], list[ListSum]] = defaultdict(list)
        self._scopes: dict[tuple[str, str], Scope] = {}
        self._tokens: dict[tuple[str, str, Policy], dict[Serialisation, int | None]] = {}

    def _scope(self, document: DocumentLists, configuration: Configuration) -> Scope:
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
            self._scope(document, configuration)

    def _count(
        self, document: DocumentLists, operation: str, policy: Policy, serialisation: Serialisation
    ) -> int | None:
        key = document.name, operation, policy
        if key not in self._tokens:
            renders = render_operation(document.graph, operation, policy)
            self._tokens[key] = {name: render.tokens for name, render in renders.items()}
        return self._tokens[key][serialisation]

    def measure(
        self, workload: Workload, document: DocumentLists, query: Query, progress: Callable[[str], None]
    ) -> None:
        for configuration in CARRIED:
            progress(f"2a {workload}/{document.name} {query.id} list cost {configuration.id}")
            scope = self._scope(document, configuration)
            ranked = scope.search(configuration.retriever, self.vectors.view(None)).retrieve(
                query.text, max(KS), candidates=range(len(scope.hits)), explicit=(), extracted=()
            )
            listed = [scope.segments[hit.position].units[0] for hit in ranked]
            for cell in self.cells:
                sizes = [self._count(document, operation, cell.policy, cell.serialisation) for operation in listed]
                for k in KS:
                    top = sizes[:k]
                    total = None if None in top else sum(size for size in top if size is not None)
                    self.lists[workload, configuration.id, cell, k].append(ListSum(total, len(top) < k))

    def release(self, document: DocumentLists) -> None:
        """Drops what the document's queries needed, so one document's index is held at a time."""
        self._scopes = {key: scope for key, scope in self._scopes.items() if key[0] != document.name}
        self._tokens = {key: tokens for key, tokens in self._tokens.items() if key[0] != document.name}
        self.vectors.forget("document")
        self.vectors.forget("query")

    def table(self) -> str:
        """One row per workload, configuration, 2b cell and k. A list holding a render with no text is counted in
        `over_cap_lists` and left out of every statistic (requirement 31). The statistics run over every list, a short
        one summed as it is (requirement 78), and again over the full-length lists alone."""
        header = ["workload", "configuration", "policy", "serialisation", "k", "lists", "over_cap_lists", "short_lists"]
        stats = ["mean", "p95", *(f"share_above_{limit}" for limit in THRESHOLDS)]
        header += stats + [f"full_{name}" for name in stats]
        lines = ["\t".join(header)]
        for (workload, configuration, cell, k), lists in sorted(self.lists.items()):
            measured = [item for item in lists if item.tokens is not None]
            sizes = [item.tokens for item in measured if item.tokens is not None]
            full = [item.tokens for item in measured if not item.is_short and item.tokens is not None]
            row = [workload, configuration, cell.policy, cell.serialisation, k, len(lists)]
            row += [len(lists) - len(measured), sum(item.is_short for item in lists)]
            row += _statistics(sizes) + _statistics(full)
            lines.append("\t".join(str(field) for field in row))
        return "\n".join(lines) + "\n"
