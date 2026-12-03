"""The parts of a derived short view are cut so that the whole is at most 64 tokens (generalization spec, Behaviour 6:
"one short view: the name, then keys with their values ... cut at 64 tokens"; ticket criterion 5: "one short view of at
most 64 tokens").

Each unit holds a short code, which is the display name (it is the declared string whose values are the most distinct:
every unit has its own code, while each of the other keys takes one of two values), and three wide string keys, each a
single word (no prose, so the type gets one short view) of far more than 30 tokens. The name part is a few tokens, far
under 64, and the three wide values together are several times 64, so the view can only be at most 64 tokens by cutting
or dropping a value part. A limit per part that is the widest sampled value would sum to several times 64, so the test
reads the limits of the written view's parts, adds one line break between each pair of parts, and holds the total to
64; and it builds the class and reads the texts it embeds, for a unit longer than every sampled one. The line break is
counted with `count_tokens`, not assumed to be one token.
"""

import json
import re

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
NAME_KEY = "code"
WIDE_KEYS = ("label", "summary", "note")
LONG_MARK = "ZZLONG"
VARIANTS = ("p", "q", "p")

WIDE_PART_RECORD = {
    "type": "object",
    "required": [NAME_KEY],
    "properties": {field: STRING for field in (NAME_KEY, *WIDE_KEYS)},
}
WIDE_METASCHEMA = {**CATALOG_METASCHEMA, "$defs": {"partRecord": WIDE_PART_RECORD}}


def wide(stem, pieces=20):
    """One word, no whitespace, of many tokens."""
    return "-".join(f"{stem}{index}" for index in range(pieces))


def wide_part(tag, variant, pieces=20, mark=""):
    """A unit with its own short code and three wide values, of which there are only two kinds across the units."""
    unit = {NAME_KEY: f"{mark}code-{tag}"}
    unit.update({field: mark + wide(f"{field}{variant}x", pieces) for field in WIDE_KEYS})
    return unit


def wide_catalog(title, tags):
    return {
        "format": "parts-catalog",
        "title": title,
        "publisher": PUBLISHER,
        "parts": [wide_part(tag, variant) for tag, variant in zip(tags, VARIANTS, strict=True)],
    }


SPRING = wide_catalog("Spring catalog", ("a1", "a2", "a3"))
AUTUMN = wide_catalog("Autumn catalog", ("b1", "b2", "b3"))
WIDE = Case(
    {"catalog.schema.json": WIDE_METASCHEMA},
    "catalog.schema.json",
    {"spring.json": SPRING, "autumn.json": AUTUMN},
)


def sampled_tokens(key):
    """The token counts of every value the samples hold at the key."""
    return [count_tokens(each[key]) for sample in (SPRING, AUTUMN) for each in sample["parts"]]


def names_key(part, key):
    return re.search(rf"\b{key}\b", part.get("path", "")) is not None


def cost(part):
    """The tokens a view part adds: its limit, or, when it is not cut, the widest sampled value it reads."""
    if part.get("tokens") is not None:
        return part["tokens"]
    if part["kind"] == "display_name":
        return max(sampled_tokens(NAME_KEY))
    named = [key for key in (NAME_KEY, *WIDE_KEYS) if names_key(part, key)]
    return max(max(sampled_tokens(key)) for key in (named or (NAME_KEY, *WIDE_KEYS)))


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
    narrowest = min(min(sampled_tokens(key)) for key in WIDE_KEYS)
    together = sum(min(sampled_tokens(key)) for key in WIDE_KEYS)
    name_widest = max(sampled_tokens(NAME_KEY))
    views = json.loads(wide_output.read_text(encoding="utf-8"))["views"]
    assert (narrowest >= WIDE_TOKENS, together > LIMIT, name_widest <= LIMIT // 4, len(views)) == (True, True, True, 1)


def test_short_view_part_limits_and_line_breaks_sum_to_at_most_64_tokens(wide_output):
    (view,) = json.loads(wide_output.read_text(encoding="utf-8"))["views"].values()
    breaks = (len(view) - 1) * count_tokens("\n")
    total = sum(cost(each) for each in view) + breaks
    widest = max(max(sampled_tokens(key)) for key in WIDE_KEYS)
    wide_parts = [each for each in view if each["kind"] == "values" and any(names_key(each, key) for key in WIDE_KEYS)]
    # The wide values together exceed the bound, so a value part is dropped or cut to get the whole under it.
    cut_or_dropped = len(wide_parts) < len(WIDE_KEYS) or any(
        each.get("tokens") is not None and each["tokens"] < widest for each in wide_parts
    )
    assert (total <= LIMIT, cut_or_dropped) == (True, True)


def test_unit_longer_than_every_sampled_unit_embeds_a_text_of_at_most_64_tokens(
    project, import_file, wide_output, recording_embedder, tmp_path
):
    embedder, documents = recording_embedder
    document = {**SPRING, "parts": [*SPRING["parts"][:2], wide_part("long", "p", pieces=300, mark=LONG_MARK)]}
    bind_derived(project, import_file, WIDE, wide_output)(
        json.dumps(document), embedder=embedder, cache_directory=tmp_path / "vectors"
    )
    # Every text the build embeds is within the bound, and the long unit's own text is one of them.
    assert (
        max(count_tokens(text) for text in documents) <= LIMIT,
        any(LONG_MARK in text for text in documents),
    ) == (True, True)
