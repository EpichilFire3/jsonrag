"""Derive lists the datetime places of a metaschema in the mapping: those it declares `format: date` or `date-time`, and
those whose pattern accepts an ISO 8601 date and refuses every non-date (words, plain numbers, version strings such as
`2024.01`); a list whose items are so declared is listed by its own place, as FHIR's Timing.event is. A place whose values are times of day only (declared `format: time`, or a pattern accepting nothing but times)
is not listed, because a time of day at a listed place warns as not a date; the spec leaves open how such a value compares,
sorts and groups, and a person can add the place to the list by hand. A hand-written mapping declares its own, and the
shipped CycloneDX 1.5, SARIF 2.1.0 and Kubernetes CRD v1 mappings list those their metaschemas declare.

AGENDA is no real format. Its one named definition, event, declares one key per kind of place, so each place's address is
`event.<key>`. The sample gives date-looking values at places that are no datetime place too (`2024.01` at a version
place, an ISO date at a place whose pattern accepts anything and at a plain string), because a sample value is never read
as a date. The shipped mappings are read from the package; a place is checked there only where its metaschema's
declaration is known: CycloneDX's metadata timestamp and SARIF's invocation start time are date-times, and a version is no
date. Every derive runs with every network connection refused.
"""

import json

import pytest
from derive_cases import DRAFT_2020_12, STRING

from jsonrag.derive import derive_mapping
from jsonrag.mapping import load_mapping

EVENT = {
    "type": "object",
    "required": ["name"],
    "properties": {
        "name": STRING,
        "startedAt": {"type": "string", "format": "date-time"},
        "day": {"type": "string", "format": "date"},
        "opensAt": {"type": "string", "format": "time"},
        "closesAt": {"type": "string", "pattern": "^([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]$"},
        "recorded": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
        "release": {"type": "string", "pattern": "^[0-9]+\\.[0-9]+$"},
        "serial": {"type": "string", "pattern": "^[0-9]+$"},
        "anything": {"type": "string", "pattern": "^.*$"},
        "label": {"type": "string", "pattern": "^[a-z]+$"},
        "contact": {"type": "string", "format": "email"},
        "note": STRING,
        "count": {"type": "integer"},
        "sessions": {"type": "array", "items": {"type": "string", "format": "date-time"}},
        "tags": {"type": "array", "items": STRING},
    },
}
AGENDA_METASCHEMA = {
    "$schema": DRAFT_2020_12,
    "type": "object",
    "properties": {"title": STRING, "events": {"type": "array", "items": {"$ref": "#/$defs/event"}}},
    "$defs": {"event": EVENT},
}


def event(name, day):
    return {
        "name": name,
        "startedAt": f"{day}T09:00:00Z",
        "day": day,
        "opensAt": "09:00:00",
        "closesAt": "17:30:00",
        "recorded": day,
        "release": "2024.01",
        "serial": "20240301",
        "anything": day,
        "label": "keynote",
        "contact": "desk@agenda.example",
        "note": day,
        "count": 2024,
        "sessions": [f"{day}T09:00:00Z", f"{day}T14:00:00Z"],
        "tags": ["keynote", day],
    }


AGENDA = {
    "title": "Spring meeting",
    "events": [event("Opening", "2024-03-01"), event("Workshop", "2024-03-02"), event("Closing", "2024-03-03")],
}


@pytest.fixture(scope="module")
def agenda_mapping(tmp_path_factory, refuse_connections):
    """The mapping derive writes for AGENDA under its metaschema, derived once for the module."""
    directory = tmp_path_factory.mktemp("agenda")
    metaschema = directory / "agenda.schema.json"
    metaschema.write_text(json.dumps(AGENDA_METASCHEMA), encoding="utf-8")
    sample = directory / "agenda.json"
    sample.write_text(json.dumps(AGENDA), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        mapping, _ = derive_mapping(str(metaschema), [sample])
    return mapping


@pytest.mark.parametrize(
    ("place", "is_listed"),
    [
        pytest.param("event.startedAt", True, id="format-date-time"),
        pytest.param("event.day", True, id="format-date"),
        pytest.param("event.opensAt", False, id="format-time-is-left-out"),
        pytest.param("event.closesAt", False, id="pattern-of-times-of-day-is-left-out"),
        pytest.param("event.recorded", True, id="pattern-of-an-iso-date"),
        pytest.param("event.release", False, id="pattern-of-a-version-whose-value-reads-as-a-date"),
        pytest.param("event.serial", False, id="pattern-that-accepts-plain-numbers"),
        pytest.param("event.anything", False, id="pattern-that-accepts-words-too"),
        pytest.param("event.label", False, id="pattern-of-words"),
        pytest.param("event.contact", False, id="format-that-is-no-date"),
        pytest.param("event.note", False, id="plain-string-with-iso-date-values"),
        pytest.param("event.count", False, id="integer"),
        pytest.param("event.sessions", True, id="array-whose-items-are-format-date-time"),
        pytest.param("event.tags", False, id="array-whose-items-are-plain-strings-with-iso-date-values"),
    ],
)
def test_place_is_listed_as_datetime_by_its_format_or_pattern(agenda_mapping, place, is_listed):
    assert (place in agenda_mapping.datetime_places) is is_listed


def test_hand_written_mapping_declares_its_own_datetime_places(project, kitchen_mapping):
    kitchen_mapping["datetime_places"] = ["recipe.cookedOn"]
    mapping = load_mapping(project.write("hand.mapping.json", kitchen_mapping))
    assert mapping.datetime_places == ("recipe.cookedOn",)


@pytest.mark.parametrize(
    ("mapping_file", "place"),
    [
        pytest.param("cyclonedx_1_5.json", "metadata.timestamp", id="cyclonedx-metadata-timestamp"),
        pytest.param("sarif_2_1_0.json", "invocation.startTimeUtc", id="sarif-invocation-start-time"),
    ],
)
def test_shipped_mapping_lists_a_place_its_metaschema_declares_as_a_date(package_directory, mapping_file, place):
    assert place in load_mapping(package_directory / "mappings" / mapping_file).datetime_places


def test_shipped_crd_mapping_lists_the_creation_timestamp(package_directory):
    # Kubernetes names its definitions by long dotted names, so only the key that ends the address is compared.
    places = load_mapping(package_directory / "mappings" / "kubernetes_crd_v1.json").datetime_places
    assert any(place.endswith(".creationTimestamp") for place in places) is True


@pytest.mark.parametrize(
    ("mapping_file", "place"),
    [
        pytest.param("cyclonedx_1_5.json", "component.version", id="cyclonedx-component-version"),
        pytest.param("sarif_2_1_0.json", "toolComponent.version", id="sarif-tool-component-version"),
    ],
)
def test_shipped_mapping_lists_no_version_place(package_directory, mapping_file, place):
    assert place not in load_mapping(package_directory / "mappings" / mapping_file).datetime_places
