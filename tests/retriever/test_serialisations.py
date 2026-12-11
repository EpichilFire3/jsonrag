"""The product writes every serialisation of the experiment record, with the same text, and unquoted is its default.

The expected text is what the experiment record's own writer gives for the same value. The record holds six
serialisations, and each is a case here.
"""

import re

import pytest
from matching_fixtures import leave_out_list_lengths, list_list_lengths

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


# Spec Behaviour 5: in unquoted notation every list of two or more items carries `# N items` right after its opening.
# AWKWARD's lists of two or more, in the order their openings are written: nested.object.array (2), its first item
# (2), empty (4), scalars (9), look-alikes (9), strings (11) and schema.properties.size.enum (2). A list of one or none
# carries no comment.
LIST_LENGTHS = [2, 2, 4, 9, 9, 11, 2]


def read_written(text, serialisation):
    """The text as written, and for unquoted the `# N items` lengths and the text with those comments left out."""
    if serialisation == "unquoted":
        return list_list_lengths(text), leave_out_list_lengths(text)
    return text


def expect_written(serialisation):
    """The experiment record's text for AWKWARD, and for unquoted the list lengths the comments must give."""
    original = write_original(AWKWARD, serialisation)
    return (LIST_LENGTHS, original) if serialisation == "unquoted" else original


@pytest.mark.parametrize("serialisation", SERIALISATIONS)
def test_serialisation_writes_the_experiment_records_text(serialisation):
    assert read_written(write(AWKWARD, serialisation), serialisation) == expect_written(serialisation)


def test_default_serialisation_is_unquoted():
    written = write(AWKWARD)
    # Every comment is one that follows a list's opening.
    assert len(re.findall(r"# \d+ items", written)) == len(LIST_LENGTHS)
    assert read_written(written, "unquoted") == expect_written("unquoted")
