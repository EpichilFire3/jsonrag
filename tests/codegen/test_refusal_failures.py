"""A document that breaks its metaschema is refused with every failure, grouped by place, value and message, each with
its count, its first 20 pointers, the value as written, what the metaschema allows and one proposed fix or none
(generalization spec, behaviour 15 and 16).

The class is the one codegen writes for the recipe-book metaschema in failing_books.py; the pantry's 27 items of type
`default` stand in for the Postman collection's 27 variables.
"""

import json

import pytest
from failing_books import ALLOWED_TYPES, FIRST_20, NOISY_STEPS, fill_pantry, list_mappings, write_book

from jsonrag.validation import DocumentRefused


def refuse(book_class, document):
    """The refusal of a document given as JSON text."""
    with pytest.raises(DocumentRefused) as refusal:
        book_class(json.dumps(document))
    return refusal.value


def test_failure_at_one_place_with_one_value_is_listed_once(book_class):
    refusal = refuse(book_class, write_book(pantry=fill_pantry(27)))
    assert len(refusal.failures) == 1


@pytest.mark.parametrize(
    ("occurrences", "count"),
    [
        pytest.param(1, 1, id="one"),
        pytest.param(21, 21, id="limit-plus-one"),
        pytest.param(27, 27, id="twenty-seven"),
    ],
)
def test_failure_counts_every_occurrence(book_class, occurrences, count):
    refusal = refuse(book_class, write_book(pantry=fill_pantry(occurrences)))
    assert [failure.count for failure in refusal.failures] == [count]


@pytest.mark.parametrize(
    ("occurrences", "pointers"),
    [
        pytest.param(1, ("/pantry/0/type",), id="one"),
        pytest.param(20, FIRST_20, id="limit"),
        pytest.param(21, FIRST_20, id="limit-plus-one"),
        pytest.param(27, FIRST_20, id="twenty-seven"),
    ],
)
def test_failure_holds_the_first_20_pointers(book_class, occurrences, pointers):
    refusal = refuse(book_class, write_book(pantry=fill_pantry(occurrences)))
    assert [tuple(failure.pointers) for failure in refusal.failures] == [pointers]


def test_failure_quotes_the_value_as_written_and_what_the_metaschema_allows(book_class):
    (failure,) = refuse(book_class, write_book(pantry=fill_pantry(27))).failures
    assert (failure.value, sorted(failure.allowed)) == ("default", sorted(ALLOWED_TYPES))


def test_optional_key_failure_proposes_omitting_that_key(book_class):
    (failure,) = refuse(book_class, write_book(pantry=fill_pantry(27))).failures
    assert (failure.fix.key, failure.fix.value) == ("type", "default")


def test_optional_key_fix_is_described_in_the_tickets_words(book_class):
    (failure,) = refuse(book_class, write_book(pantry=fill_pantry(27))).failures
    assert failure.fix.description == "omit the optional key `type`"


def test_failures_at_one_place_with_different_values_are_listed_apart(book_class):
    pantry = [*fill_pantry(2), {"name": "salt", "type": "text"}]
    refusal = refuse(book_class, write_book(pantry=pantry))
    assert sorted((failure.value, failure.count) for failure in refusal.failures) == [("default", 2), ("text", 1)]


def test_failures_inside_the_chosen_form_of_a_oneof_are_listed_once_per_place_with_every_occurrence(book_class):
    # Each step is a timer or a note; the three loud notes break the note form at volume and at heat.
    refusal = refuse(book_class, write_book(steps=NOISY_STEPS))
    listed = sorted(
        (tuple(failure.pointers), failure.count, failure.value, failure.fix.key, failure.fix.value)
        for failure in refusal.failures
    )
    assert listed == [
        (("/steps/0/heat", "/steps/3/heat", "/steps/4/heat"), 3, "medium", "heat", "medium"),
        (("/steps/0/volume", "/steps/3/volume", "/steps/4/volume"), 3, "medium", "volume", "medium"),
    ]


def test_refusal_converts_to_json_with_its_failures(book_class):
    refusal = refuse(book_class, write_book(pantry=fill_pantry(27)))
    records = [mapping for mapping in list_mappings(json.loads(refusal.to_json())) if "count" in mapping]
    assert [(record["count"], record["value"]) for record in records] == [(27, "default")]


@pytest.mark.parametrize(
    ("changes", "pointers", "value"),
    [
        pytest.param(
            {"pantry": [{"name": "flour", "type": "default"}]}, ("/pantry/0/type",), "default", id="optional-key"
        ),
        pytest.param({"tags": ["quick", {"label": "slow"}]}, ("/tags/1",), {"label": "slow"}, id="list-item"),
    ],
)
def test_fix_is_proposed_when_omitting_removes_the_failure_and_adds_none(book_class, changes, pointers, value):
    (failure,) = refuse(book_class, write_book(**changes)).failures
    assert (tuple(failure.pointers), failure.fix.value) == (pointers, value)


@pytest.mark.parametrize(
    ("document", "pointers"),
    [
        # recipes is required, so omitting it adds a failure.
        pytest.param(write_book(recipes="none"), ("/recipes",), id="required-key"),
        pytest.param({"book": "1.0"}, ("",), id="missing-key"),
        # Without its only item the list is below its minItems of 1.
        pytest.param(write_book(equipment=[{"name": "oven"}]), ("/equipment/0",), id="list-item-at-min-items"),
        # Without its only key the object is below its minProperties of 1.
        pytest.param(write_book(notes={"colour": "blue"}), ("/notes/colour",), id="optional-key-emptying-an-object"),
    ],
)
def test_no_fix_is_proposed_when_omitting_would_not_leave_a_valid_document(book_class, document, pointers):
    refusal = refuse(book_class, document)
    assert [(tuple(failure.pointers), failure.fix) for failure in refusal.failures] == [(pointers, None)]
