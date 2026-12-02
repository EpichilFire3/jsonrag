"""A node over 4,000 tokens with every reference left as a stub is returned as a pruned tree that fits (core-promotion
spec, requirements 14, 22 and 46).

Its nodes are kept breadth first, level by level and in document order within a level, until the next one would pass the
cap, and each elided run of siblings is replaced by a count. A string over 4,000 tokens by itself is cut, with a marker
that gives the number of tokens cut. The spec gives neither the count nor the marker a layout, so the tests look for the
number.

A text of n words of "hello" is n o200k_base tokens.
"""

import json
import re

import pytest
import tiktoken

from jsonrag.openapi_retrievers import OpenAPI30Retriever

O200K_BASE = tiktoken.get_encoding("o200k_base")


def hello(words):
    return " ".join(["hello"] * words)


HELLO_1500 = hello(1500)
HELLO_3000 = hello(3000)
HELLO_3900 = hello(3900)

SCHEMAS = {
    # Two texts of 1,500 tokens on the third level, and one of 3,000 below the first of them.
    "Ledger": {
        "type": "object",
        "properties": {
            "early": {
                "type": "object",
                "description": HELLO_1500,
                "properties": {"deep": {"type": "string", "description": f"Deepest {HELLO_3000}"}},
            },
            "late": {"type": "string", "description": HELLO_1500},
            "holder": {"$ref": "#/components/schemas/Holder"},
        },
    },
    "Holder": {"type": "string", "description": "Full legal name"},
    # Thirty texts of about 200 tokens on one level.
    "Form": {
        "type": "object",
        "properties": {
            f"field{number:02d}": {"type": "string", "description": f"Entry {number:02d} {hello(200)}"}
            for number in range(30)
        },
    },
    "Code": {"type": "string", "enum": [f"code-{number:04d}" for number in range(2000)]},
    "Essay": {"type": "string", "description": hello(4500)},
    "Letter": {"type": "string", "description": HELLO_3900},
}
REPORTS = {
    "openapi": "3.0.3",
    "info": {"title": "Reports", "version": "1.0.0"},
    "paths": {
        "/reports": {
            "get": {
                "operationId": "readReport",
                "description": hello(4500),
                "responses": {"200": {"description": "The report"}},
            }
        }
    },
    "components": {"schemas": SCHEMAS},
}

both_methods = pytest.mark.parametrize("method", ["get", "expand"])


@pytest.fixture(scope="module")
def reports():
    return OpenAPI30Retriever(json.dumps(REPORTS))


def is_marked_and_under_the_cap(result):
    """Marked as pruned, and at most 4,000 tokens by a count of its text."""
    return result.is_pruned and result.tokens == len(O200K_BASE.encode_ordinary(result.text)) <= 4000


def read_numbers(text):
    """Every whole number in a text, a thousands separator left out."""
    return [int(digits) for digits in re.findall(r"\d+", text.replace(",", ""))]


@both_methods
def test_node_over_the_cap_unexpanded_is_pruned_breadth_first(reports, method):
    result = getattr(reports, method)("/components/schemas/Ledger")
    properties = result.value["properties"]
    assert is_marked_and_under_the_cap(result)
    # Depth first, the 3,000 tokens under early would leave no room for late.
    assert (properties["early"]["description"], properties["late"]["description"]) == (HELLO_1500, HELLO_1500)
    assert ("Deepest" in result.text, "Full legal name" in result.text) == (False, False)


@both_methods
def test_pruned_level_keeps_its_first_nodes_in_document_order(reports, method):
    result = getattr(reports, method)("/components/schemas/Form")
    kept = [number for number in range(30) if f"Entry {number:02d}" in result.text]
    assert is_marked_and_under_the_cap(result)
    assert (kept, "field29" in result.text, result.text.count("hello")) == (
        list(range(len(kept))),
        True,
        200 * len(kept),
    )
    # The next text of about 200 tokens would pass the cap.
    assert result.tokens > 3500


@both_methods
def test_elided_run_of_siblings_is_replaced_by_its_count(reports, method):
    result = getattr(reports, method)("/components/schemas/Code")
    kept = re.findall(r"code-\d{4}", result.text)
    assert is_marked_and_under_the_cap(result)
    assert kept == [f"code-{number:04d}" for number in range(len(kept))]
    assert 2000 - len(kept) in read_numbers(re.sub(r"code-\d{4}", " ", result.text))


@both_methods
def test_string_over_the_cap_is_cut_with_the_number_of_tokens_cut(reports, method):
    result = getattr(reports, method)("/components/schemas/Essay/description")
    kept = result.value.count("hello")
    assert is_marked_and_under_the_cap(result)
    assert result.value.startswith(hello(3500))
    assert 4500 - kept in read_numbers(result.value[len(hello(kept)) :])


@both_methods
def test_string_under_the_cap_is_returned_whole(reports, method):
    result = getattr(reports, method)("/components/schemas/Letter/description")
    assert (result.value, result.is_pruned) == (HELLO_3900, False)


@both_methods
def test_long_string_in_a_pruned_operation_is_cut_to_the_room_left(reports, method):
    result = getattr(reports, method)("/paths/~1reports/get")
    description = result.value["description"]
    assert is_marked_and_under_the_cap(result)
    assert (result.value["operationId"], description.startswith(hello(3500))) == ("readReport", True)
    assert 4500 - description.count("hello") in read_numbers(description)
