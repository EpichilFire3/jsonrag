"""The scripted FHIR test of the generalization spec (requirements 31, 49 and 60 to 62): the 2,931 questions of
FHIR-AgentBench (76 templates) turned into calls of `search` and `aggregate` on the mapping `jsonrag.derive` wrote, as
it wrote it, and compared with the benchmark's own answer. No model is called and the embedder is a stub that ranks
nothing: every call is a filter.

    uv run python -m jsonrag_eval.fhir_transfer --zip demo.zip --questions qa.csv --metaschema fhir.schema.json \
        --mapping fhir-derived.mapping.json --work DIR --output DIR [--max-units N] [--shard I/N]

Every argument of `search` and `aggregate` is used, a JSONPath included, and the result of one call goes into the next
(the Encounter a question names is found by one call and its observations by the next). Each question lands in one of
five groups. `right` and `wrong` compare the product's answer with the benchmark's own answer, read by one rule
(`is_answer`, the rule the agent run of requirement 32 grades by). `refused` is a patient's Bundle the core would not
build. `not expressed` has a reason that names one of three things: a field of the mapping no argument stands in for, a
function the product does not have, or a record that is not in the patient's document. `not translated` is a question
with no such reason that this script does not ask: the script's limit, with the form it does not translate. A question is
`not expressed` whether or not its patient's Bundle is refused, so the reason is read before any Bundle is built. The
translations are written from the question templates and their SQL, the FHIR metaschema and the resource shapes, and no
answer of the benchmark is read but to grade. Rows hold ids, groups and numbers only: no question text and no patient
data.

`--max-units` raises the units limit of the build (default: the product's); the report runs the script twice, once
without it and once with it raised until no Bundle is refused for it.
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
from datetime import datetime
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import JsonValue

from jsonrag.loader import LoadError
from jsonrag.mapping import Mapping, load_mapping
from jsonrag.pointers import resolve
from jsonrag.protocols import InputMode
from jsonrag.retriever import Retriever
from jsonrag.search_arguments import SearchRefused
from jsonrag.validation import DocumentRefused
from jsonrag_eval.scripted_questions import NotExpressed, make_class, require_fields

PROFILES = "http://mimic.mit.edu/fhir/mimic/StructureDefinition/"
Bucket = Literal["not expressed", "not translated", "refused", "right", "wrong"]
Kind = Literal[
    "exists", "count", "time", "value", "total", "name", "gender", "agg", "extreme", "change", "compare", "visit"
]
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


@dataclass(frozen=True)
class Pick:
    """One selection of a question: which of its values (the first, the last), in which calendar window, in which visit."""

    nth: tuple[bool, int] | None
    window: tuple[str, str] | None
    visit: tuple[str, str] | None  # ("hosp" | "icu", "first" | "last" | "current")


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
    picks: tuple[Pick, ...]  # in the order the benchmark's SQL names them
    agg: str | None  # AVG, MAX or MIN
    sort: str | None  # max or min
    operator: str | None  # > or < between two values
    admitted_from: str | None
    answer: str


@dataclass(frozen=True)
class Plan:
    kind: Kind
    family: Family
    labels: tuple[str, ...]
    route: str | None
    compare: tuple[str, float] | None
    picks: tuple[Pick, ...]
    agg: str | None = None
    sort: str | None = None
    operator: str | None = None
    stay: str = "hosp"  # a visit question: the kind of Encounter, hosp or icu
    field: str = ""  # a visit question: start, end, type, length or list
    admitted_from: str | None = None


VISIT_TYPE = re.compile(r"rel-(hosp|icu)-(first|last|cur)")


def read_pick(times: dict[str, dict[str, str]], number: str) -> Pick | None:
    exact, glob = times.get(f"time_filter_exact{number}"), times.get(f"time_filter_global{number}", {})
    visit = VISIT_TYPE.fullmatch(glob.get("type", ""))
    if exact is None and not glob:
        return None
    return Pick(
        nth=NTH.get(exact["nlq"]) if exact else None,
        window=read_window(glob.get("sql", "")),
        visit=(visit[1], "current" if visit[2] == "cur" else visit[2]) if visit else None,
    )


def read_picks(times: dict[str, dict[str, str]], sql: str) -> tuple[Pick, ...]:
    """The selections of a question in the order its SQL names them: a difference or a comparison is the first
    subquery's value against the second's, whichever way the sentence reads."""

    def position(number: str) -> int:
        found = [
            sql.find(times[f"time_filter_{kind}{number}"]["sql"])
            for kind in ("exact", "global")
            if times.get(f"time_filter_{kind}{number}", {}).get("sql")
        ]
        return min((at for at in found if at >= 0), default=len(sql))

    numbers = sorted(("1", "2"), key=lambda number: (position(number), number))
    return tuple(pick for number in numbers if (pick := read_pick(times, number)) is not None)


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
        compare = ops.get("comparison")
        text = row["template"]
        labels = read_labels(row["proc_query"]) or tuple(
            str(place[key]) for key in ("spec_name", "procedure_name", "diagnosis_name") if key in place
        )
        admitted = re.search(r"admission_location = '([^']*)'", row["proc_query"])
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
                picks=read_picks(times, row["proc_query"]),
                agg=ops["agg_function"]["sql"] if "agg_function" in ops else None,
                sort=ops["sort"]["type"] if "sort" in ops else None,
                operator=compare["sql"] if compare else None,
                admitted_from=admitted[1] if admitted else None,
                answer=row["true_answer"],
            )
        )
    return questions


class NotScripted(Exception):
    """A question with no reason to be not expressed that this script does not translate."""


@dataclass(frozen=True)
class Present:
    """What the patients' documents hold, read from the files `split_demo` wrote: the resource types any of them has
    and the patients that have an Encounter with no `period.end`, which is the open visit."""

    types: frozenset[str]
    open_visit: frozenset[str]


def read_present(patients: Path) -> Present:
    types: set[str] = set()
    open_visit: set[str] = set()
    for path in sorted(patients.glob("*.ndjson")):
        for resource in read_resources(path):
            types.add(str(resource["resourceType"]))
            period = resource.get("period")
            if resource["resourceType"] == "Encounter" and not (isinstance(period, dict) and period.get("end")):
                open_visit.add(path.stem)
    return Present(frozenset(types), frozenset(open_visit))


def needs_links(mapping: Mapping, why: str) -> None:
    """The field a question needs is a link: NotExpressed while the mapping holds none, else the question is not translated."""
    try:
        require_fields(mapping, "links")
    except NotExpressed as refusal:
        raise NotExpressed(f"{refusal}: {why}") from refusal
    raise NotScripted(f"links are declared and this script does not read them: {why}")


def classify(question: Question, present: Present) -> Plan:
    """The plan of a question. Raises NotExpressed, with a reason of one of the three kinds, or NotScripted."""
    text = question.text
    if (question.table == "transfers" or "careunit" in text) and "Location" not in present.types:
        raise NotExpressed(
            "a record that is not in the patient's document: the care unit is the name of a Location, which names "
            "no patient, so no Bundle holds one"
        )
    if ("drug_name" in text or "name of the drug" in text) and "Medication" not in present.types:
        raise NotExpressed(
            "a record that is not in the patient's document: a drug's name is in a Medication, which names no "
            "patient, so no Bundle holds one"
        )
    is_current = bool(re.search(r"\bcurrent(ly)?\b", text)) or any(
        pick.visit and pick.visit[1] == "current" for pick in question.picks
    )
    if is_current and question.patient not in present.open_visit:
        raise NotExpressed(
            "a record that is not in the patient's document: the current visit is an Encounter with no period.end, "
            "and the patient's Bundle holds none"
        )
    if "[unit_average]" in text:
        raise NotExpressed(
            "a function the product does not have: a group by calendar day, month or year, which the group of "
            "`aggregate` (the distinct values of a key) cannot make"
        )
    if question.table in ("admissions", "icustays"):
        return classify_visit(question)
    family = FAMILIES[question.table]
    picks = question.picks or (Pick(None, None, None),)

    def plan(kind: Kind) -> Plan:
        return Plan(
            kind,
            family,
            question.labels,
            question.route,
            question.compare,
            picks,
            question.agg,
            question.sort,
            question.operator,
        )

    if question.table == "patients":
        return plan("gender")
    if text.startswith("What is the change in") or (text.startswith("Is the") and "[comparison] than the" in text):
        if len(question.picks) != 2 or any(pick.nth is None for pick in question.picks):
            raise NotScripted("two values, one without a first or last in the question")
        return plan("change" if text.startswith("What") else "compare")
    if question.table == "microbiologyevents" and re.search(
        r"organism|test result|name of the microbiology test", text
    ):
        raise NotScripted("organism and result: the chain through the test and the specimen is not translated")
    if "[sort]" in text:
        if question.sort is None or picks[0].nth is None:
            raise NotScripted("a sort without a first or last in the question")
        return plan("extreme")
    if "[agg_function]" in text:
        return plan("agg")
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
    if kind in ("time", "value", "name") and picks[0].nth is None:
        raise NotScripted("no first or last in the question")
    return plan(kind)


VISIT_FORMS = (
    # the start of the template, the kind of Encounter, what the answer is of the Encounters in the window
    ("Count the number of hospital visits", "hosp", "count"),
    ("Count the number of ICU visits", "icu", "count"),
    ("Has_verb patient {patient_id} been admitted to the hospital", "hosp", "exists"),
    ("Has_verb patient {patient_id} been to an emergency room", "hosp", "exists"),
    ("List the hospital admission time", "hosp", "list"),
    ("When was the [time_filter_exact1] hospital admission time", "hosp", "start"),
    ("When was the [time_filter_exact1] hospital discharge time", "hosp", "end"),
    ("What was the [time_filter_exact1] hospital admission type", "hosp", "type"),
    ("What was the [time_filter_exact1] length of hospital stay", "hosp", "length"),
    ("What was the [time_filter_exact1] length of ICU stay", "icu", "length"),
)
NTH_FIELDS = ("start", "end", "type", "length")


def classify_visit(question: Question) -> Plan:
    """A question about the hospital or the ICU stay is about an Encounter, found by a JSONPath on its own `period`."""
    form = next((each for each in VISIT_FORMS if question.text.startswith(each[0])), None)
    if form is None:
        raise NotScripted("a question about the stay that is not one of the forms translated")
    picks = question.picks or (Pick(None, None, None),)
    if form[2] in NTH_FIELDS and picks[0].nth is None:
        raise NotScripted("no first or last in the question")
    return Plan(
        "visit",
        FAMILIES["patients"],
        (),
        None,
        None,
        picks,
        stay=form[1],
        field=form[2],
        admitted_from=question.admitted_from,
    )


def normalise(answer: object) -> object:
    if isinstance(answer, str):
        return answer[:19].replace("T", " ")
    return answer


def is_same(product: object, gold: object) -> bool:
    if isinstance(gold, float) and isinstance(product, int | float):
        return math.isclose(float(product), gold, rel_tol=1e-6, abs_tol=1e-6)
    return product == gold


def atoms(gold: str) -> list[object]:
    """The values of a benchmark answer, a list of rows. An answer of several rows is printed as an array, with no commas
    between its rows: its strings are read between quotes, else its numbers."""
    try:
        rows = ast.literal_eval(gold)
    except ValueError:
        return re.findall(r"'([^']*)'", gold) or [float(found) for found in re.findall(r"-?\d+\.?\d*", gold)]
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
        if plan.picks[0].window and not plan.picks[0].window[0] <= when < plan.picks[0].window[1]:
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
    if plan.picks[0].nth is None or len(chosen) <= plan.picks[0].nth[1]:
        return None
    ordered = sorted(chosen, key=lambda item: moment(item, plan.family), reverse=plan.picks[0].nth[0])
    item = ordered[plan.picks[0].nth[1]]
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


ENCOUNTER_SYSTEM = "http://mimic.mit.edu/fhir/mimic/identifier/encounter-"
Arguments = dict[str, JsonValue]
EMPTY: dict[str, object] = {"exists": False, "count": 0, "total": None}


class Empty(Exception):
    """The visit a selection names is not in the document, so the selection holds no unit."""


def filters(plan: Plan, pick: Pick, extra: Sequence[dict[str, JsonValue]] = ()) -> list[dict[str, JsonValue]]:
    found: list[dict[str, JsonValue]] = [{"key": "profile", "equals": PROFILES + plan.family.profile}]
    if plan.labels:
        found.append({"key": "Coding.display", "in": list(plan.labels)})
    if plan.route:
        found.append({"key": "Coding.code", "equals": plan.route})
    if pick.window:
        found.append({"key": plan.family.time, "range": {"min": pick.window[0], "max": pick.window[1]}})
    if plan.compare:
        bound = (
            {"max": math.nextafter(plan.compare[1], -math.inf)}
            if plan.compare[0] == "<"
            else {"min": math.nextafter(plan.compare[1], math.inf)}
        )
        found.append({"key": "Quantity.value", "range": bound})
    return found + list(extra)


def read_resource(built: Retriever, pointer: str) -> dict[str, JsonValue]:
    entry = resolve(built.document, pointer)
    assert isinstance(entry, dict) and isinstance(entry["resource"], dict)
    return entry["resource"]


def quote(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def read_encounters(built: Retriever, condition: str) -> list[dict[str, JsonValue]]:
    """The Encounters a JSONPath condition selects, each read at the pointer the call gives."""
    path = f"$.entry[?@.resource.resourceType=='Encounter' && {condition}]"
    return [read_resource(built, pointer) for pointer in built.find_pointers(path)]


def read_stays(built: Retriever, stay: str) -> list[dict[str, JsonValue]]:
    return read_encounters(built, f"@.resource.identifier[0].system=={quote(ENCOUNTER_SYSTEM + stay)}")


def read_period(encounter: dict[str, JsonValue], end: str) -> str:
    period = encounter["period"]
    assert isinstance(period, dict)
    return str(period.get(end, ""))


def pick_visit(visits: list[dict[str, JsonValue]], which: str) -> dict[str, JsonValue] | None:
    """The first or last visit that is over (the benchmark's SQL: a discharge time that is not null, by admission time)
    or the open one."""
    over = sorted((each for each in visits if read_period(each, "end")), key=lambda each: read_period(each, "start"))
    if which == "current":
        return next((each for each in visits if not read_period(each, "end")), None)
    if not over:
        return None
    return over[0] if which == "first" else over[-1]


def read_scope(built: Retriever, visit: tuple[str, str]) -> str:
    """The JSONPath condition that holds for the resources of a visit: the Encounter by `encounter` or `context`. A
    hospital visit holds the ICU and emergency visits that name it by `partOf`. Raises Empty when there is no such visit."""
    stay, which = visit
    chosen = pick_visit(read_stays(built, stay), which)
    if chosen is None:
        raise Empty
    ids = [str(chosen["id"])]
    if stay == "hosp":
        for part in ("icu", "ed"):
            for each in read_stays(built, part):
                partof = each.get("partOf")
                if isinstance(partof, dict) and partof.get("reference") == f"Encounter/{chosen['id']}":
                    ids.append(str(each["id"]))
    return " || ".join(
        f"@.resource.encounter.reference=='Encounter/{each}' || @.resource.context.reference=='Encounter/{each}'"
        for each in ids
    )


def select(built: Retriever, plan: Plan, pick: Pick) -> tuple[Arguments, str | None]:
    """The arguments that select a pick's units, and the visit's condition when it has one, for a call made after it."""
    arguments: Arguments = {"filters": filters(plan, pick)}
    if not pick.visit:
        return arguments, None
    condition = read_scope(built, pick.visit)
    arguments["jsonpath"] = f"$.entry[?{condition}]"
    return arguments, condition


def narrow(arguments: Arguments, *extra: dict[str, JsonValue]) -> Arguments:
    held = arguments["filters"]
    assert isinstance(held, list)
    return {**arguments, "filters": [*held, *extra]}


def nearest(ranked: Sequence[object], percent: float) -> object:
    return ranked[max(1, math.ceil(percent * len(ranked) / 100)) - 1]


def rank_percent(units: int, nth: tuple[bool, int]) -> float:
    is_last, skip = nth
    return (units - skip - 0.5 if is_last else skip + 0.5) / units * 100


def read_rows(built: Retriever, plan: Plan, arguments: Arguments, condition: str | None) -> list[tuple[str, float]]:
    """The (time, value) of each selected unit's own `valueQuantity.value`, by a JSONPath that names that one path: the
    place `Quantity.value` also holds the bounds of a reference range, and a call by place reads all of them."""
    units = built.aggregate(**arguments).units
    path = f"$.entry[{'?' + condition if condition else '*'}].resource.valueQuantity.value"
    hits = built.search(jsonpath=path, filters=arguments["filters"], limit=max(units, 1))
    rows = []
    for hit in hits:
        for match in hit.matches:
            if match.endswith("/resource/valueQuantity/value"):
                time = resolve(built.document, f"{hit.pointer}/resource/{plan.family.time}")
                rows.append((str(time), float(resolve(built.document, match))))
    return rows


def answer_rows(plan: Plan, pick: Pick, rows: list[tuple[str, float]], kind: str) -> object:
    """What the aggregate calls answer of a pick, from the values of one path."""
    values = [value for _, value in rows]
    if kind == "total":
        return float(sum(values)) if values else None
    if not values:
        return None
    if kind == "agg":
        return {"MAX": max(values), "MIN": min(values)}.get(plan.agg or "", sum(values) / len(values))
    if kind == "extreme":
        target = max(values) if plan.sort == "max" else min(values)
        times = sorted(time for time, value in rows if value == target)
        return normalise(times[0] if pick.nth and not pick.nth[0] else times[-1])
    if pick.nth is None or len(rows) <= pick.nth[1]:
        return None
    time = nearest(sorted(time for time, _ in rows), rank_percent(len(rows), pick.nth))
    at = [value for found, value in rows if found == time]
    return sum(at) / len(at)


def ask_pick(built: Retriever, plan: Plan, pick: Pick, kind: str, *, is_one_path: bool = False) -> object:
    """The plan's answer over one pick, as calls of `aggregate` on the built retriever. A rank is a percentile of a
    count. A filter value that the document does not hold is refused by name, which is read as no unit."""
    try:
        arguments, condition = select(built, plan, pick)
        if is_one_path and kind in ("total", "agg", "value", "extreme"):
            return answer_rows(plan, pick, read_rows(built, plan, arguments, condition), kind)
        units = built.aggregate(**arguments).units
    except Empty:
        return EMPTY.get(kind)
    except SearchRefused as refusal:
        if "does not occur" not in str(refusal):
            raise
        return EMPTY.get(kind)
    if kind == "exists":
        return units > 0
    if kind == "count":
        return units
    if kind == "gender":
        groups = built.aggregate(**arguments, group="gender").groups
        return groups[0].key if groups else None
    if kind == "total":
        sums = built.aggregate(**arguments, value="Quantity.value").statistics
        return float(sums.sum) if sums and sums.sum is not None else None
    if kind == "agg":
        stats = built.aggregate(**arguments, value="Quantity.value", percentiles=[0 if plan.agg == "MIN" else 100])
        if stats.statistics is None or not stats.statistics.values:
            return None
        return stats.statistics.mean if plan.agg == "AVG" else stats.statistics.percentiles[0].value
    if kind == "extreme":
        edge = built.aggregate(**arguments, value="Quantity.value", percentiles=[100 if plan.sort == "max" else 0])
        if edge.statistics is None or not edge.statistics.percentiles:
            return None
        at = narrow(arguments, {"key": "Quantity.value", "equals": edge.statistics.percentiles[0].value})
        times = built.aggregate(**at, value=plan.family.time, percentiles=[0 if pick.nth and not pick.nth[0] else 100])
        return normalise(times.statistics.percentiles[0].value) if times.statistics else None
    if pick.nth is None or units <= pick.nth[1]:
        return None
    time = plan.family.time
    stats = built.aggregate(**arguments, value=time, percentiles=[rank_percent(units, pick.nth)]).statistics
    assert stats is not None
    ranked = stats.percentiles[0].value
    if kind == "time":
        return normalise(ranked)
    at = narrow(arguments, {"key": time, "equals": ranked})
    if kind == "name":
        groups = built.aggregate(**at, group="Coding.display").groups
        return groups[0].key if groups else None
    mean = built.aggregate(**at, value="Quantity.value").statistics
    return mean.mean if mean else None


def read_visits(built: Retriever, plan: Plan, pick: Pick) -> list[dict[str, JsonValue]]:
    """The Encounters of the plan's kind that start in the window (and, for an emergency admission, name the source)."""
    parts = [f"@.resource.identifier[0].system=={quote(ENCOUNTER_SYSTEM + plan.stay)}"]
    if pick.window:
        parts += [
            f"@.resource.period.start >= {quote(pick.window[0])}",
            f"@.resource.period.start < {quote(pick.window[1])}",
        ]
    if plan.admitted_from:
        parts.append(f"@.resource.hospitalization.admitSource.coding[0].code=={quote(plan.admitted_from)}")
    return read_encounters(built, " && ".join(parts))


def ask_visit(built: Retriever, plan: Plan) -> object:
    """A question about the hospital or the ICU stay: an Encounter found by a JSONPath on its own `period`, which the
    place `Period.start` cannot name (it is also the start of every location period inside the Encounter)."""
    pick = plan.picks[0]
    visits = read_visits(built, plan, pick)
    if plan.field == "count":
        return len(visits)
    if plan.field == "exists":
        return bool(visits)
    if plan.field == "list":
        return [normalise(read_period(each, "start")) for each in visits]
    key = "end" if plan.field == "end" else "start"
    ordered = sorted(visits, key=lambda each: read_period(each, key))
    if pick.nth is None or len(ordered) <= pick.nth[1]:
        return None
    chosen = (ordered[::-1] if pick.nth[0] else ordered)[pick.nth[1]]
    if plan.field == "type":
        priority = chosen.get("priority")
        coding = priority["coding"][0] if isinstance(priority, dict) else {}
        return coding.get("display")
    if plan.field == "length":
        begin, finish = (datetime.fromisoformat(read_period(chosen, name)) for name in ("start", "end"))
        return (finish - begin).total_seconds() / 86400
    return normalise(read_period(chosen, key))


def ask(built: Retriever, plan: Plan, *, is_one_path: bool = False) -> object:
    """The plan as calls on the built retriever; a change or a comparison asks two values, each by the plan's own call."""
    if plan.kind == "visit":
        return ask_visit(built, plan)
    if plan.kind in ("change", "compare"):
        first, second = (ask_pick(built, plan, pick, "value", is_one_path=is_one_path) for pick in plan.picks)
        if not isinstance(first, int | float) or not isinstance(second, int | float):
            return None
        return first - second if plan.kind == "change" else (first > second if plan.operator == ">" else first < second)
    return ask_pick(built, plan, plan.picks[0], plan.kind, is_one_path=is_one_path)


def bundle(resources: Sequence[dict[str, JsonValue]], path: Path) -> Path:
    path.write_text(
        json.dumps(
            {"resourceType": "Bundle", "type": "collection", "entry": [{"resource": item} for item in resources]}
        )
    )
    return path


# The kinds whose answer reads `Quantity.value`, a place that is also a reference range's bounds.
READS_QUANTITIES = ("total", "agg", "value", "extreme", "change", "compare")


def run(
    questions: Sequence[Question],
    mapping: Mapping,
    cls: type[Retriever],
    patients: Path,
    work: Path,
    present: Present,
    max_units: int | None = None,
) -> Iterator[dict[str, str | bool]]:
    """One row for each question; a patient's Bundle is built once, for the questions that reach the product. The
    reason of a question that is not expressed is read before any Bundle is built."""
    by_patient: dict[str, list[tuple[Question, Plan]]] = defaultdict(list)
    for question in questions:
        try:
            by_patient[question.patient].append((question, classify(question, present)))
        except NotExpressed as refusal:
            yield {"id": question.id, "template": question.template, "bucket": "not expressed", "reason": str(refusal)}
        except NotScripted as reason:
            yield {"id": question.id, "template": question.template, "bucket": "not translated", "reason": str(reason)}
    limits = {} if max_units is None else {"max_units": max_units}
    for patient, planned in by_patient.items():
        resources = read_resources(patients / f"{patient}.ndjson")
        try:
            built = cls(bundle(resources, work / f"{patient}.json"), embedder=StubEmbedder(), **limits)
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
            is_plain = plan.kind != "visit" and not any(pick.visit for pick in plan.picks)
            expected = gold(resources, plan) if is_plain and plan.kind in GOLD_KINDS else None
            try:
                product = ask(built, plan)
            except ValueError as error:  # a call the core refuses is a wrong answer, with its message
                yield {
                    "id": question.id,
                    "template": question.template,
                    "bucket": "wrong",
                    "reason": str(error)[:120],
                    "kind": plan.kind,
                }
                continue
            row: dict[str, str | bool] = {
                "id": question.id,
                "template": question.template,
                "bucket": "right" if is_answer(question.answer, str(product)) else "wrong",
                "reason": "",
                "kind": plan.kind,
            }
            if plan.kind in GOLD_KINDS and is_plain:
                row["is_script_gold"] = is_same(product, expected)
                row["gold_is_benchmark"] = agrees(expected, question.answer)
            if row["bucket"] == "wrong" and plan.kind in READS_QUANTITIES:
                try:
                    again = ask(built, plan, is_one_path=True)
                    row["is_right_on_one_path"] = is_answer(question.answer, str(again))
                except ValueError:
                    row["is_right_on_one_path"] = False
            yield row
        (work / f"{patient}.json").unlink()


GOLD_KINDS = ("exists", "count", "time", "value", "total", "name", "gender")


def summarise(rows: Sequence[dict[str, str | bool]], questions: Sequence[Question], output: Path) -> str:
    """The per-question and per-template tables, and the totals as text. A template's reason is the one its
    questions gave most; a template with some of each says both in its counts."""
    output.mkdir(parents=True, exist_ok=True)
    bucket = {str(row["id"]): row for row in rows}
    template_text = {question.template: question.text for question in questions}
    with (output / "fhir-transfer-per-question.tsv").open("w") as file:
        file.write("id\ttemplate\tbucket\tkind\tis_script_gold\tis_right_on_one_path\n")
        for question in questions:
            row = bucket[question.id]
            is_gold = "-" if "is_script_gold" not in row else int(bool(row["is_script_gold"]))
            one_path = "-" if "is_right_on_one_path" not in row else int(bool(row["is_right_on_one_path"]))
            file.write(
                f"{question.id}\t{question.template}\t{row['bucket']}\t{row.get('kind') or '-'}\t{is_gold}\t{one_path}\n"
            )
    names: Sequence[str] = ("not expressed", "not translated", "refused", "right", "wrong")
    by_template: dict[str, Counter[str]] = defaultdict(Counter)
    reasons: dict[str, Counter[str]] = defaultdict(Counter)
    for question in questions:
        row = bucket[question.id]
        by_template[question.template][str(row["bucket"])] += 1
        if row["bucket"] in ("not expressed", "not translated", "refused"):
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
    kinds = Counter(str(row["reason"]).partition(":")[0] for row in bucket.values() if row["bucket"] == "not expressed")
    lines += [f"not expressed, {kind}: {count}" for kind, count in kinds.most_common()]
    asked = [row for row in bucket.values() if row["bucket"] in ("right", "wrong")]
    gold = [row for row in bucket.values() if "is_script_gold" in row]
    on_gold = sum(bool(row["is_script_gold"]) for row in gold)
    joined = sum(bool(row.get("is_right_on_one_path")) for row in bucket.values())
    ceiling = total["right"] + total["wrong"] + total["not translated"]
    lines += [
        f"share expressed (not 'not expressed') {expressed / len(questions):.4f}",
        f"share expressed and answered right, against the benchmark's own answer {total['right'] / len(questions):.4f}",
        f"right of the {len(asked)} asked, against the benchmark's own answer {total['right'] / max(1, len(asked)):.4f}",
        f"ceiling if every not-translated question were right {ceiling / len(questions):.4f}",
        f"wrong answers that are right when the same call takes the values of one path only {joined}",
        f"beside it: of the {len(gold)} asked with a gold from the raw resources, the product gives it in {on_gold}",
    ]
    agree = [row for row in bucket.values() if "gold_is_benchmark" in row]
    lines.append(
        f"script gold agrees with the benchmark's own answer in {sum(bool(row['gold_is_benchmark']) for row in agree)} "
        f"of {len(agree)} asked with a gold"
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
    parser.add_argument(
        "--max-units", type=int, default=None, help="the units limit of every build; default: the product's"
    )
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
    every = read_questions(arguments.questions)
    mine = set(sorted({question.patient for question in every})[index::count])
    questions = [question for question in every if question.patient in mine]
    arguments.output.mkdir(parents=True, exist_ok=True)
    present = read_present(patients)
    with (arguments.output / f"rows.{index}.jsonl").open("a") as out:
        for row in run(questions, mapping, cls, patients, arguments.work, present, arguments.max_units):
            out.write(json.dumps(row) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
