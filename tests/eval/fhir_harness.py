"""The one harness of the scripted FHIR test's run tests, shared by tests/eval/conftest.py and the test files that build
questions for `run`.

Nothing here is FHIR data: the metaschema declares the few definitions the script's calls name, the mapping is written by
hand with one unit type, `observation`, the name the script's `Family.unit` gives an observation (as the shipped fhir_r4
mapping does), so that the long names the script's calls ask by, such as `observation.code.coding.display`, are places
of this mapping. The one patient has three invented observations, two of them heart rates. So the patient's document
has three units.
"""

from jsonrag_eval.fhir_transfer import PROFILES, Question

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
    "unit_types": {
        "observation": {"path": "$.entry[*].resource", "display_name": [{"kind": "values", "path": "$.id"}]}
    },
    "primary_unit_type": "observation",
    "views": {"short": [{"kind": "display_name"}]},
    "document_card": {"fields": [{"kind": "count", "label": "Resources", "unit_type": "observation"}]},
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
    """A question about the one patient with no route, comparison, pick, function, order or source, and the benchmark's
    answer given."""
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
