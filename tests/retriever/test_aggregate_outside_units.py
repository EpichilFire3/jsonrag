"""`aggregate` counts units only: a match that lies in no unit but the document's root adds no unit and no value, and
`search` still shows it at the root (generalization spec, Addendum 2, Behaviour 59; ticket criterion 11).

The documents use the SBOM metaschema and mapping of linked_fixtures. Two components have the licence MIT, and the document
itself states MIT, a size and a licence of no component beside its components, outside every unit.
"""

import json

import pytest
from linked_fixtures import SBOM_MAPPING, SBOM_METASCHEMA, bind, build_sbom, list_hits

MARKED_SBOM = {
    "licence": ["MIT", "CC0-1.0"],
    "size": 1000,
    "components": [
        {"name": "curl", "licence": "MIT", "size": 10},
        {"name": "git", "licence": "MIT", "size": 30},
        {"name": "zlib", "licence": "Zlib", "size": 5},
    ],
}
MIT = {"filters": [{"key": "licence", "equals": "MIT"}]}


@pytest.fixture(scope="module")
def marked():
    return build_sbom(MARKED_SBOM)


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(MIT, id="filter"),
        pytest.param({"keyword": "MIT"}, id="keyword"),
        pytest.param({"jsonpath": "$..[?@ == 'MIT']"}, id="jsonpath"),
    ],
)
def test_match_outside_every_unit_is_no_unit(marked, arguments):
    # Each selects MIT at three places: in two components and in the document's own licence list.
    assert marked.aggregate(**arguments).units == 2


def test_match_outside_every_unit_adds_no_value(marked):
    statistics = marked.aggregate(**MIT, value="size").statistics
    assert (statistics.values, statistics.sum) == (2, 40)


def test_match_outside_every_unit_adds_no_group(marked):
    aggregation = marked.aggregate(**MIT, group="licence")
    assert {group.key: group.units for group in aggregation.groups} == {"MIT": 2}


def test_only_match_outside_every_unit_gives_zero_units_and_no_statistics(marked):
    aggregation = marked.aggregate(filters=[{"key": "licence", "equals": "CC0-1.0"}], value="size")
    assert (aggregation.units, aggregation.statistics) == (0, None)


def test_aggregate_of_a_set_counts_no_match_outside_the_units_of_a_document():
    retriever = bind("SbomSetRetriever", SBOM_METASCHEMA, SBOM_MAPPING)([json.dumps(MARKED_SBOM)] * 2)
    assert retriever.aggregate(**MIT).units == 4


def test_search_shows_a_match_outside_every_unit_at_the_root(marked):
    assert list_hits(marked.search(**MIT)) == ["", "/components/0", "/components/1"]
