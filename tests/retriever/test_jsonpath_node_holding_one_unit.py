"""A JSONPath match on a node outside every unit that holds exactly one outermost unit belongs to that unit: the hit is the
unit, the match reported at the unit's root, and aggregate counts it once. A unit nested in that unit does not make the
node hold two.

The document is the SBOM of linked_fixtures.py with one more component, jq, which holds a component of its own
(oniguruma), wrapped in objects that are no unit.
"""

import copy

import pytest
from linked_fixtures import SBOM, build_sbom

JQ = "/extra/wrapped/components/0"
WRAPPED = copy.deepcopy(SBOM)
WRAPPED["extra"] = {
    "wrapped": {
        "components": [
            {
                "bom-ref": "pkg:jq",
                "name": "jq",
                "licence": "MIT",
                "size": 3,
                "released": "2021-06-01",
                "components": [
                    {
                        "bom-ref": "pkg:oniguruma",
                        "name": "oniguruma",
                        "licence": "BSD-2-Clause",
                        "size": 2,
                        "released": "2020-02-10",
                    }
                ],
            }
        ]
    }
}
NODES = [
    pytest.param("$.extra", id="object-node"),
    pytest.param("$.extra.wrapped.components", id="list-node"),
]


@pytest.fixture(scope="module")
def wrapped():
    return build_sbom(WRAPPED)


def list_wrapped_units(retriever):
    """The pointers of the units under /extra, sorted."""
    pointers = (unit.id.partition("#")[2] for unit in retriever.graph.units)
    return sorted(pointer for pointer in pointers if pointer.startswith("/extra/"))


@pytest.mark.parametrize("path", NODES)
def test_path_to_a_node_holding_one_outermost_unit_is_answered_by_it(wrapped, path):
    assert list_wrapped_units(wrapped) == [JQ, f"{JQ}/components/0"]
    hits = wrapped.search(jsonpath=path)
    assert [(hit.pointer, hit.matches) for hit in hits] == [(JQ, (JQ,))]


@pytest.mark.parametrize("path", NODES)
def test_aggregate_over_a_node_holding_one_outermost_unit_counts_it(wrapped, path):
    assert list_wrapped_units(wrapped) == [JQ, f"{JQ}/components/0"]
    assert wrapped.aggregate(jsonpath=path).units == 1
