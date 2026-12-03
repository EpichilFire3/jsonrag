"""The 64-token bound of a derived short view, and the closed places of a primary type that are boolean or nested
(generalization spec, Behaviour 6, 7, 8 and 9; ticket criterion 5).

The short view is read as the texts the built class embeds: a recording embedder (the external boundary, the hash
embedder of the root conftest) keeps every document text the constructor embeds, and the long unit is longer than every
sampled unit. A closed place is read from the mapping the command writes: a card field of the kind tally and a measured
tool filter argument, each found by the key its path names, as a whole word (the spec fixes no label and no path
syntax). The catalog of derive_cases.py holds a boolean closed place, `spare`; the nested catalog below adds an object
`mounting` of each part with a nested enum, `style`, and a nested boolean, `reinforced`.
"""

import copy
import json
import re

import pytest
from derive_cases import (
    AUTUMN,
    CATALOG,
    CATALOG_METASCHEMA,
    PART_RECORD,
    SPRING,
    Case,
    bind_derived,
    derive_case,
    part,
    words,
)

from jsonrag.tokens import count_tokens

LIMIT = 64
LONG_CODE = "ZZ-LONG"

NESTED_PART_RECORD = {
    **PART_RECORD,
    "properties": {
        **PART_RECORD["properties"],
        "mounting": {
            "type": "object",
            "properties": {"style": {"enum": ["flush", "raised"]}, "reinforced": {"type": "boolean"}},
        },
    },
}
NESTED_METASCHEMA = {**CATALOG_METASCHEMA, "$defs": {"partRecord": NESTED_PART_RECORD}}


def mount(document):
    """The document with a mounting in each part: the style and the reinforcement differ between parts."""
    mounted = copy.deepcopy(document)
    for index, each in enumerate(mounted["parts"]):
        each["mounting"] = {"style": ("flush", "raised", "flush")[index], "reinforced": index != 1}
    return mounted


NESTED_CATALOG = Case(
    {"catalog.schema.json": NESTED_METASCHEMA},
    "catalog.schema.json",
    {"spring.json": mount(SPRING), "autumn.json": mount(AUTUMN)},
)


def read_written(output):
    """The mapping file as the JSON the command wrote."""
    return json.loads(output.read_text(encoding="utf-8"))


def has_word(key, text):
    return re.search(rf"\b{key}\b", text) is not None


def tallies_of(output, key):
    """The unit types of the card's tally fields that read the key."""
    return [
        field["unit_type"]
        for field in read_written(output)["document_card"]["fields"]
        if field["kind"] == "tally" and has_word(key, field["path"])
    ]


def filter_arguments_of(output, key):
    """The measured tool filter arguments whose value reads the key."""
    filters = read_written(output)["tools"]["filters"]
    return [name for name, argument in filters.items() if has_word(key, json.dumps(argument["value"]))]


@pytest.fixture
def recording_embedder(make_hash_embedder):
    """The hash embedder and the list of the document texts it was asked to embed."""
    documents = []

    class Recording(make_hash_embedder):
        def embed(self, texts, mode):
            if mode == "document":
                documents.extend(texts)
            return super().embed(texts, mode)

    return Recording(), documents


@pytest.fixture
def catalog_output(project, no_hosted_endpoint):
    return derive_case(project, CATALOG)


@pytest.fixture
def nested_output(project, no_hosted_endpoint):
    return derive_case(project, NESTED_CATALOG)


def test_short_view_of_a_unit_longer_than_every_sampled_unit_is_at_most_64_tokens(
    project, import_file, catalog_output, recording_embedder, tmp_path
):
    embedder, documents = recording_embedder
    long_part = part(LONG_CODE, words("label", 300), words("summary", 300), "bolt", True, "m8")
    long_part["attributes"] = {"thread": words("coil", 200)}
    document = {**SPRING, "parts": [*SPRING["parts"][:2], long_part]}
    bind_derived(project, import_file, CATALOG, catalog_output)(
        json.dumps(document), embedder=embedder, cache_directory=tmp_path / "vectors"
    )
    # Every text the build embeds is within the bound, and the long unit's own text is one of them.
    assert (
        max(count_tokens(text) for text in documents) <= LIMIT,
        any(LONG_CODE in text for text in documents),
    ) == (True, True)


def test_boolean_closed_place_of_a_primary_type_is_a_card_tally(catalog_output):
    assert tallies_of(catalog_output, "spare") == ["part_record"]


def test_boolean_closed_place_of_a_primary_type_is_a_tool_filter_argument(catalog_output):
    assert len(filter_arguments_of(catalog_output, "spare")) == 1


@pytest.mark.parametrize(
    "key",
    [
        pytest.param("style", id="nested-enum"),
        pytest.param("reinforced", id="nested-boolean"),
    ],
)
def test_nested_closed_place_a_sampled_unit_holds_is_a_card_tally(nested_output, key):
    assert tallies_of(nested_output, key) == ["part_record"]


@pytest.mark.parametrize(
    "key",
    [
        pytest.param("style", id="nested-enum"),
        pytest.param("reinforced", id="nested-boolean"),
    ],
)
def test_nested_closed_place_a_sampled_unit_holds_is_a_tool_filter_argument(nested_output, key):
    assert len(filter_arguments_of(nested_output, key)) == 1
