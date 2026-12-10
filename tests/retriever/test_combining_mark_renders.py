"""A pass just under the 4,000-token cap is kept in a script with combining marks, as the experiment kept it.

The size estimate that abandons a pass early must not be above the real count. In these scripts a word is cut at its
marks by anything that counts runs of letters, while o200k_base holds a letter and its marks in one token.

The operation refers to Pet, whose description is words of one script, and Pet refers to Record, which holds 5,000 tokens.
So the render is the pass that inlines Pet alone. It is compared with p3_agent.lists.render_default.
"""

import json

import pytest

from jsonrag import OpenAPI30Retriever
from matching_fixtures import count, expect_render, read_render
from p3_agent.lists import render_default

GET_PETS = "/paths/~1pets/get"

# Common words: "that", "this", "not", "be".
THAI = "ที่ นี้ ไม่ เป็น"
# Common words: "in", "is", "of", "no".
DEVANAGARI = "में है की नहीं"
# Two words with their vowel marks: "Muhammad", "book".
ARABIC = "مُحَمَّد كِتَاب"


def describe(words, repeats):
    content = {"application/json": {"schema": {"$ref": "#/components/schemas/Pet"}}}
    return {
        "openapi": "3.0.3",
        "info": {"title": "Pets", "version": "1.0.0"},
        "paths": {"/pets": {"get": {"responses": {"200": {"description": "Done", "content": content}}}}},
        "components": {
            "schemas": {
                "Pet": {
                    "type": "object",
                    "description": " ".join([words] * repeats),
                    "properties": {"record": {"$ref": "#/components/schemas/Record"}},
                },
                "Record": {"type": "string", "description": " ".join(["hello"] * 5000)},
            }
        },
    }


@pytest.fixture
def render_original(build_original_graph):
    """The experiment's render of the operation, for words repeated the number of times given."""

    def render(words, repeats):
        return render_default(build_original_graph(describe(words, repeats)), f"document#{GET_PETS}")

    return render


@pytest.mark.parametrize(
    "words",
    [pytest.param(THAI, id="thai"), pytest.param(DEVANAGARI, id="devanagari"), pytest.param(ARABIC, id="arabic")],
)
def test_pass_just_under_the_cap_equals_the_experiment_render(render_original, words):
    # Each repeat adds the same number of tokens, so two renders say how many repeats come just under 4,000. The
    # product's header also carries the unit's id (spec Behaviour 1), so room is left for the id's tokens and a few
    # more for where on the line it sits.
    at_50, at_100 = render_original(words, 50).tokens, render_original(words, 100).tokens
    target = 3990 - count(f" {GET_PETS}")
    repeats = 50 + (target - at_50) * 50 // (at_100 - at_50)
    original = render_original(words, repeats)
    assert 3900 < original.tokens <= target

    result = OpenAPI30Retriever(json.dumps(describe(words, repeats))).get(GET_PETS)
    # The product's render, id included, is the pass just under the cap.
    assert 3900 < result.tokens <= 4000
    assert (read_render(result.text, original.text, GET_PETS), result.tokens, result.is_pruned) == (
        expect_render(original.text),
        count(result.text),
        False,
    )
