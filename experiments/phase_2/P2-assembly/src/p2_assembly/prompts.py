"""The stage 2b prompts and the text each task sends in each cell (the P2-assembly spec, requirements 19 and 73). A
request task uses phase 0's prompt unchanged; a factual task uses the one fixed prompt below. Neither explains the
serialisation. The factual prompt is fixed here, in a committed file, before any call."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.clients import ChatMessage
from jsonrag_eval.queries import load_queries
from p2_assembly.factual_tasks import FactualTask
from p2_assembly.operation import Policy, ratio_defects, render_operation
from p2_assembly.phase_0 import Phase0
from p2_assembly.plan_2b import Cell, HarnessBugError
from p2_assembly.tasks import RequestTask

FACTUAL_SYSTEM = (
    "You answer one factual question about an API operation. You are given the operation and a question about one "
    "of its fields. Reply with exactly one JSON object and nothing else, of the form "
    '{"answer": <value>}. Answer from the operation as given:\n'
    "- a yes-or-no question: true or false\n"
    "- a declared type: the type name exactly as written, as a string\n"
    "- a declared default, minimum or maximum: the value itself, with the JSON type it has in the operation "
    "(a string stays a string, a number a number, a boolean a boolean)"
)
FACTUAL_USER = "Operation:\n{render}\n\nQuestion: {question}"

Task = RequestTask | FactualTask


def hash_factual_prompt() -> str:
    """The sha256 of the factual prompt, system and user turn, which the gates' records carry."""
    return hashlib.sha256(json.dumps([FACTUAL_SYSTEM, FACTUAL_USER]).encode()).hexdigest()


def render_task_texts(
    corpus: Path, tasks: Iterable[Task], cells: Iterable[Cell]
) -> dict[tuple[str, str], dict[Cell, str]]:
    """(document, operation id) to the text of the operation in each cell. A cell with no text (over the node cap)
    is left out. Raises HarnessBugError for a render whose ratio to minified is under its bound (requirement 80)."""
    wanted = list(cells)
    policies: list[Policy] = list(dict.fromkeys(cell.policy for cell in wanted))
    operations: dict[str, set[str]] = defaultdict(set)
    for task in tasks:
        operations[task.doc].add(task.operation)
    texts: dict[tuple[str, str], dict[Cell, str]] = {}
    for doc, ids in sorted(operations.items()):
        source = load(corpus / "w-guru", doc)
        graph = OpenApiAdapter(root=corpus / "w-guru").build(source.document, source.uri, source.sha256)
        for operation in sorted(ids):
            rendered = {policy: render_operation(graph, operation, policy) for policy in policies}
            defects = [defect for policy in policies for defect in ratio_defects(operation, policy, rendered[policy])]
            if defects:
                raise HarnessBugError("ratio under its bound: " + "; ".join(defects))
            texts[doc, operation] = {
                cell: render.text
                for cell in wanted
                if (render := rendered[cell.policy][cell.serialisation]).tokens is not None
            }
    return texts


class TaskPrompts:
    """Builds the two messages a task sends with a given render."""

    def __init__(self, corpus: Path, phase_0: Phase0) -> None:
        self.phase_0 = phase_0
        self.queries = {query.id: query.text for query in load_queries("w-guru", corpus)}

    def build_messages(self, task: Task, render: str) -> tuple[ChatMessage, ...]:
        if isinstance(task, RequestTask):
            system, user = (
                self.phase_0.system,
                self.phase_0.user.format(render=render, query=self.queries[task.query_id]),
            )
        else:
            system, user = FACTUAL_SYSTEM, FACTUAL_USER.format(render=render, question=task.question)
        return ChatMessage(role="system", content=system), ChatMessage(role="user", content=user)
