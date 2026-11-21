"""The factual tasks of the P2-assembly experiment (the spec's requirements 14 and 15, and 33 for a depth with too few):
questions generated from W-GURU's specifications with no LLM, each with one atomic answer, then every answer re-derived
from a fresh read of its source document by pointer. Prints the counts by depth, kind and answer and the re-derivation
result, and records the tasks; on any mismatch it records nothing, names each one and exits 1.

    python -m p2_assembly.factual_tasks <corpus directory> <output.json>
"""

import hashlib
import json
import random
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, cast
from urllib.parse import unquote

from pydantic import JsonValue

from jsonrag.contracts import UnitGraph, UnitRecord
from jsonrag.loader import load
from jsonrag.openapi import NAME_MAPS, OpenApiAdapter
from jsonrag.pointers import escape, resolve, unescape
from jsonrag_eval.queries import load_queries
from jsonrag_eval.scoring import operation_root
from p1_retrieval.partitions import copy_inherited
from p2_assembly.operation import JsonObject, render_operation
from p2_assembly.tasks import SEED, TOKEN_LIMIT, RequestTask

Kind = Literal["required", "type", "default", "minimum", "maximum", "enum"]
Answer = bool | int | float | str

PER_DEPTH = 50
PER_OPERATION = 2
DEPTHS = (0, 1, 2)  # 2 stands for 2 or more
# Values that are data, not schema: a property named `type` inside an example must not read as a fact. This also
# skips a `default` response under `responses`, whose subtree holds no fact the other responses do not.
_OPAQUE = frozenset({"enum", "default", "example", "examples", "const"})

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


def derive_task_id(task: RequestTask | FactualTask) -> str:
    """A request task's query id; a factual task's is a hash of what makes it unique (operation, kind, logical
    pointer, subject)."""
    if isinstance(task, RequestTask):
        return task.query_id
    key = json.dumps([task.operation, task.kind, task.logical, task.subject])
    return "factual-" + hashlib.sha256(key.encode()).hexdigest()[:12]


@dataclass(frozen=True)
class FactualSelection:
    seed: int
    eligible: dict[int, int]  # by depth, 2 for 2 or more: the facts in operations under the size limit
    tasks: list[FactualTask]

    def counts(self) -> dict[int, int]:
        by_depth = Counter(min(t.depth, 2) for t in self.tasks)
        return {depth: by_depth[depth] for depth in DEPTHS}


def _normalise(value: JsonValue) -> Answer | None:
    """The atomic answer a default or a declared value stands for: a number or boolean as it is, a string (a
    NonJsonText, the loader's marker for a value YAML holds that JSON does not, becomes a plain str). A list, an object
    or null has no atomic answer, and gives None."""
    if isinstance(value, bool | int | float):
        return value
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
            if isinstance(bound := node.get(kind), int | float) and not isinstance(bound, bool):
                self.add(kind, logical, physical, hops, bound)
        members = node.get("enum")
        if isinstance(members, list) and members and all(isinstance(m, str) for m in members):
            self.add_enum(cast(list[str], members), logical, physical, hops)

    def add_enum(self, members: list[str], logical: str, physical: str, hops: int) -> None:
        """A member half the time, otherwise a value of another enum of the document that is not one of them."""
        rng = random.Random(f"{SEED}/{self.doc}/{self.operation}/{logical}")
        outsiders = [value for value in self.enum_values if value not in members]
        outsider = rng.choice(outsiders) if outsiders else None
        is_member = outsider is None or rng.random() < 0.5
        self.add("enum", logical, physical, hops, is_member, subject=rng.choice(members) if is_member else outsider)

    def add(
        self, kind: Kind, logical: str, physical: str, hops: int, answer: Answer, subject: str | None = None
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
                answer,
                question,
            )
        )


def _locate_parameters(graph: UnitGraph, unit: UnitRecord) -> dict[str, str]:
    """Where the document declares each parameter of the merged list copy_inherited builds: the inherited ones, as
    the adapter's merge rule left them in unit.inherited (an overridden path-level parameter is absent), ahead of the
    operation's own, so an own parameter's logical index is shifted by the number inherited."""
    pointer = unit.id.partition("#")[2]
    origins: dict[str, str] = {}
    for source, item in dict.fromkeys(
        (v.source.partition("#")[2], "/".join(v.path.split("/")[:3])) for v in unit.inherited
    ):
        _, key, *index = item.split("/")
        if index and unescape(key) == "parameters":
            origins[f"/parameters/{len(origins)}"] = source + item
    own = cast(JsonObject, graph.resolve(pointer)).get("parameters", [])
    for i in range(len(cast(list[JsonValue], own))):
        origins[f"/parameters/{len(origins)}"] = f"{pointer}/parameters/{i}"
    return origins


def choose_factual_tasks(candidates: dict[str, list[FactualTask]]) -> list[FactualTask]:
    """The factual tasks to run, from the candidates of each operation (operation id to the tasks the walker yields).
    PER_DEPTH per reference depth (2 stands for 2 or more) where the candidates hold them, and at most PER_OPERATION
    from one operation. The depths are served scarcest first, each to its fill target before the next, so a depth with
    fewer than PER_DEPTH eligible tasks gets every task it can hold; the shortfall is then filled from the other
    depths, up to PER_DEPTH * len(DEPTHS) in all, as far as the per-operation limit allows. Within a depth, one task
    per operation goes before a second, and the least used kind goes first so rare kinds are not drowned. Seeded: the
    same candidates give the same list, in a shuffled order."""
    rng = random.Random(SEED)
    operations = sorted(candidates)
    rng.shuffle(operations)
    chosen: dict[str, list[FactualTask]] = {operation: [] for operation in operations}
    used: Counter[Kind] = Counter()

    def pool_of(operation: str, depth: int | None) -> list[FactualTask]:
        if len(chosen[operation]) >= PER_OPERATION:
            return []
        return [
            t
            for t in candidates[operation]
            if t not in chosen[operation] and (depth is None or min(t.depth, 2) == depth)
        ]

    def take(depth: int | None) -> bool:
        """One choice: among the operations with the fewest tasks chosen so far that still hold a candidate, the least
        used kind over all of their pools, then a random operation and task of that kind. False when none is left."""
        pools = {operation: pool_of(operation, depth) for operation in operations}
        open_operations = [operation for operation, pool in pools.items() if pool]
        if not open_operations:
            return False
        fewest = min(len(chosen[operation]) for operation in open_operations)
        level = [operation for operation in open_operations if len(chosen[operation]) == fewest]
        kinds: list[Kind] = sorted({t.kind for operation in level for t in pools[operation]})
        kind = min(kinds, key=lambda k: (used[k], rng.random()))
        operation = rng.choice([o for o in level if any(t.kind == kind for t in pools[o])])
        used[kind] += 1
        chosen[operation].append(rng.choice([t for t in pools[operation] if t.kind == kind]))
        return True

    def count(depth: int | None) -> int:
        return sum(1 for ts in chosen.values() for t in ts if depth is None or min(t.depth, 2) == depth)

    scarcity = Counter(min(t.depth, 2) for ts in candidates.values() for t in ts)
    for depth in sorted(DEPTHS, key=lambda d: scarcity[d]):
        while count(depth) < PER_DEPTH and take(depth):
            pass
    while count(None) < PER_DEPTH * len(DEPTHS) and take(None):
        pass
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
            walker.origins = _locate_parameters(graph, units[operation])
            node = copy_inherited(units[operation], graph)
            walker.walk(node, "", operation.partition("#")[2], 0)
            if walker.tasks and render_operation(graph, operation, "inline-stub")["pretty"].fits(TOKEN_LIMIT):
                candidates[operation] = walker.tasks
    eligible = Counter(min(t.depth, 2) for tasks in candidates.values() for t in tasks)
    return FactualSelection(SEED, {depth: eligible[depth] for depth in DEPTHS}, choose_factual_tasks(candidates))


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
        f"depth {depth} holds {counts[depth]}, not {PER_DEPTH}: short by {PER_DEPTH - counts[depth]}"
        for depth in DEPTHS
        if counts[depth] < PER_DEPTH
    ]
    lines.append(f"by kind {dict(Counter(t.kind for t in selection.tasks))}")
    lines.append(f"by answer {dict(Counter(repr(t.answer) for t in selection.tasks if isinstance(t.answer, bool)))}")
    operations = Counter(t.operation for t in selection.tasks)
    lines.append(f"{len(operations)} operations, at most {max(operations.values(), default=0)} tasks in one")
    lines.append(
        f"re-derived {len(selection.tasks) - len(mismatches)} of {len(selection.tasks)} answers from the documents"
    )
    return "\n".join([*lines, *mismatches])


class MismatchError(Exception):
    """Raised by record_factual_tasks when a re-derived answer differs from its recorded one. `mismatches` holds one line
    per differing task (document and pointer, kind, recorded and derived answer), `selection` the selection that was
    checked. When it is raised the output file has not been written or touched."""

    def __init__(self, selection: FactualSelection, mismatches: list[str]) -> None:
        super().__init__(f"{len(mismatches)} re-derived answers differ from the recorded ones")
        self.selection = selection
        self.mismatches = mismatches


def record_factual_tasks(corpus: Path, selection: FactualSelection, output: Path) -> str:
    """Re-derive every task of the given selection from a fresh read of its document under the corpus directory, and
    write the selection to `output` as JSON only when no answer differs. Returns the report text. Raises MismatchError,
    carrying each mismatch, when any differs; the output is then left exactly as it was (an existing record unchanged,
    none created)."""
    mismatches = list_mismatches(corpus, selection.tasks)
    if mismatches:
        raise MismatchError(selection, mismatches)
    text = report(selection, mismatches)
    output.write_text(json.dumps(asdict(selection), indent=1) + "\n", encoding="utf-8")
    return text


def main(corpus: Path, output: Path) -> None:
    """Select the factual tasks of the corpus, print the report and record them through record_factual_tasks. On a
    MismatchError it prints the report with each mismatch named, writes nothing and raises SystemExit(1)."""
    selection = select_factual_tasks(corpus)
    try:
        print(record_factual_tasks(corpus, selection, output))
    except MismatchError as error:
        print(report(error.selection, error.mismatches))
        raise SystemExit(1) from error


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
