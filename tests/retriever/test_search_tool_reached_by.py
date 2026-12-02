"""The search tool's text names at most 20 of the operations that reach a hit, in the hit's own order, and counts the
rest; the hit of the retriever's own search names them all (the ruling on ticket #119).

Every operation refers to one shared schema, the only place "galvanised" is in. The paths have no digits and are written
in reverse order of name, so a number beside the pointers is a count, and a list put in another order is seen.
"""

import json
import re
from string import ascii_lowercase

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever

OPERATION = re.compile(r"/paths/~1bay-[a-z]/get")


def describe(letters):
    """A document with one operation per letter, each answering with the shared schema."""
    schema = {"$ref": "#/components/schemas/Bolt"}
    responses = {"200": {"description": "Done", "content": {"application/json": {"schema": schema}}}}
    return {
        "openapi": "3.0.3",
        "info": {"title": "Depot", "version": "1.0.0"},
        "paths": {f"/bay-{letter}": {"get": {"responses": responses}} for letter in reversed(letters)},
        "components": {"schemas": {"Bolt": {"type": "string", "description": "A galvanised bolt"}}},
    }


@pytest.mark.parametrize(
    ("operations", "counts"),
    [
        pytest.param(20, [], id="20-listed-whole"),
        pytest.param(25, ["5"], id="25-with-5-counted"),
    ],
)
def test_search_tool_names_20_operations_that_reach_a_hit_and_counts_the_rest(operations, counts):
    letters = ascii_lowercase[:operations]
    depot = OpenAPI30Retriever(json.dumps(describe(letters)))

    [hit] = depot.search("galvanised")
    assert sorted(hit.reached_by) == [f"/paths/~1bay-{letter}/get" for letter in letters]

    text, is_error = depot.call_tool("search", {"keyword": "galvanised"})
    [line] = [line for line in text.splitlines() if "reached by" in line]
    assert (OPERATION.findall(line), is_error) == (list(hit.reached_by[:20]), False)
    assert re.findall(r"\d+", OPERATION.sub("", line)) == counts
