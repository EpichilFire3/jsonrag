"""The gold scripts of the final comparison's questions (question_gold): a script reads the document and computes the gold
answer and its field pointers, or confirms over every key and value of the document that a key is absent, or present with
the value null. A recipe the script cannot confirm gets no gold.

Spec items: Behaviour 17 (every gold answer computed by a script reading the document), Behaviour 18 (absence and null
confirmed over every key and value), Failure 38 (what a script cannot confirm is dropped).

The shelter document below is small and hand-written; every expected answer and pointer is read off it by hand.
"""

import pytest

from jsonrag_eval.question_gold import (
    AbsenceGold,
    Place,
    Recipe,
    UnitGold,
    compute_gold,
    confirm_absence,
    confirm_places,
)

NAME = "shelter/shelter.json"

SHELTER = {
    "info": {"title": "Shelter API", "version": "1.0.0"},
    "kennels": [
        {"name": "North", "size": 4},
        {"name": "South", "size": 2},
        {"name": "East", "size": 7},
    ],
    "flags": {"open": False, "waitlist": 0},
    "paths": {"/kennels": {"get": {"summary": "List kennels"}}},
    "owner": None,
}


@pytest.mark.parametrize(
    ("document", "key", "state", "expected"),
    [
        pytest.param({"a": {"b": 1}}, "c", "absent", True, id="absent-nowhere"),
        pytest.param({}, "c", "absent", True, id="absent-in-an-empty-document"),
        pytest.param({"a": {"b": {"c": 1}}}, "c", "absent", False, id="present-deep-in-an-object"),
        pytest.param({"items": [{"x": 1}, {"c": 2}]}, "c", "absent", False, id="present-in-a-list-item"),
        pytest.param([[{"c": 3}]], "c", "absent", False, id="present-in-nested-lists"),
        pytest.param({"c": None}, "c", "absent", False, id="present-as-null-is-not-absent"),
        pytest.param({"a": {"c": None}}, "c", "null", True, id="null-where-present"),
        pytest.param({"a": [{"c": None}, {"d": 1, "c": None}]}, "c", "null", True, id="null-in-every-occurrence"),
        pytest.param({"a": {"c": None}, "b": [{"c": 2}]}, "c", "null", False, id="one-occurrence-not-null"),
        pytest.param({"a": 1}, "c", "null", False, id="absent-is-not-null"),
        pytest.param({"c": 0}, "c", "null", False, id="zero-is-a-value"),
        pytest.param({"c": False}, "c", "null", False, id="false-is-a-value"),
        pytest.param({"c": ""}, "c", "null", False, id="empty-string-is-a-value"),
    ],
)
def test_absence_or_null_is_confirmed_over_every_key_of_the_document(document, key, state, expected):
    assert confirm_absence(document, key, state) is expected


@pytest.mark.parametrize(
    ("recipe", "answer", "pointers"),
    [
        pytest.param(Recipe(op="value", paths=("$.info.title",)), "Shelter API", {"/info/title"}, id="value"),
        pytest.param(
            Recipe(op="value", paths=("$.paths['/kennels'].get.summary",)),
            "List kennels",
            {"/paths/~1kennels/get/summary"},
            id="value-under-a-key-holding-a-slash",
        ),
        pytest.param(Recipe(op="value", paths=("$.flags.open",)), False, {"/flags/open"}, id="false-is-an-answer"),
        pytest.param(Recipe(op="value", paths=("$.flags.waitlist",)), 0, {"/flags/waitlist"}, id="zero-is-an-answer"),
        pytest.param(
            Recipe(op="value", paths=("$.info.version", "$.info.title")),
            ["1.0.0", "Shelter API"],
            {"/info/version", "/info/title"},
            id="join-holds-both-parts",
        ),
    ],
)
def test_recipe_gold_is_read_from_the_document(recipe, answer, pointers):
    gold = compute_gold(SHELTER, NAME, recipe)
    assert (gold.form, gold.answer, {place.pointer for place in gold.places}) == ("field", answer, pointers)


def test_list_recipe_gold_is_every_selected_value():
    gold = compute_gold(SHELTER, NAME, Recipe(op="list", paths=("$.kennels[*].name",)))
    assert sorted(gold.answer) == ["East", "North", "South"]


def test_count_recipe_gold_is_the_number_of_selected_nodes():
    gold = compute_gold(SHELTER, NAME, Recipe(op="count", paths=("$.kennels[*]",)))
    assert gold.answer == 3


def test_recipe_gold_places_name_the_document():
    gold = compute_gold(SHELTER, NAME, Recipe(op="value", paths=("$.info.title",)))
    assert gold.places == (Place(document=NAME, pointer="/info/title"),)


@pytest.mark.parametrize(
    "recipe",
    [
        pytest.param(Recipe(op="value", paths=("$.info.licence",)), id="value-path-selects-nothing"),
        pytest.param(Recipe(op="value", paths=("$.kennels[*].name",)), id="value-path-selects-several"),
        pytest.param(Recipe(op="value", paths=("$.info",)), id="value-is-an-object"),
        pytest.param(Recipe(op="list", paths=("$.kennels[*]",)), id="list-of-objects"),
        pytest.param(Recipe(op="count", paths=("$.dogs[*]",)), id="count-path-selects-nothing"),
        pytest.param(Recipe(op="value", paths=("$.kennels[",)), id="path-does-not-parse"),
        pytest.param(Recipe(op="value", paths=("$.info.release", "$.info.title")), id="join-part-selects-nothing"),
        pytest.param(Recipe(op="unit", paths=("$.info.title",)), id="unit-path-selects-a-scalar"),
        pytest.param(Recipe(op="unit", paths=("$.kennels",)), id="unit-path-selects-a-list"),
        pytest.param(Recipe(op="unit", paths=("$.kennels[*]",)), id="unit-path-selects-several-objects"),
        pytest.param(Recipe(op="unit", paths=("$.dogs",)), id="unit-path-selects-nothing"),
        pytest.param(Recipe(op="unit", paths=("$.info", "$.flags")), id="unit-with-two-paths"),
        pytest.param(Recipe(op="unit"), id="unit-with-no-path"),
        pytest.param(Recipe(op="unit", paths=("$.kennels[",)), id="unit-path-does-not-parse"),
    ],
)
def test_recipe_the_script_cannot_confirm_gives_no_gold(recipe):
    assert compute_gold(SHELTER, NAME, recipe) is None


@pytest.mark.parametrize(
    ("path", "pointer"),
    [
        pytest.param("$.info", "/info", id="object-under-the-root"),
        pytest.param("$.kennels[1]", "/kennels/1", id="object-in-a-list"),
        pytest.param("$.paths['/kennels']", "/paths/~1kennels", id="object-under-a-key-holding-a-slash"),
    ],
)
def test_unit_recipe_gold_is_the_one_object_the_path_selects(path, pointer):
    gold = compute_gold(SHELTER, NAME, Recipe(op="unit", paths=(path,)))
    assert gold == UnitGold(places=(Place(document=NAME, pointer=pointer),))


@pytest.mark.parametrize(
    ("recipe", "expected"),
    [
        pytest.param(Recipe(op="absent", key="licence"), AbsenceGold(key="licence", state="absent"), id="absent-key"),
        pytest.param(Recipe(op="null", key="owner"), AbsenceGold(key="owner", state="null"), id="null-key"),
    ],
)
def test_absence_recipe_gives_absence_gold(recipe, expected):
    assert compute_gold(SHELTER, NAME, recipe) == expected


@pytest.mark.parametrize(
    "recipe",
    [
        pytest.param(Recipe(op="absent", key="name"), id="absent-key-present-in-a-list-item"),
        pytest.param(Recipe(op="null", key="title"), id="null-key-holding-a-value"),
        pytest.param(Recipe(op="null", key="licence"), id="null-key-absent"),
    ],
)
def test_absence_recipe_that_does_not_hold_gives_no_gold(recipe):
    assert compute_gold(SHELTER, NAME, recipe) is None


@pytest.mark.parametrize(
    ("pointers", "expected"),
    [
        pytest.param(("/info/title",), ["Shelter API"], id="one-place"),
        pytest.param(("/kennels/2/name", "/flags/waitlist"), ["East", 0], id="two-places"),
        pytest.param(("/info/licence",), None, id="place-names-nothing"),
        pytest.param(("/info/title", "/kennels/3/name"), None, id="one-of-two-names-nothing"),
    ],
)
def test_places_are_confirmed_only_when_every_one_names_a_node(pointers, expected):
    places = tuple(Place(document=NAME, pointer=pointer) for pointer in pointers)
    assert confirm_places(SHELTER, places) == expected
