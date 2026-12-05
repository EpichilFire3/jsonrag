"""The scripted FHIR test expresses its questions with the epic's new features, by a rule for each kind of question:
a group by calendar month goes through aggregate's grouping, a date window through a `range` filter on the datetime
place, a value is read at its long name, which starts with the record type the question is about, and the organism and
test questions follow the links from a specimen of a type.

Ticket #165 (FHIR-09), as amended 2026-12-06: "a group by calendar day, month or year goes through aggregate's day,
month or year grouping; a date window goes through a `range` filter on a datetime place; a short name whose values carry
more than one long name is asked with the long name of the record type the question is about (on FHIR,
`Observation.valueQuantity.value` rather than `Quantity.value`); the organism-and-result chain through the test and the
specimen follows the `"<Type>/<id>"` links". The seams are `ask`, `read_values` and `read_chain_ids` of
jsonrag_eval.fhir_transfer over the shipped `FHIRR4Retriever`, the class the scripted test runs with by default. An
answer of `ask` is read by `is_answer`, the one rule the scripted test grades every answer by.

Nothing here is real data. Every Bundle is a few invented resources of one patient. Every connection is refused, and
the build uses the script's own stub embedder.
"""

import json

import pytest

from jsonrag.known_retrievers import FHIRR4Retriever
from jsonrag_eval.fhir_transfer import (
    FAMILIES,
    MICRO_ORG,
    MICRO_TEST,
    PROFILES,
    Pick,
    Plan,
    StubEmbedder,
    ask,
    is_answer,
    read_chain_ids,
    read_values,
    select,
)

PATIENT = "p1"

HEART_RATE = {
    "resourceType": "Observation",
    "id": "o1",
    "meta": {"profile": [f"{PROFILES}mimic-observation-chartevents"]},
    "status": "final",
    "code": {"coding": [{"system": "https://codes.example", "code": "c1", "display": "Heart Rate"}]},
    "subject": {"reference": f"Patient/{PATIENT}"},
    "effectiveDateTime": "2150-03-01T08:00:00-05:00",
    "valueQuantity": {"value": 71, "unit": "1/min"},
    "referenceRange": [{"low": {"value": 60, "unit": "1/min"}, "high": {"value": 100, "unit": "1/min"}}],
}

BUNDLE = {
    "resourceType": "Bundle",
    "id": "ranges",
    "type": "collection",
    "entry": [{"fullUrl": "urn:uuid:3c6e1f27-8a4b-4d19-b5e2-9f0a7c3d2e81", "resource": HEART_RATE}],
}


def collection(*resources):
    """A Bundle of the resources, each entry with its own fullUrl."""
    return {
        "resourceType": "Bundle",
        "id": "features",
        "type": "collection",
        "entry": [
            {"fullUrl": f"urn:uuid:5d2a9c40-1b7e-4f63-9a08-{index:012d}", "resource": resource}
            for index, resource in enumerate(resources, start=1)
        ],
    }


def heart_rate(identifier, value, when):
    """A chartevents heart rate of the patient."""
    return {
        "resourceType": "Observation",
        "id": identifier,
        "meta": {"profile": [f"{PROFILES}mimic-observation-chartevents"]},
        "status": "final",
        "code": {"coding": [{"system": "https://codes.example", "code": "c1", "display": "Heart Rate"}]},
        "subject": {"reference": f"Patient/{PATIENT}"},
        "effectiveDateTime": when,
        "valueQuantity": {"value": value, "unit": "1/min"},
    }


def specimen(identifier, kind):
    """A microbiology specimen of a type, its code and its display the same text."""
    return {
        "resourceType": "Specimen",
        "id": identifier,
        "meta": {"profile": [f"{PROFILES}mimic-specimen"]},
        "subject": {"reference": f"Patient/{PATIENT}"},
        "type": {"coding": [{"system": "https://codes.example/specimen-type", "code": kind, "display": kind}]},
        "collection": {"collectedDateTime": "2150-03-01T06:00:00-05:00"},
    }


def microbiology_test(identifier, specimen_id):
    """A microbiology test that names its specimen by a `"Specimen/<id>"` link."""
    return {
        "resourceType": "Observation",
        "id": identifier,
        "meta": {"profile": [f"{PROFILES}mimic-observation-micro-test"]},
        "status": "final",
        "code": {"coding": [{"system": "https://codes.example/micro-test", "code": "m1", "display": "Culture"}]},
        "subject": {"reference": f"Patient/{PATIENT}"},
        "specimen": {"reference": f"Specimen/{specimen_id}"},
        "effectiveDateTime": "2150-03-01T07:00:00-05:00",
    }


def organism_of(identifier, test_id, name):
    """An organism found in a test, which it derives from by an `"Observation/<id>"` link."""
    return {
        "resourceType": "Observation",
        "id": identifier,
        "meta": {"profile": [f"{PROFILES}mimic-observation-micro-org"]},
        "status": "final",
        "code": {"coding": [{"system": "https://codes.example/organism", "code": name, "display": name}]},
        "subject": {"reference": f"Patient/{PATIENT}"},
        "derivedFrom": [{"reference": f"Observation/{test_id}"}],
        "effectiveDateTime": "2150-03-02T07:00:00-05:00",
    }


def blank():
    return Pick(nth=None, window=None, visit=None)


def plan(kind, family, picks, labels=(), **extra):
    return Plan(
        kind=kind,
        family=family,
        labels=labels,
        route=None,
        compare=None,
        picks=picks,
        stay="",
        **extra,
    )


@pytest.fixture
def build(no_hosted_endpoint):
    """The shipped FHIR class over a Bundle of the given resources."""

    def make(*resources):
        return FHIRR4Retriever(json.dumps(collection(*resources)), embedder=StubEmbedder())

    return make


@pytest.fixture
def heart_rate_with_range(no_hosted_endpoint):
    """The shipped FHIR class over the Bundle of one heart rate with a reference range."""
    return FHIRR4Retriever(json.dumps(BUNDLE), embedder=StubEmbedder())


def test_value_of_a_question_is_read_at_the_long_name_of_its_record_type(heart_rate_with_range):
    plan = Plan(
        kind="agg",
        family=FAMILIES["chartevents"],
        labels=("Heart Rate",),
        route=None,
        compare=None,
        picks=(Pick(nth=None, window=None, visit=None),),
        agg="AVG",
        sort=None,
        operator=None,
        drugs=(),
        stay="",
        field="",
        admitted_from=None,
    )
    arguments, condition = select(heart_rate_with_range, plan, plan.picks[0])
    values = read_values(heart_rate_with_range, plan, arguments, condition, is_one_path=False)
    # 71 is the Observation's value; the reference range's 60 and 100 are other values of the short name.
    assert values.total == pytest.approx(71)


def test_group_by_calendar_month_question_is_answered_with_one_value_per_month(build):
    # One heart rate in March 2150 (71) and one in April 2150 (84): by month the answer holds 71 and 84. Not grouped, the
    # mean of both is 77.5 and neither 71 nor 84 is the answer; not expressed, ask raises.
    built = build(
        heart_rate("o1", 71, "2150-03-01T08:00:00-05:00"),
        heart_rate("o2", 84, "2150-04-02T08:00:00-05:00"),
    )
    question = plan(
        "series", FAMILIES["chartevents"], (blank(),), labels=("Heart Rate",), agg="AVG", unit="month"
    )
    reply = ask(built, question)
    assert is_answer("[[71] [84]]", str(reply.value)) is True


def test_date_window_question_counts_only_the_values_inside_the_window(build):
    # The window runs from 1 March to 3 March 2150. The heart rate of 1 March is inside it; that of 5 March is two days
    # past its end. In the window the count is 1; the window ignored, it is 2; the window read as a text prefix of the
    # times, it is 0.
    built = build(
        heart_rate("o1", 71, "2150-03-01T08:00:00-05:00"),
        heart_rate("o2", 84, "2150-03-05T08:00:00-05:00"),
    )
    window = Pick(nth=None, window=("2150-03-01T00:00:00", "2150-03-03T00:00:00"), visit=None)
    question = plan("count", FAMILIES["chartevents"], (window,), labels=("Heart Rate",))
    reply = ask(built, question)
    assert is_answer("[[1]]", str(reply.value)) is True


@pytest.mark.parametrize(
    ("family", "ids"),
    [
        pytest.param(MICRO_TEST, ["t1"], id="tests-of-the-specimen-type"),
        pytest.param(MICRO_ORG, ["g1"], id="organisms-found-in-those-tests"),
    ],
)
def test_specimen_chain_question_follows_the_links_from_a_specimen_of_its_type(build, family, ids):
    # Two specimens, a blood culture (s1) and a urine (s2); a test of each (t1 names s1, t2 names s2); an organism found
    # in each test (g1 derives from t1, g2 from t2). Only the chain that starts at the blood culture is selected.
    built = build(
        specimen("s1", "Blood Culture"),
        specimen("s2", "Urine"),
        microbiology_test("t1", "s1"),
        microbiology_test("t2", "s2"),
        organism_of("g1", "t1", "Staphylococcus aureus"),
        organism_of("g2", "t2", "Escherichia coli"),
    )
    question = plan("name", family, (blank(),), specimens=("Blood Culture",))
    assert sorted(read_chain_ids(built, question)) == ids
