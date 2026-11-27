"""The two frozen agent task sets of the P3-agent card (spec requirements 15 and 16, Addendum 4): the queries eligible
as agent tasks, drawn by the recorded seed into the screen and converge sets before any LLM call.

    python -m p3_agent.task_sets draw <corpus directory> <task_sets.json>
    python -m p3_agent.task_sets counts <task_sets.json>
"""

import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import cast

from pydantic import JsonValue

from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import Query, Workload, load_queries
from jsonrag_eval.scoring import operation_root
from p1_retrieval.partitions import copy_inherited
from p2_assembly.operation import LINE, JsonObject, render_operation
from p2_assembly.tasks import _is_required_input  # P2 has no public form of this rule and its harness is not edited

SEED = 20261109
EXPERIMENTS = Path(__file__).parents[4]
PHASE_0_TASKS = EXPERIMENTS / "phase_0" / "P0-llm-screen" / "harness" / "tasks.json"
P2_REQUEST_TASKS = EXPERIMENTS / "phase_2" / "P2-assembly" / "request_tasks.json"
# set name -> (workload -> task count), requirement 16; no W-REST set (Addendum 4)
SETS: dict[str, dict[Workload, int]] = {
    "screen": {"w-guru": 75, "w-big": 75},
    "converge": {"w-guru": 100, "w-big": 100},
}


def _used_ids() -> set[str]:
    phase_0 = {task["id"] for task in json.loads(PHASE_0_TASKS.read_text(encoding="utf-8"))["tasks"]}
    p2 = {task["query_id"] for task in json.loads(P2_REQUEST_TASKS.read_text(encoding="utf-8"))["tasks"]}
    return phase_0 | p2


def _is_eligible(corpus: Path, queries: list[Query]) -> list[Query]:
    """The queries of one workload that are not field questions and whose every gold operation takes a required
    non-path parameter or a request body and has a sendable render (its unexpanded render is not over the line)."""
    workload = corpus / queries[0].workload
    eligible = []
    for doc in sorted({q.doc for q in queries}):
        source = load(workload, doc)
        graph = OpenApiAdapter(root=workload).build(source.document, source.uri, source.sha256)
        units = {unit.id: unit for unit in graph.units}
        for query in (q for q in queries if q.doc == doc):
            operations = [f"{doc}#{operation_root(gold.operations[0])}" for gold in query.gold]
            is_ok = True
            for operation in operations:
                node = cast(JsonObject, copy_inherited(units[operation], graph))
                request = [
                    *cast(list[JsonValue], node.get("parameters", [])),
                    *([node["requestBody"]] if "requestBody" in node else []),
                ]
                if "requestBody" not in node and not any(_is_required_input(graph, item) for item in request):
                    is_ok = False
                    break
                render = render_operation(graph, operation, "pointers")["minified"]
                if render.outcome != "rendered" or cast(int, render.tokens) > LINE:
                    is_ok = False
                    break
            if is_ok:
                eligible.append(query)
    return eligible


def draw(corpus: Path) -> dict[str, object]:
    """Every eligible task of each workload in the seed's order, cut into the two sets, which share no id. A workload
    with fewer eligible tasks than its sets need is an error: the sets are not drawn short."""
    used = _used_ids()
    needed: dict[Workload, int] = {}
    for counts in SETS.values():
        for workload, count in counts.items():
            needed[workload] = needed.get(workload, 0) + count
    sets: dict[str, list[dict[str, object]]] = {name: [] for name in SETS}
    pool: dict[str, int] = {}
    for workload, count in needed.items():
        queries = [q for q in load_queries(workload, corpus) if q.id not in used and q.kind != "field"]
        eligible = sorted(_is_eligible(corpus, queries), key=lambda q: q.id)
        pool[workload] = len(eligible)
        if len(eligible) < count:
            raise ValueError(f"{workload} has {len(eligible)} eligible tasks, the sets need {count}")
        random.Random(f"{SEED}:{workload}").shuffle(eligible)
        taken = 0
        for name, counts in SETS.items():
            if workload in counts:
                for query in eligible[taken : taken + counts[workload]]:
                    sets[name].append(
                        {"id": query.id, "workload": workload, "style": query.style, "operations": len(query.gold)}
                    )
                taken += counts[workload]
    return {"seed": SEED, "eligible": pool, "sets": sets}


def load_set(task_sets: dict[str, object], name: str, corpus: Path) -> list[Query]:
    """The queries of one drawn set, in the set's order, as `Query` rows with their gold operations and
    `GoldOp.equivalents`, which the plan grader reads."""
    sets = cast(dict[str, list[dict[str, str]]], task_sets["sets"])
    by_id = {
        q.id: q
        for workload in {t["workload"] for t in sets[name]}
        for q in load_queries(cast(Workload, workload), corpus)
    }
    return [by_id[task["id"]] for task in sets[name]]


def report(task_sets: dict[str, object]) -> str:
    sets = cast(dict[str, list[dict[str, object]]], task_sets["sets"])
    lines = []
    for name, tasks in sets.items():
        by = {key: dict(Counter(str(task[key]) for task in tasks)) for key in ("workload", "style", "operations")}
        lines.append(
            f"{name}: {len(tasks)} tasks; by workload {by['workload']}; style {by['style']}; operations {by['operations']}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    if sys.argv[1] == "draw":
        drawn = draw(Path(sys.argv[2]))
        Path(sys.argv[3]).write_text(json.dumps(drawn, indent=1) + "\n", encoding="utf-8")
        print(report(drawn))
    else:
        print(report(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))))
