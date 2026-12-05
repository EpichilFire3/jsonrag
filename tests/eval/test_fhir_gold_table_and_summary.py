"""The scripted FHIR test writes, for every asked question, its gold and the group of a wrong answer to the per-question
table, and its summary states the count of each group: `run`, then `summarise`.

Spec fhir-transfer, Behaviour 1: every asked question carries a gold value; a wrong answer is a benchmark mismatch, a
script error or a product error; an answer the core refused is its own group, refused. The summary holds one line
`group <name>: <count>` per group and a line `asked with no gold: <count> of <asked>`; the table is
fhir-transfer-per-question.tsv.

Nothing here is FHIR data. The harness is the shared one of tests/eval/fhir_harness.py and the `run_and_summarise`
fixture of tests/eval/conftest.py: one patient with three invented observations, two of them heart rates, so the
patient's document has three units. The one question counts the heart rates: the gold is 2. Every connection is refused.
"""

import re

import pytest
from fhir_harness import ask


def count_heart_rates(answer):
    """The question that counts the heart rates, with the benchmark's answer given."""
    return ask(
        "count",
        "chartevents",
        "Count the number of times that patient {patient_id} had a {vital_name} measurement",
        ("Heart Rate",),
        answer,
    )


RIGHT = count_heart_rates("[[2]]")
BENCHMARK_DIFFERS = count_heart_rates("[[3]]")
GROUP_LINE = re.compile(r"group (benchmark mismatch|script error|product error|refused): \d+")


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
