"""The explicit tools over a fixture index (.epf3/spec/p3-agent-card.md, Behaviour 2 and 9, Failure 56; ticket #103
criterion 5).

find_operations(query, method?, tag?) lists up to 10 operations ranked by the retrieval core, among those with the
method and the tag when given; get_operation(id) is the operation's default render (inline-stub, unquoted, under 4k);
expand_ref(pointer) renders one component; search_text(query) lists up to 10 operations by bm25-ident, never one that
matches nothing. A call with an unknown operation id, a pointer that does not resolve, arguments that do not parse, or a
tool the cell does not have is answered with an error message naming the problem.

Each test answers one call through answer_call. The rooms document holds eleven operations that all match "grooming
room", one more than a tool lists; each listed line carries its operation's path, so the lines naming a /rooms/ path
count the operations listed. In the kennels document "microchip" is only in getDog's description and "Brightwater" only
in the Kennel component's, which listKennels references.
"""

import pytest
from agent_fixtures import (
    COMPONENT_WORD,
    DOG_ID,
    KENNEL_POINTER,
    LIST_KENNELS_ID,
    MISSING_POINTER,
    OPERATION_WORD,
    UNKNOWN_ID,
    build_list,
)

from jsonrag_eval.pinned import ToolCall
from p3_agent.tools import answer_call

EXPLICIT = ("find_operations", "get_operation", "expand_ref", "search_text")

# (tools the cell has, tool called, arguments text, what the error names)
NAMED_ERRORS = [
    pytest.param(EXPLICIT, "get_operation", f'{{"id": "{UNKNOWN_ID}"}}', UNKNOWN_ID, id="unknown-operation-id"),
    pytest.param(
        EXPLICIT, "expand_ref", f'{{"pointer": "{MISSING_POINTER}"}}', MISSING_POINTER, id="unresolvable-pointer"
    ),
    pytest.param(
        ("find_operations",), "get_operation", f'{{"id": "{DOG_ID}"}}', "get_operation", id="tool-the-cell-lacks"
    ),
    pytest.param((), "search_text", '{"query": "kennel"}', "search_text", id="cell-with-no-tools"),
]

BAD_ARGUMENTS = [
    pytest.param('{"id": ', id="unparseable"),
    pytest.param("", id="empty-text"),
    pytest.param(f'["{LIST_KENNELS_ID}"]', id="array-for-object"),
    pytest.param('{"id": 5}', id="number-for-string"),
    pytest.param("{}", id="id-missing"),
]


def call(name, arguments):
    """One tool call as the model wrote it."""
    return ToolCall(id="call-1", name=name, arguments=arguments)


def count_room_lines(text):
    """How many lines of a tool's answer name a /rooms/ path."""
    return sum("/rooms/r" in line for line in text.splitlines())


def test_find_operations_lists_at_most_ten_operations(rooms_index):
    text, _ = answer_call(call("find_operations", '{"query": "grooming room"}'), EXPLICIT, rooms_index, build_list)
    assert count_room_lines(text) == 10


def test_search_text_lists_at_most_ten_operations(rooms_index):
    text, _ = answer_call(call("search_text", '{"query": "grooming room"}'), EXPLICIT, rooms_index, build_list)
    assert count_room_lines(text) == 10


def test_find_operations_keeps_only_the_method_given(kennels_index):
    arguments = '{"query": "kennel", "method": "POST"}'
    text, _ = answer_call(call("find_operations", arguments), EXPLICIT, kennels_index, build_list)
    assert ("/kennel-openings" in text, "/kennels" in text, "/dogs/{dogId}" in text) == (True, False, False)


def test_find_operations_keeps_only_the_tag_given(kennels_index):
    arguments = '{"query": "kennel", "tag": "dogs"}'
    text, _ = answer_call(call("find_operations", arguments), EXPLICIT, kennels_index, build_list)
    assert ("/dogs/{dogId}" in text, "/kennels" in text, "/kennel-openings" in text) == (True, False, False)


def test_search_text_does_not_list_an_operation_that_matches_nothing(kennels_index):
    text, _ = answer_call(call("search_text", '{"query": "microchip"}'), EXPLICIT, kennels_index, build_list)
    assert ("/dogs/{dogId}" in text, "/kennels" in text, "/kennel-openings" in text) == (True, False, False)


def test_get_operation_returns_the_operation_render(kennels_index):
    text, is_error = answer_call(call("get_operation", f'{{"id": "{DOG_ID}"}}'), EXPLICIT, kennels_index, build_list)
    assert (OPERATION_WORD in text, is_error) == (True, False)


def test_get_operation_default_render_inlines_the_referenced_component(kennels_index):
    arguments = f'{{"id": "{LIST_KENNELS_ID}"}}'
    text, _ = answer_call(call("get_operation", arguments), EXPLICIT, kennels_index, build_list)
    assert COMPONENT_WORD in text


def test_get_operation_render_is_unquoted(kennels_index):
    text, _ = answer_call(call("get_operation", f'{{"id": "{DOG_ID}"}}'), EXPLICIT, kennels_index, build_list)
    assert ('"operationId"' in text, "operationId" in text) == (False, True)


def test_expand_ref_returns_the_component_render(kennels_index):
    arguments = f'{{"pointer": "{KENNEL_POINTER}"}}'
    text, is_error = answer_call(call("expand_ref", arguments), EXPLICIT, kennels_index, build_list)
    assert (COMPONENT_WORD in text, is_error) == (True, False)


@pytest.mark.parametrize(("tools", "name", "arguments", "named"), NAMED_ERRORS)
def test_tool_error_names_the_problem(tools, name, arguments, named, kennels_index):
    text, is_error = answer_call(call(name, arguments), tools, kennels_index, build_list)
    assert (is_error, named in text) == (True, True)


@pytest.mark.parametrize("arguments", BAD_ARGUMENTS)
def test_tool_call_with_bad_arguments_is_an_error(arguments, kennels_index):
    _, is_error = answer_call(call("get_operation", arguments), EXPLICIT, kennels_index, build_list)
    assert is_error is True
