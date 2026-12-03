"""The caller passes the fixes they approve to the constructor, which applies those and no others, records each
application as a diagnostic, and refuses with whatever failures are left; a bad fix raises FixRefused naming it
(generalization spec, behaviour 16 and 17, failure 37).

A fix is always one a refusal proposed, so its kind is the product's own; the test that needs a kind outside the list
copies a proposed fix as a mapping with another kind, so the constructor is what refuses it.
"""

import json

import pytest
from failing_books import NOISY_STEPS, QUIET_STEPS, VALID_BOOK, fill_pantry, read_applications, write_book

from jsonrag.failures import FixRefused
from jsonrag.validation import DocumentRefused

PANTRY_TYPE = ("/pantry/0/type",)


def propose_fixes(book_class, document):
    """Every fix the refusal of a document proposes, keyed by the first-20 pointers of its failure."""
    with pytest.raises(DocumentRefused) as refusal:
        book_class(document)
    return {tuple(failure.pointers): failure.fix for failure in refusal.value.failures}


def write_file(path, document):
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_approved_fix_omits_only_the_approved_value_at_its_place(book_class):
    # The label holds the same value where it is allowed.
    text = json.dumps(write_book(label="default", pantry=fill_pantry(2)))
    fixes = list(propose_fixes(book_class, text).values())
    retriever = book_class(text, fixes=fixes)
    assert retriever.document == write_book(label="default", pantry=[{"name": "item-0"}, {"name": "item-1"}])


def test_approved_fixes_inside_the_chosen_form_of_a_oneof_omit_exactly_the_failing_values(book_class):
    # The note at allowed levels keeps its volume and heat; the timer is untouched.
    text = json.dumps(write_book(steps=NOISY_STEPS))
    fixes = list(propose_fixes(book_class, text).values())
    retriever = book_class(text, fixes=fixes)
    assert retriever.document == write_book(steps=QUIET_STEPS)


def test_each_application_is_a_diagnostic_with_its_pointer_and_original_value(book_class):
    text = json.dumps(write_book(pantry=fill_pantry(2)))
    fixes = list(propose_fixes(book_class, text).values())
    retriever = book_class(text, fixes=fixes)
    assert read_applications(retriever) == [("/pantry/0/type", "default"), ("/pantry/1/type", "default")]


def test_document_built_again_without_its_fixes_is_refused(book_class):
    text = json.dumps(write_book(pantry=fill_pantry(2)))
    book_class(text, fixes=list(propose_fixes(book_class, text).values()))
    with pytest.raises(DocumentRefused) as refusal:
        book_class(text)
    assert [tuple(failure.pointers) for failure in refusal.value.failures] == [("/pantry/0/type", "/pantry/1/type")]


def test_other_document_with_the_same_failure_is_refused(book_class, tmp_path):
    document = write_book(pantry=fill_pantry(1))
    first = write_file(tmp_path / "first.json", document)
    second = write_file(tmp_path / "second.json", document)
    book_class(first, fixes=list(propose_fixes(book_class, first).values()))
    with pytest.raises(DocumentRefused) as refusal:
        book_class(second)
    assert [tuple(failure.pointers) for failure in refusal.value.failures] == [PANTRY_TYPE]


def test_same_value_failing_at_another_place_is_still_refused(book_class):
    # "default" is no format either; only the pantry's fix is approved.
    text = json.dumps(write_book(format="default", pantry=fill_pantry(1)))
    fix = propose_fixes(book_class, text)[PANTRY_TYPE]
    with pytest.raises(DocumentRefused) as refusal:
        book_class(text, fixes=[fix])
    assert [tuple(failure.pointers) for failure in refusal.value.failures] == [("/format",)]


def test_failures_left_after_the_approved_fixes_are_refused_with_those(book_class):
    text = json.dumps(write_book(tags=["quick", {"label": "slow"}], pantry=fill_pantry(1)))
    fix = propose_fixes(book_class, text)[PANTRY_TYPE]
    with pytest.raises(DocumentRefused) as refusal:
        book_class(text, fixes=[fix])
    assert [tuple(failure.pointers) for failure in refusal.value.failures] == [("/tags/1",)]


def test_fix_that_matches_nothing_is_refused_naming_it(book_class):
    fix = propose_fixes(book_class, json.dumps(write_book(pantry=fill_pantry(1))))[PANTRY_TYPE]
    with pytest.raises(FixRefused, match=r"type"):
        book_class(json.dumps(VALID_BOOK), fixes=[fix])


def test_fix_of_another_document_is_refused_naming_it(book_class, tmp_path):
    document = write_book(pantry=fill_pantry(1))
    first = write_file(tmp_path / "first.json", document)
    second = write_file(tmp_path / "second.json", document)
    fix = propose_fixes(book_class, first)[PANTRY_TYPE]
    with pytest.raises(FixRefused, match=r"type"):
        book_class(second, fixes=[fix])


def test_fix_not_of_the_products_list_is_refused_naming_it(book_class):
    text = json.dumps(write_book(pantry=fill_pantry(1)))
    proposed = propose_fixes(book_class, text)[PANTRY_TYPE]
    foreign = {
        "kind": "replace the value",
        "document": proposed.document,
        "place": proposed.place,
        "key": proposed.key,
        "value": proposed.value,
        "description": proposed.description,
    }
    with pytest.raises(FixRefused, match=r"type"):
        book_class(text, fixes=[foreign])


def test_fixes_passed_with_strict_are_refused_naming_the_fix(book_class):
    text = json.dumps(write_book(pantry=fill_pantry(1)))
    fix = propose_fixes(book_class, text)[PANTRY_TYPE]
    with pytest.raises(FixRefused, match=r"type"):
        book_class(text, strict=True, fixes=[fix])
