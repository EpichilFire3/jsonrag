"""Grades an agent's plan against an agent task (the P3-agent spec, requirements 19 to 22, 52 and 53). Each plan request
is checked by phase 0's grader, unchanged, against the gold operation it targets; a task succeeds when every gold
operation, or an equivalent of it, is covered by its own valid request. Operation selection ignores validity. The
tool-call count enters only through `succeeds_at`, so one row gives success at every limit."""

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, JsonValue, ValidationError

from jsonrag_eval.queries import Query, Workload
from p2_assembly.phase_0 import Phase0, Phase0Task, load_phase_0

PRIMARY_LIMIT = 8
SECONDARY_LIMIT = 15


class PlanRequest(BaseModel):
    method: str
    path: str
    params: dict[str, JsonValue] = {}
    body: JsonValue = None


class Plan(BaseModel):
    requests: list[PlanRequest]


@dataclass(frozen=True)
class AgentOutcome:
    """What the agent loop logged for one task: its tool calls and its final reply, None when it never gave one."""

    cell: str
    model: str
    task: str
    tool_calls: int
    plan: str | None


@dataclass(frozen=True)
class PlanGrade:
    cell: str
    model: str
    task: str
    tool_calls: int
    is_finished: bool
    gold: int
    selected: int  # gold operations some request targets, valid or not
    extras: int  # requests that target no gold operation not already taken by another request
    is_success: bool

    def succeeds_at(self, limit: int) -> bool:
        return self.is_success and self.tool_calls <= limit


@dataclass(frozen=True)
class CellCurve:
    success: tuple[float, ...]  # the share of tasks that succeed at limits 1 to SECONDARY_LIMIT
    tool_calls: dict[int, int]  # finished tasks by tool calls used


def parse_plan(phase_0: Phase0, reply: str | None) -> Plan | None:
    """The plan the reply holds, parsed as phase 0 parses a reply, or None when it is not the plan shape."""
    parsed = None if reply is None else phase_0.parse(reply)
    try:
        return None if parsed is None else Plan.model_validate(parsed)
    except ValidationError:
        return None


def count_matches(edges: list[set[int]]) -> int:
    """The most requests that each cover a different gold operation, `edges` listing the gold operations each can."""
    owner: dict[int, int] = {}

    def assign(request: int, seen: set[int]) -> bool:
        for gold in edges[request] - seen:
            seen.add(gold)
            if gold not in owner or assign(owner[gold], seen):
                owner[gold] = request
                return True
        return False

    return sum(assign(request, set()) for request in range(len(edges)))


def load_harnesses(corpus: Path) -> dict[Workload, Phase0]:
    """Phase 0's harness for each workload the task sets draw on. Its loader pins the corpus to `corpus/w-guru`, so the
    W-BIG harness is loaded the same way and then pointed at `corpus/w-big`, where its documents live."""
    big = load_phase_0(corpus)
    vars(big.common)["GURU"] = str(corpus / "w-big")
    return {"w-guru": load_phase_0(corpus), "w-big": big}


class PlanGrader:
    def __init__(
        self, phase_0: Phase0, queries: Mapping[str, Query], harnesses: Mapping[Workload, Phase0] | None = None
    ) -> None:
        """`phase_0` is the harness over W-GURU; `harnesses` holds those of the other workloads (`load_harnesses`)."""
        self.phase_0 = phase_0
        self.queries = queries
        self.harnesses: Mapping[Workload, Phase0] = {"w-guru": phase_0, **(harnesses or {})}

    def is_valid(self, query: Query, request: PlanRequest) -> bool:
        """Phase 0's grader reads the parameter groups (path_params, query, headers, cookies) as keys of the request;
        the plan's `params` object holds them."""
        reply = json.dumps({**request.params, "method": request.method, "path": request.path, "body": request.body})
        harness = self.harnesses[query.workload]
        return harness.is_valid(Phase0Task(query.id, query.doc, (request.method, request.path), ""), reply)

    def read_plan(self, reply: str | None) -> Plan | None:
        """The plan a final reply holds; phase 0's strict parse here, a lenient reading in a subclass."""
        return parse_plan(self.phase_0, reply)

    def target(self, query: Query, request: PlanRequest) -> PlanRequest:
        """The request as it is matched to a gold operation and graded: as written here; a subclass may normalise it."""
        return request

    def grade(self, outcome: AgentOutcome) -> PlanGrade:
        query = self.queries[outcome.task]
        plan = self.read_plan(outcome.plan)
        requests = [self.target(query, r) for r in plan.requests] if plan else []
        golds = [{(op.method, op.path) for op in gold.operations} for gold in query.gold]
        aimed = [{i for i, ops in enumerate(golds) if (r.method.upper(), r.path) in ops} for r in requests]
        valid = [{i for i in hits if self.is_valid(query, r)} for r, hits in zip(requests, aimed, strict=True)]
        selected = count_matches(aimed)
        return PlanGrade(
            cell=outcome.cell,
            model=outcome.model,
            task=outcome.task,
            tool_calls=outcome.tool_calls,
            is_finished=outcome.plan is not None,
            gold=len(golds),
            selected=selected,
            extras=len(requests) - selected,
            is_success=count_matches(valid) == len(golds),
        )


def build_curves(grades: Iterable[PlanGrade]) -> dict[tuple[str, str], CellCurve]:
    """Per cell and model, success at every limit from 1 to 15 and the tool calls of the finished tasks. No cell is
    dropped for its counts (requirement 22)."""
    by_cell: dict[tuple[str, str], list[PlanGrade]] = defaultdict(list)
    for grade in grades:
        by_cell[grade.cell, grade.model].append(grade)
    return {
        cell: CellCurve(
            success=tuple(
                sum(grade.succeeds_at(limit) for grade in rows) / len(rows) for limit in range(1, SECONDARY_LIMIT + 1)
            ),
            tool_calls=dict(Counter(grade.tool_calls for grade in rows if grade.is_finished)),
        )
        for cell, rows in by_cell.items()
    }
