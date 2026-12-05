"""The sample of the agent run: 300 questions in proportion to their templates, in an order fixed from a seed before the
run, written as ids and read back unchanged so the order never moves after a paid call.

Each template gets its share of the count; the floors are taken first and the largest remainders take the leftover. The
shares below are worked by hand from the template sizes. Question texts carry a marker so the sample file can be read for
any text it should not hold. read_sample takes no count: it always draws 300.

Both runs of the paired sample rank with `ranking="lexical"`, so they differ only in the epic's other changes.
"""

from collections import Counter

import pytest

from jsonrag_eval.agent_run import Question, sample_questions
from jsonrag_eval.fhir_agent import RANKING, read_sample

TEXT_MARKER = "TEXT-MARKER"
SEED = 20261204


def build_questions(sizes):
    """Questions of each template, as many as its size: ids like A-000, texts holding the marker."""
    return [
        Question(id=f"{template}-{index:03d}", template=template, text=f"{TEXT_MARKER} {template} question {index}")
        for template, size in sizes.items()
        for index in range(size)
    ]


def count_templates(sample):
    return dict(Counter(question.template for question in sample))


@pytest.mark.parametrize(
    ("sizes", "count", "expected"),
    [
        # Shares 1.5, 0.9, 0.6: floors 1, 0, 0; the two leftovers go to B (0.9) and C (0.6).
        pytest.param({"A": 5, "B": 3, "C": 2}, 3, {"A": 1, "B": 1, "C": 1}, id="leftovers-to-the-largest-remainders"),
        # Shares 2.0, 1.2, 0.8: floors 2, 1, 0; the one leftover goes to C (0.8), not to the largest template.
        pytest.param({"A": 5, "B": 3, "C": 2}, 4, {"A": 2, "B": 1, "C": 1}, id="leftover-to-a-small-template"),
        # Shares 1.8, 0.9, 0.3: floors 1, 0, 0; the leftovers go to B (0.9) and A (0.8); C gets none.
        pytest.param({"A": 6, "B": 3, "C": 1}, 3, {"A": 2, "B": 1}, id="smallest-remainder-gets-none"),
        pytest.param({"A": 5, "B": 3, "C": 2}, 10, {"A": 5, "B": 3, "C": 2}, id="every-question"),
    ],
)
def test_each_template_gets_its_share_with_the_largest_remainders_taking_the_leftover(sizes, count, expected):
    sample = sample_questions(build_questions(sizes), count, SEED)
    assert count_templates(sample) == expected


def test_sample_holds_count_distinct_questions_of_the_ones_given():
    questions = build_questions({"A": 5, "B": 3, "C": 2})
    ids = [question.id for question in sample_questions(questions, 4, SEED)]
    assert (len(ids), len(set(ids)), set(ids) <= {question.id for question in questions}) == (4, 4, True)


def test_same_seed_gives_the_same_sample_in_the_same_order():
    questions = build_questions({"A": 5, "B": 3, "C": 2})
    first = sample_questions(questions, 6, SEED)
    second = sample_questions(questions, 6, SEED)
    assert [question.id for question in second] == [question.id for question in first]


# 400 questions over four templates: shares of 300 are exactly 150, 75, 45 and 30.
CORPUS_SIZES = {"A": 200, "B": 100, "C": 60, "D": 40}


def test_sample_drawn_for_a_missing_file_is_300_questions_in_proportion_to_templates(tmp_path):
    sample = read_sample(tmp_path / "sample.txt", build_questions(CORPUS_SIZES), SEED)
    assert count_templates(sample) == {"A": 150, "B": 75, "C": 45, "D": 30}


def test_written_sample_is_read_back_in_its_order_whatever_the_seed(tmp_path):
    questions = build_questions(CORPUS_SIZES)
    path = tmp_path / "sample.txt"
    written = read_sample(path, questions, SEED)
    read_back = read_sample(path, questions, 7)
    assert [question.id for question in read_back] == [question.id for question in written]


def test_sample_file_holds_the_ids_and_no_question_text(tmp_path):
    path = tmp_path / "sample.txt"
    sample = read_sample(path, build_questions(CORPUS_SIZES), SEED)
    text = path.read_text(encoding="utf-8")
    assert (TEXT_MARKER in text, all(question.id in text for question in sample)) == (False, True)


def test_agent_run_ranks_lexically():
    assert RANKING == "lexical"
