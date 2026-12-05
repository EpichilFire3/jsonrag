"""Each question of the scripted FHIR test is in one group, and the units limit of the run decides which patients are
refused.

The harness is the shared one of tests/eval/fhir_harness.py and the `run_questions` fixture of tests/eval/conftest.py:
nothing is FHIR data, and the one patient has three invented observations, two of them heart rates, so the patient's
document has three units. The three questions are one that counts the heart rates, one about a care unit, whose record
(a Location) no patient's document holds, and one the script does not translate. A drug's name is in the patient's
document, so a drug question is no case of a record that is not there. Every connection is refused.
"""

import pytest
from fhir_harness import ask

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
