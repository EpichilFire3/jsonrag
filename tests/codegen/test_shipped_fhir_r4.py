"""The shipped FHIRR4Retriever: its units are the resources, one unit type per resource type; a reference `<Type>/<id>`
is an edge to the `<Type>` unit with that id, and one naming no such unit gives the unresolved-link diagnostic while the
build goes on; a reference by `urn:uuid:` or absolute URL is no edge and stays text search finds; each unit carries its
entry's `fullUrl` as inherited context; a string FHIR's pattern refuses is refused, naming the value's pointer, the pattern
and the offending character; and the shipped mapping lists FHIR's date, dateTime and instant places, a list whose items are dateTime (Timing.event)
among them.

The Bundles are the synthetic ones of fhir_bundles.py, whose docstring says what each entry holds. Unit type names are not
read: which pointers share a unit type is. Every build has every network connection refused and passes the hash embedder of
tests/conftest.py as its default. The class's metaschema is read from this machine's directory, as the download command
left it.
"""

import json
import re

import pytest
from fhir_bundles import (
    ABSOLUTE_SUBJECT,
    CLINIC,
    ENCOUNTER,
    MISSING_SUBJECT,
    NO_BREAK_SPACE,
    NO_BREAK_SPACE_POINTER,
    OBSERVATION,
    OBSERVATION_URL,
    PATIENT,
    PATIENT_URL,
    PRACTITIONER,
    STRING_PATTERN,
    URN_SUBJECT,
)

from jsonrag.known_retrievers import FHIRR4Retriever
from jsonrag.validation import DocumentRefused

UNRESOLVED_LINK = "link.unresolved"
# How a refusal may name the no-break space apart from the value that holds it: its code point, its Unicode name, an
# escape that stands alone (not the one inside the quoted value, which a letter follows), or the character in quotes.
NAMES_NO_BREAK_SPACE = r"u\+00a0|\bno-break space\b|\bnbsp\b|\\(?:xa0|u00a0)(?![0-9a-z])|['\"`] ['\"`]"


@pytest.fixture(scope="module")
def clinic(refuse_connections):
    """CLINIC built once for the module."""
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        return FHIRR4Retriever(json.dumps(CLINIC))


def list_hits(hits):
    return sorted(hit.pointer for hit in hits)


def is_at_or_under(pointer, holder):
    return pointer == holder or pointer.startswith(f"{holder}/")


def group_units_by_type(retriever, *, is_primary):
    """The pointers of the units of each unit type that is (or is not) a primary unit type of the class's mapping, each
    group sorted, the groups sorted; the type names left out."""
    primary_types = set(FHIRR4Retriever.adapter.mapping.primary_unit_types)
    by_type = {}
    for unit in retriever.graph.units:
        if (unit.type in primary_types) is is_primary:
            by_type.setdefault(unit.type, []).append(unit.id.partition("#")[2])
    return sorted(sorted(pointers) for pointers in by_type.values())


def test_units_are_the_resources_with_one_unit_type_per_resource_type(clinic):
    # Spec Addendum 1: the resource is the primary unit; the entry is a non-primary unit type ($.entry[*]) that carries
    # fullUrl and is never ranked as an answer. CLINIC has seven entries, /entry/0 to /entry/6.
    assert group_units_by_type(clinic, is_primary=True) == [
        [PATIENT],
        [PRACTITIONER],
        [ENCOUNTER],
        [OBSERVATION, MISSING_SUBJECT, URN_SUBJECT, ABSOLUTE_SUBJECT],
    ]
    entries = ["/entry/0", "/entry/1", "/entry/2", "/entry/3", "/entry/4", "/entry/5", "/entry/6"]
    assert entries in group_units_by_type(clinic, is_primary=False)


@pytest.mark.parametrize(
    ("source", "targets"),
    [
        pytest.param(ENCOUNTER, [PATIENT], id="patient-subject-not-the-practitioner-of-the-same-id"),
        pytest.param(OBSERVATION, [PATIENT, PRACTITIONER, ENCOUNTER], id="one-link-per-target-type-and-one-in-a-list"),
    ],
)
def test_type_and_id_reference_links_to_the_unit_of_that_type(clinic, source, targets):
    assert list_hits(clinic.search(linked_from=source)) == sorted(targets)


def test_type_and_id_reference_to_a_missing_unit_gives_the_unresolved_link_diagnostic(clinic):
    # A diagnostic's pointer may be the holder's or the reference's, so only the holder is compared.
    unresolved = [entry.pointer for entry in clinic.graph.diagnostics if entry.code == UNRESOLVED_LINK]
    assert any(is_at_or_under(pointer, MISSING_SUBJECT) for pointer in unresolved) is True


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(URN_SUBJECT, id="urn-uuid-of-the-patients-full-url"),
        pytest.param(ABSOLUTE_SUBJECT, id="absolute-url-ending-in-the-patients-type-and-id"),
        pytest.param(MISSING_SUBJECT, id="type-and-id-of-no-patient-in-the-bundle"),
    ],
)
def test_reference_that_names_no_unit_by_type_and_id_is_no_edge(clinic, source):
    assert clinic.search(linked_from=source) == []


def test_reference_by_urn_stays_text_that_search_finds(clinic):
    hits = clinic.search(filters=[{"key": "reference", "equals": PATIENT_URL}])
    assert list_hits(hits) == [URN_SUBJECT]


@pytest.mark.parametrize(
    ("pointer", "full_url"),
    [
        pytest.param(PATIENT, PATIENT_URL, id="patient"),
        pytest.param(OBSERVATION, OBSERVATION_URL, id="observation"),
    ],
)
def test_unit_carries_its_entrys_full_url_as_inherited_context(clinic, pointer, full_url):
    # The fullUrl sits on the entry, outside the resource, so the unit's text holds it only as inherited context.
    assert full_url in clinic.get(pointer).text


def test_string_with_a_no_break_space_is_refused_naming_pointer_pattern_and_character(no_hosted_endpoint):
    with pytest.raises(DocumentRefused) as refusal:
        FHIRR4Retriever(json.dumps(NO_BREAK_SPACE))
    said = str(refusal.value)
    # Backslashes are dropped from both sides of the pattern, so a pattern quoted with its escapes doubled still compares.
    named = {
        "pointer": NO_BREAK_SPACE_POINTER in said,
        "pattern": STRING_PATTERN.replace("\\", "") in said.replace("\\", ""),
        "character": re.search(NAMES_NO_BREAK_SPACE, said, re.IGNORECASE) is not None,
    }
    assert [part for part, is_named in named.items() if not is_named] == [], str(refusal.value)


@pytest.mark.parametrize(
    "place",
    [
        pytest.param("Observation.effectiveDateTime", id="datetime"),
        pytest.param("Patient.birthDate", id="date"),
        pytest.param("Observation.issued", id="instant"),
        pytest.param("Timing.event", id="list-whose-items-are-datetimes"),
    ],
)
def test_shipped_fhir_mapping_lists_date_datetime_and_instant_places(place):
    assert place in FHIRR4Retriever.adapter.mapping.datetime_places
