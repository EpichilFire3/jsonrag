"""A search hit is a pruned tree of at most 4,000 tokens: the routes to its matches first, then what the matches hold
(core-promotion spec, requirements 21, 56, 67 and 71).

The spec gives neither the count of elided siblings nor the marker of a cut string a layout, so the tests look for the
number. A text of n words of "hello" is n o200k_base tokens.
"""

import json
import re

import pytest
import tiktoken

from jsonrag.openapi_retrievers import OpenAPI31Retriever

O200K_BASE = tiktoken.get_encoding("o200k_base")


def hello(words):
    return " ".join(["hello"] * words)


DONE = {"200": {"description": "Done"}}
LONG_REFUND = f"refund {hello(3500)}"
SHORT_REFUND = f"refund {hello(1500)}"
CLOSED = {"$ref": "#/components/schemas/Address", "description": "Where the bill goes"}
DEPOT = {
    "openapi": "3.1.0",
    "info": {"title": "Depot", "version": "1.0.0"},
    "paths": {
        "/refunds": {
            "get": {"description": LONG_REFUND, "summary": SHORT_REFUND, "x-note": "refund last", "responses": DONE}
        },
        "/boats": {
            "get": {"summary": "Lists each anchor", "description": "One anchor per boat", "responses": DONE},
        },
    },
    "components": {
        "schemas": {
            # Two siblings before the match and three after it, with no digit anywhere.
            "Address": {
                "properties": {
                    "city": {"type": "string"},
                    "county": {"type": "string"},
                    "street": {"type": "string", "description": "Without the number"},
                    "country": {"type": "string"},
                    "planet": {"type": "string"},
                    "galaxy": {"type": "string"},
                }
            },
            "Person": {"properties": {"billing": CLOSED}},
            # The first match holds 6,000 tokens; the second is one short string after it.
            "Cargo": {
                "properties": {
                    "parcel": {
                        "description": hello(3000),
                        "properties": {"inner": {"type": "string", "description": hello(3000)}},
                    },
                    "late": {"type": "string", "description": "The last parcel"},
                }
            },
            "Code": {"type": "string", "enum": [f"code-{number:04d}" for number in range(2000)]},
        }
    },
}

ADDRESS = "/components/schemas/Address"
CARGO = "/components/schemas/Cargo"
CODE = "/components/schemas/Code"


@pytest.fixture(scope="module")
def depot():
    return OpenAPI31Retriever(json.dumps(DEPOT))


def read_numbers(text):
    """Every whole number in a text, a thousands separator left out."""
    return [int(digits) for digits in re.findall(r"\d+", text.replace(",", ""))]


def is_marked_and_under_the_cap(hit):
    """Marked as pruned, and at most 4,000 tokens by a count of its text."""
    return hit.is_pruned and hit.tokens == len(O200K_BASE.encode_ordinary(hit.text)) <= 4000


def test_hit_holds_the_route_to_its_match_with_siblings_counted(depot):
    (hit,) = depot.search("street", scope="keys")
    elided = [name for name in ("city", "county", "country", "planet", "galaxy") if name in hit.text]
    assert (hit.pointer, hit.value["properties"]["street"], elided) == (
        ADDRESS,
        {"type": "string", "description": "Without the number"},
        [],
    )
    assert sorted(read_numbers(hit.text)) == [2, 3]


def test_matches_of_one_operation_are_merged_into_one_tree(depot):
    (hit,) = depot.search("anchor")
    assert (hit.pointer, sorted(hit.matches), hit.value["summary"], hit.value["description"]) == (
        "/paths/~1boats/get",
        ["/paths/~1boats/get/description", "/paths/~1boats/get/summary"],
        "Lists each anchor",
        "One anchor per boat",
    )


def test_hit_carries_its_unquoted_text_with_its_token_count(depot):
    (hit,) = depot.search("anchor")
    assert ("One anchor per boat" in hit.text, '"description"' in hit.text) == (True, False)
    assert (hit.tokens, hit.is_pruned) == (len(O200K_BASE.encode_ordinary(hit.text)), False)


def test_reference_in_a_hit_stays_closed_with_its_sibling_keys(depot):
    (hit,) = depot.search("billing", scope="keys")
    assert hit.value == {"properties": {"billing": CLOSED}}


def test_route_to_a_later_match_is_kept_before_the_contents_of_an_earlier_one(depot):
    (hit,) = depot.search("parcel")
    assert is_marked_and_under_the_cap(hit)
    assert (sorted(hit.matches), hit.value["properties"]["late"]["description"]) == (
        [f"{CARGO}/properties/late/description", f"{CARGO}/properties/parcel"],
        "The last parcel",
    )


def test_longest_matched_string_is_cut_to_let_the_later_routes_in(depot):
    (hit,) = depot.search("refund", scope="values")
    description = hit.value["description"]
    assert is_marked_and_under_the_cap(hit)
    assert (hit.value["summary"], hit.value["x-note"]) == (SHORT_REFUND, "refund last")
    # 4,000 less the 1,500 of the summary leaves about 2,500, and only as much as needed is cut.
    assert description.startswith(f"refund {hello(2200)}")
    assert 3500 - description.count("hello") in read_numbers(description)


def test_matched_pointers_are_complete_when_the_tree_is_pruned(depot):
    (hit,) = depot.search(filters=[{"key": "enum", "prefix": "code-"}])
    assert is_marked_and_under_the_cap(hit)
    assert sorted(hit.matches) == sorted(f"{CODE}/enum/{number}" for number in range(2000))
