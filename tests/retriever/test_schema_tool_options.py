"""The search_options tool answers in at most 4,000 o200k_base tokens, and the retriever method returns everything
(core-promotion spec, requirement 70).

CATALOGUE has 1,200 keys that occur once, `x-filler-aaa` onwards, more than fit the cap at any layout that names them:
each name alone is several tokens. `x-zebra` occurs three times, after all of them in document order and by name. None
of these names holds a digit, so a number in the answer is a count.
"""

import json
import re
from itertools import islice, product
from string import ascii_lowercase

import pytest
from matching_fixtures import count

from jsonrag.openapi_retrievers import OpenAPI30Retriever

DONE = {"default": {"description": "Done"}}
FILLERS = ["x-filler-" + "".join(letters) for letters in islice(product(ascii_lowercase, repeat=3), 1200)]
ZEBRA = {"x-zebra": "stripes", "responses": DONE}


def describe(operations, schemas):
    return {
        "openapi": "3.0.3",
        "info": {"title": "Catalogue", "version": "1.0.0"},
        "paths": {f"/{name}": {"get": operation} for name, operation in operations.items()},
        "components": {"schemas": schemas},
    }


CATALOGUE = describe(
    {
        "shelves": {"tags": ["billing"], **dict.fromkeys(FILLERS, "some text"), "responses": DONE},
        "lions": ZEBRA,
        "tigers": ZEBRA,
        "zebras": ZEBRA,
    },
    {"Item": {"properties": {"serial": {"type": "integer", "format": "int64"}}}},
)


@pytest.fixture(scope="module")
def catalogue():
    return OpenAPI30Retriever(json.dumps(CATALOGUE))


@pytest.fixture(scope="module")
def answer(catalogue):
    """The text of the search_options tool's answer."""
    return catalogue.call_tool("search_options", {}).text


def names_key(text, key):
    """Whether a text holds the key as a whole word."""
    return re.search(rf"(?<![\w-]){re.escape(key)}(?![\w-])", text) is not None


def test_answer_is_filled_up_to_the_cap(answer):
    # The next key would pass the cap, and one key is far under 100 tokens.
    assert 3900 < count(answer) <= 4000


def test_most_frequent_key_comes_before_the_keys_that_occur_once(answer):
    assert -1 < answer.find("x-zebra") < answer.find("x-filler-")


@pytest.mark.parametrize(
    "option",
    [
        pytest.param("relevance", id="sort"),
        pytest.param("int64", id="datatype"),
        pytest.param("billing", id="value-of-a-declared-key"),
    ],
)
def test_sorts_datatypes_and_declared_keys_come_before_the_ordinary_keys(answer, option):
    assert -1 < answer.find(option) < answer.find("x-zebra")


def test_answer_counts_the_keys_left_out(catalogue, answer):
    left_out = [key for key in catalogue.search_options().keys if not names_key(answer, key)]
    assert (len(left_out) > 100, str(len(left_out)) in re.findall(r"\d+", answer)) == (True, True)


def test_method_returns_every_key(catalogue):
    assert set(FILLERS) - set(catalogue.search_options().keys) == set()


def test_cap_holds_when_the_declared_values_alone_pass_it():
    tags = [name.replace("x-filler", "tag") for name in FILLERS]
    retriever = OpenAPI30Retriever(json.dumps(describe({"shelves": {"tags": tags, "responses": DONE}}, {})))
    text, is_error = retriever.call_tool("search_options", {})
    assert (count(text) <= 4000, "relevance" in text, is_error) == (True, True, False)
