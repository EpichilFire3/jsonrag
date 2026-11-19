"""The factual tasks of the P2-assembly experiment (the spec's requirements 14 and 15, and 33 for a depth with too few):
questions generated from W-GURU's specifications with no LLM, each with one atomic answer, then every answer re-derived
from a fresh read of its source document by pointer. Prints the counts by depth, kind and answer and the re-derivation
result, and records the tasks.

    python -m p2_assembly.factual_tasks <corpus directory> <output.json>
"""

import json
import random
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, cast
from urllib.parse import unquote

from pydantic import JsonValue

from jsonrag.contracts import UnitGraph
from jsonrag.loader import load
from jsonrag.openapi import NAME_MAPS, OpenApiAdapter
from jsonrag.pointers import escape, resolve
from jsonrag_eval.queries import load_queries
from jsonrag_eval.scoring import operation_root
from p1_retrieval.partitions import copy_inherited
from p2_assembly.operation import JsonObject, render_operation
from p2_assembly.tasks import SEED, TOKEN_LIMIT

Kind = Literal["required", "type", "default", "minimum", "maximum", "enum"]
Answer = bool | int | float | str

PER_DEPTH = 50
PER_OPERATION = 2
DEPTHS = (0, 1, 2)  # 2 stands for 2 or more
# Values that are data, not schema: a property named `type` inside an example must not read as a fact. This also
# skips a `default` response under `responses`, whose subtree holds no fact the other responses do not.
_OPAQUE = frozenset({"enum", "default", "example", "examples", "const"})
_ENUM_DRAWS = 20

QUESTIONS: dict[Kind, str] = {
    "required": "is the property {at} required by the object that declares it?",
    "type": "what is the declared type of {at}?",
    "default": "what is the declared default of {at}?",
    "minimum": "what is the declared minimum of {at}?",
    "maximum": "what is the declared maximum of {at}?",
    "enum": "is the value {value} one of the enum values declared at {at}?",
}


@dataclass(frozen=True)
class FactualTask:
    doc: str
    operation: str
    kind: Kind
    logical: str  # the node asked about, as a pointer within the operation with every `$ref` replaced by its target
    physical: str  # the pointer in the document of the node that holds the fact: the object, for a property's required
    subject: str | None  # the property name for required, the named value for enum
    depth: int  # the `$ref`s crossed on the logical path to the node that holds the fact
    answer: Answer
    question: str


@dataclass(frozen=True)
class FactualSelection:
    seed: int
    eligible: dict[int, int]  # by depth, 2 for 2 or more: the facts in operations under the size limit
    tasks: list[FactualTask]

    def counts(self) -> dict[int, int]:
        return {depth: count for depth in DEPTHS if (count := Counter(min(t.depth, 2) for t in self.tasks)[depth])}


def _normalise(value: JsonValue) -> Answer | None:
    """A plain scalar for a number, a boolean or a string, None for anything else: the loader's round-trip types are
    subclasses and would not compare equal in type to a re-derived value."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    return str(value) if isinstance(value, str) else None


def _list_enum_values(document: JsonValue) -> list[str]:
    """Every string in every enum list of the document, sorted: where an enum question's false value is drawn from."""
    found, stack = set(), [document]
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, dict):
            stack.extend(node.values())
            if isinstance(members := node.get("enum"), list):
                found.update(m for m in members if isinstance(m, str))
    return sorted(found)


class _FactWalker:
    """Every fact of one operation, with the operation's references followed. A component is read once, where the
    inline-stub render first shows it, and a reference back onto it is not followed."""

    def __init__(self, graph: UnitGraph, doc: str, operation: str, name: str, enum_values: list[str]) -> None:
        self.graph = graph
        self.doc = doc
        self.operation = operation
        self.name = name
        self.enum_values = enum_values
        self.origins: dict[str, str] = {}  # logical pointer to physical, for the path-level parameters copied in
        self.seen: set[str] = set()
        self.tasks: list[FactualTask] = []

    def walk(self, node: JsonValue, logical: str, physical: str, hops: int) -> None:
        if isinstance(node, list):
            for index, item in enumerate(node):
                at = f"{logical}/{index}"
                self.walk(item, at, self.origins.get(at, f"{physical}/{index}"), hops)
        elif isinstance(node, dict):
            self.read(node, logical, physical, hops)
            for key, value in node.items():
                if key == "$ref" or key.startswith("x-") or key in _OPAQUE:
                    continue
                at, where = f"{logical}/{escape(key)}", f"{physical}/{escape(key)}"
                if key in NAME_MAPS and isinstance(value, dict):
                    for name, item in value.items():
                        self.walk(item, f"{at}/{escape(name)}", f"{where}/{escape(name)}", hops)
                else:
                    self.walk(value, at, where, hops)
            self.follow(node.get("$ref"), logical, hops)

    def follow(self, ref: JsonValue, logical: str, hops: int) -> None:
        if not isinstance(ref, str) or not ref.startswith("#") or (pointer := unquote(ref[1:])) in self.seen:
            return
        try:
            target = self.graph.resolve(pointer)
        except LookupError:
            return
        self.seen.add(pointer)
        self.walk(target, logical, pointer, hops + 1)

    def read(self, node: JsonObject, logical: str, physical: str, hops: int) -> None:
        if isinstance(properties := node.get("properties"), dict) and isinstance(
            required := node.get("required", []), list
        ):
            for name in properties:
                at = f"{logical}/properties/{escape(name)}"
                self.add("required", at, physical, hops, name in required, subject=name)
        if isinstance(node.get("type"), str):
            self.add("type", logical, physical, hops, node["type"])
        if "default" in node and (default := _normalise(node["default"])) is not None:
            self.add("default", logical, physical, hops, default)
        for kind in ("minimum", "maximum"):
            if isinstance(node.get(kind), int | float) and not isinstance(node[kind], bool):
                self.add(kind, logical, physical, hops, node[kind])
        members = node.get("enum")
        if isinstance(members, list) and members and all(isinstance(m, str) for m in members):
            self.add_enum(cast(list[str], members), logical, physical, hops)

    def add_enum(self, members: list[str], logical: str, physical: str, hops: int) -> None:
        """A member half the time, otherwise a value of another enum of the document that is not one of them."""
        rng = random.Random(f"{SEED}/{self.doc}/{self.operation}/{logical}")
        others = (rng.choice(self.enum_values) for _ in range(_ENUM_DRAWS)) if self.enum_values else ()
        outsider = next((value for value in others if value not in members), None)
        is_member = outsider is None or rng.random() < 0.5
        self.add("enum", logical, physical, hops, is_member, subject=rng.choice(members) if is_member else outsider)

    def add(
        self, kind: Kind, logical: str, physical: str, hops: int, answer: JsonValue, subject: str | None = None
    ) -> None:
        question = f"In the operation `{self.name}`, with every $ref replaced by its target, "
        question += QUESTIONS[kind].format(at=logical or "the operation", value=json.dumps(subject))
        self.tasks.append(
            FactualTask(
                self.doc,
                self.operation,
                kind,
                logical,
                physical,
                subject,
                hops,
                cast(Answer, _normalise(answer)),
                question,
            )
        )


def _locate_parameters(graph: UnitGraph, operation: str) -> dict[str, str]:
    """Where the document declares each parameter of the merged list copy_inherited builds: the path item's ahead of
    the operation's own, so an own parameter's logical index is shifted by the path-level count."""
    pointer = operation.partition("#")[2]
    item = pointer.rsplit("/", 1)[0]
    origins = {}
    for owner in (item, pointer):
        parameters = cast(JsonObject, graph.resolve(owner)).get("parameters", [])
        count = len(cast(list[JsonValue], parameters))
        origins.update({f"/parameters/{len(origins) + i}": f"{owner}/parameters/{i}" for i in range(count)})
    return origins


def _pick(candidates: dict[str, list[FactualTask]]) -> list[FactualTask]:
    """50 per depth where the operations hold them, at most 2 per operation; a depth that falls short is filled from
    the others. Rounds go one task per operation first so the tasks spread, and the scarcest depth is served first."""
    rng = random.Random(SEED)
    operations = sorted(candidates)
    rng.shuffle(operations)
    chosen: dict[str, list[FactualTask]] = {operation: [] for operation in operations}
    used: Counter[Kind] = Counter()  # the least used kind goes first, or `type` would drown the rare kinds

    def take(operation: str, depth: int | None) -> bool:
        pool = [
            t
            for t in candidates[operation]
            if t not in chosen[operation] and (depth is None or min(t.depth, 2) == depth)
        ]
        if not pool or len(chosen[operation]) >= PER_OPERATION:
            return False
        kinds: list[Kind] = sorted({t.kind for t in pool})
        kind = min(kinds, key=lambda k: (used[k], rng.random()))
        used[kind] += 1
        chosen[operation].append(rng.choice([t for t in pool if t.kind == kind]))
        return True

    def count(depth: int | None) -> int:
        return sum(1 for ts in chosen.values() for t in ts if depth is None or min(t.depth, 2) == depth)

    scarcity = Counter(min(t.depth, 2) for ts in candidates.values() for t in ts)
    for _ in range(PER_OPERATION):
        for depth in sorted(DEPTHS, key=lambda d: scarcity[d]):
            for operation in operations:
                if count(depth) < PER_DEPTH:
                    take(operation, depth)
    for _ in range(PER_OPERATION):
        for operation in operations:
            if count(None) < PER_DEPTH * len(DEPTHS):
                take(operation, None)
    tasks = sorted((t for ts in chosen.values() for t in ts), key=lambda t: (t.doc, t.operation, t.logical, t.kind))
    rng.shuffle(tasks)
    return tasks


def select_factual_tasks(corpus: Path) -> FactualSelection:
    """The factual tasks of the corpus directory: facts of every gold operation of a W-GURU query whose stub-pretty
    render is at most TOKEN_LIMIT tokens, one document held at a time."""
    workload = corpus / "w-guru"
    wanted: dict[str, set[str]] = {}
    for query in load_queries("w-guru", corpus):
        for gold in query.gold:
            wanted.setdefault(query.doc, set()).add(f"{query.doc}#{operation_root(gold.operations[0])}")
    candidates: dict[str, list[FactualTask]] = {}
    for doc in sorted(wanted):
        source = load(workload, doc)
        graph = OpenApiAdapter(root=workload).build(source.document, source.uri, source.sha256)
        units = {unit.id: unit for unit in graph.units}
        enum_values = _list_enum_values(source.document)
        for operation in sorted(wanted[doc]):
            walker = _FactWalker(graph, doc, operation, units[operation].display_name, enum_values)
            walker.origins = _locate_parameters(graph, operation)
            node = copy_inherited(units[operation], graph)
            walker.walk(node, "", operation.partition("#")[2], 0)
            if walker.tasks and render_operation(graph, operation, "inline-stub")["pretty"].fits(TOKEN_LIMIT):
                candidates[operation] = walker.tasks
    eligible = Counter(min(t.depth, 2) for tasks in candidates.values() for t in tasks)
    return FactualSelection(SEED, {depth: eligible[depth] for depth in DEPTHS}, _pick(candidates))


def rederive(document: JsonValue, task: FactualTask) -> Answer | None:
    """The task's answer read from the document at the task's pointer, by the task's kind alone."""
    node = cast(JsonObject, resolve(document, task.physical))
    if task.kind == "required":
        required = cast(list[JsonValue], node.get("required", []))
        return task.subject in cast(JsonObject, node["properties"]) and task.subject in required
    if task.kind == "enum":
        return task.subject in cast(list[JsonValue], node["enum"])
    return _normalise(node[task.kind])


def list_mismatches(corpus: Path, tasks: list[FactualTask]) -> list[str]:
    """Each task whose re-derived answer, from a fresh read of its document, differs from its recorded one in value
    or in type."""
    documents: dict[str, JsonValue] = {}
    mismatches = []
    for task in tasks:
        if task.doc not in documents:
            documents[task.doc] = load(corpus / "w-guru", task.doc).document
        derived = rederive(documents[task.doc], task)
        if type(derived) is not type(task.answer) or derived != task.answer:
            mismatches.append(f"{task.doc}{task.physical} {task.kind}: recorded {task.answer!r}, derived {derived!r}")
    return mismatches


def report(selection: FactualSelection, mismatches: list[str]) -> str:
    """The count per depth and, where a depth fell short of 50, how far; the counts by kind and by answer; and the
    re-derivation result."""
    counts = selection.counts()
    lines = [f"{len(selection.tasks)} factual tasks; eligible facts by depth {selection.eligible} (2 is 2 or more)"]
    lines.append(f"by depth {counts}")
    lines += [
        f"depth {depth} holds {counts.get(depth, 0)}, not {PER_DEPTH}: short by {PER_DEPTH - counts.get(depth, 0)}"
        for depth in DEPTHS
        if counts.get(depth, 0) != PER_DEPTH
    ]
    lines.append(f"by kind {dict(Counter(t.kind for t in selection.tasks))}")
    lines.append(f"by answer {dict(Counter(repr(t.answer) for t in selection.tasks if isinstance(t.answer, bool)))}")
    operations = Counter(t.operation for t in selection.tasks)
    lines.append(f"{len(operations)} operations, at most {max(operations.values(), default=0)} tasks in one")
    lines.append(
        f"re-derived {len(selection.tasks) - len(mismatches)} of {len(selection.tasks)} answers from the documents"
    )
    return "\n".join([*lines, *mismatches])


def main(corpus: Path, output: Path) -> None:
    selection = select_factual_tasks(corpus)
    mismatches = list_mismatches(corpus, selection.tasks)
    output.write_text(json.dumps(asdict(selection), indent=1) + "\n", encoding="utf-8")
    print(report(selection, mismatches))
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
