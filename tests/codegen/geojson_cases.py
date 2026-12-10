"""Small GeoJSON-shaped documents and the metaschema the derive command reads for them, shared by the tests of a derived
adapter's lexical text and of bare pointers in a document set (spec items 7 and 10).

The metaschema declares a FeatureCollection whose `features` are Feature objects, each with a `type`, an `id`, a
`properties` object and a `geometry`. Like GeoJSON's own metaschema it declares no key inside `properties`, so a river's
name is a value under a key the metaschema does not name. Feature ids are opaque (`f0`, `g1`, ...) and hold no river
name. Both samples hold the feature type at least twice, which the derive command needs to find a unit type. Nothing here
is the real GeoJSON metaschema or a corpus document.
"""

from derive_cases import DRAFT_2020_12, Case, bind_derived, derive_case

GEOJSON_METASCHEMA = {
    "$schema": DRAFT_2020_12,
    "$id": "https://geo.example/feature-collection/1",
    "type": "object",
    "required": ["type", "features"],
    "properties": {
        "type": {"const": "FeatureCollection"},
        "features": {"type": "array", "items": {"$ref": "#/$defs/feature"}},
    },
    "$defs": {
        "feature": {
            "type": "object",
            "required": ["type", "properties", "geometry"],
            "properties": {
                "type": {"const": "Feature"},
                "id": {"type": "string"},
                "properties": {"type": "object"},
                "geometry": {"type": "object"},
            },
        }
    },
}


def feature(feature_id, properties, coordinates):
    """A Feature with a LineString geometry."""
    return {
        "type": "Feature",
        "id": feature_id,
        "properties": properties,
        "geometry": {"type": "LineString", "coordinates": coordinates},
    }


def collection(*features):
    return {"type": "FeatureCollection", "features": list(features)}


RIVERS = collection(
    feature("f0", {"name": "Danube", "length_km": 2850}, [[8.2, 48.0], [29.7, 45.2]]),
    feature("f1", {"name": "Mekong", "length_km": 4909}, [[94.7, 33.6], [106.6, 9.9]]),
    feature("f2", {"name": "Orinoco", "length_km": 2140}, [[-64.1, 2.3], [-60.8, 8.6]]),
)
DELTAS = collection(
    feature("f3", {"name": "Volga", "length_km": 3530}, [[32.5, 57.2], [47.9, 46.4]]),
    feature("f4", {"name": "Zambezi", "length_km": 2574}, [[24.0, -11.4], [36.3, -18.8]]),
)
# One feature only: /features/0 and no /features/1.
SINGLE = collection(feature("f5", {"name": "Nile", "length_km": 6650}, [[33.0, -2.3], [31.2, 31.5]]))
# The key rotationPolicy is in the first feature only; no value of either feature holds "rotation" or "policy".
GAUGES = collection(
    feature("g0", {"name": "Upper gauge", "rotationPolicy": "weekly"}, [[2.0, 47.0], [2.1, 47.1]]),
    feature("g1", {"name": "Lower gauge", "flowMeasure": "daily"}, [[2.2, 47.2], [2.3, 47.3]]),
)

GEOJSON = Case(
    {"geojson.schema.json": GEOJSON_METASCHEMA},
    "geojson.schema.json",
    {"rivers.json": RIVERS, "deltas.json": DELTAS},
)


def bind_geojson(project, import_file):
    """The class codegen writes for the GeoJSON-shaped metaschema and the mapping the derive command writes from its two
    samples, unedited."""
    return bind_derived(project, import_file, GEOJSON, derive_case(project, GEOJSON))
