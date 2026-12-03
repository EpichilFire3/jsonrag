"""The search tool's answer is at most 8,000 o200k_base tokens: whole hits in their order, then a line that counts the hits
left out (core-promotion spec, requirement 76).

No source gives the layout of the answer, so a hit is found by the word that ends its description, and a count by its
number. A text of n words of "hello" is n tokens. No path, word or key here has a digit or the word the last line must
hold.
"""

import json
import re
from string import ascii_lowercase

import pytest
from matching_fixtures import count, hello

from jsonrag import OpenAPI30Retriever

CAP = 8000
DONE = {"200": {"description": "Done"}}
SHEDS = ascii_lowercase[:10]
ANNEXED = SHEDS[:4]


def describe(paths, schemas=None):
    return {
        "openapi": "3.0.3",
        "info": {"title": "Depot", "version": "one"},
        "paths": paths,
        "components": {"schemas": schemas or {}},
    }


def write_shed(letter):
    """About 2,000 tokens, so three fit under 8,000 and a fourth does not."""
    words = "repository annex" if letter in ANNEXED else "repository"
    return {"get": {"description": f"{words} {hello(2000)} end-of-{letter}", "responses": DONE}}


DEPOT = describe(
    {
        **{f"/shed-{letter}": write_shed(letter) for letter in SHEDS},
        "/shelf": {"get": {"description": "annex end-of-k", "responses": DONE}},
    }
)


@pytest.fixture(scope="module")
def depot():
    return OpenAPI30Retriever(json.dumps(DEPOT))


def list_ends(text):
    """The word that ends each description the text holds, in order."""
    return re.findall(r"end-of-[a-k]", text)


def read_numbers(text):
    """Every whole number in a text, a thousands separator left out."""
    return [int(digits) for digits in re.findall(r"\d+", text.replace(",", ""))]


def read_last_line(text):
    return text.rstrip().splitlines()[-1]


def test_answer_over_the_cap_holds_the_first_hits_whole_and_counts_the_rest(depot):
    first_three = [end for hit in depot.search("repository")[:3] for end in list_ends(hit.text)]
    text, is_error = depot.call_tool("search", {"keyword": "repository"})
    last = read_last_line(text)
    assert (count(text) <= CAP, is_error) == (True, False)
    assert (len(first_three), list_ends(text), text.count(hello(2000))) == (3, first_three, 3)
    assert (7 in read_numbers(last), "limit" in last.lower()) == (True, True)


def test_search_of_the_retriever_returns_every_hit_to_its_limit(depot):
    hits = depot.search("repository")
    assert sorted(hit.pointer for hit in hits) == [f"/paths/~1shed-{letter}/get" for letter in SHEDS]
    assert [hit.is_pruned for hit in hits] == [False] * 10


def test_hit_after_the_first_that_does_not_fit_is_left_out_though_it_would_fit(depot):
    # In document order: four of 2,000 tokens, then one of a few.
    text, _ = depot.call_tool("search", {"keyword": "annex", "sort": "document"})
    assert (list_ends(text), 2 in read_numbers(read_last_line(text))) == (["end-of-a", "end-of-b", "end-of-c"], True)


def test_hits_that_all_fit_have_no_line_about_the_limit(depot):
    text, _ = depot.call_tool("search", {"keyword": "repository", "limit": 3})
    assert (len(list_ends(text)), "limit" in text.lower()) == (3, False)


# A path of at least 900 tokens, so twenty pointers that hold it are over 8,000 together.
LONG = "-".join(["hello"] * 900)
TWENTY = ascii_lowercase[:20]
BOLT = {"type": "string", "description": "A galvanised bolt"}
ANSWERS_BOLT = {
    "200": {"description": "Done", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Bolt"}}}}
}


@pytest.mark.parametrize(
    ("document", "pointer"),
    [
        pytest.param(
            describe({f"/{LONG}": {"get": {"x-notes": ["A galvanised note"] * 20, "responses": DONE}}}),
            rf"/paths/~1{LONG}/get/x-notes/\d+",
            id="matches",
        ),
        pytest.param(
            describe({f"/{LONG}-{letter}": {"get": {"responses": ANSWERS_BOLT}} for letter in TWENTY}, {"Bolt": BOLT}),
            rf"/paths/~1{LONG}-[a-t]/get",
            id="operations-that-reach-it",
        ),
    ],
)
def test_pointer_lines_of_the_first_hit_are_shortened_to_the_cap(document, pointer):
    text, is_error = OpenAPI30Retriever(json.dumps(document)).call_tool("search", {"keyword": "galvanised"})
    listed = re.findall(pointer, text)
    beside = " ".join(re.sub(pointer, " ", line) for line in text.splitlines() if re.search(pointer, line))
    assert (count(text) <= CAP, "galvanised" in text, is_error) == (True, True, False)
    assert (0 < len(listed) < 20, 20 - len(listed) in read_numbers(beside)) == (True, True)
