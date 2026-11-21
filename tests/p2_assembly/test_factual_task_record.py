"""The factual record is written only when every re-derived answer matches (.spec/p2-assembly-card.md, Addendum 5,
requirement 62; Behaviour 15).

When any re-derived factual answer differs from its recorded one, the generator writes no record, names each
mismatch and exits with an error. Given a generated task whose answer no longer matches its document, when the
generator ends, then the existing record is unchanged and the mismatch is named.

record_factual_tasks re-derives every task of the selection it is given from a fresh read of its document and
writes the selection only when no answer differs; otherwise it raises MismatchError, whose mismatches hold one line
per differing task naming its document and pointer and its kind, and leaves the output exactly as it was. The tests
hand it real tasks of the real selection with boolean answers negated, which is a generated task whose answer no
longer matches its document: the negated tasks and two others left as generated, not all 150, which would only
re-read every document, as the re-derivation of the whole selection is tested in test_factual_answer_rederivation.py.
Each document is served from the copy the session already loaded from the corpus.
"""

from dataclasses import replace

import pytest

from p2_assembly import factual_tasks
from p2_assembly.factual_tasks import MismatchError, record_factual_tasks

pytestmark = [pytest.mark.slow, pytest.mark.usefixtures("loaded_documents_served")]

EXISTING_RECORD = b'{"seed": 20261109, "eligible": {"0": 1}, "tasks": ["an existing record"]}\n'


def negate_boolean_answers(selection, how_many):
    """The selection cut to the first how_many boolean tasks with their answers negated and the first two other
    tasks as generated."""
    booleans = [task for task in selection.tasks if type(task.answer) is bool]
    others = [task for task in selection.tasks if task not in booleans[:how_many]][:2]
    negated = [replace(task, answer=not task.answer) for task in booleans[:how_many]]
    return replace(selection, tasks=[*negated, *others])


@pytest.fixture(scope="module")
def loaded_documents_served(factual_documents):
    """record_factual_tasks reads each document through the session's loaded copy of it, falling back to the file."""
    read_file = factual_tasks.load
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            factual_tasks,
            "load",
            lambda root, name: factual_documents[name].source if name in factual_documents else read_file(root, name),
        )
        yield


@pytest.fixture(scope="module")
def first_boolean_task(factual_selection):
    """The first selected task whose answer is a boolean, as generated."""
    return next(task for task in factual_selection.tasks if type(task.answer) is bool)


@pytest.fixture(scope="module")
def one_answer_negated(factual_selection):
    """The selection with one boolean answer negated."""
    return negate_boolean_answers(factual_selection, 1)


@pytest.fixture(scope="module")
def two_answers_negated(factual_selection):
    """The selection with two boolean answers negated."""
    return negate_boolean_answers(factual_selection, 2)


def test_record_leaves_an_existing_record_byte_identical_when_an_answer_differs(
    corpus_root, one_answer_negated, tmp_path
):
    output = tmp_path / "factual_tasks.json"
    output.write_bytes(EXISTING_RECORD)
    with pytest.raises(MismatchError):
        record_factual_tasks(corpus_root, one_answer_negated, output)
    assert output.read_bytes() == EXISTING_RECORD


def test_record_creates_no_record_when_an_answer_differs(corpus_root, one_answer_negated, tmp_path):
    output = tmp_path / "factual_tasks.json"
    with pytest.raises(MismatchError):
        record_factual_tasks(corpus_root, one_answer_negated, output)
    assert output.exists() is False


def test_record_names_one_mismatch_per_differing_task(corpus_root, two_answers_negated, tmp_path):
    with pytest.raises(MismatchError) as raised:
        record_factual_tasks(corpus_root, two_answers_negated, tmp_path / "factual_tasks.json")
    assert len(raised.value.mismatches) == 2


def test_record_mismatch_names_the_task_document_pointer_and_kind(
    corpus_root, one_answer_negated, first_boolean_task, tmp_path
):
    with pytest.raises(MismatchError) as raised:
        record_factual_tasks(corpus_root, one_answer_negated, tmp_path / "factual_tasks.json")
    line = raised.value.mismatches[0]
    named = (
        first_boolean_task.doc in line,
        first_boolean_task.physical in line or first_boolean_task.logical in line,
        first_boolean_task.kind in line,
    )
    assert named == (True, True, True)
