"""The parts of a derived short view are cut so that the whole is at most 64 tokens (generalization spec, Behaviour 6:
"one short view: the name, then keys with their values ... cut at 64 tokens"; ticket criterion 5: "one short view of at
most 64 tokens").

The sampled parts here are wide: four string keys of each unit, each sampled value a single word (no prose, so the type
gets one short view) of far more than 30 tokens. A limit per part that is the widest sampled value would sum to several
times 64, so the test reads the limits of the written view's parts, adds one line break between each pair of parts, and
holds the total to 64; and it builds the class and reads the texts it embeds, for a unit longer than every sampled one.
The line break is counted with `count_tokens`, not assumed to be one token.
"""

import json

import pytest
from derive_cases import (
    CATALOG_METASCHEMA,
    PUBLISHER,
    STRING,
    Case,
    bind_derived,
    derive_case,
)

from jsonrag.tokens import count_tokens

LIMIT = 64
WIDE_TOKENS = 30
FIELDS = ("code", "label", "summary", "note")
LONG_MARK = "ZZLONG"

WIDE_PART_RECORD = {"type": "object", "required": ["code"], "properties": {field: STRING for field in FIELDS}}
WIDE_METASCHEMA = {**CATALOG_METASCHEMA, "$defs": {"partRecord": WIDE_PART_RECORD}}


def wide(stem, pieces=20):
    """One word, no whitespace, of many tokens."""
    return "-".join(f"{stem}{index}" for index in range(pieces))


def wide_part(tag, pieces=20, mark=""):
    return {field: mark + wide(f"{field}{tag}x", pieces) for field in FIELDS}


def wide_catalog(title, tags):
    return {
        "format": "parts-catalog",
        "title": title,
        "publisher": PUBLISHER,
        "parts": [wide_part(tag) for tag in tags],
    }


SPRING = wide_catalog("Spring catalog", ("a1", "a2", "a3"))
AUTUMN = wide_catalog("Autumn catalog", ("b1", "b2", "b3"))
WIDE = Case(
    {"catalog.schema.json": WIDE_METASCHEMA},
    "catalog.schema.json",
    {"spring.json": SPRING, "autumn.json": AUTUMN},
)


@pytest.fixture
def wide_output(project, no_hosted_endpoint):
    return derive_case(project, WIDE)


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


def test_sampled_parts_are_wide_and_the_type_gets_one_short_view(wide_output):
    sampled = [value for sample in (SPRING, AUTUMN) for each in sample["parts"] for value in each.values()]
    narrowest = min(count_tokens(value) for value in sampled)
    views = json.loads(wide_output.read_text(encoding="utf-8"))["views"]
    assert (narrowest >= WIDE_TOKENS, len(views)) == (True, 1)


def test_short_view_part_limits_and_line_breaks_sum_to_at_most_64_tokens(wide_output):
    (view,) = json.loads(wide_output.read_text(encoding="utf-8"))["views"].values()
    limits = [each.get("tokens") for each in view]
    # Every part of the view is cut, as each shows a value wider than the whole view may be.
    assert None not in limits
    breaks = (len(limits) - 1) * count_tokens("\n")
    assert sum(limits) + breaks <= LIMIT


def test_unit_longer_than_every_sampled_unit_embeds_a_text_of_at_most_64_tokens(
    project, import_file, wide_output, recording_embedder, tmp_path
):
    embedder, documents = recording_embedder
    document = {**SPRING, "parts": [*SPRING["parts"][:2], wide_part("long", pieces=300, mark=LONG_MARK)]}
    bind_derived(project, import_file, WIDE, wide_output)(
        json.dumps(document), embedder=embedder, cache_directory=tmp_path / "vectors"
    )
    # Every text the build embeds is within the bound, and the long unit's own text is one of them.
    assert (
        max(count_tokens(text) for text in documents) <= LIMIT,
        any(LONG_MARK in text for text in documents),
    ) == (True, True)
