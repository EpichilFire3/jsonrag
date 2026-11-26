"""Re-deriving every factual answer from a fresh read of its document, and the record written only when none differs
(.spec/p2-assembly-card.md, Behaviour 14, requirement 12 and 13 as context, Failure 33; ticket #61 criteria 1 and 2).

Each task's answer is read again from its document at the task's pointer, by the task's kind alone, so a recorded answer
that differs in value or in type is a mismatch. record_factual_tasks re-derives the answer of every task of a selection
before it writes: when any differs it raises MismatchError carrying one line per differing task (document and pointer, kind,
recorded and derived answer), and the output is left exactly as it was, an existing record byte-identical and none created.
The corpus is the hand corpus of tests/p2_assembly/conftest.py (factual_corpus), and the tasks are those its selection
makes; a task whose boolean answer is negated is the mismatch.
"""

import json
from dataclasses import replace

import pytest

from p2_assembly.factual_tasks import MismatchError, list_mismatches, main, record_factual_tasks, rederive

EXISTING_RECORD = b'{"seed": 20261109, "eligible": {"0": 1}, "tasks": ["an existing record"]}\n'
WITHHELD = "recorded answer withheld"


def typed(value):
    """A value with its type name, so a comparison tells True from 1 and 1 from 1.0."""
    return type(value).__name__, value


def negate_boolean_answers(selection, how_many):
    """The selection cut to the first how_many boolean tasks with their answers negated and the first two other tasks as
    generated."""
    booleans = [task for task in selection.tasks if type(task.answer) is bool]
    others = [task for task in selection.tasks if task not in booleans[:how_many]][:2]
    negated = [replace(task, answer=not task.answer) for task in booleans[:how_many]]
    return replace(selection, tasks=[*negated, *others])


@pytest.fixture(scope="module")
def first_boolean_task(factual_selection):
    """The first selected task whose answer is a boolean, as generated."""
    return next(task for task in factual_selection.tasks if type(task.answer) is bool)


def test_generated_answers_have_no_mismatch(factual_corpus, factual_selection):
    assert list_mismatches(factual_corpus, factual_selection.tasks) == []


def test_a_task_with_its_boolean_answer_flipped_is_one_mismatch(factual_corpus, first_boolean_task):
    flipped = replace(first_boolean_task, answer=not first_boolean_task.answer)
    assert len(list_mismatches(factual_corpus, [flipped])) == 1


def test_a_boolean_answer_recorded_as_an_integer_is_one_mismatch(factual_corpus, first_boolean_task):
    as_integer = replace(first_boolean_task, answer=int(first_boolean_task.answer))
    assert len(list_mismatches(factual_corpus, [as_integer])) == 1


def test_rederive_reads_every_answer_from_its_document_with_the_recorded_answer_withheld(
    factual_selection, factual_documents
):
    assert [
        (task.operation, task.kind, task.physical)
        for task in factual_selection.tasks
        if typed(rederive(factual_documents[task.doc].document, replace(task, answer=WITHHELD))) != typed(task.answer)
    ] == []


def test_record_leaves_an_existing_record_byte_identical_when_an_answer_differs(
    factual_corpus, factual_selection, tmp_path
):
    output = tmp_path / "factual_tasks.json"
    output.write_bytes(EXISTING_RECORD)
    with pytest.raises(MismatchError):
        record_factual_tasks(factual_corpus, negate_boolean_answers(factual_selection, 1), output)
    assert output.read_bytes() == EXISTING_RECORD


def test_record_creates_no_record_when_an_answer_differs(factual_corpus, factual_selection, tmp_path):
    output = tmp_path / "factual_tasks.json"
    with pytest.raises(MismatchError):
        record_factual_tasks(factual_corpus, negate_boolean_answers(factual_selection, 1), output)
    assert output.exists() is False


def test_record_names_one_mismatch_per_differing_task(factual_corpus, factual_selection, tmp_path):
    with pytest.raises(MismatchError) as raised:
        record_factual_tasks(
            factual_corpus, negate_boolean_answers(factual_selection, 2), tmp_path / "factual_tasks.json"
        )
    assert len(raised.value.mismatches) == 2


def test_record_mismatch_names_the_task_document_pointer_and_kind(
    factual_corpus, factual_selection, first_boolean_task, tmp_path
):
    with pytest.raises(MismatchError) as raised:
        record_factual_tasks(
            factual_corpus, negate_boolean_answers(factual_selection, 1), tmp_path / "factual_tasks.json"
        )
    line = raised.value.mismatches[0]
    named = (
        first_boolean_task.doc in line,
        first_boolean_task.physical in line or first_boolean_task.logical in line,
        first_boolean_task.kind in line,
    )
    assert named == (True, True, True)


def test_record_writes_the_selection_when_every_answer_is_derived_again(factual_corpus, factual_selection, tmp_path):
    output = tmp_path / "factual_tasks.json"
    record_factual_tasks(factual_corpus, factual_selection, output)
    assert json.loads(output.read_text(encoding="utf-8"))["seed"] == factual_selection.seed


def test_main_prints_the_mismatches_writes_nothing_and_exits_1(
    factual_corpus, factual_selection, first_boolean_task, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        "p2_assembly.factual_tasks.select_factual_tasks",
        lambda _corpus: negate_boolean_answers(factual_selection, 1),
    )
    output = tmp_path / "factual_tasks.json"
    with pytest.raises(SystemExit) as exited:
        main(factual_corpus, output)
    assert (exited.value.code, first_boolean_task.doc in capsys.readouterr().out, output.exists()) == (1, True, False)
