"""Every value has a long name, the metaschema's property names from its unit's type down to its key, with a name-map key
written `*`, no list positions, and a restart from a definition the path re-enters. Every argument that takes a place
takes a long name too and selects exactly the values whose long name it is; a long name that is also a short name keeps
the short name's meaning. Search options list, for a short name with several long names, the 10 with the most values and
the count of the rest.

The Bundle (fhir_fixtures) has two Observations and two MedicationRequests:

    pointer                                                        long name                         value  unit
    /observations/0/valueQuantity                                  Observation.valueQuantity         70     beats/min
    /observations/1/valueQuantity                                  Observation.valueQuantity         80     /min
    /medicationRequests/0/dosageInstruction/0/doseAndRate/0/doseQuantity
                                       MedicationRequest.dosageInstruction.doseAndRate.doseQuantity  2.5    mg
    /medicationRequests/1/dosageInstruction/0/doseAndRate/0/doseQuantity                             7.5    mL

The OpenAPI 3.0 document is the retriever conftest's, with a POST whose request body has a JSON schema with a property
`status` and a plain-text schema of type string. Its other schemas are the parameter's (integer) and Pet's (object).
"""

import json

import pytest
from fhir_fixtures import (
    FHIR_METASCHEMA,
    bind_bundle_class,
    observe,
    prescribe,
    save_and_load,
    write_bundle,
    write_mapping,
)
from linked_fixtures import bind

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.search_arguments import SearchRefused

OBSERVATION_VALUE = "Observation.valueQuantity.value"
OBSERVATION_UNIT = "Observation.valueQuantity.unit"
DOSE_VALUE = "MedicationRequest.dosageInstruction.doseAndRate.doseQuantity.value"
DOSE_UNIT = "MedicationRequest.dosageInstruction.doseAndRate.doseQuantity.unit"
DOSE = "/dosageInstruction/0/doseAndRate/0/doseQuantity"

TOP_SCHEMA_TYPE = "operation.requestBody.content.*.schema.type"
ADD_PET = {
    "requestBody": {
        "content": {
            "application/json": {"schema": {"type": "object", "properties": {"status": {"type": "string"}}}},
            "text/plain": {"schema": {"type": "string"}},
        }
    },
    "responses": {"200": {"description": "Added."}},
}


@pytest.fixture(scope="module")
def bundle():
    observations = [
        observe(0, valueQuantity={"value": 70, "unit": "beats/min"}),
        observe(1, valueQuantity={"value": 80, "unit": "/min"}),
    ]
    medication_requests = [prescribe(0, 2.5, "mg"), prescribe(1, 7.5, "mL")]
    return bind_bundle_class()(write_bundle(observations, medication_requests))


@pytest.fixture(scope="module")
def pets(change_document):
    return OpenAPI30Retriever(json.dumps(change_document("3.0", {("paths", "/pets", "post"): ADD_PET})))


def list_matches(hits):
    return sorted(match for hit in hits for match in hit.matches)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # 70 + 80 over two numbers: no dose value is in it.
        pytest.param(OBSERVATION_VALUE, (2, 0, 150, pytest.approx(75.0)), id="observation-long-name"),
        # 70 + 80 + 2.5 + 7.5 over four numbers: the short name still covers every path into Quantity.
        pytest.param(
            "Quantity.value", (4, 0, pytest.approx(160.0), pytest.approx(40.0)), id="short-name-keeps-every-path"
        ),
    ],
)
def test_value_by_long_or_short_name_summarises_the_values_it_selects(bundle, value, expected):
    statistics = bundle.aggregate(value=value).statistics
    assert (statistics.values, statistics.not_numbers, statistics.sum, statistics.mean) == expected


def test_group_by_long_name_groups_only_the_values_at_its_path(bundle):
    aggregation = bundle.aggregate(group=DOSE_UNIT)
    # The Observations' units (beats/min, /min) share the short name Quantity.unit and are no group here.
    assert {group.key: group.units for group in aggregation.groups} == {"mg": 1, "mL": 1}


def test_list_values_takes_a_long_name(bundle):
    listed = bundle.list_values(OBSERVATION_UNIT)
    assert (sorted(listed.values), listed.distinct, listed.rest) == ([("/min", 1), ("beats/min", 1)], 2, 0)


def test_search_filter_takes_a_long_name(bundle):
    hits = bundle.search(filters=[{"key": OBSERVATION_UNIT, "exists": True}])
    assert list_matches(hits) == ["/observations/0/valueQuantity/unit", "/observations/1/valueQuantity/unit"]


def test_datatype_filter_takes_a_long_name(bundle):
    hits = bundle.search(filters=[{"key": DOSE_VALUE, "datatype": "number"}])
    assert list_matches(hits) == [f"/medicationRequests/0{DOSE}/value", f"/medicationRequests/1{DOSE}/value"]


def test_loaded_build_summarises_a_long_name_as_the_build_did(tmp_path):
    observations = [
        observe(0, valueQuantity={"value": 70, "unit": "beats/min"}),
        observe(1, valueQuantity={"value": 80, "unit": "/min"}),
    ]
    loaded = save_and_load(bind_bundle_class(), write_bundle(observations, [prescribe(0, 2.5, "mg")]), tmp_path)
    statistics = loaded.aggregate(value=OBSERVATION_VALUE).statistics
    # The dose, 2.5, shares the short name Quantity.value and is not in the long name's mean.
    assert (statistics.values, statistics.sum, statistics.mean) == (2, 150, pytest.approx(75.0))


def list_values_of(retriever, name):
    return retriever.list_values(name)


def summarise(retriever, name):
    return retriever.aggregate(value=name)


def group_by(retriever, name):
    return retriever.aggregate(group=name)


def filter_on(retriever, name):
    return retriever.search(filters=[{"key": name, "exists": True}])


@pytest.mark.parametrize(
    ("call", "name"),
    [
        # value is a key of the document, but no MedicationRequest has a valueQuantity.
        pytest.param(list_values_of, "MedicationRequest.valueQuantity.value", id="list-values-path-of-another-unit"),
        # Quantity declares code; no value in the document is there.
        pytest.param(summarise, "Observation.valueQuantity.code", id="aggregate-value-key-the-document-lacks"),
        pytest.param(group_by, "Observation.doseQuantity.unit", id="aggregate-group-property-the-unit-lacks"),
        # The path leaves out doseAndRate.
        pytest.param(filter_on, "MedicationRequest.dosageInstruction.doseQuantity.value", id="filter-path-cut-short"),
    ],
)
def test_long_name_that_names_no_path_is_refused_naming_it(bundle, call, name):
    with pytest.raises(SearchRefused) as refusal:
        call(bundle, name)
    assert name in str(refusal.value)


def test_short_name_with_one_long_name_has_no_long_names_listed(bundle):
    # Only Quantity's keys are reached by two paths; every other short name has one long name.
    assert set(bundle.search_options().long_names) == {"Quantity.value", "Quantity.unit"}


QUANTITIES = {"type": "array", "items": {"$ref": "#/$defs/Quantity"}}
PANEL_METASCHEMA = {
    **FHIR_METASCHEMA,
    "$defs": {
        **FHIR_METASCHEMA["$defs"],
        "Observation": {
            "type": "object",
            "properties": {"id": {"type": "string"}, **{f"q{number:02d}": QUANTITIES for number in range(1, 13)}},
        },
    },
}


def build_panel(long_names):
    """One Observation whose lists q01, q02, ... hold 12, 11, ... Quantities, one list per long name asked: every
    value's short name is Quantity.value and its long name Observation.qNN.value."""
    observation = {"id": "panel"}
    for number in range(1, long_names + 1):
        observation[f"q{number:02d}"] = [{"value": 1.5}] * (13 - number)
    return bind("PanelRetriever", PANEL_METASCHEMA, write_mapping())(json.dumps({"observations": [observation]}))


TOP_10 = [
    ("Observation.q01.value", 12),
    ("Observation.q02.value", 11),
    ("Observation.q03.value", 10),
    ("Observation.q04.value", 9),
    ("Observation.q05.value", 8),
    ("Observation.q06.value", 7),
    ("Observation.q07.value", 6),
    ("Observation.q08.value", 5),
    ("Observation.q09.value", 4),
    ("Observation.q10.value", 3),
]


@pytest.mark.parametrize(
    ("long_names", "rest"),
    [
        pytest.param(10, 0, id="10-long-names"),
        pytest.param(11, 1, id="11-long-names"),
        pytest.param(12, 2, id="12-long-names"),
    ],
)
def test_search_options_list_the_10_long_names_with_the_most_values(long_names, rest):
    listed = build_panel(long_names).search_options().long_names["Quantity.value"]
    # Most values first; the list positions are not in the names.
    assert (list(listed.counts.items()), listed.rest) == (TOP_10, rest)


def test_long_name_with_a_name_map_key_selects_the_type_of_every_top_request_schema(pets):
    # The JSON and the plain-text schema; not status's type, the parameter's or Pet's.
    assert sorted(pets.list_values(TOP_SCHEMA_TYPE).values) == [("object", 1), ("string", 1)]


def test_search_options_list_the_restarted_and_the_top_long_names_of_schema_type(pets):
    counts = pets.search_options().long_names["Schema.type"].counts
    # status's schema re-enters the Schema definition, so the type of status is named from Schema.
    assert (counts.get(TOP_SCHEMA_TYPE), "Schema.type" in counts) == (2, True)


def test_long_name_equal_to_a_short_name_selects_every_value_of_the_short_name(pets):
    values = dict(pets.list_values("Schema.type").values)
    # The parameter's integer and the plain-text schema's string are no values of the long name Schema.type, which
    # names status's type alone; the short name covers them.
    assert (values.get("integer"), values.get("string")) == (1, 2)
