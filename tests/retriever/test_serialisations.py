"""The product's serialisations against the experiment record's (ticket #116: "All six serialisations are available,
unquoted the default and minified an option").

The expected text is what the experiment record's own writer gives for the same value. That the record holds six is
asserted in tests/p2_assembly/test_serialisation_round_trip.py.
"""

import pytest

from jsonrag.serialise import write
from p2_assembly.serialisations import SERIALISATIONS
from p2_assembly.serialisations import write as write_original

# The keys are not in alphabetical order, so a writer that sorts them differs.
AWKWARD = {
    "nested": {"object": {"array": [[1, [2]], {"inner": [{"leaf": "end"}]}]}},
    "empty": [{}, [], {"object": {}, "array": []}, ""],
    "scalars": [None, True, False, 0, -7, 9007199254740993, 1.5, 2.0, 1e-07],
    "look-alikes": ["null", "true", "false", "0", "-7", "1.5", "1e-07", "{}", "[]"],
    "strings": [
        'say "hi"',
        "it's",
        "back\\slash",
        "key: value",
        "a,b",
        "# comment",
        "line\nbreak",
        " leading",
        "trailing ",
        "café \U0001f415",
        "a sentence of many words " * 6 + "that is longer than a line",
    ],
    "keys": {
        "with space": 1,
        "with.dot": 2,
        "/with/slash": 3,
        "with:colon": 4,
        'with"quote': 5,
        "with~tilde": 6,
        "café": 7,
        "0": 8,
        "true": 9,
        "": 10,
    },
    "schema": {
        "type": "object",
        "required": ["name"],
        "properties": {
            "name": {"type": "string", "description": "The dog's name."},
            "size": {"type": "string", "enum": ["small", "large"]},
            "owner": {"$ref": "#/components/schemas/Owner"},
        },
    },
}


@pytest.mark.parametrize("serialisation", SERIALISATIONS)
def test_serialisation_writes_the_experiment_records_text(serialisation):
    assert write(AWKWARD, serialisation) == write_original(AWKWARD, serialisation)


def test_default_serialisation_is_unquoted():
    assert write(AWKWARD) == write_original(AWKWARD, "unquoted")
