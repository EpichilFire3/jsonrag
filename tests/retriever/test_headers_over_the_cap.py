"""A unit whose header line alone fills the 4,000-token cap has its header cut, in get, in expand and in a search hit,
so that no result is over the cap.

An operation's header is its method and path. A path of n words of "hello" is n o200k_base tokens and a few. The cut header
ends in a marker that gives the tokens cut; its layout is not specified, so the tests look for the number.
"""

import json
import re

import pytest
from matching_fixtures import count, find_pointer, hello

from jsonrag import OpenAPI30Retriever

LONG_PATH = f"/{hello(5000)}"
LONG_POINTER = find_pointer(LONG_PATH)


def describe(path):
    operation = {"summary": "Raises the anchor", "responses": {"200": {"description": "Done"}}}
    return json.dumps(
        {"openapi": "3.0.3", "info": {"title": "Boats", "version": "1.0.0"}, "paths": {path: {"get": operation}}}
    )


@pytest.fixture(scope="module")
def boats():
    return OpenAPI30Retriever(describe(LONG_PATH))


def is_marked_and_under_the_cap(result):
    """Marked as pruned, and at most 4,000 tokens by a count of its text."""
    return result.is_pruned and result.tokens == count(result.text) <= 4000


def read_cut(header):
    """The words a header kept and the whole numbers it holds."""
    return header.count("hello"), [int(digits) for digits in re.findall(r"\d+", header.replace(",", ""))]


# The header in full is the method, the path and the unit's id (spec Behaviour 1), and the id, the pointer, holds the
# path's words too. Each word is one token; the rest of the full header is the method, the slashes and the pointer's
# `/paths/~1` and `/get`. Where on the line the id sits is not fixed, so the tokens cut are known to within those few.
FULL_HEADER_WORDS = LONG_PATH.count("hello") + LONG_POINTER.count("hello")
FULL_HEADER_REST = count("GET /") + count(" /paths/~1/get")


def holds_the_tokens_cut(numbers, kept):
    """Whether one of the numbers is the tokens a header that kept `kept` words cut from the full header."""
    least = FULL_HEADER_WORDS - kept - 2
    return any(least <= number <= least + FULL_HEADER_REST + 4 for number in numbers)


@pytest.mark.parametrize("method", ["get", "expand"])
def test_header_over_the_cap_is_cut_with_the_number_of_tokens_cut(boats, method):
    result = getattr(boats, method)(LONG_POINTER)
    header = result.text.split("\n")[0]
    kept, numbers = read_cut(header)
    assert is_marked_and_under_the_cap(result)
    # The start of the header, up to the cap.
    assert (header.startswith(f"GET /{hello(3500)}"), holds_the_tokens_cut(numbers, kept)) == (True, True)


def test_header_that_fills_the_cap_still_gives_a_result_under_it():
    # Each word after the first adds one token, so this header is exactly 4,000 and leaves no room for the operation.
    path = f"/{hello(4001 - count('GET /hello'))}"
    assert count(f"GET {path}") == 4000
    result = OpenAPI30Retriever(describe(path)).get(find_pointer(path))
    assert is_marked_and_under_the_cap(result)


def test_header_of_a_search_hit_is_cut_the_same_way(boats):
    (hit,) = boats.search("anchor")
    kept, numbers = read_cut(hit.text.split("\n")[0])
    assert is_marked_and_under_the_cap(hit)
    assert (hit.pointer, hit.matches) == (LONG_POINTER, (f"{LONG_POINTER}/summary",))
    assert (0 < kept < 5000, holds_the_tokens_cut(numbers, kept)) == (True, True)


def test_search_tool_keeps_to_its_cap_when_the_pointer_alone_is_over_4000_tokens(boats):
    text, is_error = boats.call_tool("search", {"keyword": "anchor"})
    assert (0 < count(text) <= 8000, "GET /hello" in text, is_error) == (True, True, False)
