"""The request-construction tasks of the P2-assembly experiment (the spec's requirements 12 and 13, and 33 for a count
that differs from the card's): every W-GURU query that passes the filters, in an order fixed by the seed. Prints the
filter funnel and the counts by style and depth, and records the query ids.

    python -m p2_assembly.tasks <corpus directory> <output.json>
"""

import json
import random
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import cast
from urllib.parse import unquote

from pydantic import JsonValue

from jsonrag.contracts import UnitGraph
from jsonrag.loader import load
from jsonrag.openapi import NAME_MAPS, OpenApiAdapter
from jsonrag.pointers import escape
from jsonrag_eval.queries import Query, load_queries
from p1_retrieval.partitions import copy_inherited
from p2_assembly.operation import JsonObject, render_operation

SEED = 20261109
TOKEN_LIMIT = 6_000
PHASE_0_TASKS = Path(__file__).parents[4] / "phase_0" / "P0-llm-screen" / "harness" / "tasks.json"

# Counted on 2026-11-19 (requirement 13); the run uses its own count and reports the difference (requirement 33).
CARD_COUNT = 116
CARD_STYLES = {"llm": 92, "human": 24}
CARD_DEPTHS = {1: 59, 2: 30, 3: 27}  # 3 is depth 3 or more


@dataclass(frozen=True)
class RequestTask:
    query_id: str
    doc: str
    operation: str
    style: str
    depth: int  # the deepest `$ref` chain on the request side
    tokens: int  # stub-pretty, o200k_base


@dataclass(frozen=True)
class Selection:
    seed: int
    funnel: list[tuple[str, int]]
    tasks: list[RequestTask]

    def counts(self) -> tuple[dict[str, int], dict[int, int]]:
        """Tasks by style, and by depth with 3 standing for 3 or more."""
        depths = Counter(min(task.depth, 3) for task in self.tasks)
        return dict(Counter(task.style for task in self.tasks)), {depth: depths[depth] for depth in (1, 2, 3)}


def _is_required_input(graph: UnitGraph, param: JsonValue) -> bool:
    """A required parameter that is not in the path, or a body or form parameter (Swagger 2.0). A parameter may be a
    `$ref` to a shared one, itself a `$ref`."""
    for _ in range(50):
        if not (isinstance(param, dict) and isinstance(ref := param.get("$ref"), str)):
            break
        param = graph.resolve(unquote(ref.removeprefix("#")))
    return isinstance(param, dict) and (
        (param.get("required") is True and param.get("in") != "path") or param.get("in") in ("body", "formData")
    )


def _chain_depth(
    graph: UnitGraph, node: JsonValue, path: frozenset[str] = frozenset(), is_name_map: bool = False
) -> int:
    """The most `$ref`s one chain of them passes through in node, 0 when it holds none. A reference back onto the
    chain counts as one and is not followed. Which sites are references is the adapter's rule, as in operation.py: an
    x- value is opaque and a key of a name-map mapping is a name."""
    if isinstance(node, list):
        return max((_chain_depth(graph, item, path) for item in node), default=0)
    if not isinstance(node, dict):
        return 0
    depth = max(
        (
            _chain_depth(graph, value, path, key in NAME_MAPS and not is_name_map)
            for key, value in node.items()
            if (key != "$ref" or is_name_map) and not (key.startswith("x-") and not is_name_map)
        ),
        default=0,
    )
    ref = node.get("$ref")
    if is_name_map or not isinstance(ref, str) or not ref.startswith("#"):
        return depth
    pointer = unquote(ref[1:])
    try:
        target = graph.resolve(pointer)
    except LookupError:
        return max(depth, 1)
    return max(depth, 1 + (0 if pointer in path else _chain_depth(graph, target, path | {pointer})))


def _funnel_stages(queries: list[Query], phase_0_ids: set[str], kinds: dict[str, str]) -> list[tuple[str, list[Query]]]:
    """The filters that need no document, each with the queries that pass it and all those before."""
    stages = [
        ("single-operation queries of kind op", lambda q: kinds[q.id] == "op" and len(q.gold) == 1),
        ("not ending in a question mark", lambda q: not q.text.rstrip().endswith("?")),
        ("outside phase 0's tasks", lambda q: q.id not in phase_0_ids),
    ]
    passing, funnel = queries, []
    for name, keep in stages:
        passing = [q for q in passing if keep(q)]
        funnel.append((name, passing))
    return funnel


def select_request_tasks(corpus: Path) -> Selection:
    """Every request-construction task of the corpus directory, in the seed's order. The filters that read a document
    run in one pass over it, one document held at a time, and are counted in the funnel in the order the spec lists
    them."""
    workload = corpus / "w-guru"
    queries = load_queries("w-guru", corpus)
    kinds = {
        row["id"]: row["kind"]
        for row in map(json.loads, (workload / "query_meta.jsonl").read_text(encoding="utf-8").splitlines())
    }
    phase_0_ids = {task["id"] for task in json.loads(PHASE_0_TASKS.read_text(encoding="utf-8"))["tasks"]}
    stages = _funnel_stages(queries, phase_0_ids, kinds)
    funnel = [("W-GURU queries", len(queries)), *((name, len(passing)) for name, passing in stages)]
    survivors = stages[-1][1]

    has_input, has_ref, fitting = [], [], []
    for doc in sorted({q.doc for q in survivors}):
        source = load(workload, doc)
        graph = OpenApiAdapter(root=workload).build(source.document, source.uri, source.sha256)
        for query in (q for q in survivors if q.doc == doc):
            gold = query.gold[0]
            operation = f"{doc}#/paths/{escape(gold.path)}/{gold.method.lower()}"
            node = cast(JsonObject, copy_inherited(next(u for u in graph.units if u.id == operation), graph))
            request = [
                *cast(list[JsonValue], node.get("parameters", [])),
                *([node["requestBody"]] if "requestBody" in node else []),
            ]
            if "requestBody" not in node and not any(_is_required_input(graph, item) for item in request):
                continue
            has_input.append(query)
            depth = _chain_depth(graph, request)
            if depth == 0:
                continue
            has_ref.append(query)
            stub_pretty = render_operation(graph, operation, "inline-stub")["pretty"]
            if stub_pretty.fits(TOKEN_LIMIT) and stub_pretty.tokens is not None:
                fitting.append(RequestTask(query.id, doc, operation, query.style, depth, stub_pretty.tokens))
    funnel += [
        ("a required non-path parameter or a request body", len(has_input)),
        ("a $ref on the request side", len(has_ref)),
        (f"stub-pretty at most {TOKEN_LIMIT:,} o200k_base tokens", len(fitting)),
    ]
    tasks = sorted(fitting, key=lambda task: task.query_id)
    random.Random(SEED).shuffle(tasks)
    return Selection(SEED, funnel, tasks)


def report(selection: Selection) -> str:
    """The funnel, the counts by style and depth, and, when the build's own count differs from the card's, each
    difference."""
    styles, depths = selection.counts()
    lines = [f"{count:5d}  {name}" for name, count in selection.funnel]
    lines.append(f"{len(selection.tasks)} request tasks; by style {styles}; by depth {depths} (3 is 3 or more)")
    card = {"tasks": CARD_COUNT, **CARD_STYLES, **{f"depth {d}": n for d, n in CARD_DEPTHS.items()}}
    own = {"tasks": len(selection.tasks), **styles, **{f"depth {d}": n for d, n in depths.items()}}
    differences = [f"{name}: {own.get(name, 0)}, the card's {n}" for name, n in card.items() if own.get(name, 0) != n]
    lines.append(
        "differs from the card's counts of 2026-11-19: " + "; ".join(differences)
        if differences
        else "matches the card's counts of 2026-11-19"
    )
    return "\n".join(lines)


def main(corpus: Path, output: Path) -> None:
    selection = select_request_tasks(corpus)
    output.write_text(json.dumps(asdict(selection), indent=1) + "\n", encoding="utf-8")
    print(report(selection))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
