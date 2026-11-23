"""Stage 2a: the card's 36 cells (6 reference policies x 6 serialisations) measured on every W-BIG operation and every
W-GURU gold operation with no LLM call (the P2-assembly spec, requirements 6 to 10, 31, 40, 41, 46, 55 and 57).

`python -m p2_assembly.stage_2a --estimate RECORD` times the stage on a sample and writes the ceiling record;
`python -m p2_assembly.stage_2a --ceiling RECORD [--output DIR]` runs the stage under the ceiling that record holds.
--documents limits either to those documents, and with no --output nothing is written."""

import argparse
import json
import time
from collections import defaultdict
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Literal, NamedTuple, Protocol, get_args

import numpy as np
from pydantic import JsonValue
from tokenizers import Tokenizer

from jsonrag.contracts import UnitGraph
from jsonrag.loader import load
from jsonrag.openapi import NAME_MAPS, OpenApiAdapter
from jsonrag_eval.queries import Query, Workload, load_queries
from p1_retrieval.chunkers import count_o200k_tokens
from p1_retrieval.run import CORPUS, find_main_checkout, is_decisive
from p2_assembly.ceiling import (
    FIELDS_STEP,
    LIST_COST_STEP,
    LIST_INDEX_STEP,
    STAGE_2A_STEPS,
    TABLES_STEP,
    CeilingError,
    CeilingRecord,
    TimedStep,
    current_commit,
    draw_sample,
    estimate_ceiling,
    read_ceiling,
    write_record,
)
from p2_assembly.list_cost import ListCost, choose_cells
from p2_assembly.operation import (
    BUDGETS,
    Policy,
    References,
    Render,
    find_operation,
    is_field_visible,
    measure_references,
    ratio_defects,
    render_operation,
)
from p2_assembly.operation_rows import OPERATION_ROWS, ROW_POLICIES, OperationRow, SixthCheck, check_sixth, make_rows
from p2_assembly.plan_2b import HarnessBugError, PlanNames, read_plan_names, required_failures
from p2_assembly.serialisations import Serialisation
from p2_assembly.stage_2a_tables import (
    CELLS,
    DOCUMENT_P95,
    EXCLUDED,
    FIELDS,
    REACHABILITY,
    SHARES,
    SIXTH_CELL,
    DocumentP95,
    Excluded,
)
from p2_assembly.stage_limits import StageLimits, StageStopped
from p2_assembly.tsv import format_tsv

# Each model's own tokenizer, at the revision measured; o200k_base decides and is counted by the render itself.
TOKENIZERS = {
    "deepseek-v4.1-flash": ("deepseek-ai/DeepSeek-V4.1-Flash", "314113f8a7dadb388215396ba5fbee2c610a04d6"),
    "gemma-4-31b": ("google/gemma-4-31b-it", "842da3794eaa0b77d5f08bae87a17459d91ff475"),
    "gpt-oss-20b": ("openai/gpt-oss-20b", "6cee5e81ee83917806bbde320786a8fb61efebee"),
}
COUNTED = ("o200k_base", *TOKENIZERS)
WORKLOADS: tuple[Workload, ...] = ("w-guru", "w-big")  # requirement 57: W-GURU first, then W-BIG
POLICIES: tuple[Policy, ...] = get_args(Policy)
Status = Literal["complete", "budget", "stalled"]
PROGRESS_EVERY = 100  # operations between progress lines
DOCUMENT_POLICIES: tuple[Policy, ...] = ("deref-control", "inline-stub")


class Cell(NamedTuple):
    """One operation rendered in one cell. `tokens` is None for a render with no text (over the node cap, or a
    library failure) or left unwritten as over the line, which fits no budget and joins no token statistic. A render
    over the line that was written has its o200k_base count alone (requirement 79)."""

    workload: Workload
    policy: Policy
    serialisation: Serialisation
    tokens: Mapping[str, int] | None
    is_round_trip: bool | None
    coverage: float | None  # None when the operation's parameters, body and 2xx responses reach no component
    is_over_the_line: bool = False


class DocumentRender(NamedTuple):
    """One W-BIG operation's pretty render under a policy of DOCUMENT_POLICIES, kept for the per-document size report."""

    document: str
    policy: Policy
    tokens: int | None  # o200k_base; None for a render with no text
    outcome: Literal["rendered", "over the node cap", "library failure", "over the line"]
    is_over_the_line: bool


class FieldResult(NamedTuple):
    """One gold field pointer judged in the render of its gold operation under one policy and serialisation."""

    workload: Workload
    document: str
    query: str
    pointer: str
    policy: Policy
    serialisation: Serialisation
    render: Literal["rendered", "over the node cap", "library failure", "over the line"]
    is_visible: bool


class FieldTarget(NamedTuple):
    """A field-level query's gold field, with the operation it was asked of."""

    query: str
    operation: str
    pointer: str


class Document(NamedTuple):
    name: str
    graph: UnitGraph
    operations: list[str]  # the ids of the operations the tables measure
    fields: list[FieldTarget]  # the gold field pointers reachability judges
    queries: list[Query]  # the queries list cost ranks this document for: W-BIG's, W-GURU's decision queries


class Stage2aResult(NamedTuple):
    status: Status
    stage: str  # what was running when the stage was stopped, empty when complete
    tables: Mapping[str, str]
    operation_rows: Sequence[OperationRow]  # requirement 66: typed rows, written by `main` beside the tables
    sixth: SixthCheck | None  # the rows' sixth cell against the plan's; None with no plan, or W-GURU not completed
    stop: str  # why the run stops before list cost and stage 2b (requirements 32 and 66), empty when it continues


class _Shares:
    def __init__(self) -> None:
        self.operations = 0
        self.same_text = 0
        self.over_cap = 0  # operations whose inline-stub render is over the node cap, left out of the mean
        self.extension_shares: list[float] = []  # per operation, requirement 58


class TokenCounter(Protocol):
    """Counts a text under each of the three models' tokenizers, by TOKENIZERS name."""

    def count_others(self, text: str) -> Mapping[str, int]: ...


class TokenizerCounter:
    """Counts a text under every tokenizer, the three models' loaded on first use."""

    def __init__(self) -> None:
        self.tokenizers: dict[str, Tokenizer] = {}

    def count_others(self, text: str) -> dict[str, int]:
        if not self.tokenizers:
            self.tokenizers = {
                name: Tokenizer.from_pretrained(repo, revision=revision)
                for name, (repo, revision) in TOKENIZERS.items()
            }
        return {
            name: len(tokenizer.encode(text, add_special_tokens=False).ids)
            for name, tokenizer in self.tokenizers.items()
        }


def _extension_members(node: JsonValue, is_name_map: bool = False) -> Iterator[tuple[str, JsonValue]]:
    """The outermost `x-` members, by the rule a reference is read under: a key in a name-map mapping is a name."""
    if isinstance(node, list):
        for item in node:
            yield from _extension_members(item)
    elif isinstance(node, dict):
        for key, value in node.items():
            if key.startswith("x-") and not is_name_map:
                yield key, value
            else:
                yield from _extension_members(value, key in NAME_MAPS and not is_name_map)


def _operations(graph: UnitGraph, gold: Sequence[tuple[str, str]] | None) -> list[str]:
    """Every operation's id, or the ids of the (method, path) pairs given, found by their display name."""
    operations = {unit.display_name: unit.id for unit in graph.units if unit.type == "operation"}
    if gold is None:
        return list(operations.values())
    return [operations[f"{method} {path}"] for method, path in gold]


def _documents(workload: Workload, root: Path, only: Collection[str] | None) -> Iterator[Document]:
    """Each document the stage measures: W-BIG's every operation, W-GURU's gold operations (the gold labels, not
    their equivalents), and the gold field pointers of its field-level queries."""
    queries = load_queries(workload, root)
    gold: dict[str, dict[tuple[str, str], None]] = defaultdict(dict)
    for query in sorted(queries, key=lambda q: q.id):
        for op in query.gold:
            gold[query.doc][(op.method, op.path)] = None
    for document in sorted(gold):
        if only is not None and document not in only:
            continue
        source = load(root / workload, document)
        graph = OpenApiAdapter(root / workload).build(source.document, source.uri, source.sha256)
        fields = [
            FieldTarget(
                query.id, _operations(graph, [(query.gold[0].method, query.gold[0].path)])[0], query.gold_pointer
            )
            for query in sorted(queries, key=lambda q: q.id)
            if query.doc == document and query.gold_pointer is not None
        ]
        size = sum(unit.type == "operation" for unit in graph.units)
        decision = [
            query
            for query in sorted(queries, key=lambda q: q.id)
            if query.doc == document and (workload == "w-big" or is_decisive(query, "own", size))
        ]
        yield Document(
            document,
            graph,
            _operations(graph, None if workload == "w-big" else list(gold[document])),
            fields,
            decision,
        )


def _coverage(render: Render, references: References) -> float | None:
    """Requirement 59: the weight of the reachable components the render inlines over the reachable weight; None
    when the operation reaches no weight."""
    total = sum(references.weights.values())
    if total == 0:
        return None
    return sum(weight for pointer, weight in references.weights.items() if pointer in render.inlined) / total


def _extension_share(render: Render) -> float:
    """Requirement 58: the o200k_base tokens of the render's `x-` members, each as minified JSON on its own, over the
    tokens of the render as sent (its method-and-path line included)."""
    members = sum(
        count_o200k_tokens(f"{json.dumps(key)}:{json.dumps(value, separators=(',', ':'), ensure_ascii=False)}")
        for key, value in _extension_members(render.tree)
    )
    return members / render.tokens if render.tokens else 0.0


class Measurements:
    """What the stage has measured so far; its tables are written from whatever it holds when it ends."""

    def __init__(self, counter: TokenCounter) -> None:
        self.counter = counter
        self.cells: list[Cell] = []
        self.excluded: list[Excluded] = []
        self.operation_rows: list[OperationRow] = []
        self.document_renders: list[DocumentRender] = []  # W-BIG's pretty renders under DOCUMENT_POLICIES
        self.failures: list[str] = []  # requirement 32: pretty, minified or unquoted renders that failed round-trip
        self.ratio_defects: list[str] = []  # requirement 80: renders whose tokens over minified's are under the bound
        self.fields: list[FieldResult] = []
        self.field_renders: dict[tuple[str, str, str], dict[tuple[Policy, Serialisation], Render]] = {}
        self.fields_judged = 0
        self.shares: dict[Workload, _Shares] = {workload: _Shares() for workload in WORKLOADS}
        self.operations = 0

    def measure(
        self,
        workload: Workload,
        document: str,
        graph: UnitGraph,
        operation_id: str,
        progress: Callable[[str], None],
        has_gold_field: bool = False,
    ) -> None:
        """Renders the operation under every policy for the tables. When it is the gold operation of a field-level
        query, each render's policy, serialisation and inlined components are kept for judge_field (requirement 69)."""
        operation = find_operation(graph, operation_id)
        name = operation.display_name
        kept = self.field_renders.setdefault((workload, document, operation_id), {}) if has_gold_field else None
        references = measure_references(graph, operation_id)
        shares = self.shares[workload]
        for policy in POLICIES:
            progress(f"2a {workload}/{document} {name} {policy}")
            renders = render_operation(graph, operation_id, policy)
            if workload == "w-guru" and policy in ROW_POLICIES:
                self.operation_rows += make_rows(document, operation_id, policy, renders.items())
            self.failures += required_failures(
                (operation_id, policy, serialisation, render.tokens, render.is_round_trip)
                for serialisation, render in renders.items()
            )
            self.ratio_defects += ratio_defects(operation_id, policy, renders)
            if workload == "w-big" and policy in DOCUMENT_POLICIES:
                pretty = renders["pretty"]
                self.document_renders.append(
                    DocumentRender(document, policy, pretty.tokens, pretty.outcome, pretty.is_over_the_line)
                )
            for serialisation, render in renders.items():
                if kept is not None:
                    kept[policy, serialisation] = replace(render, text="", tree=None)
                if render.tokens is None:
                    self.cells.append(Cell(workload, policy, serialisation, None, None, None, render.is_over_the_line))
                    continue
                if render.is_over_the_line:
                    tokens = {"o200k_base": render.tokens}
                    self.cells.append(Cell(workload, policy, serialisation, tokens, None, None, True))
                    continue
                coverage = _coverage(render, references)
                tokens = {"o200k_base": render.tokens, **self.counter.count_others(render.text)}
                self.cells.append(Cell(workload, policy, serialisation, tokens, render.is_round_trip, coverage))
            first = next(iter(renders.values()))
            if (outcome := first.outcome) not in ("rendered", "over the line"):
                self.excluded.append(Excluded(workload, document, name, policy, outcome, first.library_failure or ""))
            if policy == "inline-stub":
                stub = renders["minified"]
                if stub.tokens is None:
                    shares.over_cap += 1
                else:
                    shares.extension_shares.append(_extension_share(stub))
        shares.operations += 1
        shares.same_text += references.is_cycles_only_same
        self.operations += 1

    def judge_field(
        self, workload: Workload, document: Document, target: FieldTarget, progress: Callable[[str], None]
    ) -> None:
        """Requirements 41 and 69: the gold field is judged in the renders measure() made of its gold operation, under
        each policy and serialisation, with no second render. The operation must have been measured with
        has_gold_field."""
        progress(f"2a {workload}/{document.name} {target.query} field")
        renders = self.field_renders[workload, document.name, target.operation]
        for (policy, serialisation), render in renders.items():
            # Requirement 83: a written render over the line has a count, so `outcome` reads rendered; the field is
            # still left out of the share.
            kind = "over the line" if render.is_over_the_line else render.outcome
            visible = not render.is_over_the_line and is_field_visible(
                document.graph, target.operation, render, target.pointer
            )
            self.fields.append(
                FieldResult(workload, document.name, target.query, target.pointer, policy, serialisation, kind, visible)
            )
        self.fields_judged += 1

    def cell_table(self) -> str:
        groups: dict[tuple[Workload, Policy, Serialisation], list[Cell]] = defaultdict(list)
        for cell in self.cells:
            groups[cell.workload, cell.policy, cell.serialisation].append(cell)
        header = ["workload", "policy", "serialisation", "operations", "excluded"]
        header += [f"{stat}_{name}" for name in COUNTED for stat in ("median", "p95", "max")]
        header += [f"fit_{budget // 1000}k" for budget in BUDGETS.values()]
        header += ["round_trip_share", "coverage_mean", "coverage_operations"]
        header += ["over_the_line", "unwritten", "sendable", "fit_operations"]
        rows = []
        for (workload, policy, serialisation), cells in sorted(groups.items()):
            # Requirement 84a: o200k_base statistics run over every render with a count, the other three tokenizers,
            # fit, round-trip and coverage over the sendable renders alone. Fit keeps the renders with no text in its
            # denominator, as a render that fits no budget; `fit_operations` and `sendable` are the denominators.
            counted = [cell for cell in cells if cell.tokens is not None]
            sendable = [cell for cell in counted if not cell.is_over_the_line]
            over_the_line = sum(cell.is_over_the_line for cell in cells)
            unwritten = over_the_line - (len(counted) - len(sendable))
            row: list[object] = [
                workload,
                policy,
                serialisation,
                len(cells),
                len(cells) - len(counted) - unwritten,
            ]
            for name in COUNTED:
                counts = [cell.tokens[name] for cell in (counted if name == "o200k_base" else sendable) if cell.tokens]
                row += [f"{stat:.0f}" if stat is not None else "" for stat in _summary(counts)]
            o200k = [cell.tokens["o200k_base"] for cell in sendable if cell.tokens]
            fit_operations = len(cells) - over_the_line
            row += [
                f"{sum(count <= budget for count in o200k) / fit_operations:.4f}" if fit_operations else ""
                for budget in BUDGETS.values()
            ]
            row.append(
                f"{sum(cell.is_round_trip is True for cell in sendable) / len(sendable):.4f}" if sendable else ""
            )
            coverages = [cell.coverage for cell in sendable if cell.coverage is not None]
            row.append(f"{sum(coverages) / len(coverages):.4f}" if coverages else "")
            row.append(len(coverages))
            row += [over_the_line, unwritten, len(sendable), fit_operations]
            rows.append(row)
        return format_tsv(header, rows)

    def share_table(self) -> str:
        rows = [
            [
                workload,
                shares.operations,
                shares.over_cap,
                f"{sum(shares.extension_shares) / len(shares.extension_shares):.4f}" if shares.extension_shares else "",
                f"{shares.same_text / shares.operations:.4f}" if shares.operations else "",
            ]
            for workload, shares in self.shares.items()
        ]
        return format_tsv(
            [
                "workload",
                "operations",
                "extension_share_over_cap",
                "extension_token_share",
                "once_per_operation_equals_cycles_only_share",
            ],
            rows,
        )

    def field_table(self) -> str:
        return format_tsv(
            ["workload", "document", "query", "pointer", "policy", "serialisation", "render", "visibility"],
            [
                (
                    *result[:7],
                    "over the line"
                    if result.render == "over the line"
                    else "visible"
                    if result.is_visible
                    else "not-visible",
                )
                for result in self.fields
            ],
        )

    def reachability_table(self) -> str:
        """The share of gold field pointers visible, per workload and policy, judged on the minified render
        (requirement 69). A pointer whose render has no text is left out of `pointers` and the share, and counted in
        `no_text`; one whose render is over the line (requirement 83) is left out the same way and counted in
        `over_the_line`. Its rows in the field table say which."""
        groups: dict[tuple[Workload, Policy], list[FieldResult]] = defaultdict(list)
        for result in self.fields:
            if result.serialisation == "minified":
                groups[result.workload, result.policy].append(result)
        rows = []
        for (workload, policy), results in sorted(groups.items()):
            judged = [result.is_visible for result in results if result.render == "rendered"]
            share = f"{sum(judged) / len(judged):.4f}" if judged else ""
            over_the_line = sum(result.render == "over the line" for result in results)
            no_text = len(results) - len(judged) - over_the_line
            rows.append([workload, policy, len(judged), sum(judged), share, no_text, over_the_line])
        return format_tsv(
            ["workload", "policy", "pointers", "visible", "visible_share", "no_text", "over_the_line"], rows
        )

    def document_rows(self) -> list[DocumentP95]:
        """Per W-BIG document and policy, in document order, the size report of the pretty renders (requirement 84)."""
        groups: dict[tuple[str, Policy], list[DocumentRender]] = defaultdict(list)
        for render in self.document_renders:
            groups[render.document, render.policy].append(render)
        rows = []
        for (document, policy), renders in sorted(groups.items()):
            sizes = [render.tokens for render in renders if render.tokens is not None]
            median, p95, largest = _summary(sizes)
            rows.append(
                DocumentP95(
                    document,
                    policy,
                    len(renders),
                    sum(render.outcome == "library failure" for render in renders),
                    sum(render.outcome == "over the node cap" for render in renders),
                    p95,
                    median,
                    largest,
                    sum(render.tokens is not None and not render.is_over_the_line for render in renders) / len(renders),
                    sum(render.is_over_the_line for render in renders) / len(renders),
                )
            )
        return rows

    def document_table(self) -> str:
        return format_tsv(
            DocumentP95._fields,
            [
                (
                    *row[:5],
                    *(f"{value:.1f}" if value is not None else "None" for value in row[5:8]),
                    *(f"{share:.4f}" for share in row[8:]),
                )
                for row in self.document_rows()
            ],
        )

    def excluded_table(self) -> str:
        return format_tsv(["workload", "document", "operation", "policy", "reason", "error"], self.excluded)


def _summary(counts: Sequence[int]) -> tuple[float, float, float] | tuple[None, None, None]:
    """Median, p95 and maximum; None for each when nothing was measured, written as an empty field."""
    if not counts:
        return None, None, None
    median, p95 = np.percentile(counts, [50, 95])
    return float(median), float(p95), float(max(counts))


def find_stage_units(root: Path, only: Collection[str] | None) -> dict[tuple[Workload, str], Document]:
    """Every (workload, document) the stage measures, W-GURU's first."""
    return {
        (workload, document.name): document for workload in WORKLOADS for document in _documents(workload, root, only)
    }


def estimate_stage_2a(
    documents: Collection[str] | None = None,
    report: Callable[[str], None] = print,
    root: Path | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> CeilingRecord:
    """Time the steps stage 2a runs on a sample of their units (requirement 56). Free: no LLM call."""
    root = root or find_main_checkout() / CORPUS
    units = find_stage_units(root, documents)
    measurements = Measurements(TokenizerCounter())
    measurements.counter.count_others("")  # load the tokenizers before the clock starts

    by_label: dict[str, tuple[Workload, Document]] = {
        f"{workload}/{document}": (workload, found) for (workload, document), found in units.items()
    }

    def run_tables(label: str, operation: str) -> None:
        workload, document = by_label[label]
        measurements.measure(workload, document.name, document.graph, operation, lambda _: None)

    # The field step judges from renders the tables step made, so the renders of the fields it will sample are made
    # first, outside the clock, into the measurements the field step reads.
    judged = Measurements(TokenizerCounter())
    judged.counter = measurements.counter
    for workload, document in by_label.values():
        for query in draw_sample([target.query for target in document.fields]):
            operation = next(target.operation for target in document.fields if target.query == query)
            if (workload, document.name, operation) not in judged.field_renders:
                report(f"ceiling: rendering {document.name} {operation} for the field step")
                judged.measure(workload, document.name, document.graph, operation, lambda _: None, True)

    def run_fields(label: str, query: str) -> None:
        workload, document = by_label[label]
        target = next(target for target in document.fields if target.query == query)
        judged.judge_field(workload, document, target, lambda _: None)

    lists = ListCost(choose_cells(None))

    def run_list_index(label: str, _: str) -> None:
        lists.prepare(by_label[label][1])

    def run_lists(label: str, query: str) -> None:
        workload, document = by_label[label]
        lists.measure(workload, document, next(q for q in document.queries if q.id == query), lambda _: None)

    tables = TimedStep(TABLES_STEP, {label: found.operations for label, (_, found) in by_label.items()}, run_tables)
    fields = TimedStep(
        FIELDS_STEP,
        {label: [target.query for target in found.fields] for label, (_, found) in by_label.items()},
        run_fields,
    )
    # The index step runs first and its index stays held, so the list-cost step's queries do not time the build again.
    list_index = TimedStep(
        LIST_INDEX_STEP,
        {label: [label] if found.queries else [] for label, (_, found) in by_label.items()},
        run_list_index,
    )
    list_cost = TimedStep(
        LIST_COST_STEP,
        {label: [query.id for query in found.queries] for label, (_, found) in by_label.items()},
        run_lists,
    )
    return estimate_ceiling([tables, fields, list_index, list_cost], current_commit(), clock=clock, report=report)


def run_stage_2a(
    documents: Collection[str] | None = None,
    limits: StageLimits | None = None,
    report: Callable[[str], None] = print,
    root: Path | None = None,
    ceiling: Path | None = None,
    plan: PlanNames | None = None,
) -> Stage2aResult:
    """Measure every cell, W-GURU's operations first. The ceiling is the one the record at `ceiling` holds (a
    CeilingError when there is none, or it did not time every step run here); `limits` replaces it. The stage stops
    when its ceiling runs out or it stalls, and then its tables hold what was measured and its result names the step
    that was running. A pretty, minified or unquoted render that fails round-trip under any policy stops the run
    when its operation is measured, W-BIG's included, as does a render whose ratio to minified is under its serialisation's
    bound (requirement 80). Given the frozen plan's names, a sixth cell the rows name
    differently from the plan's stops it when W-GURU is complete, before any W-BIG operation is measured. Either is
    the result's `stop`, and the tables and rows measured so far are kept. A run over the whole corpus (no
    `documents`) needs the plan; a subset may omit it. The sixth cell is compared only when every task operation of
    the plan was measured (SixthCheck.outcome says "not checked" otherwise)"""
    if documents is None and plan is None:
        raise ValueError("a run over the whole corpus needs the frozen plan: pass plan, or limit it with documents")
    if limits is None:
        if ceiling is None:
            raise CeilingError("stage 2a needs a ceiling record: pass the path the estimator wrote")
        limits = StageLimits(read_ceiling(ceiling, STAGE_2A_STEPS).ceiling_seconds)
    root = root or find_main_checkout() / CORPUS
    measurements = Measurements(TokenizerCounter())
    lists = ListCost(choose_cells(plan))
    status: Status = "complete"
    running = ""
    stop = ""
    sixth: SixthCheck | None = None
    try:
        with limits:
            for workload in WORKLOADS:
                workload_documents = list(_documents(workload, root, documents))
                for document in workload_documents:
                    report(f"2a {workload}/{document.name}: {len(document.operations)} operations")
                    field_operations = {target.operation for target in document.fields}
                    for operation in document.operations:
                        measurements.measure(
                            workload,
                            document.name,
                            document.graph,
                            operation,
                            limits.progress,
                            operation in field_operations,
                        )
                        if measurements.failures:
                            raise HarnessBugError(
                                "failed round-trip, a harness bug: " + "; ".join(measurements.failures)
                            )
                        if measurements.ratio_defects:
                            raise HarnessBugError(
                                "ratio under its bound, a harness defect: " + "; ".join(measurements.ratio_defects)
                            )
                        if measurements.operations % PROGRESS_EVERY == 0:
                            report(f"2a {measurements.operations} operations measured")
                    report(f"2a {workload}/{document.name}: {len(document.fields)} gold fields")
                    for target in document.fields:
                        measurements.judge_field(workload, document, target, limits.progress)
                        if measurements.fields_judged % PROGRESS_EVERY == 0:
                            report(f"2a {measurements.fields_judged} gold fields judged")
                # Requirement 66: the rows are complete with W-GURU's documents, so a stop is found before W-BIG.
                if workload == "w-guru" and plan:
                    sixth = check_sixth(measurements.operation_rows, plan)
                    stop = sixth.stop
                    if stop:
                        break
                # Requirement 57: list cost is the last of a workload's steps, so W-GURU's is whole before W-BIG starts.
                for document in workload_documents:
                    if not document.queries:
                        continue
                    report(f"2a {workload}/{document.name}: list cost of {len(document.queries)} queries")
                    limits.progress(f"2a {workload}/{document.name} list cost index")
                    lists.prepare(document)
                    for query in document.queries:
                        lists.measure(workload, document, query, limits.progress)
                        if lists.ratio_defects:
                            raise HarnessBugError(
                                "ratio under its bound, a harness defect: " + "; ".join(lists.ratio_defects)
                            )
                    lists.release(document)
    except HarnessBugError as bug:
        stop = str(bug)
    except StageStopped as stopped:
        status = stopped.reason
        running = stopped.stage
        report(f"2a stopped ({status}) while running {running}")
    tables = {
        CELLS.removesuffix(".tsv"): measurements.cell_table(),
        SHARES.removesuffix(".tsv"): measurements.share_table(),
        EXCLUDED.removesuffix(".tsv"): measurements.excluded_table(),
        FIELDS.removesuffix(".tsv"): measurements.field_table(),
        REACHABILITY.removesuffix(".tsv"): measurements.reachability_table(),
        "stage_2a_list_cost": lists.table(),
        DOCUMENT_P95.removesuffix(".tsv"): measurements.document_table(),
        "stage_2a_status": format_tsv(
            ["status", "stage_running", "operations_measured"], [[status, running, measurements.operations]]
        ),
    }
    return Stage2aResult(status, running, tables, measurements.operation_rows, sixth, stop)


def _sixth_table(result: Stage2aResult) -> str:
    """The sixth cell the rows name, the plan's, whether they were compared, and any stop reason: the record of
    criterion 9 on a run that continues, and the one place a stop is written down."""
    sixth = result.sixth
    row = (
        [sixth.rows_sixth or "", sixth.plan_sixth or "", sixth.outcome, sixth.measured, sixth.expected]
        if sixth
        else [""] * 5
    )
    header = ["rows_sixth", "plan_sixth", "check", "task_operations_measured", "task_operations_in_plan", "stop"]
    return format_tsv(header, [[*row, result.stop]])


def write_result(result: Stage2aResult, directory: Path) -> None:
    """The result's tables, its per-operation rows and the sixth-cell record, in `directory`."""
    directory.mkdir(parents=True, exist_ok=True)
    for name, table in result.tables.items():
        (directory / f"{name}.tsv").write_text(table)
    (directory / OPERATION_ROWS).write_text(format_tsv(OperationRow._fields, result.operation_rows))
    (directory / SIXTH_CELL).write_text(_sixth_table(result))


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m p2_assembly.stage_2a", description="Run stage 2a of the P2 card.")
    parser.add_argument("--documents", nargs="+", help="measure only these documents (a scratch subset)")
    parser.add_argument("--output", type=Path, help="write the tables here; without it nothing is written")
    parser.add_argument("--estimate", type=Path, help="time the stage on a sample and write the ceiling record here")
    parser.add_argument("--ceiling", type=Path, help="the ceiling record the run reads its ceiling from")
    parser.add_argument("--plan", type=Path, help="the frozen plan; its sixth cell is checked against the rows")
    arguments = parser.parse_args(argv)

    def report(line: str) -> None:
        print(line, flush=True)

    if arguments.estimate is not None:
        record = estimate_stage_2a(arguments.documents, report=report)
        write_record(record, arguments.estimate)
        print(f"ceiling {record.ceiling_minutes} min (estimate {record.estimate_seconds:.1f} s)")
        return
    plan = read_plan_names(arguments.plan) if arguments.plan else None
    result = run_stage_2a(arguments.documents, report=report, ceiling=arguments.ceiling, plan=plan)
    print(result.tables["stage_2a_cells"], end="")
    print(result.tables["stage_2a_reachability"], end="")
    sixth_table = _sixth_table(result)
    print(sixth_table, end="")
    if arguments.output is not None:
        write_result(result, arguments.output)
    if result.stop:
        raise SystemExit(f"stage 2a stops before list cost and stage 2b: {result.stop}")


if __name__ == "__main__":
    main()
