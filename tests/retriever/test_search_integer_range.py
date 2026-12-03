"""A filter integer outside the signed 64-bit range is refused, naming the filter, by the search and in the same words by the
search tool (core-promotion spec, requirement 86). The range is -9223372036854775808 to 9223372036854775807.
"""

import json

import pytest

from jsonrag import OpenAPI30Retriever
from jsonrag.search_arguments import SearchRefused

WEIGHTS = "/paths/~1scales/get/x-weight"
SCALES = {
    "openapi": "3.0.3",
    "info": {"title": "Scales", "version": "1.0.0"},
    "paths": {"/scales": {"get": {"x-weight": [5, 10], "responses": {"200": {"description": "Done"}}}}},
}


@pytest.fixture(scope="module")
def scales():
    return OpenAPI30Retriever(json.dumps(SCALES))


@pytest.mark.parametrize(
    "condition",
    [
        pytest.param({"equals": 9223372036854775808}, id="equals-one-over"),
        pytest.param({"in": [5, 9223372036854775808]}, id="member-of-in-one-over"),
        pytest.param({"range": {"max": 9223372036854775808}}, id="upper-bound-one-over"),
        pytest.param({"range": {"min": -9223372036854775809}}, id="lower-bound-one-under"),
    ],
)
def test_integer_outside_64_bits_is_refused_in_the_same_words_by_the_tool(scales, condition):
    arguments = {"filters": [{"key": "x-weight", **condition}]}
    with pytest.raises(SearchRefused, match="filter") as refusal:
        scales.search(**arguments)
    assert tuple(scales.call_tool("search", arguments)) == (str(refusal.value), True)


def test_the_64_bit_bounds_themselves_are_searched(scales):
    bounds = {"min": -9223372036854775808, "max": 9223372036854775807}
    hits = scales.search(filters=[{"key": "x-weight", "range": bounds}])
    assert [sorted(hit.matches) for hit in hits] == [[f"{WEIGHTS}/0", f"{WEIGHTS}/1"]]
