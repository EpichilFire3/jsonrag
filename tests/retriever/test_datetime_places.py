"""A place the mapping lists as a datetime place: a range filter compares instants, a value at less than full precision is
a period matched on overlap, and a value or a bound with no offset is UTC. Aggregate orders datetimes as instants, gives
no sum or mean, and groups them by day, month or year by the date as written. Equals and prefix still match the text. A
value that is not a date stays text with one diagnostic. Removing the place from the list makes its values text again.

Every Bundle here (fhir_fixtures) holds Observations only, each with one effectiveDateTime, the place
Observation.effectiveDateTime. The range Bundle, with each value's instant or period in UTC:

    /observations/0  2020-05-03T23:30:00-04:00  2020-05-04 03:30
    /observations/1  2020-05-04T01:00:00Z       2020-05-04 01:00
    /observations/2  2020-05                    all of May 2020
    /observations/3  2020-04-30                 all of 30 April
    /observations/4  2020-06-01T12:00:00Z       2020-06-01 12:00
    /observations/5  2020-05-04T00:00:00        2020-05-04 00:00 (no offset)
    /observations/6  2020-05-03T21:00:00-04:00  2020-05-04 01:00, the instant of /observations/1 written otherwise
    /observations/7  2020-02-29                 all of 29 February (a leap day)
"""

import pytest
from fhir_fixtures import DATETIME_PLACE, bind_bundle_class, observe_at, save_and_load, write_bundle

from jsonrag.search_arguments import SearchRefused

RANGE_VALUES = (
    "2020-05-03T23:30:00-04:00",
    "2020-05-04T01:00:00Z",
    "2020-05",
    "2020-04-30",
    "2020-06-01T12:00:00Z",
    "2020-05-04T00:00:00",
    "2020-05-03T21:00:00-04:00",
    "2020-02-29",
)

# Each value's date as written, then in UTC where that differs:
#   0 2020-05-03T23:30:00-04:00  3 May (4 May in UTC)
#   1 2020-05-04T01:00:00Z       4 May
#   2 2020-05                    a month: in no daily group
#   3 2020                       a year: in no daily or monthly group
#   4 2020-12-31T22:00:00-03:00  31 December 2020 (1 January 2021 in UTC)
#   5 2020-05-04T23:00:00        4 May (no offset: grouped as written)
GROUP_VALUES = (
    "2020-05-03T23:30:00-04:00",
    "2020-05-04T01:00:00Z",
    "2020-05",
    "2020",
    "2020-12-31T22:00:00-03:00",
    "2020-05-04T23:00:00",
)

# In UTC by start: 2 (3 May 21:00), 3 (4 May from 00:00 to its end), 1 (4 May 01:00), 0 (4 May 03:30). As text the order
# is 0, 3, 1, 2; ordered by a period's end, 3 would come last.
ORDER_VALUES = (
    "2020-05-03T23:30:00-04:00",
    "2020-05-04T01:00:00Z",
    "2020-05-04T02:00:00+05:00",
    "2020-05-04",
)

NOT_A_DATE = "/observations/0/effectiveDateTime"


def build(values, datetime_places=(DATETIME_PLACE,)):
    return bind_bundle_class(datetime_places)(write_bundle(observe_at(*values)))


@pytest.fixture(scope="module")
def ranged():
    return build(RANGE_VALUES)


@pytest.fixture(scope="module")
def grouped():
    return build(GROUP_VALUES)


@pytest.fixture(scope="module")
def ordered():
    return build(ORDER_VALUES)


@pytest.fixture(scope="module")
def with_a_non_date():
    """2020-13-45 is no date; the second Observation's value is."""
    return build(("2020-13-45", "2020-05-04T01:00:00Z"))


def list_units(hits):
    return sorted(hit.pointer for hit in hits)


def search_range(retriever, bounds):
    return list_units(retriever.search(filters=[{"key": DATETIME_PLACE, "range": bounds}]))


@pytest.mark.parametrize(
    ("bounds", "units"),
    [
        pytest.param(
            {"min": "2020-05-04T00:00:00Z"},
            [
                "/observations/0",
                "/observations/1",
                "/observations/2",
                "/observations/4",
                "/observations/5",
                "/observations/6",
            ],
            id="from-an-instant-across-offsets",
        ),
        pytest.param(
            {"min": "2020-05-15"}, ["/observations/2", "/observations/4"], id="after-a-day-matches-the-month-period"
        ),
        pytest.param(
            {"min": "2020-05-04T01:00:00Z", "max": "2020-05-04T01:00:00Z"},
            ["/observations/1", "/observations/2", "/observations/6"],
            id="bounds-are-inclusive",
        ),
        pytest.param(
            {"max": "2020-05"},
            [
                "/observations/0",
                "/observations/1",
                "/observations/2",
                "/observations/3",
                "/observations/5",
                "/observations/6",
                "/observations/7",
            ],
            id="partial-max-ends-at-its-period-end",
        ),
        pytest.param(
            {"min": "2020-05-04T03:00:00"},
            ["/observations/0", "/observations/2", "/observations/4"],
            id="bound-without-offset-is-utc",
        ),
        pytest.param(
            {"min": "2020-05-03T23:00:00Z", "max": "2020-05-04T00:30:00Z"},
            ["/observations/2", "/observations/5"],
            id="value-without-offset-is-utc",
        ),
        pytest.param({"min": "2020-02-29", "max": "2020-02-29"}, ["/observations/7"], id="leap-day"),
    ],
)
def test_range_on_a_datetime_place_compares_instants(ranged, bounds, units):
    assert search_range(ranged, bounds) == units


@pytest.mark.parametrize(
    "bounds",
    [
        pytest.param({"min": "2020-13"}, id="month-13"),
        pytest.param({"max": "2020-02-30"}, id="thirtieth-of-february"),
        pytest.param({"min": "May 2020"}, id="words"),
    ],
)
def test_range_bound_that_is_not_iso_8601_is_refused_naming_it(ranged, bounds):
    (bound,) = bounds.values()
    with pytest.raises(SearchRefused) as refusal:
        ranged.search(filters=[{"key": DATETIME_PLACE, "range": bounds}])
    assert bound in str(refusal.value)


@pytest.mark.parametrize(
    ("condition", "units"),
    [
        # /observations/6 is the same instant, written in another offset.
        pytest.param({"equals": "2020-05-04T01:00:00Z"}, ["/observations/1"], id="equals"),
        pytest.param({"prefix": "2020-05-04"}, ["/observations/1", "/observations/5"], id="prefix-of-a-day"),
        # /observations/0 and /observations/6 fall on 4 May in UTC; their text starts with 3 May.
        pytest.param({"prefix": "2020-05-03"}, ["/observations/0", "/observations/6"], id="prefix-of-the-written-day"),
    ],
)
def test_string_filter_on_a_datetime_place_matches_its_text(ranged, condition, units):
    assert list_units(ranged.search(filters=[{"key": DATETIME_PLACE, **condition}])) == units


@pytest.mark.parametrize(
    ("group_by", "groups", "without_group"),
    [
        pytest.param("day", {"2020-05-03": 1, "2020-05-04": 2, "2020-12-31": 1}, 2, id="day"),
        pytest.param("month", {"2020-05": 4, "2020-12": 1}, 1, id="month"),
        pytest.param("year", {"2020": 6}, 0, id="year"),
    ],
)
def test_aggregate_groups_a_datetime_place_by_the_date_as_written(grouped, group_by, groups, without_group):
    aggregation = grouped.aggregate(group=DATETIME_PLACE, group_by=group_by)
    found = {group.key: group.units for group in aggregation.groups}
    assert (found, aggregation.units_without_group) == (groups, without_group)


def test_percentiles_of_a_datetime_place_order_instants_and_periods_by_their_start(ordered):
    statistics = ordered.aggregate(value=DATETIME_PLACE, percentiles=[0, 50, 75, 100]).statistics
    found = sorted((entry.percentile, entry.value, entry.pointer) for entry in statistics.percentiles)
    # Nearest rank over four values: 50 is rank 2, 75 rank 3.
    assert found == [
        (0, "2020-05-04T02:00:00+05:00", "/observations/2/effectiveDateTime"),
        (50, "2020-05-04", "/observations/3/effectiveDateTime"),
        (75, "2020-05-04T01:00:00Z", "/observations/1/effectiveDateTime"),
        (100, "2020-05-03T23:30:00-04:00", "/observations/0/effectiveDateTime"),
    ]


def test_datetime_place_gives_no_sum_or_mean_and_counts_its_values_as_not_numbers(ordered):
    statistics = ordered.aggregate(value=DATETIME_PLACE).statistics
    assert (statistics.values, statistics.not_numbers, statistics.sum, statistics.mean) == (4, 4, None, None)


def test_value_that_is_not_a_date_gets_one_diagnostic(with_a_non_date):
    assert len([entry for entry in with_a_non_date.diagnostics if entry.pointer == NOT_A_DATE]) == 1


def test_value_that_is_not_a_date_is_kept_as_text(with_a_non_date):
    hits = with_a_non_date.search(filters=[{"key": DATETIME_PLACE, "equals": "2020-13-45"}])
    assert list_units(hits) == ["/observations/0"]


def test_value_that_is_not_a_date_is_in_no_group(with_a_non_date):
    aggregation = with_a_non_date.aggregate(group=DATETIME_PLACE, group_by="day")
    assert {group.key: group.units for group in aggregation.groups} == {"2020-05-04": 1}


def test_value_that_is_not_a_date_matches_no_range(with_a_non_date):
    assert search_range(with_a_non_date, {"min": "1900", "max": "2100"}) == ["/observations/1"]


def test_place_removed_from_the_datetime_list_compares_its_values_as_text():
    # As text in code-point order only 2020-05-04T01:00:00Z and 2020-06-01T12:00:00Z are at or after the bound; as
    # instants six values would be.
    text = build(RANGE_VALUES, datetime_places=())
    assert search_range(text, {"min": "2020-05-04T00:00:00Z"}) == ["/observations/1", "/observations/4"]


def test_loaded_build_compares_a_datetime_range_as_instants(tmp_path):
    # The first is 03:30 UTC on 4 May; the third is 22:00 UTC on 3 May.
    text = write_bundle(observe_at("2020-05-03T23:30:00-04:00", "2020-05-04T01:00:00Z", "2020-05-03T22:00:00Z"))
    loaded = save_and_load(bind_bundle_class((DATETIME_PLACE,)), text, tmp_path)
    assert search_range(loaded, {"min": "2020-05-04T00:00:00Z"}) == ["/observations/0", "/observations/1"]


def test_search_options_list_datetime_among_the_datatypes(ranged):
    vocabularies = ranged.search_options().datatypes.values()
    assert any({"datetime", "string"} <= set(types) for types in vocabularies)
