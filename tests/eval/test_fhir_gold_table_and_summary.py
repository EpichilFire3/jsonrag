"""The scripted FHIR test writes, for every asked question, its gold and the group of a wrong answer to the per-question
table, and its summary states the count of each group: `run`, then `summarise`.

Spec fhir-transfer, Behaviour 1: every asked question carries a gold value; a wrong answer is a benchmark mismatch, a
script error or a product error; an answer the core refused is its own group, refused. The summary holds one line
`group <name>: <count>` per group and a line `asked with no gold: <count> of <asked>`; the table is
fhir-transfer-per-question.tsv.

Nothing here is FHIR data. The harness is the one of tests/eval/test_fhir_question_groups.py: a metaschema declaring the
few definitions the script's calls name, a mapping with a resource as its only unit, and one patient with three invented
observations, two of them heart rates, so the patient's document has three units. The one question counts the heart
rates: the gold is 2. Every connection is refused.
"""

import csv
import json
import re

import pytest

from jsonrag.mapping import Mapping
from jsonrag_eval.fhir_transfer import PROFILES, Present, Question, run, summarise
from jsonrag_eval.scripted_questions import make_class

STRING = {"type": "string"}
PATIENT = "p1"

METASCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "resourceType": {"const": "Bundle"},
        "entry": {"type": "array", "items": {"$ref": "#/$defs/Bundle_Entry"}},
    },
    "$defs": {
        "Bundle_Entry": {"type": "object", "properties": {"resource": {"$ref": "#/$defs/Observation"}}},
        "Observation": {
            "type": "object",
            "properties": {
                "resourceType": STRING,
                "id": STRING,
                "meta": {"$ref": "#/$defs/Meta"},
                "code": {"$ref": "#/$defs/CodeableConcept"},
                "subject": {"$ref": "#/$defs/Reference"},
                "effectiveDateTime": STRING,
                "valueQuantity": {"$ref": "#/$defs/Quantity"},
            },
        },
        "Meta": {"type": "object", "properties": {"profile": {"type": "array", "items": STRING}}},
        "CodeableConcept": {
            "type": "object",
            "properties": {"coding": {"type": "array", "items": {"$ref": "#/$defs/Coding"}}},
        },
        "Coding": {"type": "object", "properties": {"system": STRING, "code": STRING, "display": STRING}},
        "Reference": {"type": "object", "properties": {"reference": STRING}},
        "Quantity": {"type": "object", "properties": {"value": {"type": "number"}, "unit": STRING}},
    },
}

MAPPING = {
    "schema_version": "0.1.0",
    "unit_types": {"resource": {"path": "$.entry[*].resource", "display_name": [{"kind": "values", "path": "$.id"}]}},
    "primary_unit_type": "resource",
    "views": {"short": [{"kind": "display_name"}]},
    "document_card": {"fields": [{"kind": "count", "label": "Resources", "unit_type": "resource"}]},
    "render_header": [{"kind": "display_name"}],
    "stub_line": [{"kind": "display_name"}],
    "name_map_keys": [],
    "filter_keys": [],
    "text_keys": [],
    "tools": {"find": "find_resources", "get": "get_resource", "filters": {}},
}


def observe(number, code, display, value):
    return {
        "resourceType": "Observation",
        "id": f"o{number}",
        "meta": {"profile": [f"{PROFILES}mimic-observation-chartevents"]},
        "code": {"coding": [{"system": "https://codes.example", "code": code, "display": display}]},
        "subject": {"reference": f"Patient/{PATIENT}"},
        "effectiveDateTime": f"2150-03-0{number}T08:00:00-05:00",
        "valueQuantity": {"value": value, "unit": "1/min"},
    }


OBSERVATIONS = [
    observe(1, "c1", "Heart Rate", 71),
    observe(2, "c2", "Respiratory Rate", 16),
    observe(3, "c1", "Heart Rate", 84),
]


def count_heart_rates(answer):
    """The question that counts the heart rates, with the benchmark's answer given."""
    return Question(
        id="count",
        template="T-count",
        patient=PATIENT,
        table="chartevents",
        text="Count the number of times that patient {patient_id} had a {vital_name} measurement",
        labels=("Heart Rate",),
        route=None,
        compare=None,
        picks=(),
        agg=None,
        sort=None,
        operator=None,
        admitted_from=None,
        answer=answer,
    )


RIGHT = count_heart_rates("[[2]]")
BENCHMARK_DIFFERS = count_heart_rates("[[3]]")
GROUP_LINE = re.compile(r"group (benchmark mismatch|script error|product error|refused): \d+")


@pytest.fixture
def run_and_summarise(tmp_path, no_hosted_endpoint):
    """Run the questions over the one patient and summarise the rows: the summary text and the per-question table's
    rows by question id."""
    metaschema = tmp_path / "records.schema.json"
    metaschema.write_text(json.dumps(METASCHEMA), encoding="utf-8")
    mapping = Mapping.model_validate(MAPPING)
    patients = tmp_path / "patients"
    patients.mkdir()
    lines = "".join(json.dumps(observation) + "\n" for observation in OBSERVATIONS)
    (patients / f"{PATIENT}.ndjson").write_text(lines, encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    output = tmp_path / "output"
    output.mkdir()
    present = Present(types=frozenset({"Observation"}), open_visit=frozenset())

    def ask_all(questions, **options):
        rows = list(run(questions, make_class(metaschema, mapping), patients, work, present, **options))
        summary = summarise(rows, questions, output)
        with (output / "fhir-transfer-per-question.tsv").open(newline="", encoding="utf-8") as table:
            written = {row["id"]: row for row in csv.DictReader(table, delimiter="\t")}
        return summary, written

    return ask_all


def test_per_question_table_carries_the_gold_of_an_asked_question(run_and_summarise):
    _, table = run_and_summarise([RIGHT])
    assert table["count"]["gold"] == "2"


def test_summary_counts_no_asked_question_without_a_gold(run_and_summarise):
    summary, _ = run_and_summarise([RIGHT])
    assert "asked with no gold: 0 of 1" in [line.strip() for line in summary.splitlines()]


def test_wrong_answer_names_its_group_in_the_per_question_table(run_and_summarise):
    _, table = run_and_summarise([BENCHMARK_DIFFERS])
    assert table["count"]["group"] == "benchmark mismatch"


def test_refused_answer_is_in_the_refused_group_in_the_per_question_table(run_and_summarise):
    _, table = run_and_summarise([RIGHT], max_units=2)
    assert table["count"]["group"] == "refused"


def test_refused_answer_carries_the_refusal_reason_in_the_per_question_table(run_and_summarise):
    _, table = run_and_summarise([RIGHT], max_units=2)
    assert table["count"]["reason"].strip() != ""


@pytest.mark.parametrize(
    ("question", "max_units", "lines"),
    [
        pytest.param(
            BENCHMARK_DIFFERS,
            None,
            [
                "group benchmark mismatch: 1",
                "group product error: 0",
                "group refused: 0",
                "group script error: 0",
            ],
            id="benchmark-mismatch-run",
        ),
        pytest.param(
            RIGHT,
            2,
            [
                "group benchmark mismatch: 0",
                "group product error: 0",
                "group refused: 1",
                "group script error: 0",
            ],
            id="refused-run",
        ),
    ],
)
def test_summary_states_the_count_of_each_group(run_and_summarise, question, max_units, lines):
    summary, _ = run_and_summarise([question], max_units=max_units)
    stated = sorted(line.strip() for line in summary.splitlines() if GROUP_LINE.fullmatch(line.strip()))
    assert stated == lines
