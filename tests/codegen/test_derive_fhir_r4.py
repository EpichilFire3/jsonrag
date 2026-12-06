"""Derive on the HL7 FHIR R4 metaschema writes one unit type per resource definition, rooted at the entry's `resource`,
and lists FHIR's dateTime, date and instant places as datetime places.

The sample is the synthetic CLINIC Bundle of fhir_bundles.py: a Patient, a Practitioner, an Encounter and four
Observations. The metaschema is named by its $id, read from the shipped FHIRR4Retriever, and read from this machine's
metaschema directory. A resource definition's unit type is named after it in snake case, so Patient gives `patient`;
a place's address is `<owner>.<key>`, the owner being the resource definition that declares the key. A unit type's path
is checked through the class codegen writes for the derived mapping, by the pointers find_pointers gives in the sample.
Every derive runs with every network connection refused.
"""

import json

import pytest
from fhir_bundles import CLINIC, ENCOUNTER, PATIENT, PRACTITIONER, read_id

from jsonrag.codegen import write_retrievers
from jsonrag.derive import derive_mapping, write_mapping
from jsonrag.known_retrievers import FHIRR4Retriever

OBSERVATIONS = ["/entry/3/resource", "/entry/4/resource", "/entry/5/resource", "/entry/6/resource"]


@pytest.fixture(scope="module")
def clinic_mapping(tmp_path_factory, refuse_connections):
    """The mapping derive writes for CLINIC under the FHIR R4 metaschema, derived once for the module."""
    sample = tmp_path_factory.mktemp("fhir-derive") / "clinic.json"
    sample.write_text(json.dumps(CLINIC), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        mapping, _ = derive_mapping(read_id(FHIRR4Retriever), [sample])
    return mapping


def test_derive_on_fhir_writes_a_unit_type_per_resource_definition(clinic_mapping):
    resources = ["encounter", "observation", "patient", "practitioner"]
    assert sorted(set(clinic_mapping.unit_types) & set(resources)) == resources


@pytest.mark.parametrize(
    ("unit_type", "pointers"),
    [
        pytest.param("observation", OBSERVATIONS, id="observation"),
        pytest.param("patient", [PATIENT], id="patient-not-the-practitioner"),
        pytest.param("encounter", [ENCOUNTER], id="encounter"),
        pytest.param("practitioner", [PRACTITIONER], id="practitioner"),
    ],
)
def test_fhir_resource_unit_type_is_rooted_at_the_entrys_resource(
    project, import_file, no_hosted_endpoint, unit_type, pointers
):
    sample = project.write("clinic.json", CLINIC)
    output = write_mapping(read_id(FHIRR4Retriever), [sample], project.root / "derived.mapping.json")
    path = json.loads(output.read_text(encoding="utf-8"))["unit_types"][unit_type]["path"]
    manifest = project.list_entries({"metaschema": read_id(FHIRR4Retriever), "mapping": output.name})
    retriever = import_file(write_retrievers(manifest)).KitchenRetriever(json.dumps(CLINIC))
    assert sorted(retriever.find_pointers(path)) == sorted(pointers)


@pytest.mark.parametrize(
    "place",
    [
        pytest.param("Observation.effectiveDateTime", id="datetime"),
        pytest.param("Patient.birthDate", id="date"),
        pytest.param("Observation.issued", id="instant"),
    ],
)
def test_derive_on_fhir_lists_date_datetime_and_instant_places(clinic_mapping, place):
    assert place in clinic_mapping.datetime_places


@pytest.mark.parametrize(
    "place",
    [
        # FHIR's id pattern accepts an ISO date and words alike.
        pytest.param("Patient.id", id="id-pattern-accepting-words"),
        pytest.param("Observation.status", id="code"),
        pytest.param("Patient.gender", id="code-enum"),
    ],
)
def test_derive_on_fhir_lists_no_place_that_is_not_a_date(clinic_mapping, place):
    assert place not in clinic_mapping.datetime_places
