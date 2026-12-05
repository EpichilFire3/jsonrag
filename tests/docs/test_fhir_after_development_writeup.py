"""The write-up of the FHIR results, docs/research/generalization/fhir-after-development.md: results after development on
FHIR with no pass mark, the scripted test's share and group counts before and after, the `max_units` of each run, and
the agent run after against its baseline, 100 against 100 and on the questions both runs answered.

Ticket #165 (FHIR-09) and spec fhir-transfer, Behaviours 32 and 33. The write-up is free to choose its words. What is
read is markers, in any case: the label "after development", the names of the groups and of `max_units`, the scripted
test and the agent run, the baseline, and numbers beside them. A group's count before and after is a line naming the
group with two numbers on it (a table row, or a sentence). The figures themselves are measured by the recorded runs and
are not read.
"""

import re
from pathlib import Path

import pytest

WRITEUP = Path(__file__).resolve().parents[2] / "docs" / "research" / "generalization" / "fhir-after-development.md"

# A number of the text: not the digits of a name like FHIR-01 or of a longer word.
NUMBER = re.compile(r"(?<![\w.-])\d[\d,]*(?:\.\d+)?(?!\w)")
PERCENT = re.compile(r"\d+(?:\.\d+)?\s*%")
WHOLE_100 = re.compile(r"(?<![\d.,])100(?![\d,]|\.\d)")


def lines():
    return WRITEUP.read_text(encoding="utf-8").splitlines()


def paragraphs():
    return re.split(r"\n\s*\n", WRITEUP.read_text(encoding="utf-8"))


def paragraphs_naming(*words):
    return [
        paragraph
        for paragraph in paragraphs()
        if all(re.search(word, paragraph, re.IGNORECASE) for word in words) and NUMBER.search(paragraph)
    ]


def test_writeup_labels_its_fhir_results_as_after_development():
    assert re.search(r"after\s+development", WRITEUP.read_text(encoding="utf-8"), re.IGNORECASE)


def test_writeup_gives_fhir_no_pass_verdict():
    verdicts = [
        line
        for line in lines()
        if re.search(r"\bfhir\b", line, re.IGNORECASE)
        and (re.search(r"\b(passes|passed)\b", line, re.IGNORECASE) or re.search(r"\b(PASS|FAIL)\b", line))
    ]
    assert verdicts == []


def test_writeup_states_the_max_units_of_the_scripted_rerun():
    assert paragraphs_naming(r"max[_-]units", r"\bscripted\b") != [], (
        "no paragraph names max_units and the scripted test with a number"
    )


def test_writeup_states_the_raised_max_units_of_the_agent_runs():
    assert paragraphs_naming(r"max[_-]units", r"\bagent\b") != [], (
        "no paragraph names max_units and the agent run with a number"
    )


@pytest.mark.parametrize(
    "group",
    [
        pytest.param("benchmark mismatch", id="benchmark-mismatch"),
        pytest.param("script error", id="script-error"),
        pytest.param("product error", id="product-error"),
        pytest.param("refused", id="refused"),
        pytest.param("not expressed", id="not-expressed"),
        pytest.param("not translated", id="not-translated"),
    ],
)
def test_writeup_gives_the_count_of_a_group_before_and_after(group):
    naming = re.compile(r"\b" + group.replace(" ", r"\s+") + r"s?\b", re.IGNORECASE)
    stating = [line for line in lines() if naming.search(line) and len(NUMBER.findall(line)) >= 2]
    assert stating != [], f"no line names {group} with a count before and a count after"


def test_writeup_gives_the_scripted_share_before_and_after():
    stating = [line for line in lines() if len(PERCENT.findall(line)) >= 2]
    assert stating != [], "no line gives two shares"


def test_writeup_compares_the_agent_runs_100_against_100():
    stating = [line for line in lines() if len(WHOLE_100.findall(line)) >= 2]
    assert stating != [], "no line gives 100 questions for each run"


def test_writeup_states_how_many_questions_both_runs_answered():
    assert paragraphs_naming(r"\bboth\b", r"\banswer") != [], (
        "no paragraph states with a number the questions both runs answered"
    )


def test_writeup_compares_the_agent_run_after_with_its_baseline():
    assert paragraphs_naming(r"\bbaseline\b", r"\bagent\b") != [], (
        "no paragraph gives the agent run against its baseline with a number"
    )
