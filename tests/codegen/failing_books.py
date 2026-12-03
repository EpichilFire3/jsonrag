"""A recipe-book metaschema whose places fail in the ways the refusal and fix tests need; the class codegen writes for
it is the `book_class` fixture of conftest.py (generalization spec, behaviour 15 to 18, failure 37).

Nothing here is an OpenAPI or Postman fact. The pantry's items carry an optional `type` with four allowed values, the
shape of a Postman variable; the other places give a list item, a required key, a list at its minimum and an object
that an omission would empty. The steps allow two forms told apart by the constant `kind`; the note form carries two
optional keys, `volume` and `heat`, each with two allowed levels.
"""

import copy

from jsonrag.validation import CoercionDiagnostic

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"

ALLOWED_TYPES = ["string", "boolean", "any", "number"]

LEVELS = ["low", "high"]

TIMER = {
    "type": "object",
    "required": ["kind", "minutes"],
    "properties": {"kind": {"const": "timer"}, "minutes": {"type": "integer"}},
}
NOTE = {
    "type": "object",
    "required": ["kind", "text"],
    "properties": {
        "kind": {"const": "note"},
        "text": {"type": "string"},
        "volume": {"enum": LEVELS},
        "heat": {"enum": LEVELS},
    },
}

BOOK_METASCHEMA = {
    "$schema": DRAFT_2020_12,
    "$id": "https://kitchen.example/recipe-book/1",
    "type": "object",
    "required": ["book", "recipes"],
    "properties": {
        "book": {"type": "string"},
        "recipes": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "properties": {"summary": {"type": "string"}, "cuisine": {"type": "string"}},
            },
        },
        "label": {"type": "string"},
        "format": {"enum": ["paper", "digital"]},
        "pantry": {"type": "array", "items": {"$ref": "#/$defs/item"}},
        "tags": {"type": "array", "items": {"type": "string"}},
        "equipment": {"type": "array", "minItems": 1, "items": {"type": "string"}},
        "notes": {"type": "object", "minProperties": 1, "properties": {"colour": {"enum": ["red", "green"]}}},
        "steps": {"type": "array", "items": {"$ref": "#/$defs/step"}},
    },
    "$defs": {
        "item": {
            "type": "object",
            "required": ["name"],
            "properties": {"name": {"type": "string"}, "type": {"enum": ALLOWED_TYPES}},
        },
        "step": {"oneOf": [TIMER, NOTE]},
    },
}

VALID_BOOK = {"book": "1.0", "recipes": {"bread": {"summary": "A plain loaf.", "cuisine": "french"}}}

FIRST_20 = (
    "/pantry/0/type",
    "/pantry/1/type",
    "/pantry/2/type",
    "/pantry/3/type",
    "/pantry/4/type",
    "/pantry/5/type",
    "/pantry/6/type",
    "/pantry/7/type",
    "/pantry/8/type",
    "/pantry/9/type",
    "/pantry/10/type",
    "/pantry/11/type",
    "/pantry/12/type",
    "/pantry/13/type",
    "/pantry/14/type",
    "/pantry/15/type",
    "/pantry/16/type",
    "/pantry/17/type",
    "/pantry/18/type",
    "/pantry/19/type",
)


# Notes whose volume and heat are both "medium", a level of neither key, at three of five steps; a timer and a note at
# allowed levels lie between them.
LOUD_NOTE = {"kind": "note", "text": "Stir.", "volume": "medium", "heat": "medium"}
NOISY_STEPS = [
    LOUD_NOTE,
    {"kind": "timer", "minutes": 5},
    {"kind": "note", "text": "Rest.", "volume": "low", "heat": "high"},
    LOUD_NOTE,
    LOUD_NOTE,
]
QUIET_STEPS = [
    {"kind": "note", "text": "Stir."},
    {"kind": "timer", "minutes": 5},
    {"kind": "note", "text": "Rest.", "volume": "low", "heat": "high"},
    {"kind": "note", "text": "Stir."},
    {"kind": "note", "text": "Stir."},
]


def write_book(**changes):
    """The valid book with each top-level key in changes set."""
    return {**copy.deepcopy(VALID_BOOK), **changes}


def fill_pantry(count, kind="default"):
    """A pantry of count items, each with a name and the given type."""
    return [{"name": f"item-{index}", "type": kind} for index in range(count)]


def read_applications(retriever):
    """The (pointer, original) of every coercion diagnostic a retriever recorded, sorted by pointer."""
    entries = [entry for entry in retriever.diagnostics if isinstance(entry, CoercionDiagnostic)]
    return sorted((entry.pointer, entry.original) for entry in entries)


def list_mappings(node):
    """Every JSON object in a parsed JSON value, the value itself included."""
    if isinstance(node, dict):
        return [node, *(found for value in node.values() for found in list_mappings(value))]
    if isinstance(node, list):
        return [found for value in node for found in list_mappings(value)]
    return []
