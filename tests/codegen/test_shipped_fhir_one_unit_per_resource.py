"""The shipped FHIRR4Retriever counts each resource once: a Bundle of N resources builds N units, because the entry is no
unit and its `fullUrl` reaches the resource through an `ancestor_path` rule. A resource that holds an entry is answered by
that resource in a search, and every one of FHIR's 146 resource types is linked, in one walk of the document.

The Bundles are those of fhir_bundles.py, with a Specimen and a MedicationRequest added for the links of types the
mapping did not link before. Every build has every network connection refused.
"""

import json

import pytest
from fhir_bundles import CLINIC, OBSERVATION, OBSERVATION_URL, PATIENT, PATIENT_URL, bundle, entry, observation

from jsonrag.known_retrievers import FHIRR4Retriever

SPECIMEN = "/entry/1/resource"
REQUEST = "/entry/2/resource"
LINKED = bundle(
    entry("urn:uuid:aa", {"resourceType": "Specimen", "id": "s1"}),
    entry(
        "urn:uuid:bb",
        {
            "resourceType": "MedicationRequest",
            "id": "m1",
            "status": "active",
            "intent": "order",
            "medicationCodeableConcept": {"text": "Aspirin"},
            "subject": {"reference": "Patient/p1"},
        },
    ),
)
LINKED["entry"].insert(0, CLINIC["entry"][0])
LINKED["entry"].append(
    entry(
        "urn:uuid:cc",
        observation(
            "o9", "Patient/p1", specimen={"reference": "Specimen/s1"}, basedOn=[{"reference": "MedicationRequest/m1"}]
        ),
    )
)
OBSERVED = "/entry/3/resource"


@pytest.fixture(scope="module")
def retrievers(refuse_connections):
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        return FHIRR4Retriever(json.dumps(CLINIC)), FHIRR4Retriever(json.dumps(LINKED))


def test_mapping_links_each_of_the_146_resource_types_and_holds_no_entry_unit():
    mapping = FHIRR4Retriever.adapter.mapping
    linked = {link.target.prefix for link in mapping.links}
    resource_types = {unit_type.path.split("'")[1] for unit_type in mapping.unit_types.values()}
    assert (len(mapping.links), linked) == (146, {f"{name}/" for name in resource_types})
    assert [name for name, unit_type in mapping.unit_types.items() if unit_type.path == "$.entry[*]"] == []


def test_bundle_of_n_resources_builds_n_units(retrievers):
    clinic, _ = retrievers
    assert len(clinic.graph.units) == len(CLINIC["entry"])


@pytest.mark.parametrize(
    ("source", "target"),
    [pytest.param(OBSERVED, SPECIMEN, id="specimen"), pytest.param(OBSERVED, REQUEST, id="medication-request")],
)
def test_reference_to_a_type_the_mapping_once_left_out_is_an_edge(retrievers, source, target):
    _, linked = retrievers
    assert target in [hit.pointer for hit in linked.search(linked_from=source)]


def test_unit_inherits_the_full_url_of_its_entry(retrievers):
    clinic, _ = retrievers
    inherited = {value.value for unit in clinic.graph.units if unit.id.endswith(PATIENT) for value in unit.inherited}
    assert (inherited, PATIENT_URL in clinic.get(PATIENT).text) == ({PATIENT_URL}, True)


def test_search_for_the_full_url_answers_with_the_resource_unit(retrievers):
    clinic, _ = retrievers
    hits = clinic.search(filters=[{"key": "fullUrl", "equals": OBSERVATION_URL}])
    assert [hit.pointer for hit in hits] == [OBSERVATION]


def test_path_to_an_entry_holding_one_resource_is_answered_by_the_resource(retrievers):
    clinic, _ = retrievers
    hits = clinic.search(jsonpath="$.entry[?@.resource.resourceType=='Observation']")
    assert sorted((hit.pointer, hit.matches) for hit in hits) == sorted(
        (f"/entry/{index}/resource", (f"/entry/{index}/resource",)) for index in (3, 4, 5, 6)
    )
    assert clinic.aggregate(jsonpath="$.entry[?@.resource.resourceType=='Observation']").units == 4


@pytest.mark.parametrize(
    ("path", "place"),
    [pytest.param("$.entry", "/entry", id="holds-several-units"), pytest.param("$.type", "/type", id="holds-none")],
)
def test_path_to_a_node_holding_several_units_or_none_is_answered_at_the_root(retrievers, path, place):
    clinic, _ = retrievers
    hits = clinic.search(jsonpath=path)
    assert [(hit.pointer, hit.matches) for hit in hits] == [("", (place,))]
    assert clinic.aggregate(jsonpath=path).units == 0


def test_path_with_dozens_of_alternatives_is_answered_and_one_over_the_limit_is_refused(retrievers):
    clinic, _ = retrievers
    terms = [f"@.fullUrl == 'absent{number}'" for number in range(39)]
    answered = clinic.search(jsonpath=f"$.entry[?{' || '.join([*terms, f'@.fullUrl == {PATIENT_URL!r}'])}]")
    assert [hit.pointer for hit in answered] == [PATIENT]
    with pytest.raises(Exception, match="too many filter conditions"):
        clinic.search(jsonpath=f"$.entry[?{' || '.join(f'@.fullUrl == {number}' for number in range(100))}]")
