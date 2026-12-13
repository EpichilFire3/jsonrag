"""The final comparison's question records: five kinds over eight formats, every gold confirmed by a script, the confirmed
questions split 70/30 into a tuning set and a held-out set.

A question arrives as a `Candidate`: with its own gold (a stored set, a scripted question, FHIR-AgentBench) or with a
`Recipe` a writer proposed. `build_questions` runs the gold scripts and drops, and counts, every candidate whose gold a
script cannot confirm; FHIR-AgentBench's questions keep the benchmark's answer and are not put through it. The held-out
set is written to the records and read by the final runs only.
"""

import argparse
import csv
import hashlib
import json
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Literal

from pydantic import JsonValue, model_validator
from ruamel.yaml import YAML, YAMLError
from ruamel.yaml.constructor import SafeConstructor

from jsonrag.contracts import Frozen
from jsonrag.pointers import escape
from jsonrag_eval.fhir_transfer import Kind as PlanKind
from jsonrag_eval.fhir_transfer import NotScripted, Present, classify, read_questions
from jsonrag_eval.queries import CORPUS, Query, Workload, load_queries
from jsonrag_eval.question_gold import (
    BenchmarkGold,
    FieldGold,
    Gold,
    Place,
    Recipe,
    UnitGold,
    compute_gold,
    confirm_places,
)
from jsonrag_eval.routing import DATA_CLASSES
from jsonrag_eval.scripted_questions import NotExpressed

Kind = Literal["find_unit", "deep_fact", "count_list", "join", "absent_null"]
KINDS: tuple[Kind, ...] = ("find_unit", "deep_fact", "count_list", "join", "absent_null")
Format = Literal["openapi-small", "openapi-large", "postman", "crd", "cyclonedx", "sarif", "fhir", "geojson"]
SHIPPED: tuple[Format, ...] = ("openapi-small", "openapi-large", "postman", "crd", "cyclonedx", "sarif", "fhir")
UNSEEN: tuple[Format, ...] = ("geojson",)
# Absent and null questions run end-to-end only (spec Behaviour 15), so a format with no end-to-end run has none.
RETRIEVAL_ONLY: tuple[Format, ...] = ("postman", "sarif")
# The sources whose documents never leave the allowed route: FHIR, which has no workload of its own, and every workload
# routing.DATA_CLASSES classes restricted.
RESTRICTED_SOURCES = ("fhir", *(workload for workload, each in DATA_CLASSES.items() if each == "restricted"))
HELD_OUT_PERCENT = 30
SHIPPED_MINIMUM = 27  # 30% of 27 is 8: at least 9 held out after the rounded-up share, so a drop or two leaves 8
UNSEEN_MINIMUM = 8
SEED = 20261206
FORMAT_OF_WORKLOAD: dict[Workload, Format] = {
    "w-guru": "openapi-small",
    "w-soc": "openapi-small",
    "w-rest": "openapi-small",
    "w-big": "openapi-large",
    "w-pm": "postman",
}
# The kind of a scripted question, fixed once (spec Addendum 1, item 6): a lookup finds the unit, a filter, count, group or
# percentile counts or lists, a links question joins a result to its rule or a component to its dependency.
ScriptedKind = Literal["lookup", "filter", "count", "group", "percentile", "links"]
SCRIPTED_KINDS: dict[ScriptedKind, Kind] = {
    "lookup": "find_unit",
    "filter": "count_list",
    "count": "count_list",
    "group": "count_list",
    "percentile": "count_list",
    "links": "join",
}
# The kind of a FHIR-AgentBench template, by the plan kind the scripted FHIR test reads from its text, fixed once.
BENCHMARK_KINDS: dict[PlanKind, Kind] = {
    "exists": "find_unit",
    "time": "deep_fact",
    "value": "deep_fact",
    "name": "deep_fact",
    "gender": "deep_fact",
    "count": "count_list",
    "total": "count_list",
    "agg": "count_list",
    "extreme": "join",
    "change": "join",
    "compare": "join",
    "visit": "join",
}
ReadDocument = Callable[[str], JsonValue]


class Candidate(Frozen):
    """A question before its gold is confirmed: it holds a gold of its own or a recipe, never both. One with neither (a
    stored question whose unit the document lacks) is dropped by the build."""

    id: str
    format: Format
    kind: Kind
    text: str
    document: str
    source: str
    gold: Gold | None = None
    recipe: Recipe | None = None

    @model_validator(mode="after")
    def _has_not_both(self) -> "Candidate":
        if self.gold is not None and self.recipe is not None:
            raise ValueError(f"candidate {self.id} holds a gold and a recipe: a question has one or the other")
        return self


class Question(Frozen):
    id: str
    format: Format
    kind: Kind
    text: str
    document: str
    source: str
    gold: Gold


class SplitQuestion(Question):
    split: Literal["tuning", "held_out"]


class Dropped(Frozen):
    format: Format
    kind: Kind
    count: int


class Shortfall(Frozen):
    format: Format
    kind: Kind
    have: int
    need: int


class QuestionRecords(Frozen):
    """What the final runs read: every question with its set, what was dropped, and the seed the split ranked by. An id
    names one question: the runs look a question up by it."""

    seed: int
    questions: tuple[SplitQuestion, ...]
    dropped: tuple[Dropped, ...]

    @model_validator(mode="after")
    def _has_unique_ids(self) -> "QuestionRecords":
        repeated = sorted(i for i, count in Counter(q.id for q in self.questions).items() if count > 1)
        if repeated:
            raise ValueError(f"{len(repeated)} question ids name more than one question: {', '.join(repeated)}")
        return self


class ScriptedRecord(Frozen):
    """A scripted question as the computed-answer scripts state it, over a document, with the places its answer rests on."""

    kind: ScriptedKind
    document: str
    text: str
    places: tuple[Place, ...]
    answer: JsonValue


class BenchmarkRow(Frozen):
    id: str
    plan_kind: PlanKind
    text: str
    answer: str
    document: str


def unit_pointer(method: str, path: str) -> str:
    return f"/paths/{escape(path)}/{method.lower()}"


def request_pointer(collection: JsonValue, names: str) -> str | None:
    """The pointer of the Postman request a gold key names (folder names, then the request's, joined by `/`), or None when
    the collection has no such item."""
    node, pointer = collection, ""
    for name in names.split("/"):
        items = node.get("item", []) if isinstance(node, dict) else []
        found = next((index for index, item in enumerate(items) if item.get("name") == name), None)
        if found is None:
            return None
        node, pointer = items[found], f"{pointer}/item/{found}"
    return pointer


def from_stored(queries: Iterable[Query], read_document: ReadDocument) -> list[Candidate]:
    """A stored set's questions. One that has a field pointer is a deep fact with that field as its gold; one with only
    its unit keeps the unit (an OpenAPI operation, or a Postman request) as gold and finds the unit. A stored question is
    one question, never two. A gold operation the document does not hold is left out, and the build drops a question
    left with none. Every document is named from the corpus data directory, `w-guru/<doc>`."""
    candidates = []
    for query in queries:
        fmt = FORMAT_OF_WORKLOAD[query.workload]
        document = f"{query.workload}/{query.doc}"
        if query.gold_pointer is not None:
            gold: Gold | None = FieldGold(places=(Place(document=document, pointer=query.gold_pointer),), answer=None)
            kind: Kind = "deep_fact"
        else:
            places = []
            for operation in query.gold:
                for file, method, path in operation.operations:
                    named = f"{query.workload}/{file}"
                    is_request = method == "REQUEST"
                    pointer = request_pointer(read_document(named), path) if is_request else unit_pointer(method, path)
                    if pointer is not None:
                        places.append(Place(document=named, pointer=pointer))
            gold, kind = (UnitGold(places=tuple(places)) if places else None), "find_unit"
        candidates.append(
            Candidate(
                id=query.id, format=fmt, kind=kind, text=query.text, document=document, source=query.workload, gold=gold
            )
        )
    return candidates


def from_scripted(fmt: Format, records: Iterable[ScriptedRecord]) -> list[Candidate]:
    """Scripted questions with field gold: the places their answers rest on and the answer the script computed."""
    return [
        Candidate(
            id=f"{fmt}-scripted-{number:04d}",
            format=fmt,
            kind=SCRIPTED_KINDS[record.kind],
            text=record.text,
            document=record.document,
            source="scripted",
            gold=FieldGold(places=record.places, answer=record.answer),
        )
        for number, record in enumerate(records, 1)
    ]


def from_benchmark(rows: Iterable[BenchmarkRow]) -> list[Candidate]:
    """FHIR-AgentBench's questions, each with the benchmark's answer as its gold."""
    return [
        Candidate(
            id=row.id,
            format="fhir",
            kind=BENCHMARK_KINDS[row.plan_kind],
            text=row.text,
            document=row.document,
            source="fhir-agentbench",
            gold=BenchmarkGold(answer=row.answer),
        )
        for row in rows
    ]


def read_benchmark(path: Path) -> tuple[list[BenchmarkRow], int]:
    """The rows of FHIR-AgentBench's question file (the CSV `fhir_transfer.read_questions` reads: the asked question in
    its `question` column) and the number left out. A question's kind comes from the plan kind the scripted FHIR test
    gives it, which reads its template alone; one that test cannot plan has no kind in the fixed table and is left out.
    Its document is the patient's Bundle, `fhir/<patient>.json`."""
    csv.field_size_limit(10**9)
    with path.open(newline="", encoding="utf-8") as file:
        asked = {row["question_id"]: row["question"] for row in csv.DictReader(file)}
    rows, left_out = [], 0
    for question in read_questions(path):
        # The kind rests on the template; this present keeps `classify` from refusing a question for a record that the
        # patient's document, never read here, might lack.
        present = Present(frozenset({"Location"}), frozenset({question.patient}))
        try:
            kind = classify(question, present).kind
        except (NotExpressed, NotScripted):
            left_out += 1
            continue
        document = f"fhir/{question.patient}.json"
        rows.append(
            BenchmarkRow(
                id=question.id, plan_kind=kind, text=asked[question.id], answer=question.answer, document=document
            )
        )
    return rows, left_out


def _confirm(candidate: Candidate, read_document: ReadDocument) -> Gold | None:
    gold = candidate.gold
    if isinstance(gold, BenchmarkGold):
        return gold
    if isinstance(gold, UnitGold | FieldGold):
        values_by_document = [confirm_places(read_document(place.document), (place,)) for place in gold.places]
        if any(values is None for values in values_by_document):
            return None
        if isinstance(gold, FieldGold) and gold.answer is None:
            values = [found[0] for found in values_by_document if found]
            return FieldGold(places=gold.places, answer=values[0] if len(values) == 1 else values)
        return gold
    if candidate.recipe is None or not fits_kind(candidate.kind, candidate.recipe):
        return None
    return compute_gold(read_document(candidate.document), candidate.document, candidate.recipe)


def fits_kind(kind: Kind, recipe: Recipe) -> bool:
    """Whether a writer's recipe asks what its kind asks: one object for find-the-unit, one scalar for a deep fact, a count or
    a list over one path, one path per part for a join, an absent or null key. A recipe of another shape would carry gold
    of another kind under this kind's label, so the build drops it and counts it."""
    one_path = len(recipe.paths) == 1
    return {
        "find_unit": recipe.op == "unit" and one_path,
        "deep_fact": recipe.op == "value" and one_path,
        "count_list": recipe.op in ("count", "list") and one_path,
        "join": recipe.op in ("value", "list") and len(recipe.paths) > 1,
        "absent_null": recipe.op in ("absent", "null"),
    }[kind]


def build_questions(
    candidates: Iterable[Candidate], read_document: ReadDocument
) -> tuple[list[Question], list[Dropped]]:
    """The questions whose gold a script confirms, in the order given, and the count dropped per format and kind. A
    document that cannot be read drops its candidates the same way."""
    confirmed: list[Question] = []
    dropped: Counter[tuple[Format, Kind]] = Counter()
    for candidate in candidates:
        try:
            gold = _confirm(candidate, read_document)
        except (OSError, json.JSONDecodeError, YAMLError):
            gold = None
        if gold is None:
            dropped[candidate.format, candidate.kind] += 1
        else:
            confirmed.append(Question(**candidate.model_dump(exclude={"gold", "recipe"}), gold=gold))
    return confirmed, [Dropped(format=f, kind=k, count=n) for (f, k), n in sorted(dropped.items())]


def measured_kinds(fmt: Format) -> tuple[Kind, ...]:
    return tuple(kind for kind in KINDS if not (kind == "absent_null" and fmt in RETRIEVAL_ONLY))


def shortfalls(questions: Sequence[Question]) -> list[Shortfall]:
    """Every format and measured kind with fewer confirmed questions than the minimum: 27 for a shipped format, 8 for an
    unseen one."""
    held = Counter((question.format, question.kind) for question in questions)
    found = []
    for fmt in (*SHIPPED, *UNSEEN):
        need = SHIPPED_MINIMUM if fmt in SHIPPED else UNSEEN_MINIMUM
        found += [
            Shortfall(format=fmt, kind=kind, have=held[fmt, kind], need=need)
            for kind in measured_kinds(fmt)
            if held[fmt, kind] < need
        ]
    return found


def _ranked(questions: Iterable[Question]) -> list[Question]:
    """The questions in a seeded order that depends on each id alone, so an added question moves no other one."""
    return sorted(questions, key=lambda each: hashlib.sha256(f"{SEED}:{each.id}".encode()).hexdigest())


def split_questions(questions: Iterable[Question]) -> list[SplitQuestion]:
    """A shipped format's questions, 70/30 by kind with the held-out share rounded up; an unseen format's all held out.
    No question lands in both sets."""
    grouped: dict[tuple[Format, Kind], list[Question]] = {}
    for question in questions:
        grouped.setdefault((question.format, question.kind), []).append(question)
    split = []
    for (fmt, _), group in grouped.items():
        ranked = _ranked(group)
        held_out = len(ranked) if fmt in UNSEEN else -(-len(ranked) * HELD_OUT_PERCENT // 100)
        split += [
            SplitQuestion(**each.model_dump(), split="held_out" if index < held_out else "tuning")
            for index, each in enumerate(ranked)
        ]
    return split


class _DatesAsText(SafeConstructor):
    """A YAML date stays the text it was written as, as the product's loader keeps it: JSON has no date."""


_DatesAsText.add_constructor("tag:yaml.org,2002:timestamp", SafeConstructor.construct_yaml_str)


def load_yaml(text: str) -> JsonValue:
    yaml = YAML(typ="safe", pure=True)
    yaml.Constructor = _DatesAsText
    return yaml.load(text)


def reader_under(root: Path) -> ReadDocument:
    """Documents by their name under `root`, JSON or YAML, parsed once, a YAML date kept as its text."""
    cache: dict[str, JsonValue] = {}

    def read(name: str) -> JsonValue:
        if name not in cache:
            text = (root / name).read_text(encoding="utf-8")
            cache[name] = load_yaml(text) if name.endswith((".yaml", ".yml")) else json.loads(text)
        return cache[name]

    return read


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.question_sets")
    commands = parser.add_subparsers(dest="command", required=True)
    stored = commands.add_parser("stored", help="write the stored sets' questions as candidates, one JSON per line")
    stored.add_argument("workloads", nargs="+", choices=sorted(FORMAT_OF_WORKLOAD))
    stored.add_argument("output", type=Path)
    benchmark = commands.add_parser("benchmark", help="write FHIR-AgentBench's questions as candidates, JSON per line")
    benchmark.add_argument("questions", type=Path, help="the benchmark's question file (CSV)")
    benchmark.add_argument("output", type=Path)
    build = commands.add_parser("build", help="confirm candidates, split; write the question records")
    build.add_argument("output", type=Path)
    build.add_argument("candidates", nargs="+", type=Path, help="JSON Lines files of candidates")
    build.add_argument("--root", type=Path, default=CORPUS, help="the directory the documents are named from")
    arguments = parser.parse_args()
    if arguments.command == "stored":
        read = reader_under(CORPUS)
        lines = [c.model_dump_json() for w in arguments.workloads for c in from_stored(load_queries(w), read)]
        arguments.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{len(lines)} candidates")
        return
    if arguments.command == "benchmark":
        rows, left_out = read_benchmark(arguments.questions)
        lines = [c.model_dump_json() for c in from_benchmark(rows)]
        arguments.output.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
        print(f"{len(lines)} candidates, {left_out} left out: the scripted FHIR test gives them no plan kind")
        return
    candidates = [
        Candidate.model_validate_json(line)
        for path in arguments.candidates
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]
    confirmed, dropped = build_questions(candidates, reader_under(arguments.root))
    split = split_questions(confirmed)
    records = QuestionRecords(seed=SEED, questions=tuple(split), dropped=tuple(dropped))
    arguments.output.write_text(records.model_dump_json(indent=1) + "\n", encoding="utf-8")
    print(f"{len(confirmed)} confirmed, {sum(d.count for d in dropped)} dropped")
    for gap in shortfalls(confirmed):
        print(f"short: {gap.format} {gap.kind} has {gap.have} of {gap.need}")


if __name__ == "__main__":
    main()
