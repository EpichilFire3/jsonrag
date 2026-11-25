"""A render over the line keeps its size and nothing else (.spec/p2-assembly-card.md, Addendum 9 Behaviour 79 and
Failure 85; ticket #82 criteria 1 and 2).

A render is sendable when its o200k_base count is at most 131,072, the smallest context window among the carried
LLMs; above that it is over the line. A render over the line keeps its o200k_base count and the mark, and is never
round-trip checked. Minified and pretty are always written and counted. Yaml, ts-like, flat-paths and unquoted are
written only when the minified count does not show them over the line by requirement 80's bound with 131,072 in place
of the budget: a minified count over 131,072 / 0.95 = 137,970.5 rules out yaml, ts-like and flat-paths, and one over
131,072 / 0.75 = 174,762.7 rules out unquoted too. A serialisation the bound rules out is over the line with no count.
A render whose minified count lies between 131,072 and 174,762.7 has its unquoted text written and counted, sendable or
over the line by its own count.

The hand document is built through the real OpenAPI adapter. Each long text is words of "hello": o200k_base reads the
first word as one token and each later " hello" as one more, in every serialisation
(tests/p2_assembly/test_budgeted_pass_bound.py relies on the same), so a text of n words holds at least n tokens.
Every operation's 200 response references one component that holds the bulk; inline-stub inlines it.
- getHuge references Huge, a description of 221,264 words (the minified size of the Stripe render of criterion 1):
  minified at least 221,264, over 174,762.7, so only minified and pretty are written.
- getPlain references Plain, 150,000 words: minified about 150,000, between 137,970.5 and 174,762.7, so unquoted is
  written and, at about 150,000 tokens, over the line by its own count; yaml, ts-like and flat-paths are not.
- getNear references Near, 134,000 words: minified about 134,000, between 131,072 and 137,970.5, so every
  serialisation is written, and each holds at least 134,000 tokens, over the line by its own count.
- getMixed references Mixed, a description of 70,000 words beside 88 properties, each an object whose example is the
  150 short members of document D1 (tests/p2_assembly/conftest.py, examples_document: minified 935 tokens, unquoted
  637). With its property wrapper a copy is taken as about 905 minified tokens and 614 unquoted, so minified is about
  149,700, over 137,970.5 and under 174,762.7, and unquoted about 124,100, a ratio of about 0.83, at least 0.75 and
  under the line (ledger ruling on the mixed document). Its unquoted render is sendable by its own count.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import LINE, render_operation

SHA = "9c56cc51b374c3ba189210d5b6d4bf57790d351c96c47c02190ecf1e430635ab"
NAME = "over-the-line.json"

HUGE_WORDS = 221_264
PLAIN_WORDS = 150_000
NEAR_WORDS = 134_000
MIXED_WORDS = 70_000
MIXED_COPIES = 88
EXAMPLE = {f"k{index}": f"v{index}" for index in range(150)}

OPERATIONS = {
    "huge": f"{NAME}#/paths/~1huge/get",
    "plain": f"{NAME}#/paths/~1plain/get",
    "near": f"{NAME}#/paths/~1near/get",
    "mixed": f"{NAME}#/paths/~1mixed/get",
}


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


def get_operation(operation_id, component):
    """A GET operation whose 200 response references the component named."""
    return {
        "operationId": operation_id,
        "responses": {
            "200": {
                "description": "ok",
                "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{component}"}}},
            }
        },
    }


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Over the line", "version": "1.0.0"},
    "paths": {
        "/huge": {"get": get_operation("getHuge", "Huge")},
        "/plain": {"get": get_operation("getPlain", "Plain")},
        "/near": {"get": get_operation("getNear", "Near")},
        "/mixed": {"get": get_operation("getMixed", "Mixed")},
    },
    "components": {
        "schemas": {
            "Huge": {"type": "string", "description": hello(HUGE_WORDS)},
            "Plain": {"type": "string", "description": hello(PLAIN_WORDS)},
            "Near": {"type": "string", "description": hello(NEAR_WORDS)},
            "Mixed": {
                "type": "object",
                "description": hello(MIXED_WORDS),
                "properties": {f"p{index}": {"type": "object", "example": EXAMPLE} for index in range(MIXED_COPIES)},
            },
        }
    },
}


@pytest.fixture(scope="module")
def inline_stub_renders():
    """Each operation of the document rendered under inline-stub, by its short name, then by serialisation."""
    graph = OpenApiAdapter().build(copy.deepcopy(DOCUMENT), NAME, SHA)
    return {name: render_operation(graph, operation, "inline-stub") for name, operation in OPERATIONS.items()}


def test_line_is_131072_o200k_base_tokens():
    assert LINE == 131_072


# Each render written and counted over the line, with the fewest o200k_base tokens its hello text guarantees.
COUNTED_OVER_THE_LINE = [
    pytest.param("huge", "minified", 221_264, id="huge-minified-always-written"),
    pytest.param("huge", "pretty", 221_264, id="huge-pretty-always-written"),
    pytest.param("plain", "minified", 150_000, id="plain-minified"),
    pytest.param("plain", "pretty", 150_000, id="plain-pretty"),
    pytest.param("plain", "unquoted", 150_000, id="plain-unquoted-over-the-line-by-its-own-count"),
    pytest.param("mixed", "minified", 131_073, id="mixed-minified"),
    pytest.param("mixed", "pretty", 131_073, id="mixed-pretty"),
    pytest.param("near", "minified", 134_000, id="near-minified"),
    pytest.param("near", "pretty", 134_000, id="near-pretty"),
    pytest.param("near", "unquoted", 134_000, id="near-unquoted-written-under-the-bound"),
    pytest.param("near", "yaml", 134_000, id="near-yaml-written-under-the-bound"),
    pytest.param("near", "ts-like", 134_000, id="near-ts-like-written-under-the-bound"),
    pytest.param("near", "flat-paths", 134_000, id="near-flat-paths-written-under-the-bound"),
]

# Each serialisation requirement 80's bound rules out by the operation's minified count.
RULED_OUT = [
    pytest.param("huge", "yaml", id="huge-yaml"),
    pytest.param("huge", "ts-like", id="huge-ts-like"),
    pytest.param("huge", "flat-paths", id="huge-flat-paths"),
    pytest.param("huge", "unquoted", id="huge-unquoted-minified-over-the-line-over-three-quarters"),
    pytest.param("plain", "yaml", id="plain-yaml"),
    pytest.param("plain", "ts-like", id="plain-ts-like"),
    pytest.param("plain", "flat-paths", id="plain-flat-paths"),
    pytest.param("mixed", "yaml", id="mixed-yaml"),
    pytest.param("mixed", "ts-like", id="mixed-ts-like"),
    pytest.param("mixed", "flat-paths", id="mixed-flat-paths"),
]


@pytest.mark.parametrize(("operation", "serialisation", "at_least"), COUNTED_OVER_THE_LINE)
def test_render_over_the_line_keeps_its_o200k_base_count_and_its_mark(
    operation, serialisation, at_least, inline_stub_renders
):
    render = inline_stub_renders[operation][serialisation]
    assert (render.is_over_the_line, render.tokens >= at_least) == (True, True)


@pytest.mark.parametrize(("operation", "serialisation"), RULED_OUT)
def test_serialisation_the_bound_rules_out_is_over_the_line_with_no_count(
    operation, serialisation, inline_stub_renders
):
    render = inline_stub_renders[operation][serialisation]
    assert (render.tokens, render.is_over_the_line) == (None, True)


# Every operation and every serialisation at least once, counted and ruled out alike: none is sendable.
OVER_THE_LINE = [
    pytest.param("huge", "pretty", id="huge-pretty"),
    pytest.param("huge", "unquoted", id="huge-unquoted"),
    pytest.param("plain", "minified", id="plain-minified"),
    pytest.param("plain", "yaml", id="plain-yaml"),
    pytest.param("near", "ts-like", id="near-ts-like"),
    pytest.param("near", "pretty", id="near-pretty"),
    pytest.param("mixed", "flat-paths", id="mixed-flat-paths"),
    pytest.param("mixed", "minified", id="mixed-minified"),
]


@pytest.mark.parametrize(("operation", "serialisation"), OVER_THE_LINE)
def test_render_over_the_line_is_never_round_trip_checked(operation, serialisation, inline_stub_renders):
    assert inline_stub_renders[operation][serialisation].is_round_trip is None


def test_unquoted_render_is_sendable_by_its_own_count_when_minified_is_between_the_line_and_its_bound(
    inline_stub_renders,
):
    # getMixed's minified render is over the line (test above, mixed-minified); its unquoted text holds the 70,000
    # words and about 54,000 tokens of examples, under 131,072.
    render = inline_stub_renders["mixed"]["unquoted"]
    assert (render.is_over_the_line, 70_000 <= render.tokens <= 131_072) == (False, True)
