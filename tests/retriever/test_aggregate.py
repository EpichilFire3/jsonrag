"""`aggregate`: counts, sum, mean and nearest-rank percentiles of a value over the units search selects, grouped by a key
(generalization spec, Behaviour 26 and 27, Failure 39).

SBOM and its table of values are in linked_fixtures. Its five components are the primary units; its three dependency
entries are units of another type, which a selection of no argument leaves out.
"""

import re

import pytest
from linked_fixtures import CURL, GIT, OPENSSL, ZLIB, build_sbom

from jsonrag.search_arguments import SearchRefused


@pytest.fixture(scope="module")
def sbom():
    return build_sbom()


def build_catalogue(units):
    """A document of components two to a family, in order: 40 units make 20 families, 41 add a 21st with one unit."""
    components = [
        {"bom-ref": f"pkg:c{number:02d}", "name": f"c{number:02d}", "family": f"fam{number // 2:02d}"}
        for number in range(units)
    ]
    return build_sbom({"components": components})


def read_statistics(aggregation):
    statistics = aggregation.statistics
    return (aggregation.units, statistics.values, statistics.not_numbers, statistics.sum, statistics.mean)


@pytest.mark.parametrize(
    ("arguments", "units", "names"),
    [
        pytest.param({"keyword": "apache"}, 1, ["openssl"], id="keyword"),
        pytest.param({"jsonpath": "$.components[?@.size > 20]"}, 3, ["git", "nginx", "openssl"], id="jsonpath"),
        pytest.param({"filters": [{"key": "licence", "equals": "MIT"}]}, 2, ["curl", "git"], id="filters"),
        pytest.param({"links_to": OPENSSL}, 3, ["curl", "git", "nginx"], id="links-to"),
        pytest.param({"linked_from": CURL}, 2, ["openssl", "zlib"], id="linked-from"),
        pytest.param(
            {"links_to": OPENSSL, "filters": [{"key": "licence", "equals": "MIT"}]},
            2,
            ["curl", "git"],
            id="links-and-filters",
        ),
        pytest.param({"within": f"{CURL}/components"}, 1, ["zlib"], id="within-alone"),
    ],
)
def test_aggregate_covers_the_units_search_selects(sbom, arguments, units, names):
    aggregation = sbom.aggregate(**arguments, group="name")
    assert (aggregation.units, sorted(group.key for group in aggregation.groups)) == (units, names)


def test_aggregate_without_a_selection_covers_every_primary_unit(sbom):
    assert sbom.aggregate().units == 5


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param("size", (5, 5, 0, 110, pytest.approx(22.0)), id="numbers"),
        # zlib has no score: it is a unit and adds no value. 7.5 + 9 + 4 = 20.5 over 3 numbers.
        pytest.param("score", (5, 4, 1, pytest.approx(20.5), pytest.approx(6.833333)), id="numbers-beside-a-string"),
        # git has two licences.
        pytest.param("licence", (5, 6, 6, None, None), id="strings-only-has-no-sum-or-mean"),
    ],
)
def test_value_statistics_are_over_the_units_values(sbom, value, expected):
    assert read_statistics(sbom.aggregate(value=value)) == expected


def test_unit_with_two_group_values_counts_in_both_groups(sbom):
    aggregation = sbom.aggregate(value="size", group="licence")
    groups = {group.key: (group.units, group.statistics.sum) for group in aggregation.groups}
    assert groups == {
        "MIT": (2, 40),
        "Apache-2.0": (1, 40),
        "BSD-2-Clause": (1, 25),
        "GPL-2.0": (1, 30),
        "Zlib": (1, 5),
    }


def test_value_counts_once_for_the_innermost_unit_around_it(sbom):
    aggregation = sbom.aggregate(value="size", group="name")
    groups = {group.key: (group.units, group.statistics.values, group.statistics.sum) for group in aggregation.groups}
    assert groups == {
        "openssl": (1, 1, 40),
        "curl": (1, 1, 10),
        "zlib": (1, 1, 5),
        "nginx": (1, 1, 25),
        "git": (1, 1, 30),
    }


@pytest.mark.parametrize(
    ("units", "expected"),
    [
        pytest.param(40, (20, 20, 0, False), id="20-groups"),
        pytest.param(41, (20, 21, 1, False), id="21-groups"),
    ],
)
def test_groups_past_the_top_20_are_counted_as_left_out(units, expected):
    aggregation = build_catalogue(units).aggregate(group="family")
    keys = {group.key for group in aggregation.groups}
    assert (len(aggregation.groups), aggregation.group_count, aggregation.units_left_out, "fam20" in keys) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            "size",
            [
                (0, 5, f"{ZLIB}/size"),
                (30, 10, f"{CURL}/size"),
                (50, 25, "/components/2/size"),
                (100, 40, f"{OPENSSL}/size"),
            ],
            id="numbers",
        ),
        pytest.param(
            "released",
            [
                (0, "2022-05-09", f"{GIT}/released"),
                (30, "2023-11-15", f"{CURL}/released"),
                (50, "2024-03-01", f"{OPENSSL}/released"),
                (100, "2025-01-30", f"{ZLIB}/released"),
            ],
            id="iso-dates",
        ),
    ],
)
def test_percentile_is_a_value_of_the_document_with_its_pointer(sbom, value, expected):
    # Nearest rank over five values: 30 is rank ceil(1.5) = 2, where interpolation would give no value of the document.
    statistics = sbom.aggregate(value=value, percentiles=[0, 30, 50, 100]).statistics
    found = sorted((entry.percentile, entry.value, entry.pointer) for entry in statistics.percentiles)
    assert found == expected


def test_percentile_of_a_place_holding_numbers_and_strings_is_refused_with_the_two_counts(sbom):
    with pytest.raises(SearchRefused) as refusal:
        sbom.aggregate(value="score", percentiles=[50])
    # Three numbers (openssl, curl, git) and one string (nginx).
    assert {"3", "1"} <= set(re.findall(r"\d+", str(refusal.value)))


@pytest.mark.parametrize(
    ("arguments", "name"),
    [
        pytest.param({"value": "size", "percentiles": [-1]}, "percentiles", id="percentile-below-0"),
        pytest.param({"value": "size", "percentiles": [101]}, "percentiles", id="percentile-above-100"),
        pytest.param({"percentiles": [50]}, "percentile", id="percentile-without-a-value"),
    ],
)
def test_aggregate_refuses_what_it_cannot_honour(sbom, arguments, name):
    with pytest.raises(SearchRefused, match=name):
        sbom.aggregate(**arguments)


@pytest.mark.parametrize(
    ("arguments", "name", "closest"),
    [
        pytest.param({"value": "sise"}, "value", "size", id="value"),
        pytest.param({"group": "license"}, "group", "licence", id="group"),
    ],
)
def test_unknown_key_is_refused_with_the_closest(sbom, arguments, name, closest):
    with pytest.raises(SearchRefused, match=rf"\b{name}\b") as refusal:
        sbom.aggregate(**arguments)
    assert closest in str(refusal.value)


def test_selection_of_no_unit_gives_zero_units_and_no_statistics(sbom):
    aggregation = sbom.aggregate(keyword="quagga", value="size", percentiles=[50])
    assert (aggregation.units, aggregation.statistics) == (0, None)


def test_dictionary_form_refuses_a_percentile_above_100(sbom):
    with pytest.raises(SearchRefused, match="percentiles"):
        sbom.aggregate_arguments({"value": "size", "percentiles": [101]})
