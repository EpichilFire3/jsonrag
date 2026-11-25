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
    # Collections and nested empties.
    pytest.param({"edge": {}}, id="empty-object"),
    pytest.param({"edge": []}, id="empty-array"),
    pytest.param({"edge": [{}, [], {"inner": []}]}, id="nested-empties"),
    pytest.param({"edge": ["same", "same"]}, id="duplicate-items"),
    pytest.param({"edge": [1, "1", None, "null", True, "true", 1.5, "1.5"]}, id="scalars-beside-their-look-alikes"),
    pytest.param({"a": {"b": {"c": [[["deep"]]]}}}, id="deep-nesting"),
    # Absence and nullness: present values, not absence.
    pytest.param({"edge": None}, id="null"),
    pytest.param({"edge": True}, id="true"),
    pytest.param({"edge": False}, id="false"),
    pytest.param({"edge": ""}, id="empty-string"),
    # Numbers.
    pytest.param({"edge": 0}, id="zero"),
    pytest.param({"edge": -1}, id="minus-one"),
    pytest.param({"edge": 1.5}, id="decimal"),
    pytest.param({"edge": 0.1}, id="point-one"),
    pytest.param({"edge": 1e-07}, id="small-exponent"),
    pytest.param({"edge": 9007199254740993}, id="above-2-53"),
    pytest.param({"edge": -9007199254740993}, id="below-minus-2-53"),
    # Strings: blanks and look-alikes.
    pytest.param({"edge": " "}, id="one-space"),
    pytest.param({"edge": " \t "}, id="whitespace-only"),
    pytest.param({"edge": " padded "}, id="leading-and-trailing-blanks"),
    pytest.param({"edge": "null"}, id="string-null"),
    pytest.param({"edge": "true"}, id="string-true"),
    pytest.param({"edge": "false"}, id="string-false"),
    pytest.param({"edge": "None"}, id="string-none"),
    pytest.param({"edge": "0"}, id="string-zero"),
    pytest.param({"edge": "-1.5"}, id="numeric-string"),
    pytest.param({"edge": "1e3"}, id="exponent-string"),
    # Strings: unicode.
    pytest.param({"edge": "café"}, id="accented-nfc"),
    pytest.param({"edge": "café"}, id="accented-nfd-combining"),
    pytest.param({"edge": "東京"}, id="cjk"),
    pytest.param({"edge": "مرحبا"}, id="right-to-left"),
    pytest.param({"edge": "\U0001f469‍\U0001f469‍\U0001f467"}, id="emoji-with-joiners"),
    pytest.param({"edge": "a\N{ZERO WIDTH SPACE}b"}, id="zero-width-space"),
    # Strings: control characters, quotes and escapes.
    pytest.param({"edge": "line\nbreak"}, id="newline"),
    pytest.param({"edge": "carriage\rreturn"}, id="carriage-return"),
    pytest.param({"edge": "tab\there"}, id="tab"),
    pytest.param({"edge": "nul\x00byte"}, id="null-byte"),
    pytest.param({"edge": 'say "hi"'}, id="double-quotes"),
    pytest.param({"edge": "it's"}, id="apostrophe"),
    pytest.param({"edge": "back\\slash"}, id="backslash"),
    # Strings: structural characters of the notations, and interpolation payloads stored as data.
    pytest.param({"edge": "{brace}"}, id="braces"),
    pytest.param({"edge": "[bracket]"}, id="brackets"),
    pytest.param({"edge": "a,b"}, id="comma"),
    pytest.param({"edge": "a:b"}, id="colon"),
    pytest.param({"edge": "#/components/schemas/Dog"}, id="reference-pointer"),
    pytest.param({"edge": "<b>bold</b> %s {0}; DROP TABLE dogs;--"}, id="interpolation-payloads"),
    pytest.param({"edge": "x" * 5000}, id="five-thousand-characters"),
    # Keys.
    pytest.param({"": "empty key"}, id="empty-key"),
    pytest.param({" spaced key ": "v"}, id="key-with-blanks"),
    pytest.param({"a,b": "v"}, id="key-with-comma"),
    pytest.param({"a:b": "v"}, id="key-with-colon"),
    pytest.param({"{brace}": "v"}, id="key-with-braces"),
    pytest.param({"[0]": "v"}, id="key-with-brackets"),
    pytest.param({"0": "digit key"}, id="digit-key"),
    pytest.param({"null": "v"}, id="keyword-key"),
    pytest.param({"line\nbreak": "v"}, id="key-with-newline"),
    pytest.param({'quote"d': "v"}, id="key-with-double-quote"),
    pytest.param({"x-café 東京": "v"}, id="unicode-x-key"),
    pytest.param({"$ref": "#/components/schemas/Dog"}, id="ref-key"),
    pytest.param({"x-rate-limit-tier": "gold-plan", "example": {"name": "Rex"}}, id="x-key-and-example"),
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
