"""The six serialisations and the round-trip check each render is held to (.spec/p2-assembly-card.md,
Behaviour 5; ticket #56 criterion 3; the P2-assembly card's round-trip definition as the bundle's
is_round_trip carries it: the text, read back, is the value; flat-paths is held to the same set of
(pointer, value) pairs; a malformed text fails).

Pretty and minified are JSON, and unquoted is the lossless notation phase 0 called compact, so a value written
in any of the three reads back to that very value, whatever it holds: the table below walks the edge-case
checklist's strings, numbers, nulls, collections and keys, each inside an object as an operation's members
are. Yaml, ts-like and flat-paths are the candidates for the sixth cell and may fail round-trip (spec,
failure item 32), so no value is asserted to pass under them; every serialisation must still report a fail
when the text reads back to something else, or to nothing.

Addendum 2, Behaviour 51, separates the two tests: unquoted passes only on exactly the same JSON value, as pretty
and minified do, while flat-paths keeps the card's test, the same set of (pointer, value) pairs. An array and an
object keyed by its indexes hold the same pairs as different JSON, so the first three fail on that swap and
flat-paths passes, the one value it is asserted to pass on.
"""

import pytest
from pairing import paired

from p2_assembly.serialisations import SERIALISATIONS, is_round_trip, write

SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
LOSSLESS = ["pretty", "minified", "unquoted"]
JSON_SERIALISATIONS = ["pretty", "minified"]

DOG = {"name": "Biscuit the beagle", "breed": "whippet-longcoat", "tags": ["gentle", "small"]}

VALUES = [
    # One row per class of the edge-case checklist, with its boundary where it has one; unquoted is written by hand.
    pytest.param({"edge": {}}, id="empty-object"),
    pytest.param({"edge": [{}, [], {"inner": []}]}, id="nested-empties"),
    pytest.param({"edge": [1, "1", None, "null", True, "true", 1.5, "1.5"]}, id="scalars-beside-their-look-alikes"),
    pytest.param({"a": {"b": {"c": [[["deep"]]]}}}, id="deep-nesting"),
    pytest.param({"edge": ""}, id="empty-string"),
    pytest.param({"edge": 1e-07}, id="small-exponent"),
    pytest.param({"edge": 9007199254740993}, id="above-2-53"),
    pytest.param({"edge": " padded "}, id="leading-and-trailing-blanks"),
    pytest.param({"edge": "café"}, id="accented-nfd-combining"),
    pytest.param({"edge": "\U0001f469‍\U0001f469‍\U0001f467"}, id="emoji-with-joiners"),
    pytest.param({"edge": "line\nbreak"}, id="newline"),
    pytest.param({"edge": 'say "hi" back\\slash'}, id="quotes-and-backslash"),
    pytest.param({"edge": "nul\x00byte"}, id="null-byte"),
    pytest.param({"edge": "<b>bold</b> %s {0}; DROP TABLE dogs;--"}, id="interpolation-payloads"),
    pytest.param(
        {"edge": ["a,b", "a:b", "[bracket]", "{brace}", "#/components/schemas/Dog"]}, id="structural-characters"
    ),
    pytest.param(
        {
            "": 1,
            " spaced ": 2,
            "a,b": 3,
            "a:b": 4,
            "{brace}": 5,
            "[0]": 6,
            "0": 7,
            "null": 8,
            "line\nbreak": 9,
            'quote"d': 10,
            "$ref": 11,
        },
        id="keys-the-notation-must-escape",
    ),
]

# Pairs a lossless notation must tell apart: text written for the first must not read back as the second.
LOOK_ALIKES = [
    pytest.param({"edge": "0"}, {"edge": 0}, id="numeric-string-against-number"),
    pytest.param({"edge": "1.5"}, {"edge": 1.5}, id="decimal-string-against-decimal"),
    pytest.param({"edge": "null"}, {"edge": None}, id="string-null-against-null"),
    pytest.param({"edge": "true"}, {"edge": True}, id="string-true-against-true"),
    pytest.param({"edge": ""}, {"edge": None}, id="empty-string-against-null"),
    pytest.param({"edge": []}, {"edge": {}}, id="empty-array-against-empty-object"),
    pytest.param({"edge": " padded "}, {"edge": "padded"}, id="blanks-against-trimmed"),
    pytest.param({"edge": "café"}, {"edge": "café"}, id="nfc-against-nfd"),
    pytest.param({"key ": "v"}, {"key": "v"}, id="key-with-trailing-blank-against-trimmed-key"),
]

# Values the text of DOG must not read back as, under any serialisation and under flat-paths' pair set.
OTHER_DOGS = [
    pytest.param(
        {"name": "Biscuit the beagle", "breed": "pointer", "tags": ["gentle", "small"]}, id="one-leaf-changed"
    ),
    pytest.param({"name": "Biscuit the beagle", "tags": ["gentle", "small"]}, id="one-key-missing"),
    pytest.param(
        {"name": "Biscuit the beagle", "breed": "whippet-longcoat", "tags": ["gentle", "small"], "age": "3"},
        id="one-key-extra",
    ),
]

# Values with the same (pointer, value) pairs, /edge/0 to "a" and /edge/1 to "b", though their JSON differs.
SAME_PAIRS = [
    pytest.param({"edge": ["a", "b"]}, {"edge": {"0": "a", "1": "b"}}, id="array-against-object-with-index-keys"),
    pytest.param({"edge": {"0": "a", "1": "b"}}, {"edge": ["a", "b"]}, id="object-with-index-keys-against-array"),
]


def test_serialisations_are_the_six_the_card_names():
    assert sorted(SERIALISATIONS) == SIX


@pytest.mark.parametrize("value", VALUES)
def test_unquoted_reads_back_to_the_value(value):
    # Pretty and minified are json.dumps and json.loads, so one value stands for the value factor there; unquoted is
    # written by hand, so it carries the whole edge-case checklist.
    assert is_round_trip(write(value, "unquoted"), value, "unquoted") is True


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_json_serialisation_reads_back_to_the_value(serialisation):
    value = {"edge": [1, "1", None, "null", True, "true", 1.5, "1.5"]}
    assert is_round_trip(write(value, serialisation), value, serialisation) is True


@pytest.mark.parametrize(("value", "look_alike"), LOOK_ALIKES)
def test_unquoted_keeps_look_alike_values_apart(value, look_alike):
    assert is_round_trip(write(value, "unquoted"), look_alike, "unquoted") is False


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_json_serialisation_keeps_a_look_alike_value_apart(serialisation):
    text = write({"edge": "0"}, serialisation)
    assert is_round_trip(text, {"edge": 0}, serialisation) is False


@pytest.mark.parametrize(("other", "serialisation"), paired(OTHER_DOGS, SIX))
def test_round_trip_check_fails_for_a_different_value(serialisation, other):
    text = write(DOG, serialisation)
    assert is_round_trip(text, other, serialisation) is False


@pytest.mark.parametrize("serialisation", SIX)
def test_round_trip_check_fails_for_truncated_text(serialisation):
    text = write(DOG, serialisation)
    assert is_round_trip(text[: len(text) // 2], DOG, serialisation) is False


@pytest.mark.parametrize("serialisation", SIX)
def test_round_trip_check_fails_for_empty_text(serialisation):
    assert is_round_trip("", DOG, serialisation) is False


@pytest.mark.parametrize(("value", "other", "serialisation"), paired(SAME_PAIRS, LOSSLESS))
def test_lossless_round_trip_fails_for_another_shape_with_the_same_pointer_value_pairs(serialisation, value, other):
    text = write(value, serialisation)
    assert is_round_trip(text, other, serialisation) is False


@pytest.mark.parametrize(("value", "other"), SAME_PAIRS)
def test_flat_paths_round_trip_passes_for_another_shape_with_the_same_pointer_value_pairs(value, other):
    text = write(value, "flat-paths")
    assert is_round_trip(text, other, "flat-paths") is True
