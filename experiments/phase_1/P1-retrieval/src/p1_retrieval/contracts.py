"""Data contracts of the P1-retrieval experiment, versioned on the product's terms."""
from pathlib import Path
from typing import Literal

from jsonrag_eval.queries import Style, Workload
from jsonrag_eval.scoring import Row
from pydantic import Field

from jsonrag.contracts import Contract, Frozen
from p1_retrieval.retrievers import RetrieverLevel
from p1_retrieval.texts import BreadcrumbLevel, EmbeddedTextLevel

Partition = Literal["window-512", "recursive-json", "leaf", "operation", "operation+component"]
EmbeddedText = EmbeddedTextLevel
Breadcrumb = BreadcrumbLevel
FilterLevel = Literal["off", "on"]


class PerQueryRow(Contract):
    """One query retrieved under one cell: a row of the per-query result tables (per_query*.tsv,
    tab-separated, headed by these field names) that the analysis reads."""

    schema_version: str = "0.1.0"
    partition: Partition
    embedded_text: EmbeddedText | None = Field(
        description="Null for the partitions other than operation and operation+component."
    )
    breadcrumb: Breadcrumb
    retriever: RetrieverLevel
    filter: FilterLevel
    embedding_model: str = Field(description="As configured, such as BAAI/bge-small-en-v1.5.")
    condition: str = Field(description='"own" for the query\'s own scope, else the pooled set it searched.')
    workload: Workload = Field(description="The corpus workload id.")
    document: str = Field(description="Relative to its workload directory, as queries.jsonl names it.")
    doc_ops: int = Field(ge=0, description="Operations in the document.")
    query_id: str
    style: Style
    author: str
    hit_at_10: bool


class Cell(Frozen):
    """One combination of the card's design factors, P, E, H, R and F; the embedding model is held apart, so the
    re-check runs the same cell under another model."""

    partition: Partition
    embedded_text: EmbeddedText | None = Field(
        description="Null for the partitions other than operation and operation+component."
    )
    breadcrumb: Breadcrumb
    retriever: RetrieverLevel
    filter: FilterLevel

    @property
    def id(self) -> str:
        """The levels joined by dots, the embedded text left out where it is null: the decision rule's last
        tie-break and the cell's name in VERDICT.md."""
        levels = (self.partition, self.embedded_text, self.breadcrumb, self.retriever, self.filter)
        return ".".join(level for level in levels if level is not None)


class Check(Frozen):
    """One of the card's correctness checks on one cell."""

    name: str
    has_passed: bool
    detail: str = Field(description="What failed; empty when the check passed.")


class CellSummary(Contract):
    """One cell's measures over one workload, condition and stage: a line of summaries.jsonl, which the decision rule
    and VERDICT.md read."""

    schema_version: str = "0.1.0"
    cell: Cell
    embedding_model: str = Field(description="As configured, such as BAAI/bge-small-en-v1.5.")
    stage: Literal["grid", "confirmation", "recheck"] = Field(
        description="The conditional short-breadcrumb cells belong to the grid."
    )
    workload: Workload
    condition: str = Field(description='"own" for the queries\' own scopes, else the pooled set searched.')
    is_decisive: bool = Field(
        description="Whether the decision rule reads the row: own-scope W-GURU queries on documents with more than 10 "
        "operations (the card's decision set), and own-scope W-REST and W-SOC; false for the other W-GURU documents, "
        "W-BIG and every pooled condition."
    )
    breakdowns: tuple[Row, ...] = Field(
        description="The scorer's report over the row's queries; its one workload row holds the row's overall measures."
    )
    injected_tokens: float = Field(gt=0, description="Mean tokens injected at k = 10.")
    latency_p50: float = Field(ge=0, description="Seconds per query, the query embedding included.")
    latency_p95: float = Field(ge=0, description="Seconds per query, the query embedding included.")
    filter_false_negative_rate: float | None = Field(
        description="The share of the row's queries for which, after the rerun rule, some gold operation is outside "
        "the candidate set and no listed equivalent remains in it (ruling R23); null at F off."
    )
    reruns: int | None = Field(ge=0, description="Queries rerun without the filter; null at F off.")
    checks: tuple[Check, ...] = Field(
        description="The card's correctness checks other than the filter false-negative rate, which has its own field."
    )
    indexes: int = Field(ge=1, description="Indexes the cell's retrieval needs, the first complexity criterion.")
    segments: int = Field(ge=0, description="Segments or chunks indexed over the row's documents.")
    truncated_share: float | None = Field(
        description="Of the embedded texts of the cell's partition, embedded text and breadcrumb, the share the "
        "embedding model truncates, in its own tokens; null for a cell that embeds nothing."
    )
    window: int | None = Field(
        description="W, the o200k_base size window-512 and recursive-json cut at; null for the other partitions."
    )
    oversized: int | None = Field(
        description="recursive-json chunks over W, counted and not cut (ruling R18); null for the other partitions."
    )

    @property
    def overall(self) -> Row:
        return next(row for row in self.breakdowns if row.by == "workload")

    @property
    def per_1k(self) -> float:
        """Recall@10 per 1k injected tokens: the row's mean recall@10 over its mean injected tokens at k = 10."""
        return self.overall.recall[10] * 1000 / self.injected_tokens

    @property
    def human_recall_at_5(self) -> float | None:
        return next((row.recall[5] for row in self.breakdowns if (row.by, row.group) == ("style", "human")), None)


CONTRACTS = (PerQueryRow, CellSummary)
SCHEMAS = Path(__file__).with_name("schemas")
