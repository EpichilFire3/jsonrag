"""Stage 2a's written tables as typed rows: the file names the stage writes and the verdict reads, the row types and the
readers (`tsv.read_tsv`), each with a named error that names the path and the line.

The per-document p95 table (requirements 44 and 77) has its own reader; the six tables the verdict reads (cells,
shares, excluded, fields, reachability and the sixth-cell record) are read together by `read_stage_2a_tables`. A row type
holds the columns the verdict reads; a table may carry more."""

from collections.abc import Sequence
from pathlib import Path
from typing import Literal, NamedTuple

from jsonrag_eval.queries import Workload
from p2_assembly.operation import Policy
from p2_assembly.serialisations import Serialisation
from p2_assembly.tsv import read_tsv

CELLS = "stage_2a_cells.tsv"
SHARES = "stage_2a_shares.tsv"
EXCLUDED = "stage_2a_excluded.tsv"
FIELDS = "stage_2a_fields.tsv"
REACHABILITY = "stage_2a_reachability.tsv"
SIXTH_CELL = "stage_2a_sixth_cell.tsv"
DOCUMENT_P95 = "stage_2a_document_p95.tsv"  # requirements 44 and 77: W-BIG's per-document size report on pretty


class DocumentP95(NamedTuple):
    """The size report of one W-BIG document's pretty renders under one policy (requirements 44, 77 and 84). The shares
    are over every operation, renders with no text included; the token statistics are over the renders that have a
    count, renders over the line included. Over-cap renders and library failures have none and are counted apart
    (`over_cap`, `library_failures`)."""

    document: str
    policy: Policy
    operations: int
    library_failures: int
    over_cap: int
    p95_o200k_base: float | None  # None when no render has a count
    median_o200k_base: float | None
    max_o200k_base: float | None
    sendable_share: float
    over_the_line_share: float


class Excluded(NamedTuple):
    workload: Workload
    document: str
    operation: str
    policy: Policy
    reason: Literal["over the node cap", "library failure"]
    error: str


class CellRow(NamedTuple):
    """One workload, policy and serialisation of the cells table."""

    workload: Workload
    policy: Policy
    serialisation: Serialisation
    operations: int
    excluded: int  # the renders with no text
    p95_o200k_base: float | None
    coverage_mean: float | None
    coverage_operations: int


class ShareRow(NamedTuple):
    """One workload of the shares table."""

    workload: Workload
    operations: int
    extension_share_over_cap: int
    extension_token_share: float | None
    once_per_operation_equals_cycles_only_share: float | None


class FieldRow(NamedTuple):
    """One gold field pointer in one render, as the fields table writes it."""

    workload: Workload
    document: str
    query: str
    pointer: str
    policy: Policy
    serialisation: Serialisation
    render: Literal["rendered", "over the node cap", "library failure", "over the line"]
    visibility: Literal["visible", "not-visible", "over the line"]


class ReachabilityRow(NamedTuple):
    """The gold fields visible on the minified render, per workload and policy."""

    workload: Workload
    policy: Policy
    pointers: int
    visible: int
    visible_share: float | None
    no_text: int
    over_the_line: int


class SixthCellRow(NamedTuple):
    """The sixth-cell record: all but `stop` are empty when no plan was given or W-GURU did not complete."""

    rows_sixth: Serialisation | None
    plan_sixth: Serialisation | None
    check: Literal["same", "differs", "not checked"] | None
    task_operations_measured: int | None
    task_operations_in_plan: int | None
    stop: str


class Stage2aTables(NamedTuple):
    """The six tables the verdict reads, as typed rows."""

    cells: Sequence[CellRow]
    shares: Sequence[ShareRow]
    excluded: Sequence[Excluded]
    fields: Sequence[FieldRow]
    reachability: Sequence[ReachabilityRow]
    sixth_cell: Sequence[SixthCellRow]


class DocumentP95Error(Exception):
    """The per-document p95 file cannot be read: the message names the path and the line."""


class Stage2aTablesError(Exception):
    """One of stage 2a's six tables cannot be read: the message names the path and the line."""


def read_document_p95(path: Path) -> list[DocumentP95]:
    """The rows `Measurements.document_table` wrote. DocumentP95Error, naming the path and the line, when the file is
    unreadable, its header lacks a field or a line does not validate; the cause is kept."""
    return read_tsv(path, DocumentP95, DocumentP95Error)


def read_stage_2a_tables(directory: Path) -> Stage2aTables:
    """The six tables of a stage 2a output directory. Stage2aTablesError, naming the path and the line, for the first
    that is missing, unreadable or does not validate."""
    return Stage2aTables(
        read_tsv(directory / CELLS, CellRow, Stage2aTablesError),
        read_tsv(directory / SHARES, ShareRow, Stage2aTablesError),
        read_tsv(directory / EXCLUDED, Excluded, Stage2aTablesError),
        read_tsv(directory / FIELDS, FieldRow, Stage2aTablesError),
        read_tsv(directory / REACHABILITY, ReachabilityRow, Stage2aTablesError),
        read_tsv(directory / SIXTH_CELL, SixthCellRow, Stage2aTablesError),
    )
