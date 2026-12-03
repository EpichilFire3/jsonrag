"""What the declared-link and aggregation tests share (generalization spec, Behaviour 23 to 27): a small SBOM, its
metaschema and a hand-written mapping, and the binder that makes a retriever class of a metaschema and a mapping the way
codegen binds one (a subclass of Retriever with `metaschema` and `adapter`).

SBOM has four top-level components and one component (zlib) inside curl. Three components depend on openssl. The
dependency entries are units of a type that is not primary, and each names its linking component by a value (`ref`)
and its targets by their `bom-ref`.

    component                 licence             size  score  released
    /components/0             openssl Apache-2.0  40    7.5    2024-03-01
    /components/1             curl    MIT         10    9      2023-11-15
    /components/1/components/0 zlib   Zlib        5     -      2025-01-30
    /components/2             nginx   BSD-2-Clause 25   "n/a"  2024-07-20
    /components/3             git     GPL-2.0, MIT 30   4      2022-05-09

    curl depends on openssl and zlib; nginx on openssl; git on openssl and curl.
"""

import json

from jsonrag.adapter import Adapter
from jsonrag.mapping import Mapping
from jsonrag.retriever import Retriever

OPENSSL = "/components/0"
CURL = "/components/1"
ZLIB = "/components/1/components/0"
NGINX = "/components/2"
GIT = "/components/3"

SBOM_METASCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "components": {"type": "array", "items": {"$ref": "#/$defs/component"}},
        "dependencies": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"ref": {"type": "string"}, "dependsOn": {"type": "array", "items": {"type": "string"}}},
            },
        },
    },
    "$defs": {
        "component": {
            "type": "object",
            "properties": {
                "bom-ref": {"type": "string"},
                "name": {"type": "string"},
                "family": {"type": "string"},
                "size": {"type": "integer"},
                "released": {"type": "string"},
                "components": {"type": "array", "items": {"$ref": "#/$defs/component"}},
            },
        }
    },
}

SBOM = {
    "bomFormat": "CycloneDX",
    "components": [
        {
            "bom-ref": "pkg:openssl",
            "name": "openssl",
            "licence": "Apache-2.0",
            "size": 40,
            "score": 7.5,
            "released": "2024-03-01",
        },
        {
            "bom-ref": "pkg:curl",
            "name": "curl",
            "licence": "MIT",
            "size": 10,
            "score": 9,
            "released": "2023-11-15",
            "components": [
                {"bom-ref": "pkg:zlib", "name": "zlib", "licence": "Zlib", "size": 5, "released": "2025-01-30"}
            ],
        },
        {
            "bom-ref": "pkg:nginx",
            "name": "nginx",
            "licence": "BSD-2-Clause",
            "size": 25,
            "score": "n/a",
            "released": "2024-07-20",
        },
        {
            "bom-ref": "pkg:git",
            "name": "git",
            "licence": ["GPL-2.0", "MIT"],
            "size": 30,
            "score": 4,
            "released": "2022-05-09",
        },
    ],
    "dependencies": [
        {"ref": "pkg:curl", "dependsOn": ["pkg:openssl", "pkg:zlib"]},
        {"ref": "pkg:nginx", "dependsOn": ["pkg:openssl"]},
        {"ref": "pkg:git", "dependsOn": ["pkg:openssl", "pkg:curl"]},
    ],
}

BY_BOM_REF = {"kind": "id", "path": "$['bom-ref']"}

SBOM_MAPPING = {
    "schema_version": "0.1.0",
    "unit_types": {
        "component": {"path": "$..components[*]", "display_name": [{"kind": "values", "path": "$.name"}]},
        "dependency": {"path": "$.dependencies[*]", "display_name": [{"kind": "values", "path": "$.ref"}]},
    },
    "primary_unit_type": "component",
    "views": {"terse": [{"kind": "display_name"}, {"kind": "values", "path": "$.licence"}]},
    "links": [
        {
            "path": "$.dependencies[*]",
            "source": {"values": "$.ref", "unit_type": "component", "by": BY_BOM_REF},
            "target": {"values": "$.dependsOn[*]", "unit_type": "component", "by": BY_BOM_REF},
        }
    ],
    "document_card": {"fields": [{"kind": "count", "label": "Components", "unit_type": "component"}]},
    "render_header": [{"kind": "display_name"}],
    "stub_line": [{"kind": "display_name"}],
    "name_map_keys": [],
    "filter_keys": ["licence"],
    "text_keys": ["name"],
    "tools": {"find": "find_components", "get": "get_component", "filters": {}},
}


def bind(name, metaschema, mapping):
    """A retriever class bound to the metaschema and the mapping, as codegen writes one."""
    return type(name, (Retriever,), {"metaschema": metaschema, "adapter": Adapter(Mapping.model_validate(mapping))})


def build_sbom(document=None):
    """A retriever of SBOM, or of another document under the SBOM metaschema and mapping."""
    retriever_class = bind("SbomRetriever", SBOM_METASCHEMA, SBOM_MAPPING)
    return retriever_class(json.dumps(SBOM if document is None else document))


def list_hits(hits):
    """The unit pointers of search hits, sorted: the spec states no order for a link search."""
    return sorted(hit.pointer for hit in hits)
