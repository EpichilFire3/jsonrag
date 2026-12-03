"""Where a place allows several forms told apart by a constant, a value is validated against the form its constant
names, and the verdict is the one the full check gives (generalization spec, behaviour 18).

A step is a timer or a note, told apart by `kind`; each form requires its constant. The expected verdicts are those of
a full JSON Schema check of the step's oneOf, worked out by hand.
"""

import json

import pytest
from failing_books import bind_book_class, write_book

from jsonrag.validation import DocumentRefused


@pytest.fixture
def book_class(project, import_file):
    """The class codegen writes for the failing-book metaschema."""
    return bind_book_class(project, import_file)


@pytest.mark.parametrize(
    "step",
    [
        pytest.param({"kind": "timer", "minutes": 5}, id="timer"),
        pytest.param({"kind": "note", "text": "Stir."}, id="note"),
        # The timer form fails on its constant, so exactly one form holds.
        pytest.param({"kind": "note", "text": "Stir.", "minutes": 5}, id="note-with-a-key-of-the-other-form"),
    ],
)
def test_value_valid_under_the_form_its_constant_names_is_built(book_class, step):
    document = write_book(steps=[step])
    retriever = book_class(json.dumps(document))
    assert retriever.document == document


@pytest.mark.parametrize(
    "step",
    [
        # A valid note's fields under the timer's constant: the timer lacks minutes, the note fails its constant.
        pytest.param({"kind": "timer", "text": "Stir."}, id="form-of-the-other-constant"),
        pytest.param({"kind": "pause", "minutes": 5}, id="constant-of-no-form"),
        pytest.param({"minutes": 5}, id="no-constant"),
        # A list converts to no integer.
        pytest.param({"kind": "timer", "minutes": [5]}, id="broken-field"),
    ],
)
def test_value_the_full_check_refuses_is_refused(book_class, step):
    with pytest.raises(DocumentRefused) as refusal:
        book_class(json.dumps(write_book(steps=[step])))
    # At least one pointer, and every pointer at the step or inside it.
    within_step = {pointer.startswith("/steps/0") for failure in refusal.value.failures for pointer in failure.pointers}
    assert within_step == {True}
