"""Grades every logged reply twice (the P2-assembly spec, requirements 21, 22 and 73): strict, which decides, and
repaired, which only appends the closing brackets a cut-off reply lacks. A request reply is graded by phase 0's grader
unchanged; a factual reply is parsed by phase 0's parser, and its `answer` key is compared with the task's answer by
JSON type. A fact the render does not show is graded like any other, so a wrong or missing answer is a miss."""

from collections.abc import Iterable
from pathlib import Path

from jsonrag_eval.queries import load_queries
from p2_assembly.factual_tasks import Answer, FactualTask, derive_task_id
from p2_assembly.phase_0 import Phase0, Phase0Task
from p2_assembly.plan_2b import Plan2b
from p2_assembly.stage_2b import MeasuredRow
from p2_assembly.tasks import RequestTask

CLOSERS = {"{": "}", "[": "]"}


class GradedRow(MeasuredRow):
    """The measured row it grades, with its two scores. `strict` is primary and decides."""

    strict: bool
    repaired: bool


def append_closers(reply: str) -> str:
    """The reply with the brackets it leaves open closed at its very end, nothing else added. A reply that is cut
    inside a string, or whose brackets do not nest, is returned as it is: closing them would be a guess."""
    open_closers: list[str] = []
    in_string = is_escaped = False
    for char in reply:
        if in_string:
            if is_escaped:
                is_escaped = False
            elif char == "\\":
                is_escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in CLOSERS:
            open_closers.append(CLOSERS[char])
        elif char in "}]" and (not open_closers or open_closers.pop() != char):
            return reply
    return reply if in_string else reply + "".join(reversed(open_closers))


def is_same_answer(given: object, answer: Answer) -> bool:
    """Equal by JSON type: a boolean only equals a boolean, numbers compare numerically, a string never equals a
    number, and strings compare exactly."""
    if isinstance(answer, bool) or isinstance(given, bool):
        return isinstance(answer, bool) and isinstance(given, bool) and given == answer
    if isinstance(answer, str) or isinstance(given, str):
        return isinstance(answer, str) and isinstance(given, str) and given == answer
    return isinstance(given, int | float) and given == answer


class Grader:
    """Grades the rows of the plan's tasks; the corpus is the directory holding w-guru."""

    def __init__(self, corpus: Path, phase_0: Phase0, plan: Plan2b) -> None:
        self.phase_0 = phase_0
        queries = {query.id: query for query in load_queries("w-guru", corpus)}
        self.requests: dict[str, Phase0Task] = {}
        self.facts: dict[str, FactualTask] = {}
        for task in (*plan.request_tasks, *plan.factual_tasks):
            if isinstance(task, RequestTask):
                query = queries[task.query_id]
                first = query.gold[0]
                gold = (first.method, first.path)
                self.requests[task.query_id] = Phase0Task(task.query_id, task.doc, gold, query.text)
            else:
                self.facts[derive_task_id(task)] = task

    def is_correct(self, row: MeasuredRow, reply: str) -> bool:
        if row.kind == "request":
            return self.phase_0.is_valid(self.requests[row.task], reply)
        parsed = self.phase_0.grade.parse(reply)
        if parsed is None or "answer" not in parsed:
            return False
        return is_same_answer(parsed["answer"], self.facts[row.task].answer)

    def grade(self, row: MeasuredRow) -> GradedRow:
        return GradedRow(
            **row.model_dump(),
            strict=self.is_correct(row, row.content),
            repaired=self.is_correct(row, append_closers(row.content)),
        )

    def grade_all(self, rows: Iterable[MeasuredRow]) -> list[GradedRow]:
        return [self.grade(row) for row in rows]
