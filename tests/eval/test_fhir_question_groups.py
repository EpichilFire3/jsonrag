"""Each question of the scripted FHIR test is in one group, and the units limit of the run decides which patients are
refused.

Nothing here is FHIR data: the metaschema declares the few definitions the script's calls name, the mapping is written by
hand with a resource as its only unit, and the one patient has three invented observations, two of them heart rates. So the
patient's document has three units. The three questions are one that counts the heart rates, one about a care unit, whose
record (a Location) no patient's document holds, and one the script does not translate. A drug's name is in the patient's
document, so a drug question is no case of a record that is not there. Every connection is refused.
"""

import json

import pytest

from jsonrag.mapping import Mapping
from jsonrag_eval.fhir_transfer import PROFILES, NotScripted, Present, Question, classify, run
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


def ask(identifier, table, text, labels, answer):
    return Question(
        id=identifier,
        template=f"T-{identifier}",
        patient=PATIENT,
        table=table,
        text=text,
        labels=labels,
        route=None,
        compare=None,
        picks=(),
        agg=None,
        sort=None,
        operator=None,
        admitted_from=None,
        answer=answer,
    )


COUNT = ask(
    "count",
    "chartevents",
    "Count the number of times that patient {patient_id} had a {vital_name} measurement",
    ("Heart Rate",),
    "[[2]]",
)
CAREUNIT = ask(
    "careunit",
    "transfers",
    "What was the name of the [time_filter_exact1] careunit of patient {patient_id}",
    (),
    "[['micu']]",
)
ORGANISM = ask(
    "organism",
    "microbiologyevents",
    "What was the [time_filter_exact1] organism found in the microbiology test of patient {patient_id}",
    (),
    "[['yeast']]",
)


@pytest.fixture
def run_questions(tmp_path, no_hosted_endpoint):
    """The rows of a run over the one patient, by the id of their question."""
    metaschema = tmp_path / "records.schema.json"
    metaschema.write_text(json.dumps(METASCHEMA), encoding="utf-8")
    mapping = Mapping.model_validate(MAPPING)
    patients = tmp_path / "patients"
    patients.mkdir()
    lines = "".join(json.dumps(observation) + "\n" for observation in OBSERVATIONS)
    (patients / f"{PATIENT}.ndjson").write_text(lines, encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    present = Present(types=frozenset({"Observation"}), open_visit=frozenset())

    def ask_all(questions, **options):
        rows = list(run(questions, make_class(metaschema, mapping), patients, work, present, **options))
        return {row["id"]: row for row in rows}

    return ask_all


def test_each_question_is_in_the_group_its_case_calls_for(run_questions):
    rows = run_questions([COUNT, CAREUNIT, ORGANISM])
    assert {identifier: row["bucket"] for identifier, row in rows.items()} == {
        "count": "right",
        "careunit": "not expressed",
        "organism": "not translated",
    }


@pytest.mark.parametrize(
    ("max_units", "bucket"),
    [
        pytest.param(2, "refused", id="document-over-the-limit"),
        pytest.param(3, "right", id="limit-raised-to-the-document"),
    ],
)
def test_units_limit_of_the_run_decides_whether_a_patient_is_refused(run_questions, max_units, bucket):
    assert run_questions([COUNT], max_units=max_units)["count"]["bucket"] == bucket


def test_question_that_is_not_expressed_stays_so_for_a_refused_patient(run_questions):
    rows = run_questions([COUNT, CAREUNIT], max_units=2)
    assert (rows["count"]["bucket"], rows["careunit"]["bucket"]) == ("refused", "not expressed")


def test_not_expressed_question_names_the_record_that_is_not_in_the_document(run_questions):
    assert "location" in run_questions([CAREUNIT])["careunit"]["reason"].lower()


def test_question_over_a_table_with_no_plan_is_not_translated_rather_than_an_error():
    present = Present(frozenset({"Location"}), frozenset({PATIENT}))
    question = ask("moves", "transfers", "When did patient {patient_id} last move to a ward?", (), "2130-01-01")

    with pytest.raises(NotScripted, match="transfers table"):
        classify(question, present)
