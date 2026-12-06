"""A synthetic FHIR-like Bundle for the long place name and datetime place tests: a small metaschema, a hand-written
mapping and the binder that makes a retriever class of them, as codegen binds one.

Nothing in it is FHIR data. The Bundle holds its Observations and its MedicationRequests in two lists, each list a unit
type of the mapping named after the resource, so a long name starts with `Observation` or `MedicationRequest`. An
Observation's `valueQuantity` and a MedicationRequest's `dosageInstruction[].doseAndRate[].doseQuantity` are both the
`Quantity` definition, so their `value` and `unit` share the short names `Quantity.value` and `Quantity.unit` and differ in
their long names:

    Observation.valueQuantity.value
    MedicationRequest.dosageInstruction.doseAndRate.doseQuantity.value

`Quantity` declares a `code` no document here holds. An Observation's `effectiveDateTime` is a plain string in the
metaschema; it is a datetime place only when the mapping lists `Observation.effectiveDateTime`.
"""

import json

from linked_fixtures import bind
from saved_build_fixtures import NamedEmbedder

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
STRING = {"type": "string"}
DATETIME_PLACE = "Observation.effectiveDateTime"

FHIR_METASCHEMA = {
    "$schema": DRAFT_2020_12,
    "type": "object",
    "properties": {
        "resourceType": {"const": "Bundle"},
        "observations": {"type": "array", "items": {"$ref": "#/$defs/Observation"}},
        "medicationRequests": {"type": "array", "items": {"$ref": "#/$defs/MedicationRequest"}},
    },
    "$defs": {
        "Observation": {
            "type": "object",
            "properties": {
                "resourceType": STRING,
                "id": STRING,
                "effectiveDateTime": STRING,
                "valueQuantity": {"$ref": "#/$defs/Quantity"},
            },
        },
        "MedicationRequest": {
            "type": "object",
            "properties": {
                "resourceType": STRING,
                "id": STRING,
                "dosageInstruction": {"type": "array", "items": {"$ref": "#/$defs/Dosage"}},
            },
        },
        "Dosage": {
            "type": "object",
            "properties": {
                "text": STRING,
                "doseAndRate": {"type": "array", "items": {"$ref": "#/$defs/Dosage_DoseAndRate"}},
            },
        },
        "Dosage_DoseAndRate": {"type": "object", "properties": {"doseQuantity": {"$ref": "#/$defs/Quantity"}}},
        "Quantity": {
            "type": "object",
            "properties": {"value": {"type": "number"}, "unit": STRING, "code": STRING},
        },
    },
}


def write_mapping(datetime_places=()):
    """The hand-written mapping of the Bundle, listing the datetime places given."""
    return {
        "schema_version": "0.1.0",
        "unit_types": {
            "Observation": {"path": "$.observations[*]", "display_name": [{"kind": "values", "path": "$.id"}]},
            "MedicationRequest": {
                "path": "$.medicationRequests[*]",
                "display_name": [{"kind": "values", "path": "$.id"}],
            },
        },
        "primary_unit_type": "Observation",
        "further_primary_unit_types": ["MedicationRequest"],
        "views": {"short": [{"kind": "display_name"}]},
        "document_card": {"fields": [{"kind": "count", "label": "Observations", "unit_type": "Observation"}]},
        "render_header": [{"kind": "display_name"}],
        "stub_line": [{"kind": "display_name"}],
        "name_map_keys": [],
        "filter_keys": [],
        "text_keys": [],
        "datetime_places": list(datetime_places),
        "tools": {"find": "find_resources", "get": "get_resource", "filters": {}},
    }


def bind_bundle_class(datetime_places=()):
    """A retriever class bound to the Bundle metaschema and its mapping with the datetime places given."""
    return bind("BundleRetriever", FHIR_METASCHEMA, write_mapping(datetime_places))


def save_and_load(retriever_class, text, directory):
    """Build the text with the class under the named embedder, save it and load it back."""
    built = retriever_class(text, embedder=NamedEmbedder(), cache_directory=directory / "cache")
    built.save(directory / "bundle")
    return retriever_class.load(directory / "bundle", embedder=NamedEmbedder(), cache_directory=directory / "cache")


def write_bundle(observations, medication_requests=()):
    """The Bundle's text, holding the resources given."""
    document = {"resourceType": "Bundle", "observations": list(observations)}
    if medication_requests:
        document["medicationRequests"] = list(medication_requests)
    return json.dumps(document)


def observe(number, **fields):
    """An Observation with the id o<number> and the fields given."""
    return {"resourceType": "Observation", "id": f"o{number}", **fields}


def observe_at(*instants):
    """One Observation per effectiveDateTime given, in order: the one at index n is /observations/n."""
    return [observe(number, effectiveDateTime=instant) for number, instant in enumerate(instants)]


def prescribe(number, value, unit):
    """A MedicationRequest with the id m<number> and one dose of the value and unit given."""
    dose = {"doseQuantity": {"value": value, "unit": unit}}
    return {
        "resourceType": "MedicationRequest",
        "id": f"m{number}",
        "dosageInstruction": [{"text": "with food", "doseAndRate": [dose]}],
    }
