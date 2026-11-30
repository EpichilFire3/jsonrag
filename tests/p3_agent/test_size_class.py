"""The size class of a specification, and the pair every later list of it reads (.epf3/spec/p3-agent-card.md, Addendum 1
Behaviour 58 and 60).

A specification with at most 100 operations is small; one with more is large. An operation is one method of one path, so
a path with GET and POST holds two (ledger ruling R13). Every list built after stage 3a uses the pair chosen for its
specification's size class; choice_for is the seam the cells read (ledger ruling R18).

Each hand document is built through the real OpenAPI adapter and holds tiny operations only.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p3_agent.lists import size_class
from p3_agent.stage_3a import Choice, choice_for

SHA = "5e6f7a8b9c0d1e2f5e6f7a8b9c0d1e2f5e6f7a8b9c0d1e2f5e6f7a8b9c0d1e2f"


def document(paths, methods):
    """A document of the given number of paths, each holding one tiny operation per method given."""
    return {
        "openapi": "3.0.3",
        "info": {"title": f"Kennel Registry {paths}", "version": "1.0.0"},
        "paths": {
            f"/entry{number:03d}": {
                method: {
                    "operationId": f"{method}Entry{number:03d}",
                    "summary": f"Entry {number:03d}",
                    "responses": {"200": {"description": "ok"}},
                }
                for method in methods
            }
            for number in range(1, paths + 1)
        },
    }


def build_graph(paths, methods=("get",)):
    """The unit graph the OpenAPI adapter builds from the document of that many paths and methods."""
    name = f"registry-{paths}-{len(methods)}.json"
    return OpenApiAdapter().build(copy.deepcopy(document(paths, methods)), name, SHA)


@pytest.mark.parametrize(
    ("paths", "methods", "expected"),
    [
        pytest.param(100, ("get",), "small", id="100-operations-at-the-bound-small"),
        pytest.param(101, ("get",), "large", id="101-operations-one-over-large"),
        pytest.param(60, ("get", "post"), "large", id="120-operations-on-60-paths-large"),
    ],
)
def test_size_class_is_small_up_to_100_operations_and_large_above(paths, methods, expected):
    assert size_class(build_graph(paths, methods)) == expected


# The large class's pair first, and the two pairs distinct in budget and rule, so a wrong pick shows.
CHOICES = (
    Choice(size_class="large", budget=8_000, rule="equal-split", is_fallback=False),
    Choice(size_class="small", budget=4_000, rule="rank-greedy", is_fallback=False),
)


@pytest.mark.parametrize(
    ("paths", "expected"),
    [
        pytest.param(100, ("small", 4_000, "rank-greedy"), id="small-specification-at-the-bound"),
        pytest.param(101, ("large", 8_000, "equal-split"), id="large-specification-one-over"),
    ],
)
def test_every_later_list_reads_the_pair_of_its_specifications_size_class(paths, expected):
    choice = choice_for(CHOICES, build_graph(paths))
    assert (choice.size_class, choice.budget, choice.rule) == expected
