"""The scripted FHIR test computes its own answer (its gold) by plain code over a patient's resources, for every kind of
question it asks: `gold(resources, plan)`.

Spec fhir-transfer, Behaviour 1: the gold covers change, compare, aggregate, extreme, prescription and visit questions,
including picks scoped to a visit. A change takes the value of each pick and subtracts the second from the first, and
rests on its two values; a compare holds the first pick's value against the second's (">" or "<"), a bool. An aggregate
is AVG, MIN or MAX over the selected values; an extreme is the time ("max" or "min") of the unit holding the highest or
lowest value, an ISO time read to the minute, T or space. Nothing here is FHIR data: one invented patient has four chartevents observations (three heart
rates, 71 then 90 in the first hospital stay and 84 in the second, and one respiratory rate), two prescriptions
(Furosemide, then Insulin), two hospital stays (admission types URGENT, then EW EMER.) and one ICU stay inside the
first. The resources are listed out of time order, so a first or a last read by document order is wrong.

A prescription's gold name is the list `drug_names` gives, read from the coding of the NAME_SYSTEM code system, not
from the first display. A visit question's gold is what its field (VISIT_FORMS) asks of the stays of its kind; a length
of stay is in days, as the benchmark's SQL subtracts julian days. An emergency-room visit is a hospital stay whose
hospitalization.admitSource.coding[0].code is the plan's admitted_from ("EMERGENCY ROOM"). A pick naming a drug the document does not hold is
Empty.
"""

import pytest

from jsonrag_eval.fhir_transfer import (
    ENCOUNTER_SYSTEM,
    FAMILIES,
    NAME_SYSTEM,
    NTH,
    PROFILES,
    Empty,
    Pick,
    Plan,
    gold,
    pick,
)

PATIENT = "p1"


def observe(identifier, code, display, value, when, encounter):
    return {
        "resourceType": "Observation",
        "id": identifier,
        "meta": {"profile": [f"{PROFILES}mimic-observation-chartevents"]},
        "code": {"coding": [{"system": "https://codes.example", "code": code, "display": display}]},
        "subject": {"reference": f"Patient/{PATIENT}"},
        "encounter": {"reference": f"Encounter/{encounter}"},
        "effectiveDateTime": when,
        "valueQuantity": {"value": value, "unit": "1/min"},
    }


def prescribe(identifier, name, when):
    return {
        "resourceType": "MedicationRequest",
        "id": identifier,
        "meta": {"profile": [f"{PROFILES}mimic-medication-request"]},
        "subject": {"reference": f"Patient/{PATIENT}"},
        "authoredOn": when,
        "medicationCodeableConcept": {"coding": [{"system": NAME_SYSTEM, "code": name, "display": name}]},
        "dosageInstruction": [{"doseAndRate": [{"doseQuantity": {"value": 20, "unit": "mg"}}]}],
    }


def hospital_stay(identifier, start, end, admission_type, admit_source=None):
    stay = {
        "resourceType": "Encounter",
        "id": identifier,
        "meta": {"profile": [f"{PROFILES}mimic-encounter"]},
        "identifier": [{"system": f"{ENCOUNTER_SYSTEM}hosp", "value": identifier}],
        "status": "finished",
        "priority": {
            "coding": [
                {"system": "https://codes.example/admission-type", "code": admission_type, "display": admission_type}
            ]
        },
        "subject": {"reference": f"Patient/{PATIENT}"},
        "period": {"start": start, "end": end},
    }
    if admit_source is not None:
        stay["hospitalization"] = admitted(admit_source)
    return stay


def admitted(source):
    """Where a stay's patient came from, at the FHIR path hospitalization.admitSource.coding[0].code."""
    return {
        "admitSource": {"coding": [{"system": "https://codes.example/admit-source", "code": source, "display": source}]}
    }


ICU_STAY = {
    "resourceType": "Encounter",
    "id": "e3",
    "identifier": [{"system": f"{ENCOUNTER_SYSTEM}icu", "value": "e3"}],
    "status": "finished",
    "subject": {"reference": f"Patient/{PATIENT}"},
    "partOf": {"reference": "Encounter/e1"},
    "period": {"start": "2150-03-01T10:00:00-05:00", "end": "2150-03-02T06:00:00-05:00"},
}

RESOURCES = [
    observe("o4", "c1", "Heart Rate", 84, "2150-03-05T08:00:00-05:00", "e2"),
    prescribe("m2", "Insulin", "2150-03-02T09:00:00-05:00"),
    hospital_stay("e2", "2150-03-05T07:00:00-05:00", "2150-03-07T12:00:00-05:00", "EW EMER."),
    observe("o1", "c1", "Heart Rate", 71, "2150-03-01T08:00:00-05:00", "e1"),
    ICU_STAY,
    observe("o2", "c2", "Respiratory Rate", 16, "2150-03-01T09:00:00-05:00", "e1"),
    prescribe("m1", "Furosemide", "2150-03-01T09:00:00-05:00"),
    hospital_stay("e1", "2150-03-01T07:00:00-05:00", "2150-03-02T12:00:00-05:00", "URGENT"),
    observe("o3", "c1", "Heart Rate", 90, "2150-03-02T08:00:00-05:00", "e1"),
]


def plan(
    kind,
    table,
    *,
    labels=(),
    picks=(),
    stay="",
    field="",
    agg=None,
    sort=None,
    operator=None,
    drugs=(),
    admitted_from=None,
):
    return Plan(
        kind=kind,
        family=FAMILIES[table],
        labels=labels,
        route=None,
        compare=None,
        picks=picks,
        agg=agg,
        sort=sort,
        operator=operator,
        drugs=drugs,
        stay=stay,
        field=field,
        admitted_from=admitted_from,
    )


def nth(which):
    return Pick(nth=NTH[which], window=None, visit=None)


def blank():
    return Pick(nth=None, window=None, visit=None)


HEART_RATE = ("Heart Rate",)
LAST_MINUS_FIRST = plan("change", "chartevents", labels=HEART_RATE, picks=(nth("last"), nth("first")))


@pytest.mark.parametrize(
    ("question", "value"),
    [
        pytest.param(LAST_MINUS_FIRST, 13, id="change-last-minus-first"),
        pytest.param(
            plan("change", "chartevents", labels=HEART_RATE, picks=(nth("first"), nth("last"))),
            -13,
            id="change-first-minus-last",
        ),
        pytest.param(
            plan("visit", "patients", picks=(Pick(nth=None, window=None, visit=None),), stay="hosp", field="count"),
            2,
            id="visit-count-of-hospital-stays",
        ),
        pytest.param(
            plan(
                "count",
                "chartevents",
                labels=HEART_RATE,
                picks=(Pick(nth=None, window=None, visit=("hosp", "first")),),
            ),
            2,
            id="count-in-first-hospital-visit",
        ),
        pytest.param(
            plan("count", "chartevents", labels=("Glucose",), picks=(blank(),)),
            0,
            id="count-of-a-label-no-resource-holds",
        ),
    ],
)
def test_numeric_gold_of_a_kind_is_the_value_its_resources_give(question, value):
    assert gold(RESOURCES, question).value == pytest.approx(value)


def test_prescription_name_gold_is_the_drug_first_prescribed():
    question = plan("name", "prescriptions", picks=(nth("first"),))
    assert gold(RESOURCES, question).value == ["Furosemide"]


LASIX_REQUEST = {
    "resourceType": "MedicationRequest",
    "id": "m9",
    "meta": {"profile": [f"{PROFILES}mimic-medication-request"]},
    "subject": {"reference": f"Patient/{PATIENT}"},
    "authoredOn": "2150-03-01T09:00:00-05:00",
    "medicationCodeableConcept": {
        "coding": [
            {"system": "https://codes.example/ndc", "code": "0054-8299", "display": "Lasix 20 mg tablet"},
            {"system": NAME_SYSTEM, "code": "Furosemide", "display": "Furosemide"},
        ]
    },
    "dosageInstruction": [{"doseAndRate": [{"doseQuantity": {"value": 20, "unit": "mg"}}]}],
}


def test_prescription_name_gold_is_the_name_its_name_system_coding_holds():
    question = plan("name", "prescriptions", picks=(nth("first"),))
    assert gold([LASIX_REQUEST], question).value == ["Furosemide"]


def test_count_gold_of_a_pick_naming_a_drug_counts_only_its_prescriptions():
    question = plan("count", "prescriptions", picks=(blank(),), drugs=("Insulin",))
    assert gold(RESOURCES, question).value == pytest.approx(1)


def test_pick_naming_a_drug_the_document_does_not_hold_is_empty():
    question = plan("count", "prescriptions", picks=(blank(),), drugs=("Heparin",))
    with pytest.raises(Empty):
        pick(RESOURCES, question, blank())


def minute(time):
    """An ISO time read to the minute, T or space."""
    return str(time)[:16].replace(" ", "T")


def visit(stay, field, which=None):
    """A question about the hospital or the ICU stay, with no window and, for a field of one visit, which visit."""
    chosen = Pick(nth=NTH[which] if which else None, window=None, visit=None)
    return plan("visit", "patients", picks=(chosen,), stay=stay, field=field)


def test_visit_count_gold_of_icu_stays():
    assert gold(RESOURCES, visit("icu", "count")).value == pytest.approx(1)


def test_visit_exists_gold_of_a_hospital_admission_is_yes():
    assert gold(RESOURCES, visit("hosp", "exists")).value == 1


EMERGENCY_ROOM = "EMERGENCY ROOM"
REFERRED = hospital_stay("e1", "2150-03-01T07:00:00-05:00", "2150-03-02T12:00:00-05:00", "URGENT", "PHYSICIAN REFERRAL")
ICU_FROM_EMERGENCY_ROOM = {**ICU_STAY, "hospitalization": admitted(EMERGENCY_ROOM)}


@pytest.mark.parametrize(
    ("resources", "been"),
    [
        pytest.param(
            [
                REFERRED,
                hospital_stay(
                    "e2", "2150-03-05T07:00:00-05:00", "2150-03-07T12:00:00-05:00", "EW EMER.", EMERGENCY_ROOM
                ),
            ],
            1,
            id="a-hospital-stay-admitted-from-the-emergency-room",
        ),
        pytest.param(
            [
                REFERRED,
                hospital_stay(
                    "e2", "2150-03-05T07:00:00-05:00", "2150-03-07T12:00:00-05:00", "EW EMER.", "TRANSFER FROM HOSPITAL"
                ),
            ],
            0,
            id="hospital-stays-admitted-from-elsewhere",
        ),
        pytest.param(
            [REFERRED, ICU_FROM_EMERGENCY_ROOM],
            0,
            id="only-an-icu-stay-names-the-emergency-room",
        ),
    ],
)
def test_visit_exists_gold_of_an_emergency_room_visit_reads_the_admit_source(resources, been):
    question = plan(
        "visit",
        "patients",
        picks=(blank(),),
        stay="hosp",
        field="exists",
        admitted_from=EMERGENCY_ROOM,
    )
    assert gold(resources, question).value == been


def test_visit_list_gold_is_every_hospital_admission_time():
    assert sorted(minute(time) for time in gold(RESOURCES, visit("hosp", "list")).value) == [
        "2150-03-01T07:00",
        "2150-03-05T07:00",
    ]


@pytest.mark.parametrize(
    ("question", "time"),
    [
        pytest.param(visit("hosp", "start", "first"), "2150-03-01T07:00", id="first-hospital-admission-time"),
        pytest.param(visit("hosp", "end", "last"), "2150-03-07T12:00", id="last-hospital-discharge-time"),
    ],
)
def test_visit_time_gold_is_the_time_of_the_chosen_stay(question, time):
    assert minute(gold(RESOURCES, question).value) == time


def test_visit_type_gold_is_the_admission_type_of_the_first_stay():
    assert gold(RESOURCES, visit("hosp", "type", "first")).value == "URGENT"


@pytest.mark.parametrize(
    ("question", "days"),
    [
        pytest.param(visit("hosp", "length", "first"), 29 / 24, id="length-of-first-hospital-stay"),
        pytest.param(visit("icu", "length", "first"), 20 / 24, id="length-of-first-icu-stay"),
    ],
)
def test_visit_length_gold_is_the_days_between_admission_and_discharge(question, days):
    assert gold(RESOURCES, question).value == pytest.approx(days, abs=1e-2)


def test_change_gold_rests_on_both_values():
    assert sorted(gold(RESOURCES, LAST_MINUS_FIRST).inputs) == [71, 84]


@pytest.mark.parametrize(
    ("function", "value"),
    [
        pytest.param("AVG", 81.67, id="avg-of-the-heart-rates"),
        pytest.param("MIN", 71, id="min-of-the-heart-rates"),
        pytest.param("MAX", 90, id="max-of-the-heart-rates"),
    ],
)
def test_aggregate_gold_is_the_function_over_the_values_of_the_label(function, value):
    question = plan("agg", "chartevents", labels=HEART_RATE, picks=(blank(),), agg=function)
    assert gold(RESOURCES, question).value == pytest.approx(value, abs=1e-2)


@pytest.mark.parametrize(
    ("direction", "minute"),
    [
        pytest.param("max", "2150-03-02T08:00", id="time-of-the-highest-heart-rate"),
        pytest.param("min", "2150-03-01T08:00", id="time-of-the-lowest-heart-rate"),
    ],
)
def test_extreme_gold_is_the_time_of_the_highest_or_lowest_value(direction, minute):
    question = plan("extreme", "chartevents", labels=HEART_RATE, picks=(blank(),), sort=direction)
    assert gold(RESOURCES, question).value[:16].replace(" ", "T") == minute


@pytest.mark.parametrize(
    ("operator", "holds"),
    [
        pytest.param(">", True, id="last-greater-than-first"),
        pytest.param("<", False, id="last-less-than-first"),
    ],
)
def test_compare_gold_is_the_first_picks_value_against_the_second(operator, holds):
    question = plan("compare", "chartevents", labels=HEART_RATE, picks=(nth("last"), nth("first")), operator=operator)
    assert gold(RESOURCES, question).value is holds
