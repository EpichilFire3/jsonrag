"""Only the calls that give the answer decide script error or product error.

The user's ruling (Option B): "record which call gives the answer; only that call's values decide script error vs
product error." A recording class (`recording`) adds to its instance's `returned` the values of every `aggregate` and
`search` call made while `answering` is on for that instance; a call made outside it, the kind that only finds a visit,
a drug or a value to look the answer up by, adds nothing, and neither does a call made under `answering(built,
is_on=False)`.

The built retriever is the class `make_class` writes for the harness metaschema and mapping of fhir_harness.py, over
the one patient's three observations as a Bundle, with the script's own stub embedder. A count over every unit is 3;
a count over the first unit alone is 1. No FHIR data is read.
"""

import json

import pytest
from fhir_harness import MAPPING, METASCHEMA, OBSERVATIONS

from jsonrag.mapping import Mapping
from jsonrag_eval.fhir_transfer import StubEmbedder, answering, recording
from jsonrag_eval.scripted_questions import make_class

FIRST_UNIT = "$.entry[0].resource"


@pytest.fixture
def recorded(tmp_path, no_hosted_endpoint):
    """An instance of the recording class over the one patient's Bundle of three observations."""
    metaschema = tmp_path / "records.schema.json"
    metaschema.write_text(json.dumps(METASCHEMA), encoding="utf-8")
    cls = recording(make_class(metaschema, Mapping.model_validate(MAPPING)))
    document = {"resourceType": "Bundle", "entry": [{"resource": observation} for observation in OBSERVATIONS]}
    return cls(json.dumps(document), embedder=StubEmbedder())


def test_only_the_call_made_while_answering_adds_its_values_to_returned(recorded):
    outside = recorded.aggregate()
    with answering(recorded):
        inside = recorded.aggregate(jsonpath=FIRST_UNIT)
    assert (outside.units, inside.units) == (3, 1)
    assert (3 in recorded.returned, 1 in recorded.returned) == (False, True)


def test_call_made_while_answering_is_off_adds_nothing_to_returned(recorded):
    with answering(recorded, is_on=False):
        inside = recorded.aggregate(jsonpath=FIRST_UNIT)
    assert inside.units == 1
    assert 1 not in recorded.returned
