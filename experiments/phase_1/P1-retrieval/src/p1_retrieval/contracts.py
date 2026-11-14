"""Data contracts of the P1-retrieval experiment, versioned on the product's terms."""
from pathlib import Path
from typing import Literal

from jsonrag_eval.queries import Style, Workload
from pydantic import Field

from jsonrag.contracts import Contract
from p1_retrieval.retrievers import RetrieverLevel

Partition = Literal["window-512", "recursive-json", "leaf", "operation", "operation+component"]
EmbeddedText = Literal["terse", "descriptive", "full", "multi-view"]
Breadcrumb = Literal["none", "short", "long"]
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


CONTRACTS = (PerQueryRow,)
SCHEMAS = Path(__file__).with_name("schemas")
