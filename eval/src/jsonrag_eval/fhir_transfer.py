"""The scripted FHIR test of the generalization spec (requirements 31 and 49): the 2,931 questions of FHIR-AgentBench
(76 templates) turned into calls of `search` and `aggregate` on the mapping `jsonrag.derive` wrote, as it wrote it, and
compared with the benchmark's own answer, and beside it with a gold computed from the raw MIMIC-IV-on-FHIR resources by
plain Python that does not use the product. No model is called and the embedder is a stub that ranks nothing: every
call is a filter.

    uv run python -m jsonrag_eval.fhir_transfer --zip demo.zip --questions qa.csv --metaschema fhir.schema.json \
        --mapping fhir-derived.mapping.json --work DIR --output DIR [--shard I/N]

Each question lands in one bucket. `not expressed` needs a field the derive command never writes (a link): the reason
names it. `not scripted` is a question the mapping could ask that this script does not translate yet, and the reason
names the form. `refused` is a patient's Bundle the core would not build. `right` and `wrong` compare the product's
answer with the benchmark's own answer, read by one rule (`is_answer`, the rule the agent run of requirement 32 grades
by); a row also says whether the product's answer is the script's gold, a check of the selection. Rows hold ids,
buckets and numbers only: no question text and no patient data.
"""

import argparse
import ast
import csv
import gzip
import io
import json
import math
import re
import sqlite3
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import JsonValue

from jsonrag.loader import LoadError
from jsonrag.mapping import Mapping, load_mapping
from jsonrag.protocols import InputMode
from jsonrag.retriever import Retriever
from jsonrag.search_arguments import SearchRefused
from jsonrag.validation import DocumentRefused
from jsonrag_eval.scripted_questions import NotExpressed, make_class, require_fields

PROFILES = "http://mimic.mit.edu/fhir/mimic/StructureDefinition/"
Bucket = Literal["not expressed", "not scripted", "refused", "right", "wrong"]
Kind = Literal["exists", "count", "time", "value", "total", "name", "gender"]
NTH = {"first": (False, 0), "last": (True, 0), "second": (False, 1), "second to last": (True, 1)}


@dataclass(frozen=True)
class Family:
    """Where a table of the benchmark sits in the resources: the profile, the key of its time and its labels' place."""

    profile: str
    time: str
    has_value: bool = True


FAMILIES = {
    "chartevents": Family("mimic-observation-chartevents", "effectiveDateTime"),
    "labevents": Family("mimic-observation-labevents", "effectiveDateTime"),
    "outputevents": Family("mimic-observation-outputevents", "effectiveDateTime"),
    "prescriptions": Family("mimic-medication-request", "authoredOn", has_value=False),
    "microbiologyevents": Family("mimic-specimen", "collectedDateTime", has_value=False),
    "procedures_icd": Family("mimic-procedure", "performedDateTime", has_value=False),
    "diagnoses_icd": Family("mimic-condition", "", has_value=False),
    "patients": Family("mimic-patient", "", has_value=False),
}


@dataclass(frozen=True)
class Question:
    id: str
    template: str
    patient: str
    table: str
    text: str
    labels: tuple[str, ...]
    route: str | None
    compare: tuple[str, float] | None
    nth: tuple[bool, int] | None
    window: tuple[str, str] | None
    scope: str
    answer: str


@dataclass(frozen=True)
class Plan:
    kind: Kind
    family: Family
    labels: tuple[str, ...]
    route: str | None
    compare: tuple[str, float] | None
    nth: tuple[bool, int] | None
    window: tuple[str, str] | None


def template_ids(rows: Sequence[dict[str, str]]) -> dict[str, str]:
    """T01 to T76: templates by size, then by text, so the id is the same on every read."""
    counts = Counter(row["template"] for row in rows)
    ordered = sorted(counts, key=lambda text: (-counts[text], text))
    return {text: f"T{position:02d}" for position, text in enumerate(ordered, 1)}


def read_labels(sql: str) -> tuple[str, ...]:
    found = re.findall(r"(?:label|long_title|spec_type_desc) (?:=|IN) (\([^)]*\)|'[^']*')", sql)
    return tuple(dict.fromkeys(re.findall(r"'([^']*)'", " ".join(found))))


def sql_time(expression: str) -> str:
    """An ISO time, by the SQLite date functions the benchmark's own SQL is written in."""
    with closing(sqlite3.connect(":memory:")) as database:
        return str(database.execute(f"SELECT {expression}").fetchone()[0]).replace(" ", "T")


def read_window(sql: str) -> tuple[str, str] | None:
    """The time filter of a question as the first and last prefix of an ISO time it holds, read as its SQL states it:
    a calendar bound (`strftime`), a relative bound (`datetime(x) >= datetime(base, '-N unit')`), the unit of a base
    (`datetime(x, 'start of unit') = datetime(base, 'start of unit', '-N unit')`) and, in a year or a month, a month or a day of it."""
    low, high = "", "~"
    unit = re.search(r"datetime\([\w.]+,'start of (\w+)'\) = (datetime\('[^']*','start of \w+','[^']*'\))", sql)
    if unit:
        low, high = sql_time(unit[2]), sql_time(f"datetime({unit[2]},'+1 {unit[1]}')")
    since = re.search(r"datetime\([\w.]+\) >= (datetime\('[^']*','[^']*'\))", sql)
    if since:
        low = sql_time(since[1])
    for fmt, operator, text in re.findall(r"strftime\('(%[^']*)',[^)]*\) (>=|<=|=) '([^']*)'", sql):
        if fmt in ("%m", "%m-%d", "%d"):  # a month or a day of the year or the month the base names
            low = f"{low[: 7 if fmt == '%d' else 4]}-{text}"
            high = low + "~"
            continue
        if operator in (">=", "="):
            low = max(low, text.replace(" ", "T"))
        if operator in ("<=", "="):
            high = min(high, text.replace(" ", "T") + "~")
    return (low, high) if low or high != "~" else None


def read_questions(path: Path) -> list[Question]:
    csv.field_size_limit(10**9)
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    ids = template_ids(rows)
    questions = []
    for row in rows:
        values = ast.literal_eval(row["val_dict"])
        times, ops = values["time_placeholder"], values["op_placeholder"]
        place = values["val_placeholder"]
        exact = times.get("time_filter_exact1", {}).get("nlq", "")
        glob = times.get("time_filter_global1", {})
        sql = glob.get("sql", "")
        scope = "visit" if re.search(r"ORDER BY|IS (NOT )?NULL", sql) else "calendar" if sql else "none"
        compare = ops.get("comparison")
        text = row["template"]
        labels = read_labels(row["proc_query"]) or tuple(
            str(place[key]) for key in ("spec_name", "procedure_name", "diagnosis_name") if key in place
        )
        questions.append(
            Question(
                id=row["question_id"],
                template=ids[text],
                patient=row["patient_fhir_id"],
                table=row["main_table_name"],
                text=text,
                labels=labels,
                route=place.get("drug_route"),
                compare=(compare["sql"], float(place["vital_value"])) if compare and "vital_value" in place else None,
                nth=NTH.get(exact) if "time_filter_exact1" in times else None,
                window=read_window(sql),
                scope=scope,
                answer=row["true_answer"],
            )
        )
    return questions


def needs_links(mapping: Mapping, why: str) -> None:
    """The field a question needs is a link: NotExpressed while the mapping holds none, else the question is not translated."""
    try:
        require_fields(mapping, "links")
    except NotExpressed as refusal:
        raise NotExpressed(f"{refusal}: {why}") from refusal
    raise NotScripted(f"links are declared and this script does not read them: {why}")


def encounter_periods(question: Question, mapping: Mapping) -> None:
    """A question about the admission or the unit stay is about an Encounter, which the derived mapping cannot tell
    from the encounters of the other kinds and the periods of the units inside it: always NotExpressed, naming the
    field it needs (requirement 49)."""
    text = question.text.lower()
    if "current" in text:
        needs_links(mapping, "the current visit is reached from a value by Encounter.period.end absent and a reference")
    if "icu" in text or "emergency room" in text or question.table == "icustays":
        needs_links(mapping, "an ICU or emergency stay differs from a hospital visit by Encounter.partOf, a reference")
    raise NotExpressed(
        "needs a place for the visit's own Period.start and Period.end: a Period.start key also matches the location "
        "periods inside the unit"
    )


def classify(question: Question, mapping: Mapping) -> Plan:
    """The plan of a question. Raises NotExpressed (a field the mapping lacks) or NotScripted."""
    text = question.text
    if question.scope == "visit":
        needs_links(mapping, "the visit a value belongs to is Observation.encounter, a reference")
    if question.table == "transfers":
        needs_links(mapping, "the care unit is Encounter.location.location, a reference to a Location")
    if "drug_name" in text or "name of the drug" in text:
        needs_links(mapping, "the drug name is in the Medication that MedicationRequest.medicationReference names")
    if question.table == "microbiologyevents" and re.search(
        r"organism|test result|name of the microbiology test", text
    ):
        needs_links(mapping, "organism and result are Observations that reach the specimen by a reference")
    if question.table in ("admissions", "icustays") or "length" in text or "unit_count" in text:
        encounter_periods(question, mapping)
    family = FAMILIES[question.table]

    def plan(kind: Kind) -> Plan:
        return Plan(
            kind=kind,
            family=family,
            labels=question.labels,
            route=question.route,
            compare=question.compare,
            nth=question.nth,
            window=question.window,
        )

    if question.table == "patients":
        return plan("gender")
    if re.search(r"\[sort\]|\[unit_average\]|change in|\[comparison\] than the|time_filter_exact2", text):
        raise NotScripted("two selections or a computed series")
    if "[agg_function]" in text:
        raise NotScripted("maximum, minimum and average are not translated")
    if text.startswith("Has_verb"):
        kind: Kind = "exists"
    elif text.startswith("Count"):
        kind = "count"
    elif text.startswith("When was"):
        kind = "time"
    elif "total" in text:
        kind = "total"
    elif "name of the specimen" in text:
        kind = "name"
    elif "measured" in text and family.has_value:
        kind = "value"
    else:
        raise NotScripted("answer form not translated")
    if kind in ("time", "value", "name") and question.nth is None:
        raise NotScripted("no first or last in the question")
    return plan(kind)


class NotScripted(Exception):
    """A question the mapping could ask that this script does not translate."""


def normalise(answer: object) -> object:
    if isinstance(answer, str):
        return answer[:19].replace("T", " ")
    return answer


def is_same(product: object, gold: object) -> bool:
    if isinstance(gold, float) and isinstance(product, int | float):
        return math.isclose(float(product), gold, rel_tol=1e-6, abs_tol=1e-6)
    return product == gold


def atoms(gold: str) -> list[object]:
    """The values of a benchmark answer, a list of rows."""
    rows = ast.literal_eval(gold)
    return [value for row in rows for value in (row if isinstance(row, list | tuple) else [row])]


def is_answer(gold: str, reply: str) -> bool:
    """Every value of the benchmark's answer is in the reply: a number within 1e-2 of a number written there, a string as
    written (a time to the minute, T or space), 1 and 0 as yes and no."""
    text = re.sub(r"(?<=\d)t(?=\d)", " ", reply.lower())
    numbers = [float(found) for found in re.findall(r"-?\d+\.?\d*", reply)]
    for value in atoms(gold):
        if isinstance(value, int | float) and not isinstance(value, bool):
            has_yes = bool(re.search(r"\b(yes|true)\b", text))
            has_no = bool(re.search(r"\b(no|false)\b", text))
            if value in (0, 1) and (has_yes or has_no) and (has_yes if value == 1 else has_no):
                continue
            if not any(math.isclose(found, float(value), rel_tol=1e-2, abs_tol=1e-2) for found in numbers):
                return False
        elif isinstance(value, str):
            wanted = value.lower()[:16] if re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d", value) else value.lower()
            if wanted not in text:
                return False
        else:
            return False
    return True


def agrees(expected: object, benchmark: str) -> bool:
    """Whether the gold of the script is the benchmark's own answer, read loosely: a check of the selection, not a score."""
    if isinstance(expected, bool):
        return expected == bool(re.search(r"\b1\b|True", benchmark))
    if isinstance(expected, int | float):
        return any(math.isclose(float(n), float(expected), abs_tol=1e-6) for n in re.findall(r"-?\d+\.?\d*", benchmark))
    return expected is not None and str(expected).lower() in benchmark.lower()


def split_demo(demo: Path, directory: Path) -> None:
    """The demo's resources one file of lines for each patient (a resource names its patient by `subject` or
    `patient`), the resources no patient owns left out."""
    files: dict[str, io.TextIOBase] = {}
    with zipfile.ZipFile(demo) as archive:
        for name in archive.namelist():
            if not name.endswith(".ndjson.gz"):
                continue
            with gzip.open(io.BytesIO(archive.read(name)), "rt") as lines:
                for line in lines:
                    resource = json.loads(line)
                    owner = resource.get("subject") or resource.get("patient") or {}
                    patient = resource["id"] if resource["resourceType"] == "Patient" else owner.get("reference", "")
                    patient = patient.removeprefix("Patient/")
                    if patient and patient not in files:
                        files[patient] = (directory / f"{patient}.ndjson").open("w")
                    if patient:
                        files[patient].write(line.rstrip("\n") + "\n")
    for file in files.values():
        file.close()


def read_resources(path: Path) -> list[dict[str, JsonValue]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def pick(resources: Sequence[dict[str, JsonValue]], plan: Plan) -> list[dict[str, JsonValue]]:
    """The gold's selection: the resources of the plan's profile, label, route, window and comparison."""
    found = []
    for resource in resources:
        meta = resource.get("meta")
        if not isinstance(meta, dict) or meta["profile"] != [PROFILES + plan.family.profile]:
            continue
        if (
            plan.labels
            and plan.labels[0] not in texts(resource, "display")
            and len(set(plan.labels) & set(texts(resource, "display"))) == 0
        ):
            continue
        if plan.route and plan.route not in texts(resource, "code"):
            continue
        when = moment(resource, plan.family)
        if plan.window and not plan.window[0] <= when < plan.window[1]:
            continue
        if plan.compare and not holds(number(resource), plan.compare):
            continue
        found.append(resource)
    return found


def moment(resource: dict[str, JsonValue], family: Family) -> str:
    """The time of a resource, wherever the key sits in it (a Specimen's is under `collection`)."""
    found = texts(resource, family.time)
    return found[0] if found else ""


def texts(node: JsonValue, key: str) -> list[str]:
    """Every string a key holds anywhere in the resource."""
    if isinstance(node, dict):
        return [
            item
            for name, child in node.items()
            for item in ([child] if name == key and isinstance(child, str) else texts(child, key))
        ]
    if isinstance(node, list):
        return [item for child in node for item in texts(child, key)]
    return []


def number(resource: dict[str, JsonValue]) -> float | None:
    quantity = resource.get("valueQuantity")
    value = quantity.get("value") if isinstance(quantity, dict) else None
    return float(value) if isinstance(value, int | float) else None


def holds(value: float | None, compare: tuple[str, float]) -> bool:
    if value is None:
        return False
    return value < compare[1] if compare[0] == "<" else value > compare[1]


def gold(resources: Sequence[dict[str, JsonValue]], plan: Plan) -> object:
    chosen = pick(resources, plan)
    if plan.kind == "exists":
        return bool(chosen)
    if plan.kind == "count":
        return len(chosen)
    if plan.kind == "gender":
        return str(chosen[0].get("gender")) if chosen else None
    values = [number(item) for item in chosen if number(item) is not None]
    if plan.kind == "total":
        return float(sum(values)) if values else None
    if plan.nth is None or len(chosen) <= plan.nth[1]:
        return None
    ordered = sorted(chosen, key=lambda item: moment(item, plan.family), reverse=plan.nth[0])
    item = ordered[plan.nth[1]]
    if plan.kind == "time":
        return normalise(moment(item, plan.family))
    if plan.kind == "name":
        return (texts(item, "display") or [None])[0]
    return number(item)


class StubEmbedder:
    """Ranks nothing: every vector is the same and the model is unnamed, so nothing is cached."""

    model = ""
    revision = ""
    input_limit = 512

    def count_tokens(self, texts: Sequence[str], mode: InputMode) -> list[int]:
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts: Sequence[str], mode: InputMode) -> np.ndarray:
        return np.ones((len(texts), 4), dtype=np.float32)

    async def aembed(self, texts: Sequence[str], mode: InputMode) -> np.ndarray:
        return self.embed(texts, mode)


def filters(plan: Plan, extra: Sequence[dict[str, JsonValue]] = ()) -> list[dict[str, JsonValue]]:
    found: list[dict[str, JsonValue]] = [{"key": "profile", "equals": PROFILES + plan.family.profile}]
    if plan.labels:
        found.append({"key": "Coding.display", "in": list(plan.labels)})
    if plan.route:
        found.append({"key": "Coding.code", "equals": plan.route})
    if plan.window:
        found.append({"key": plan.family.time, "range": {"min": plan.window[0], "max": plan.window[1]}})
    if plan.compare:
        bound = (
            {"max": math.nextafter(plan.compare[1], -math.inf)}
            if plan.compare[0] == "<"
            else {"min": math.nextafter(plan.compare[1], math.inf)}
        )
        found.append({"key": "Quantity.value", "range": bound})
    return found + list(extra)


def ask(built: Retriever, plan: Plan) -> object:
    """The plan as calls of `aggregate` on the built retriever. A rank is a percentile of a count. A filter value that
    the document does not hold is refused by name, which is read as a selection of no unit."""
    base = filters(plan)
    try:
        units = built.aggregate(filters=base).units
    except SearchRefused as refusal:
        if "does not occur" not in str(refusal):
            raise
        return {"exists": False, "count": 0, "total": None}.get(plan.kind)
    if plan.kind == "exists":
        return units > 0
    if plan.kind == "count":
        return units
    if plan.kind == "gender":
        groups = built.aggregate(filters=base, group="gender").groups
        return groups[0].key if groups else None
    if plan.kind == "total":
        sums = built.aggregate(filters=base, value="Quantity.value").statistics
        return float(sums.sum) if sums and sums.sum is not None else None
    if plan.nth is None or units <= plan.nth[1]:
        return None
    is_last, skip = plan.nth
    rank = (units - skip - 0.5 if is_last else skip + 0.5) / units * 100
    time = plan.family.time
    stats = built.aggregate(filters=base, value=time, percentiles=[rank]).statistics
    assert stats is not None
    ranked = stats.percentiles[0].value
    if plan.kind == "time":
        return normalise(ranked)
    at = filters(plan, [{"key": time, "equals": ranked}])
    if plan.kind == "name":
        groups = built.aggregate(filters=at, group="Coding.display").groups
        return groups[0].key if groups else None
    mean = built.aggregate(filters=at, value="Quantity.value").statistics
    return mean.mean if mean else None


def bundle(resources: Sequence[dict[str, JsonValue]], path: Path) -> Path:
    path.write_text(
        json.dumps(
            {"resourceType": "Bundle", "type": "collection", "entry": [{"resource": item} for item in resources]}
        )
    )
    return path


def run(
    questions: Sequence[Question], mapping: Mapping, cls: type[Retriever], patients: Path, work: Path
) -> Iterator[dict[str, str | bool]]:
    """One row for each question; a patient's Bundle is built once, for the questions that reach the product."""
    by_patient: dict[str, list[tuple[Question, Plan]]] = defaultdict(list)
    for question in questions:
        try:
            by_patient[question.patient].append((question, classify(question, mapping)))
        except NotExpressed as refusal:
            yield {"id": question.id, "template": question.template, "bucket": "not expressed", "reason": str(refusal)}
        except NotScripted as reason:
            yield {"id": question.id, "template": question.template, "bucket": "not scripted", "reason": str(reason)}
    for patient, planned in by_patient.items():
        resources = read_resources(patients / f"{patient}.ndjson")
        try:
            built = cls(bundle(resources, work / f"{patient}.json"), embedder=StubEmbedder())
        except (LoadError, DocumentRefused, ValueError) as error:
            for question, _ in planned:
                yield {
                    "id": question.id,
                    "template": question.template,
                    "bucket": "refused",
                    "reason": f"{type(error).__name__}: {str(error)[:120]}",
                }
            continue
        for question, plan in planned:
            expected = gold(resources, plan)
            try:
                product = ask(built, plan)
                yield {
                    "id": question.id,
                    "template": question.template,
                    "bucket": "right" if is_answer(question.answer, str(product)) else "wrong",
                    "reason": "",
                    "kind": plan.kind,
                    "is_script_gold": is_same(product, expected),
                    "gold_is_benchmark": agrees(expected, question.answer),
                }
            except ValueError as error:  # a call the core refuses is a wrong answer, with its message
                yield {
                    "id": question.id,
                    "template": question.template,
                    "bucket": "wrong",
                    "reason": str(error)[:120],
                    "kind": plan.kind,
                    "is_script_gold": False,
                }
        (work / f"{patient}.json").unlink()


def summarise(rows: Sequence[dict[str, str | bool]], questions: Sequence[Question], output: Path) -> str:
    """The per-question and per-template tables, and the totals as text. A template's reason is the one its
    questions gave most; a template with some of each says both in its counts."""
    output.mkdir(parents=True, exist_ok=True)
    bucket = {str(row["id"]): row for row in rows}
    template_text = {question.template: question.text for question in questions}
    with (output / "fhir-transfer-per-question.tsv").open("w") as file:
        file.write("id\ttemplate\tbucket\tkind\tis_script_gold\n")
        for question in questions:
            row = bucket[question.id]
            is_gold = "-" if "is_script_gold" not in row else int(bool(row["is_script_gold"]))
            file.write(f"{question.id}\t{question.template}\t{row['bucket']}\t{row.get('kind') or '-'}\t{is_gold}\n")
    names: Sequence[str] = ("not expressed", "not scripted", "refused", "right", "wrong")
    by_template: dict[str, Counter[str]] = defaultdict(Counter)
    reasons: dict[str, Counter[str]] = defaultdict(Counter)
    for question in questions:
        row = bucket[question.id]
        by_template[question.template][str(row["bucket"])] += 1
        if row["bucket"] in ("not expressed", "not scripted", "refused"):
            reasons[question.template][
                re.sub(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "<patient>", str(row["reason"]))[:160]
            ] += 1
    with (output / "fhir-transfer-per-template.tsv").open("w") as file:
        file.write("template\tquestions\t" + "\t".join(names) + "\treasons\tdescription\n")
        for name in sorted(by_template):
            counts = by_template[name]
            why = " | ".join(f"{reason} ({n})" for reason, n in reasons[name].most_common())
            file.write(
                f"{name}\t{sum(counts.values())}\t"
                + "\t".join(str(counts[n]) for n in names)
                + f"\t{why}\t{template_text[name][:140].rstrip()}\n"
            )
    total = Counter(str(row["bucket"]) for row in bucket.values())
    expressed = len(questions) - total["not expressed"]
    lines = [f"questions {len(questions)}"] + [f"{name} {total[name]}" for name in names]
    asked = [row for row in bucket.values() if "is_script_gold" in row]
    on_gold = sum(bool(row["is_script_gold"]) for row in asked)
    ceiling = total["right"] + total["wrong"] + total["not scripted"]
    lines += [
        f"share expressed (not 'not expressed') {expressed / len(questions):.4f}",
        f"share expressed and answered right, against the benchmark's own answer {total['right'] / len(questions):.4f}",
        f"right of the {len(asked)} asked of the product, against the benchmark's own answer {total['right'] / max(1, len(asked)):.4f}",
        f"ceiling if every not-scripted question were right ({total['right']} + {total['wrong']} + {total['not scripted']}) / {len(questions)} = {ceiling / len(questions):.4f}",
        f"beside it: the product's answer is the script's own gold in {on_gold} of {len(asked)} asked, {on_gold / len(questions):.4f} of the questions",
    ]
    agree = [row for row in bucket.values() if "gold_is_benchmark" in row]
    lines.append(
        f"script gold agrees with the benchmark's own answer in {sum(bool(row['gold_is_benchmark']) for row in agree)} of {len(agree)} asked"
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.fhir_transfer", description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument("--metaschema", type=Path, required=True)
    parser.add_argument("--mapping", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--shard", default="0/1")
    parser.add_argument("--summarise", action="store_true", help="write the tables from the rows in --output")
    arguments = parser.parse_args()
    if arguments.summarise:
        rows = [
            json.loads(line)
            for path in sorted(arguments.output.glob("rows.*.jsonl"))
            for line in path.read_text().splitlines()
        ]
        print(summarise(rows, read_questions(arguments.questions), arguments.output))
        return
    patients = arguments.work / "patients"
    if not patients.exists():
        patients.mkdir(parents=True)
        split_demo(arguments.zip, patients)
    mapping = load_mapping(arguments.mapping)
    cls = make_class(arguments.metaschema, mapping)
    index, count = map(int, arguments.shard.split("/"))
    ordered = sorted({question.patient for question in read_questions(arguments.questions)})
    mine = set(ordered[index::count])
    questions = [question for question in read_questions(arguments.questions) if question.patient in mine]
    arguments.output.mkdir(parents=True, exist_ok=True)
    with (arguments.output / f"rows.{index}.jsonl").open("a") as out:
        for row in run(questions, mapping, cls, patients, arguments.work):
            out.write(json.dumps(row) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
