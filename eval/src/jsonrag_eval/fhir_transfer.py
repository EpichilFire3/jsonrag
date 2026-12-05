"""The scripted FHIR test: the 2,931 questions of
FHIR-AgentBench (76 templates) turned into calls of `search` and `aggregate` on the mapping `jsonrag.derive` wrote, as
it wrote it, and compared with the benchmark's own answer. No model is called and the embedder is a stub that ranks
nothing: every call is a filter.

    uv run python -m jsonrag_eval.fhir_transfer --zip demo.zip --questions qa.csv --work DIR --output DIR \
        [--max-units N] [--shard I/N] [--metaschema fhir.schema.json --mapping fhir-derived.mapping.json]

Without `--mapping` the class tested is the built-in `FHIRR4Retriever`.

Every argument of `search` and `aggregate` is used, a JSONPath included, and the result of one call goes into the next
(the Encounter a question names is found by one call and its observations by the next). Every value the script uses
comes from the result of such a call, never from the document itself; the script puts values in order,
chooses the first, last or nth, compares two and subtracts one from another, and each row says whether its answer needed
that. The document is read for the gold only, a check of the selection that no answer is taken from. Each question lands in one of
five groups. `right` and `wrong` compare the product's answer with the benchmark's own answer, read by one rule
(`is_answer`, the rule the agent run of `fhir_agent` grades by). `refused` is a patient's Bundle the core would not
build. `not expressed` has a reason that names one of three things: a field of the mapping no argument stands in for, a
function the product does not have, or a record that is not in the patient's document. `not translated` is a question
with no such reason that this script does not ask: the script's limit, with the form it does not translate. A question is
`not expressed` whether or not its patient's Bundle is refused, so the reason is read before any Bundle is built. The
translations are written from the question templates and their SQL, the FHIR metaschema and the resource shapes, and no
answer of the benchmark is read but to grade.

Every question that reaches the product also has a gold, computed by plain code over the patient's resources with no
call of the product, for every kind it asks (a drug's name, a visit and a pick scoped to a visit included). The script
records the values each call of the product that gives the answer returned (a call that only finds a visit, a drug or an
Encounter along the way is not one). A wrong answer is then in one of four groups: `benchmark mismatch` (the product's
answer is the gold's and the benchmark's differs), `script error` (the values the gold rests on were among those the
answering calls returned, so the script's translation or arithmetic put them wrong), `product error` (they were not) and
`refused` (the core refused a call, or a patient's Bundle, with its reason kept). The summary counts each group. Rows
hold ids, groups, golds and numbers: no question text. A gold is a patient's value, so the output directory is scratch.

The questions use the features of the product by a rule for each kind of question, never for an answer: a group by day,
month or year is `aggregate`'s `group_by` on a datetime place; a window is a `range` filter on a datetime place, whose
bounds are ISO 8601 instants with the UTC offset the patient's own values carry on that date (the benchmark's windows
are local times); a short name that carries several long names is asked by the long name of the record type the question
is about, which starts with the resource's unit type (`observation.valueQuantity.value`), so that doses, reference
ranges and other resources' quantities are not in it; the organism, test and result questions follow the links, from the specimens of a type to the
tests that name them (`links_to`) and from those to the organisms derived from them. A microbiology question scoped to a
visit is `not expressed`: no microbiology record names an Encounter.

`--max-units` raises the units limit of the build (default: the product's); the report runs the script twice, once
without it and once with it raised until no Bundle is refused for it. `--summarise` takes the same flag and states the
value in the summary's `max_units` line, so the figures carry the limit they were measured with.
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
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import JsonValue

from jsonrag.aggregate import Aggregation, Group
from jsonrag.loader import LoadError
from jsonrag.mapping import load_mapping
from jsonrag.moments import read_moment
from jsonrag.protocols import InputMode
from jsonrag.retriever import Retriever
from jsonrag.search import SearchHit
from jsonrag.search_arguments import SearchRefused
from jsonrag.validation import DocumentRefused
from jsonrag_eval.scripted_questions import NotExpressed, make_class

PROFILES = "http://mimic.mit.edu/fhir/mimic/StructureDefinition/"
Bucket = Literal["not expressed", "not translated", "refused", "right", "wrong"]
Kind = Literal[
    "exists",
    "count",
    "time",
    "value",
    "total",
    "name",
    "gender",
    "agg",
    "extreme",
    "change",
    "compare",
    "visit",
    "series",
]
GROUPS = ("benchmark mismatch", "script error", "product error", "refused")
Row = dict[str, JsonValue]
NTH = {"first": (False, 0), "last": (True, 0), "second": (False, 1), "second to last": (True, 1)}


@dataclass(frozen=True)
class Family:
    """Where a table of the benchmark sits in the resources: the profile, the key of its time and the path of its value.
    The places a call names are long names, which start with `unit`, the name of the resource's unit type in the mapping,
    so that `observation.valueQuantity.value` holds an observation's value and not a dose or a reference range."""

    profile: str
    time: str
    has_value: bool = True
    value_path: str = "valueQuantity.value"
    unit: str = "observation"
    time_path: str = ""  # the time's path in the resource when it is not directly under it
    name_path: str = "code.coding.display"

    @property
    def time_place(self) -> str:
        return f"{self.unit}.{self.time_path or self.time}"

    @property
    def name_place(self) -> str:
        return f"{self.unit}.{self.name_path}"

    @property
    def value_place(self) -> str:
        return f"{self.unit}.{LIST_POSITION.sub('', self.value_path)}"


LIST_POSITION = re.compile(r"\[\d+\]")
MICRO_TEST = Family("mimic-observation-micro-test", "effectiveDateTime", has_value=False)
MICRO_ORG = Family("mimic-observation-micro-org", "effectiveDateTime", has_value=False)
FAMILIES = {
    "chartevents": Family("mimic-observation-chartevents", "effectiveDateTime"),
    "labevents": Family("mimic-observation-labevents", "effectiveDateTime"),
    "outputevents": Family("mimic-observation-outputevents", "effectiveDateTime"),
    "prescriptions": Family(
        "mimic-medication-request",
        "authoredOn",
        has_value=False,
        value_path="dosageInstruction[0].doseAndRate[0].doseQuantity.value",
        unit="medication_request",
    ),
    "microbiologyevents": Family(
        "mimic-specimen",
        "collectedDateTime",
        has_value=False,
        unit="specimen",
        time_path="collection.collectedDateTime",
        name_path="type.coding.display",
    ),
    "procedures_icd": Family("mimic-procedure", "performedDateTime", has_value=False, unit="procedure"),
    "diagnoses_icd": Family("mimic-condition", "", has_value=False, unit="condition"),
    "patients": Family("mimic-patient", "", has_value=False, unit="patient"),
}


def template_ids(rows: Sequence[dict[str, str]]) -> dict[str, str]:
    """T01 to T76: templates by size, then by text, so the id is the same on every read."""
    counts = Counter(row["template"] for row in rows)
    ordered = sorted(counts, key=lambda text: (-counts[text], text))
    return {text: f"T{position:02d}" for position, text in enumerate(ordered, 1)}


def read_labels(sql: str) -> tuple[str, ...]:
    found = re.findall(r"(?:label|long_title|spec_type_desc) (?:=|IN) (\([^)]*\)|'[^']*')", sql)
    drugs = re.findall(r"prescriptions\.drug (?:=|IN) (\((?:\s*'(?:[^']|'')*'\s*,?)+\)|'(?:[^']|'')*')", sql)
    return tuple(dict.fromkeys(re.findall(r"'([^']*)'", " ".join(found)))) or tuple(
        dict.fromkeys(name.replace("''", "'") for name in re.findall(r"'((?:[^']|'')*)'", " ".join(drugs)))
    )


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
    unit: Literal["day", "month", "year"] | None = None  # a series question: the calendar group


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
    drugs: tuple[str, ...] = ()  # the drug names a prescription question names
    stay: str = "hosp"  # a visit question: the kind of Encounter, hosp or icu
    field: str = ""  # a visit question: start, end, type, length or list
    admitted_from: str | None = None
    unit: Literal["day", "month", "year"] | None = None  # a series question: the calendar group
    specimens: tuple[str, ...] | None = None  # a microbiology question: the specimen types its chain starts from


CALENDAR: dict[str, Literal["day", "month", "year"]] = {"daily": "day", "monthly": "month", "yearly": "year"}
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
        route = re.search(
            r"prescriptions\.route = '([^']*)'", row["proc_query"]
        )  # the SQL's case, not the placeholder's
        questions.append(
            Question(
                id=row["question_id"],
                template=ids[text],
                patient=row["patient_fhir_id"],
                table=row["main_table_name"],
                text=text,
                labels=labels,
                route=route[1] if route else place.get("drug_route"),
                compare=(compare["sql"], float(place["vital_value"])) if compare and "vital_value" in place else None,
                picks=read_picks(times, row["proc_query"]),
                agg=ops["agg_function"]["sql"] if "agg_function" in ops else None,
                sort=ops["sort"]["type"] if "sort" in ops else None,
                operator=compare["sql"] if compare else None,
                admitted_from=admitted[1] if admitted else None,
                answer=row["true_answer"],
                unit=CALENDAR[ops["unit_average"]["type"]] if "unit_average" in ops else None,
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


def refuse_unexpressed(question: Question, present: Present) -> None:
    """Raises NotExpressed when the question needs a record the patient's document lacks or a function the product does
    not have."""
    text = question.text
    if (question.table == "transfers" or "careunit" in text) and "Location" not in present.types:
        raise NotExpressed(
            "a record that is not in the patient's document: the care unit is the name of a Location, which names "
            "no patient, so no Bundle holds one"
        )
    is_current = bool(re.search(r"\bcurrent(ly)?\b", text)) or any(
        pick.visit and pick.visit[1] == "current" for pick in question.picks
    )
    if is_current and question.patient not in present.open_visit:
        raise NotExpressed(
            "a record that is not in the patient's document: the current visit is an Encounter with no period.end, "
            "and the patient's Bundle holds none"
        )


def classify(question: Question, present: Present) -> Plan:
    """The plan of a question. Raises NotExpressed, with a reason of one of the three kinds, or NotScripted."""
    refuse_unexpressed(question, present)
    text = question.text
    if question.table in ("admissions", "icustays"):
        return classify_visit(question)
    family = FAMILIES[question.table]
    picks = question.picks or (Pick(None, None, None),)

    drugs = question.labels if question.table == "prescriptions" else ()

    def plan(kind: Kind) -> Plan:
        return Plan(
            kind,
            family,
            () if drugs else question.labels,
            question.route,
            question.compare,
            picks,
            question.agg,
            question.sort,
            question.operator,
            drugs=drugs,
            unit=question.unit,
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
        return classify_micro(question, picks)
    if question.unit:
        return plan("series")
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
    elif "name of the specimen" in text or "name of the drug" in text:
        kind = "name"
    elif text.startswith("What was the dose of") or ("measured" in text and family.has_value):
        kind = "value"
    else:
        raise NotScripted("answer form not translated")
    if kind in ("time", "value", "name") and picks[0].nth is None:
        raise NotScripted("no first or last in the question")
    return plan(kind)


def classify_micro(question: Question, picks: tuple[Pick, ...]) -> Plan:
    """An organism, a test result or the name of a test: an Observation of the test or of the organism, which a
    specimen type selects through the links (a test names its specimen, an organism derives from its test)."""
    if any(each.visit for each in picks):
        raise NotExpressed("a record that is not in the patient's document: a microbiology result names no Encounter")
    kind: Kind = "exists" if question.text.startswith("Has_verb") else "name"
    if kind == "name" and picks[0].nth is None:
        raise NotScripted("no first or last in the question")
    family = MICRO_ORG if "organism" in question.text else MICRO_TEST
    return Plan(kind, family, (), None, None, picks, specimens=question.labels or None)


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
    if isinstance(gold, list) and isinstance(product, list):
        return sorted(map(str, product)) == sorted(map(str, gold))  # a list's order is no part of its answer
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
    if isinstance(expected, list):
        return all(agrees(each, benchmark) for each in expected)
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


@dataclass(frozen=True)
class Gold:
    """The script's own answer to a question, by plain code over the resources, and the values it rests on: a change
    rests on two values, a length of stay on two times, anything else on itself. A product error and a script error differ
    in whether the product's calls returned those values."""

    value: object
    inputs: tuple[object, ...]


def plain(value: object) -> Gold:
    return Gold(value, (value,))


def has_profile(resource: dict[str, JsonValue], profile: str) -> bool:
    meta = resource.get("meta")
    return isinstance(meta, dict) and meta.get("profile") == [PROFILES + profile]


def dig(node: JsonValue, route: str) -> JsonValue:
    """What a dotted route with list positions (`a[0].b`) reaches in the node, None where it ends."""
    for step in route.split("."):
        key, _, position = step.partition("[")
        node = node.get(key) if isinstance(node, dict) else None
        if position:
            at = int(position.rstrip("]"))
            node = node[at] if isinstance(node, list) and at < len(node) else None
    return node


def stays(resources: Sequence[dict[str, JsonValue]], stay: str) -> list[dict[str, JsonValue]]:
    """The Encounters of a kind (hosp, icu or ed) that have a period, as the document holds them."""
    return [
        each
        for each in resources
        if each["resourceType"] == "Encounter"
        and isinstance(each.get("period"), dict)
        and dig(each, "identifier[0].system") == ENCOUNTER_SYSTEM + stay
    ]


def visit_references(resources: Sequence[dict[str, JsonValue]], visit: tuple[str, str]) -> set[str]:
    """The references of the Encounters a visit is: the chosen one and, for a hospital visit, the ICU and emergency
    visits that name it by `partOf`. Raises Empty when there is no such visit."""
    stay, which = visit
    chosen = pick_visit(stays(resources, stay), which)
    if chosen is None:
        raise Empty
    found = {f"Encounter/{chosen['id']}"}
    if stay == "hosp":
        found |= {
            f"Encounter/{each['id']}"
            for part in ("icu", "ed")
            for each in stays(resources, part)
            if dig(each, "partOf.reference") == f"Encounter/{chosen['id']}"
        }
    return found


def request_ids(resources: Sequence[dict[str, JsonValue]], names: Sequence[str]) -> set[str]:
    """The ids of the prescriptions that bear one of these drug names, in their own coding or in the dispense or the
    administration that refers to them."""
    found: set[str] = set()
    for resource in resources:
        if not set(names) & set(texts(resource, "code")):
            continue
        if has_profile(resource, "mimic-medication-request"):
            found.add(str(resource["id"]))
        for key in ("authorizingPrescription", "request"):
            found |= {each.removeprefix("MedicationRequest/") for each in texts(resource.get(key, []), "reference")}
    return found


def drug_names(resources: Sequence[dict[str, JsonValue]], request: str) -> list[str]:
    """The names a prescription bears, from itself and from the resources that refer to it."""
    found: set[str] = set()
    for resource in resources:
        if resource.get("id") != request and f"MedicationRequest/{request}" not in texts(resource, "reference"):
            continue
        for coding in find_values(resource.get("medicationCodeableConcept", {}), "coding"):
            for each in coding if isinstance(coding, list) else []:
                if isinstance(each, dict) and each.get("system") == NAME_SYSTEM and "code" in each:
                    found.add(str(each["code"]))
    return sorted(found)


def chain_ids(resources: Sequence[dict[str, JsonValue]], plan: Plan) -> set[str]:
    """The ids of the tests, or of the organisms found in them, that start from a specimen of the plan's types: a test
    names its specimen and an organism derives from its test."""
    assert plan.specimens is not None
    specimens = {
        f"Specimen/{each['id']}"
        for each in resources
        if has_profile(each, "mimic-specimen") and set(plan.specimens) & set(texts(each, "display"))
    }
    tests = {
        str(each["id"])
        for each in resources
        if has_profile(each, MICRO_TEST.profile) and dig(each, "specimen.reference") in specimens
    }
    if plan.family == MICRO_TEST:
        return tests
    return {
        str(each["id"])
        for each in resources
        if has_profile(each, MICRO_ORG.profile)
        and {f"Observation/{test}" for test in tests} & set(texts(each.get("derivedFrom", []), "reference"))
    }


def pick(resources: Sequence[dict[str, JsonValue]], plan: Plan, at: Pick) -> list[dict[str, JsonValue]]:
    """The gold's selection: the resources of the plan's profile, drugs, visit, label, route, window and comparison.
    Raises Empty when the visit or the drug the pick names is not in the document."""
    visit = visit_references(resources, at.visit) if at.visit else None
    requests = request_ids(resources, plan.drugs) if plan.drugs else None
    if plan.specimens is not None:
        requests = chain_ids(resources, plan)
    if (plan.drugs or plan.specimens is not None) and not requests:
        raise Empty
    found = []
    for resource in resources:
        if not has_profile(resource, plan.family.profile):
            continue
        if requests is not None and resource["id"] not in requests:
            continue
        if visit and not visit & {str(dig(resource, f"{key}.reference")) for key in ("encounter", "context")}:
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
        if at.window and not at.window[0] <= when < at.window[1]:
            continue
        if plan.compare and not holds(number(resource, plan.family), plan.compare):
            continue
        found.append(resource)
    return found


def moment(resource: dict[str, JsonValue], family: Family) -> str:
    """The time of a resource, wherever the key sits in it (a Specimen's is under `collection`)."""
    found = texts(resource, family.time)
    return found[0] if found else ""


def find_values(node: JsonValue, key: str) -> list[JsonValue]:
    """Every value a key holds anywhere in the node, the first one found in each branch."""
    if isinstance(node, dict):
        return [item for name, child in node.items() for item in ([child] if name == key else find_values(child, key))]
    if isinstance(node, list):
        return [item for child in node for item in find_values(child, key)]
    return []


def texts(node: JsonValue, key: str) -> list[str]:
    return [item for item in find_values(node, key) if isinstance(item, str)]


def number(resource: dict[str, JsonValue], family: Family) -> float | None:
    value = dig(resource, family.value_path)
    return float(value) if isinstance(value, int | float) else None


def holds(value: float | None, compare: tuple[str, float]) -> bool:
    if value is None:
        return False
    return value < compare[1] if compare[0] == "<" else value > compare[1]


def read_series(chosen: Sequence[dict[str, JsonValue]], plan: Plan) -> list[float]:
    """The gold of a calendar group: the aggregate of the values in each day, month or year as the time writes it, in
    the order of the groups."""
    assert plan.unit is not None
    size = {"day": 10, "month": 7, "year": 4}[plan.unit]
    groups: dict[str, list[float]] = defaultdict(list)
    for item in chosen:
        written = moment(item, plan.family)[:size]
        if len(written) == size and (value := number(item, plan.family)) is not None:
            groups[written].append(value)
    pick_one = {"AVG": lambda each: sum(each) / len(each), "MIN": min, "MAX": max}[str(plan.agg)]
    return [pick_one(groups[key]) for key in sorted(groups)]


def gold_pick(resources: Sequence[dict[str, JsonValue]], plan: Plan, at: Pick, kind: str) -> Gold:
    """The gold of one pick: what a plan of this kind answers over the resources the pick selects."""
    try:
        chosen = pick(resources, plan, at)
    except Empty:
        return plain(EMPTY.get(kind))
    if kind == "exists":
        return plain(bool(chosen))
    if kind == "count":
        return plain(len(chosen))
    if kind == "gender":
        return plain(str(chosen[0].get("gender")) if chosen else None)
    if kind == "series":
        return plain(read_series(chosen, plan))
    values = [value for item in chosen if (value := number(item, plan.family)) is not None]
    if kind in ("total", "agg", "extreme") and not values:
        return plain(None)
    if kind == "total":
        return plain(float(sum(values)))
    if kind == "agg":
        return plain(
            sum(values) / len(values) if plan.agg == "AVG" else min(values) if plan.agg == "MIN" else max(values)
        )
    if kind == "extreme":
        edge = max(values) if plan.sort == "max" else min(values)
        times = sorted(moment(item, plan.family) for item in chosen if number(item, plan.family) == edge)
        return plain(normalise(times[0] if at.nth and not at.nth[0] else times[-1]))
    if at.nth is None or len(chosen) <= at.nth[1]:
        return plain(None)
    ordered = sorted(chosen, key=lambda item: moment(item, plan.family), reverse=at.nth[0])
    item = ordered[at.nth[1]]
    if kind == "time":
        return plain(normalise(moment(item, plan.family)))
    if kind == "name" and plan.family == MICRO_ORG:  # one test can find several organisms at one time
        return plain(
            sorted(
                {
                    str(texts(each["code"], "display")[0])
                    for each in chosen
                    if moment(each, plan.family) == moment(item, plan.family)
                }
            )
        )
    if kind == "name":
        return plain(
            drug_names(resources, str(item["id"]))
            if plan.family == FAMILIES["prescriptions"]
            else (texts(item.get("code", item.get("type", {})), "display") or [None])[0]
        )
    return plain(number(item, plan.family))


def gold_visit(resources: Sequence[dict[str, JsonValue]], plan: Plan) -> Gold:
    """The gold of a question about the hospital or the ICU stay: the Encounters of the kind that start in the window
    (and, for an emergency admission, name the source), then what the field asks of them."""
    at = plan.picks[0]
    found = [
        each
        for each in stays(resources, plan.stay)
        if (not at.window or at.window[0] <= read_period(each, "start") < at.window[1])
        and (not plan.admitted_from or dig(each, "hospitalization.admitSource.coding[0].code") == plan.admitted_from)
    ]
    if plan.field == "count":
        return plain(len(found))
    if plan.field == "exists":
        return plain(bool(found))
    if plan.field == "list":
        return plain([normalise(read_period(each, "start")) for each in found])
    key = "end" if plan.field == "end" else "start"
    ordered = sorted((each for each in found if read_period(each, key)), key=lambda each: read_period(each, key))
    if at.nth is None or len(ordered) <= at.nth[1]:
        return plain(None)
    chosen = (ordered[::-1] if at.nth[0] else ordered)[at.nth[1]]
    if plan.field == "type":
        return plain(dig(chosen, "priority.coding[0].display"))
    if plan.field == "length":
        begin, finish = (read_period(chosen, name) for name in ("start", "end"))
        if not finish:
            return Gold(None, ())
        days = (datetime.fromisoformat(finish) - datetime.fromisoformat(begin)).total_seconds() / 86400
        return Gold(days, (begin, finish))
    return plain(normalise(read_period(chosen, key)))


def gold(resources: Sequence[dict[str, JsonValue]], plan: Plan) -> Gold:
    """The plan's answer by plain code over the resources: a change or a comparison takes the value of each pick and
    subtracts or compares them."""
    if plan.kind == "visit":
        return gold_visit(resources, plan)
    if plan.kind not in ("change", "compare"):
        return gold_pick(resources, plan, plan.picks[0], plan.kind)
    first, second = (gold_pick(resources, plan, at, "value").value for at in plan.picks)
    if not isinstance(first, int | float) or not isinstance(second, int | float):
        return Gold(None, ())
    if plan.kind == "change":
        return Gold(first - second, (first, second))
    return Gold(first > second if plan.operator == ">" else first < second, (first, second))


def is_among(value: object, returned: Sequence[object]) -> bool:
    """Whether a value of the gold is one of the values the answering calls returned: a count read as yes or no, a
    number as written, a string as written or as a time to the second."""
    numbers = [each for each in returned if isinstance(each, int | float) and not isinstance(each, bool)]
    if isinstance(value, list):
        return bool(value) and all(is_among(each, returned) for each in value)
    if isinstance(value, bool):
        return any((each > 0) == value for each in numbers)
    if isinstance(value, int | float):
        return any(is_same(each, float(value)) for each in numbers)
    return isinstance(value, str) and any(
        value in (each, normalise(each)) for each in returned if isinstance(each, str)
    )


def read_leaves(node: object) -> list[object]:
    if isinstance(node, dict):
        return [leaf for child in node.values() for leaf in read_leaves(child)]
    if isinstance(node, list):
        return [leaf for child in node for leaf in read_leaves(child)]
    return [node]


def read_returned(answer: Aggregation | list[SearchHit]) -> list[object]:
    """The values a call of the product gives: the leaves of what a search shows, or the counts, group keys, sums, means
    and percentile values of an aggregate."""
    if isinstance(answer, list):
        return [leaf for hit in answer for leaf in read_leaves(hit.value)]
    found: list[object] = [answer.units, *(each.key for each in answer.groups), *(each.units for each in answer.groups)]
    for stats in (answer.statistics, *(each.statistics for each in answer.groups)):
        if stats:
            found += [stats.values, stats.sum, stats.mean, *(each.value for each in stats.percentiles)]
    return found


def recording(cls: type[Retriever]) -> type[Retriever]:
    """The class, with every `aggregate` and `search` call made while `is_answering` is set (see `answering`) adding the
    values it returned to the instance's `returned`."""

    class Recording(cls):
        def __init__(self, *args: object, **kwargs: object) -> None:
            super().__init__(*args, **kwargs)
            self.returned: list[object] = []
            self.is_answering = False

        def aggregate(self, *args: object, **kwargs: object) -> Aggregation:
            answer = super().aggregate(*args, **kwargs)
            if self.is_answering:
                self.returned += read_returned(answer)
            return answer

        def search(self, *args: object, **kwargs: object) -> list[SearchHit]:
            hits = super().search(*args, **kwargs)
            if self.is_answering:
                self.returned += read_returned(hits)
            return hits

    return Recording


@contextmanager
def answering(built: Retriever, is_on: bool = True) -> Iterator[None]:
    """The calls made inside give the answer, so what a recording class keeps of them decides script error or product
    error; the calls that only find a visit, a drug or a value to look up the answer by are made outside."""
    built.is_answering = is_on  # type: ignore[attr-defined]
    try:
        yield
    finally:
        built.is_answering = False  # type: ignore[attr-defined]


def read_group(reply: object, expected: Gold, returned: Sequence[object]) -> str:
    """The group of a wrong answer: the product's answer is the gold's (the benchmark differs), or the values the gold
    rests on were among those the answering calls returned (the script put them wrong), or they were not (the product
    did)."""
    if is_same(reply, expected.value):
        return "benchmark mismatch"
    if expected.inputs and all(is_among(each, returned) for each in expected.inputs):
        return "script error"
    return "product error"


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
NAME_SYSTEM = "http://mimic.mit.edu/fhir/mimic/CodeSystem/mimic-medication-name"
Arguments = dict[str, JsonValue]
EMPTY: dict[str, object] = {"exists": False, "count": 0, "total": None, "series": []}


class Empty(Exception):
    """The visit or the drug a selection names is not in the document, so the selection holds no unit."""


@dataclass(frozen=True)
class Reply:
    """What a plan answers, and whether the script itself put values in order, chose one, compared two or subtracted
    one from another to get it, which no single call gives."""

    value: object
    is_scripted: bool = False


def range_bounds(window: tuple[str, str], offsets: Sequence[tuple[datetime, str]]) -> dict[str, JsonValue]:
    """The bounds of a window as a `range` filter reads them. The window is in the patient's local time, so each bound is
    a full instant (a partial date is its period's first or last microsecond, the window's `~` marking an inclusive end,
    and an instant that ends the window is excluded by stopping a microsecond before it) with the offset of the patient's
    value nearest to it: a bound with no offset is UTC, and the values carry -04:00 in summer and -05:00 in winter."""

    def write(text: str, *, is_end: bool, gap: int = 0) -> str:
        moment = read_moment(text)
        assert moment is not None and moment.start is not None and moment.end is not None
        local = datetime(1970, 1, 1) + timedelta(microseconds=moment.end if is_end else moment.start)
        local -= timedelta(microseconds=gap)
        offset = min(offsets, key=lambda each: abs(each[0] - local))[1] if offsets else ""
        return local.isoformat() + offset

    low, high = window
    bounds: dict[str, JsonValue] = {"min": write(low, is_end=False)} if low else {}
    if high.endswith("~") and high != "~":
        bounds["max"] = write(high.removesuffix("~"), is_end=True)
    elif high != "~":
        bounds["max"] = write(high, is_end=False, gap=1)
    return bounds


def read_offsets(built: Retriever, family: Family) -> list[tuple[datetime, str]]:
    """The local time and the UTC offset of each value of the family's time place, from what a search shows of it, in
    time order: the offsets the patient's own values carry on each date."""
    held: list[dict[str, JsonValue]] = [{"key": "profile", "equals": PROFILES + family.profile}]
    trees = read_hits(built, path(None, f".resource.{family.time_path or family.time}"), held)
    written = [datetime.fromisoformat(text) for tree in trees for text in texts(tree, family.time)]
    return sorted((each.replace(tzinfo=None), each.isoformat()[-6:]) for each in written if each.tzinfo)


def filters(
    plan: Plan, pick: Pick, offsets: Sequence[tuple[datetime, str]], extra: Sequence[dict[str, JsonValue]] = ()
) -> list[dict[str, JsonValue]]:
    found: list[dict[str, JsonValue]] = [{"key": "profile", "equals": PROFILES + plan.family.profile}]
    if plan.labels:
        found.append({"key": plan.family.name_place, "in": list(plan.labels)})
    if plan.route:
        found.append({"key": f"{plan.family.unit}.dosageInstruction.route.coding.code", "equals": plan.route})
    if pick.window:
        found.append({"key": plan.family.time_place, "range": range_bounds(pick.window, offsets)})
    if plan.compare:
        bound = (
            {"max": math.nextafter(plan.compare[1], -math.inf)}
            if plan.compare[0] == "<"
            else {"min": math.nextafter(plan.compare[1], math.inf)}
        )
        found.append({"key": plan.family.value_place, "range": bound})
    return found + list(extra)


def quote(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def path(condition: str | None, tail: str = "") -> str:
    """The JSONPath of what `tail` selects in the entries a condition holds for, else in every entry."""
    return f"$.entry[{'?' + condition if condition else '*'}]{tail}"


def read_hits(built: Retriever, jsonpath: str, held: Sequence[dict[str, JsonValue]] = ()) -> list[JsonValue]:
    """What a search shows of each unit it returns: the pruned tree of what the JSONPath selected in it."""
    units = built.aggregate(jsonpath=jsonpath, filters=held).units
    return [hit.value for hit in built.search(jsonpath=jsonpath, filters=held, limit=units)] if units else []


def read_stays(built: Retriever, stay: str, extra: str = "") -> list[dict[str, JsonValue]]:
    """The visits of a kind (hosp, icu or ed) that an extra condition (`" && ..."`) holds for: their id, period, priority
    and partOf, as a search shows them (a unit is the resource, so its tree starts there)."""
    condition = f"@.resource.identifier[0].system=={quote(ENCOUNTER_SYSTEM + stay)}{extra}"
    trees = read_hits(built, path(condition, ".resource['id','period','partOf','priority']"))
    return [tree for tree in trees if isinstance(tree, dict)]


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


def is_absent(refusal: SearchRefused) -> bool:
    """Whether a filter was refused for naming what the document does not hold, a value or (a long name is a key only
    where some value is at it) a place, which is read as no unit."""
    text = str(refusal)
    return "does not occur" in text or (text.startswith("filters[") and "is not a key of search options" in text)


def read_without_absent(built: Retriever, jsonpath: str, held: Sequence[dict[str, JsonValue]]) -> list[JsonValue]:
    """`read_hits`, where a filter naming what the document does not hold is read as no unit."""
    try:
        return read_hits(built, jsonpath, held)
    except SearchRefused as refusal:
        if not is_absent(refusal):
            raise
        return []


def read_request_ids(built: Retriever, names: Sequence[str]) -> list[str]:
    """The ids of the prescriptions that bear one of these drug names: a prescription holds its name in its own coding
    or not at all, and then the dispense or the administration that refers to it holds it."""
    found: set[str] = set()
    for name in names:
        own = {"key": "profile", "equals": PROFILES + "mimic-medication-request"}
        for tail, unit, extra in (
            (".resource.authorizingPrescription..reference", "medication_dispense", []),
            (".resource.request..reference", "medication_administration", []),
            (".resource.id", "medication_request", [own]),
        ):
            by_name = {"key": f"{unit}.medicationCodeableConcept.coding.code", "equals": name}
            trees = read_without_absent(built, path(None, tail), [by_name, *extra])
            found |= {
                str(each).removeprefix("MedicationRequest/")
                for tree in trees
                for key in ("reference", "id")
                for each in find_values(tree, key)
            }
    return sorted(found)


def read_drug_names(built: Retriever, arguments: Arguments, condition: str | None) -> list[str]:
    """The drug names of the selected prescriptions, each from the prescription itself or else from the dispense or the
    administration that refers to it (one call for each, since a list of references one of which the document does not
    hold is refused)."""
    trees = read_hits(built, path(condition, ".resource.id"), read_filters(arguments))
    ids = [str(each) for tree in trees for each in find_values(tree, "id")]
    coding = path(None, f".resource.medicationCodeableConcept.coding[?@.system=={quote(NAME_SYSTEM)}].code")
    names: set[str] = set()
    for each in ids:
        for key, value in (("MedicationRequest.id", each), ("reference", f"MedicationRequest/{each}")):
            with answering(built):
                found = read_without_absent(built, coding, [{"key": key, "equals": value}])
            names |= {str(name) for tree in found for name in find_values(tree, "code")}
    return sorted(names)


def read_filters(arguments: Arguments) -> list[dict[str, JsonValue]]:
    held = arguments["filters"]
    assert isinstance(held, list)
    return [each for each in held if isinstance(each, dict)]


def find_linked(built: Retriever, held: list[dict[str, JsonValue]], links_to: str | None = None) -> list[SearchHit]:
    """The units the filters select that link to the unit at a pointer, each with the id it holds."""
    selection: Arguments = {"jsonpath": path(None, ".resource.id"), "filters": held, "links_to": links_to}
    units = built.aggregate(**selection).units
    return built.search(**selection, limit=units) if units else []


def read_chain_ids(built: Retriever, plan: Plan) -> list[str]:
    """The ids of the tests, or of the organisms found in them, that start from a specimen of the plan's types, each step
    by the links the mapping declares: `links_to` gives the units that link to a unit, a test to its specimen and an
    organism to its test."""
    assert plan.specimens is not None

    of_specimen: list[dict[str, JsonValue]] = [{"key": "profile", "equals": PROFILES + "mimic-specimen"}]
    of_test: list[dict[str, JsonValue]] = [{"key": "profile", "equals": PROFILES + MICRO_TEST.profile}]
    specimens = find_linked(
        built, [*of_specimen, {"key": FAMILIES["microbiologyevents"].name_place, "in": list(plan.specimens)}]
    )
    tests = [test for each in specimens for test in find_linked(built, of_test, each.pointer)]
    ends = tests
    if plan.family == MICRO_ORG:
        of_org: list[dict[str, JsonValue]] = [{"key": "profile", "equals": PROFILES + MICRO_ORG.profile}]
        ends = [org for test in tests for org in find_linked(built, of_org, test.pointer)]
    return sorted({str(each) for hit in ends for each in find_values(hit.value, "id")})


def select(built: Retriever, plan: Plan, pick: Pick) -> tuple[Arguments, str | None]:
    """The arguments that select a pick's units, and the visit's condition when it has one, for a call made after it."""
    owner, ids = "", []
    if plan.drugs:
        owner, ids = "MedicationRequest", read_request_ids(built, plan.drugs)
    elif plan.specimens is not None:
        owner, ids = "Observation", read_chain_ids(built, plan)
    if owner and not ids:
        raise Empty
    offsets = read_offsets(built, plan.family) if pick.window else []
    arguments: Arguments = {"filters": filters(plan, pick, offsets, [{"key": f"{owner}.id", "in": ids}] if ids else [])}
    if not pick.visit:
        return arguments, None
    condition = read_scope(built, pick.visit)
    arguments["jsonpath"] = path(condition)
    return arguments, condition


def narrow(arguments: Arguments, *extra: dict[str, JsonValue]) -> Arguments:
    return {**arguments, "filters": [*read_filters(arguments), *extra]}


def rank_percent(units: int, nth: tuple[bool, int]) -> float:
    is_last, skip = nth
    return (units - skip - 0.5 if is_last else skip + 0.5) / units * 100


@dataclass(frozen=True)
class Values:
    """What the values of the selected units come to."""

    count: int
    total: float | None
    mean: float | None
    low: float | None
    high: float | None


def read_values(
    built: Retriever, plan: Plan, arguments: Arguments, condition: str | None, *, is_one_path: bool
) -> Values:
    """The numbers of the selected units, by one call of `aggregate` over the long name of the value (a place the other
    resources' quantities and the bounds of a reference range are not in), or (`is_one_path`) from what a search shows of
    the one path that is the unit's own value, the script adding them up."""
    if is_one_path:
        trees = read_hits(built, path(condition, f".resource.{plan.family.value_path}"), read_filters(arguments))
        found = [float(each) for tree in trees for each in find_values(tree, "value") if isinstance(each, int | float)]
        mean = sum(found) / len(found) if found else None
        return Values(
            len(found), sum(found) if found else None, mean, min(found, default=None), max(found, default=None)
        )
    stats = built.aggregate(**arguments, value=plan.family.value_place, percentiles=[0, 100]).statistics
    if stats is None:
        return Values(0, None, None, None, None)
    edges = {each.percentile: each.value for each in stats.percentiles}
    low, high = edges.get(0), edges.get(100)
    return Values(
        stats.values - stats.not_numbers,
        stats.sum,
        stats.mean,
        float(low) if isinstance(low, int | float) else None,
        float(high) if isinstance(high, int | float) else None,
    )


def narrow_to_value(
    arguments: Arguments, plan: Plan, condition: str | None, edge: float, *, is_one_path: bool
) -> Arguments:
    """The units that hold the value, by the place or (`is_one_path`) by the one path."""
    if not is_one_path:
        return narrow(arguments, {"key": plan.family.value_place, "equals": edge})
    held = f"@.resource.{plan.family.value_path}=={json.dumps(edge)}"
    return {**arguments, "jsonpath": path(f"({condition}) && {held}" if condition else held)}


def read_series_values(groups: Sequence[Group], plan: Plan) -> list[float]:
    """The aggregate the question asks of each group, in the order of the groups' dates: a group with no number has none."""
    values = []
    for group in sorted(groups, key=lambda each: each.key):
        stats = group.statistics
        if stats is None or stats.values == stats.not_numbers:
            continue
        edges = {each.percentile: each.value for each in stats.percentiles}
        found = stats.mean if plan.agg == "AVG" else edges[0] if plan.agg == "MIN" else edges[100]
        if isinstance(found, int | float):
            values.append(float(found))
    return values


def ask_pick(built: Retriever, plan: Plan, pick: Pick, kind: str, *, is_one_path: bool = False) -> object:
    """The plan's answer over one pick, as calls of `aggregate` on the built retriever. A rank is a percentile of a
    count. A filter value that the document does not hold is refused by name, which is read as no unit. `is_one_path`
    makes the same calls but reads the values of one path, where the first ask reads a place."""
    try:
        arguments, condition = select(built, plan, pick)
        with answering(built, is_on=kind in ("exists", "count")):
            units = built.aggregate(**arguments).units
    except Empty:
        return EMPTY.get(kind)
    except SearchRefused as refusal:
        if not is_absent(refusal):
            raise
        return EMPTY.get(kind)
    if kind == "exists":
        return units > 0
    if kind == "count":
        return units
    if kind == "gender":
        with answering(built):
            groups = built.aggregate(**arguments, group="gender").groups
        return groups[0].key if groups else None
    if kind == "series":
        with answering(built):
            groups = built.aggregate(
                **arguments,
                value=plan.family.value_place,
                group=plan.family.time_place,
                group_by=plan.unit,
                percentiles=[0, 100],
            ).groups
        return read_series_values(groups, plan)
    if kind in ("total", "agg", "extreme"):
        with answering(built, is_on=kind != "extreme"):
            values = read_values(built, plan, arguments, condition, is_one_path=is_one_path)
        if not values.count:
            return None
        if kind == "total":
            return float(values.total or 0)
        if kind == "agg":
            return values.mean if plan.agg == "AVG" else values.low if plan.agg == "MIN" else values.high
        edge = values.high if plan.sort == "max" else values.low
        at = narrow_to_value(arguments, plan, condition, edge or 0.0, is_one_path=is_one_path)
        with answering(built):
            times = built.aggregate(
                **at, value=plan.family.time_place, percentiles=[0 if pick.nth and not pick.nth[0] else 100]
            )
        return normalise(times.statistics.percentiles[0].value) if times.statistics else None
    if pick.nth is None or units <= pick.nth[1]:
        return None
    time = plan.family.time_place
    with answering(built, is_on=kind == "time"):
        stats = built.aggregate(**arguments, value=time, percentiles=[rank_percent(units, pick.nth)]).statistics
    assert stats is not None
    ranked = stats.percentiles[0].value
    if kind == "time":
        return normalise(ranked)
    at = narrow(arguments, {"key": time, "equals": ranked})
    if kind == "name":
        if plan.family == FAMILIES["prescriptions"]:
            return read_drug_names(built, at, condition)
        with answering(built):
            groups = built.aggregate(**at, group=plan.family.name_place).groups
        if plan.family == MICRO_ORG:
            return [group.key for group in groups]
        return groups[0].key if groups else None
    with answering(built):
        return read_values(built, plan, at, condition, is_one_path=is_one_path).mean


def read_visits(plan: Plan, pick: Pick) -> str:
    """The extra condition that selects the Encounters of the plan's kind that start in the window (and, for an emergency
    admission, name the source)."""
    parts = []
    if pick.window:
        parts += [
            f"@.resource.period.start >= {quote(pick.window[0])}",
            f"@.resource.period.start < {quote(pick.window[1])}",
        ]
    if plan.admitted_from:
        parts.append(f"@.resource.hospitalization.admitSource.coding[0].code=={quote(plan.admitted_from)}")
    return "".join(f" && {part}" for part in parts)


def ask_visit(built: Retriever, plan: Plan) -> Reply:
    """A question about the hospital or the ICU stay: an Encounter found by a JSONPath on its own `period`, which the
    place `Period.start` cannot name (it is also the start of every location period inside the Encounter). The visits are
    counted by `aggregate`; their times and priority are what a search shows of them, and the script orders them."""
    pick = plan.picks[0]
    extra = read_visits(plan, pick)
    if plan.field in ("count", "exists"):
        condition = f"@.resource.identifier[0].system=={quote(ENCOUNTER_SYSTEM + plan.stay)}{extra}"
        with answering(built):
            units = built.aggregate(jsonpath=path(condition)).units
        return Reply(units if plan.field == "count" else units > 0)
    with answering(built):
        visits = read_stays(built, plan.stay, extra)
    if plan.field == "list":
        return Reply([normalise(read_period(each, "start")) for each in visits])
    key = "end" if plan.field == "end" else "start"
    ordered = sorted(visits, key=lambda each: read_period(each, key))
    if pick.nth is None or len(ordered) <= pick.nth[1]:
        return Reply(None, is_scripted=True)
    chosen = (ordered[::-1] if pick.nth[0] else ordered)[pick.nth[1]]
    if plan.field == "type":
        priority = chosen.get("priority")
        coding = priority["coding"][0] if isinstance(priority, dict) else {}
        return Reply(coding.get("display"), is_scripted=True)
    if plan.field == "length":
        begin, finish = (datetime.fromisoformat(read_period(chosen, name)) for name in ("start", "end"))
        return Reply((finish - begin).total_seconds() / 86400, is_scripted=True)
    return Reply(normalise(read_period(chosen, key)), is_scripted=True)


def ask(built: Retriever, plan: Plan, *, is_one_path: bool = False) -> Reply:
    """The plan as calls on the built retriever; a change or a comparison asks two values, each by the plan's own call,
    and the script subtracts or compares them. A pick in a visit chooses the visit from the visits a search shows."""
    if plan.kind == "visit":
        return ask_visit(built, plan)
    if plan.kind in ("change", "compare"):
        first, second = (ask_pick(built, plan, pick, "value", is_one_path=is_one_path) for pick in plan.picks)
        if not isinstance(first, int | float) or not isinstance(second, int | float):
            return Reply(None, is_scripted=True)
        answer = (
            first - second if plan.kind == "change" else (first > second if plan.operator == ">" else first < second)
        )
        return Reply(answer, is_scripted=True)
    return Reply(
        ask_pick(built, plan, plan.picks[0], plan.kind, is_one_path=is_one_path),
        is_scripted=plan.kind == "series" or any(each.visit for each in plan.picks),
    )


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
    cls: type[Retriever],
    patients: Path,
    work: Path,
    present: Present,
    max_units: int | None = None,
) -> Iterator[Row]:
    """One row for each question; a patient's Bundle is built once, for the questions that reach the product. The
    reason of a question that is not expressed is read before any Bundle is built. A question that reaches the product
    carries its gold, and a wrong or refused answer its group."""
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
        golds = {question.id: gold(resources, plan) for question, plan in planned}
        try:
            built = recording(cls)(bundle(resources, work / f"{patient}.json"), embedder=StubEmbedder(), **limits)
        except (LoadError, DocumentRefused, ValueError) as error:
            for question, plan in planned:
                yield {
                    "id": question.id,
                    "template": question.template,
                    "bucket": "refused",
                    "reason": f"{type(error).__name__}: {str(error)[:120]}",
                    "kind": plan.kind,
                    "group": "refused",
                    "gold": golds[question.id].value,
                }
            continue
        for question, plan in planned:
            expected = golds[question.id]
            built.returned.clear()
            try:
                reply = ask(built, plan)
            except ValueError as error:
                yield {
                    "id": question.id,
                    "template": question.template,
                    "bucket": "wrong",
                    "reason": str(error)[:120],
                    "kind": plan.kind,
                    "group": "refused" if isinstance(error, SearchRefused) else "script error",
                    "gold": expected.value,
                }
                continue
            returned = list(built.returned)
            row: Row = {
                "id": question.id,
                "template": question.template,
                "bucket": "right" if is_answer(question.answer, str(reply.value)) else "wrong",
                "reason": "",
                "kind": plan.kind,
                "is_scripted": reply.is_scripted,
                "gold": expected.value,
                "is_script_gold": is_same(reply.value, expected.value),
                "gold_is_benchmark": agrees(expected.value, question.answer),
            }
            if row["bucket"] == "wrong":
                row["group"] = read_group(reply.value, expected, returned)
            if row["bucket"] == "wrong" and plan.kind in READS_QUANTITIES:
                try:
                    row["is_right_on_one_path"] = is_answer(
                        question.answer, str(ask(built, plan, is_one_path=True).value)
                    )
                except ValueError as error:  # a re-ask the core refuses is not right, and says why
                    row["is_right_on_one_path"] = False
                    row["one_path_error"] = str(error)[:120]
            yield row
        (work / f"{patient}.json").unlink()


def mask_patient(reason: str) -> str:
    return re.sub(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "<patient>", reason)


def summarise(rows: Sequence[Row], questions: Sequence[Question], output: Path, max_units: int | None = None) -> str:
    """The per-question and per-template tables, and the totals as text. A template's reason is the one its
    questions gave most; a template with some of each says both in its counts. `max_units` is the limit the run
    used (None: the product's), stated on the second line."""
    output.mkdir(parents=True, exist_ok=True)
    bucket = {str(row["id"]): row for row in rows}
    template_text = {question.template: question.text for question in questions}
    with (output / "fhir-transfer-per-question.tsv").open("w") as file:
        file.write("id\ttemplate\tbucket\tkind\tgroup\tgold\tis_script_gold\tis_right_on_one_path\treason\n")
        for question in questions:
            row = bucket[question.id]
            is_gold = "-" if "is_script_gold" not in row else int(bool(row["is_script_gold"]))
            one_path = "-" if "is_right_on_one_path" not in row else int(bool(row["is_right_on_one_path"]))
            gold_value = json.dumps(row["gold"]) if "gold" in row else "-"
            file.write(
                f"{question.id}\t{question.template}\t{row['bucket']}\t{row.get('kind') or '-'}\t{row.get('group') or '-'}"
                f"\t{gold_value}\t{is_gold}\t{one_path}\t{mask_patient(str(row['reason'])) or '-'}\n"
            )
    names: Sequence[str] = ("not expressed", "not translated", "refused", "right", "wrong")
    by_template: dict[str, Counter[str]] = defaultdict(Counter)
    reasons: dict[str, Counter[str]] = defaultdict(Counter)
    for question in questions:
        row = bucket[question.id]
        by_template[question.template][str(row["bucket"])] += 1
        if row["bucket"] in ("not expressed", "not translated", "refused"):
            reasons[question.template][mask_patient(str(row["reason"]))[:160]] += 1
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
    lines = [f"questions {len(questions)}", f"max_units {'default' if max_units is None else max_units}"]
    lines += [f"{name} {total[name]}" for name in names]
    kinds = Counter(str(row["reason"]).partition(":")[0] for row in bucket.values() if row["bucket"] == "not expressed")
    lines += [f"not expressed, {kind}: {count}" for kind, count in kinds.most_common()]
    asked = [row for row in bucket.values() if row["bucket"] in ("right", "wrong")]
    gold = [row for row in bucket.values() if "is_script_gold" in row]
    on_gold = sum(bool(row["is_script_gold"]) for row in gold)
    joined = sum(bool(row.get("is_right_on_one_path")) for row in bucket.values())
    again = [row for row in bucket.values() if "is_right_on_one_path" in row]
    refused_again = [row for row in again if "one_path_error" in row]
    right = [row for row in bucket.values() if row["bucket"] == "right"]
    scripted = [row for row in right if row.get("is_scripted")]
    groups = Counter(str(row["group"]) for row in bucket.values() if "group" in row)
    ceiling = total["right"] + total["wrong"] + total["not translated"]
    lines += [f"group {name}: {groups[name]}" for name in GROUPS]
    lines += [
        f"asked with no gold: {sum('gold' not in row for row in asked)} of {len(asked)}",
        f"share expressed (not 'not expressed') {expressed / len(questions):.4f}",
        f"share expressed and answered right, against the benchmark's own answer {total['right'] / len(questions):.4f}",
        f"right of the {len(asked)} asked, against the benchmark's own answer {total['right'] / max(1, len(asked)):.4f}",
        f"ceiling if every not-translated question were right {ceiling / len(questions):.4f}",
        f"wrong answers right when the same call takes one path only {joined} (of {len(again)} asked again, {len(refused_again)} raised)",
        f"right answers that needed the script to order, choose, compare or subtract {len(scripted)} of {len(right)}",
        f"beside it: of the {len(gold)} asked with a gold from the raw resources, the product gives it in {on_gold}",
    ]
    agree = [row for row in bucket.values() if "gold_is_benchmark" in row]
    lines.append(
        f"script gold agrees with the benchmark's own answer in {sum(bool(row['gold_is_benchmark']) for row in agree)} "
        f"of {len(agree)} asked with a gold"
    )
    return "\n".join(lines)


def refuse_lone_class_flag(parser: argparse.ArgumentParser, arguments: argparse.Namespace) -> None:
    """`--mapping` and `--metaschema` name the class together; one alone is the parser's error, not a class that is
    another than the one named."""
    if (arguments.mapping is None) != (arguments.metaschema is None):
        parser.error("--mapping and --metaschema come together")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.fhir_transfer", description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument(
        "--metaschema", type=Path, help="with --mapping, the class codegen would write; else the built-in"
    )
    parser.add_argument("--mapping", type=Path, help="a mapping to test; default: `FHIRR4Retriever`, as shipped")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--shard", default="0/1")
    parser.add_argument(
        "--max-units", type=int, default=None, help="the units limit of every build; default: the product's"
    )
    parser.add_argument("--summarise", action="store_true", help="write the tables from the rows in --output")
    arguments = parser.parse_args()
    refuse_lone_class_flag(parser, arguments)
    if arguments.summarise:
        rows = [
            json.loads(line)
            for path in sorted(arguments.output.glob("rows.*.jsonl"))
            for line in path.read_text().splitlines()
        ]
        print(summarise(rows, read_questions(arguments.questions), arguments.output, arguments.max_units))
        return
    patients = arguments.work / "patients"
    if not patients.exists():
        patients.mkdir(parents=True)
        split_demo(arguments.zip, patients)
    if arguments.mapping is None:
        from jsonrag.known_retrievers import FHIRR4Retriever  # downloads the FHIR schema at first import

        cls: type[Retriever] = FHIRR4Retriever
    else:
        cls = make_class(arguments.metaschema, load_mapping(arguments.mapping))
    index, count = map(int, arguments.shard.split("/"))
    every = read_questions(arguments.questions)
    mine = set(sorted({question.patient for question in every})[index::count])
    questions = [question for question in every if question.patient in mine]
    arguments.output.mkdir(parents=True, exist_ok=True)
    present = read_present(patients)
    with (arguments.output / f"rows.{index}.jsonl").open("a") as out:
        for row in run(questions, cls, patients, arguments.work, present, arguments.max_units):
            out.write(json.dumps(row) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
