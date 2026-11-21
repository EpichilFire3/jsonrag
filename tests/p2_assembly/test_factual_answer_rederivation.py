"""Each factual answer re-derived from its source document by pointer (.spec/p2-assembly-card.md, Behaviour 15,
Done when; ticket #61 criterion 3).

Every factual answer matches the value re-derived from its source document, and is re-derived before the run.
rederive reads a task's answer from the document at the task's pointer by the task's kind alone, so it is asked
with the recorded answer withheld and must still give the recorded answer. list_mismatches names each task whose
re-derived answer, from a fresh read of its document, differs from the recorded one in value or in type; a JSON
true and a JSON 1 are different answers after parsing (requirement 21), so a boolean answer recorded as the
integer of the same truth value is a mismatch.

The corpus is read-only data, read for real; the selection and the loaded specifications are shared through
tests/p2_assembly/conftest.py. Values are compared with their type, so True and 1 never pass for each other. The two
tests that re-derive all 150 tasks through list_mismatches are served the documents the session already loaded from
the same corpus files, instead of each reading every document again; the one-task tests still read their document
from the file.
"""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from p2_assembly import factual_tasks
from p2_assembly.factual_tasks import FactualTask, list_mismatches, rederive

pytestmark = pytest.mark.slow

CHECKOUT = Path(__file__).resolve().parents[2]
COMMITTED_RECORD = CHECKOUT / "experiments" / "phase_2" / "P2-assembly" / "factual_tasks.json"
WITHHELD = "recorded answer withheld"


def typed(value):
    """A value with its type name, so a comparison tells True from 1 and 1 from 1.0."""
    return type(value).__name__, value


@pytest.fixture(scope="module")
def loaded_documents_served(factual_documents):
    """list_mismatches reads each document through the session's loaded copy of it, falling back to the file."""
    read_file = factual_tasks.load
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            factual_tasks,
            "load",
            lambda root, name: factual_documents[name].source if name in factual_documents else read_file(root, name),
        )
        yield


@pytest.fixture(scope="module")
def boolean_task(factual_selection):
    """The first selected task whose answer is a boolean."""
    return next(task for task in factual_selection.tasks if type(task.answer) is bool)


@pytest.mark.usefixtures("loaded_documents_served")
def test_generated_answers_have_no_mismatch(corpus_root, factual_selection):
    assert list_mismatches(corpus_root, factual_selection.tasks) == []


def test_a_task_with_its_boolean_answer_flipped_is_one_mismatch(corpus_root, boolean_task):
    flipped = replace(boolean_task, answer=not boolean_task.answer)
    assert len(list_mismatches(corpus_root, [flipped])) == 1


def test_a_boolean_answer_recorded_as_an_integer_is_one_mismatch(corpus_root, boolean_task):
    as_integer = replace(boolean_task, answer=int(boolean_task.answer))
    assert len(list_mismatches(corpus_root, [as_integer])) == 1


def test_rederive_reads_every_answer_from_its_document_with_the_recorded_answer_withheld(
    factual_selection, factual_documents
):
    assert [
        (task.operation, task.kind, task.physical)
        for task in factual_selection.tasks
        if typed(rederive(factual_documents[task.doc].document, replace(task, answer=WITHHELD))) != typed(task.answer)
    ] == []


@pytest.mark.usefixtures("loaded_documents_served")
def test_committed_record_answers_have_no_mismatch(corpus_root):
    committed = json.loads(COMMITTED_RECORD.read_text(encoding="utf-8"))
    assert list_mismatches(corpus_root, [FactualTask(**row) for row in committed["tasks"]]) == []
