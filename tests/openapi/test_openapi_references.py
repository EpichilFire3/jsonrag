"""The resolver: local and root-relative references become typed edges; a `$ref` inside an `x-`
extension stays an opaque value; a reference naming nothing becomes an unresolved edge plus a
`ref.dangling` warning; a relative-file reference outside the configured root becomes an unresolved
edge plus a `ref.out_of_root` warning; reference cycles are found, each cycle edge carries its
required-only, array or polymorphic flag, and `ref.cycle` is reported below error
(.spec/p1-harness-core.md, requirements 7, 8, 9, 35, 36 and 37; ticket criteria 5, 6 and 7).

A reference's edge path and a dangling diagnostic's pointer are compared with one trailing "/$ref"
removed (ledger ruling R5). Relative-file cases go through the loader, as a document enters the
adapter (Data flow, Ingest), so the adapter sees each document where it lies under tmp_path.
"""

import json

import pytest

from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter

SHA = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
INFO = {"title": "Pets", "version": "1.0.0"}

UD = "dangling-ref.json"
CREATE_ORDER = UD + "#/paths/~1orders/post"
UC = "stripe-cyclic.json"


def site_of(path):
    """A reference's path or pointer with one trailing "/$ref" removed."""
    return None if path is None else path.removesuffix("/$ref")


def build(document, uri):
    return OpenApiAdapter().build(document, uri, SHA)


def build_file(path, adapter):
    source = load(path)
    return adapter.build(source.document, source.uri, source.sha256)


def ref_edges(graph):
    return [edge for record in graph.units for edge in record.edges if edge.type == "ref"]


def codes(graph):
    return [(diagnostic.code, diagnostic.severity) for diagnostic in graph.diagnostics]


def cycle_of(edge):
    """An edge's cycle flags as a list, or None for an edge in no cycle (ledger ruling R7)."""
    return None if edge.cycle is None else list(edge.cycle)


def write_json(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def document_referencing(reference):
    """A 3.0 document whose one operation's response schema is the given reference."""
    return {
        "openapi": "3.0.3",
        "info": INFO,
        "paths": {
            "/pets": {
                "get": {
                    "operationId": "listPets",
                    "responses": {
                        "200": {
                            "description": "Pets",
                            "content": {"application/json": {"schema": {"$ref": reference}}},
                        }
                    },
                }
            }
        },
    }


# References inside x- extensions: the Spotify-shaped policy reference to an absent ../policies.yaml,
# and a local reference to a missing schema two levels inside a root-level extension.

SPOTIFY_URI = "spotify-policy.json"
SPOTIFY_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Spotify-shaped", "version": "1.0.0"},
    "paths": {
        "/me": {
            "get": {
                "operationId": "get-current-users-profile",
                "x-spotify-policy": {"$ref": "../policies.yaml"},
                "responses": {"200": {"description": "A user"}},
            }
        }
    },
}

GATEWAY_URI = "gateway-extension.json"
GATEWAY_DOCUMENT = {
    "openapi": "3.0.3",
    "info": INFO,
    "x-amazon-apigateway-integration": {"responses": {"default": {"$ref": "#/components/schemas/Missing"}}},
    "paths": {"/pets": {"get": {"operationId": "listPets", "responses": {"200": {"description": "Pets"}}}}},
}

EXTENSION_CASES = [
    pytest.param(SPOTIFY_DOCUMENT, SPOTIFY_URI, id="relative-file-policy-on-an-operation"),
    pytest.param(GATEWAY_DOCUMENT, GATEWAY_URI, id="local-reference-nested-in-a-root-extension"),
]


@pytest.mark.parametrize(("document", "uri"), EXTENSION_CASES)
def test_reference_inside_an_x_extension_yields_no_edge(document, uri):
    graph = build(document, uri)
    assert [(edge.source, edge.reference) for edge in ref_edges(graph)] == []


@pytest.mark.parametrize(("document", "uri"), EXTENSION_CASES)
def test_reference_inside_an_x_extension_yields_no_diagnostic(document, uri):
    graph = build(document, uri)
    assert codes(graph) == []


@pytest.mark.parametrize(
    ("document", "uri", "unit_id", "path", "value"),
    [
        pytest.param(
            SPOTIFY_DOCUMENT,
            SPOTIFY_URI,
            SPOTIFY_URI + "#/paths/~1me/get",
            "/x-spotify-policy/$ref",
            "../policies.yaml",
            id="relative-file-policy-on-an-operation",
        ),
        pytest.param(
            GATEWAY_DOCUMENT,
            GATEWAY_URI,
            GATEWAY_URI + "#",
            "/x-amazon-apigateway-integration/responses/default/$ref",
            "#/components/schemas/Missing",
            id="local-reference-nested-in-a-root-extension",
        ),
    ],
)
def test_reference_inside_an_x_extension_is_kept_as_an_opaque_value(document, uri, unit_id, path, value):
    graph = build(document, uri)
    record = {record.id: record for record in graph.units}[unit_id]
    assert (path, value) in record.other.items()


def test_reference_in_a_property_named_like_an_extension_is_resolved():
    document = {
        "openapi": "3.0.3",
        "info": INFO,
        "paths": {},
        "components": {
            "schemas": {
                "Deployment": {
                    "type": "object",
                    "properties": {"x-kubernetes-validations": {"$ref": "#/components/schemas/Rule"}},
                },
                "Rule": {"type": "object"},
            }
        },
    }
    graph = build(document, "kubernetes.json")
    assert [(edge.source, edge.target, edge.reference) for edge in ref_edges(graph)] == [
        (
            "kubernetes.json#/components/schemas/Deployment",
            "kubernetes.json#/components/schemas/Rule",
            "#/components/schemas/Rule",
        )
    ]


# A dangling local reference (golden/dangling-ref.json): the request body names a missing schema.


def test_dangling_reference_becomes_an_unresolved_edge(golden_document):
    graph = build(golden_document(UD), UD)
    record = {record.id: record for record in graph.units}[CREATE_ORDER]
    assert [
        (edge.type, edge.target, edge.reference, site_of(edge.path)) for edge in record.edges if edge.type == "ref"
    ] == [("ref", None, "#/components/schemas/OrderInput", "/requestBody/content/application~1json/schema")]


def test_dangling_reference_gets_one_ref_dangling_warning(golden_document):
    graph = build(golden_document(UD), UD)
    assert [
        (diagnostic.code, diagnostic.severity, diagnostic.document, site_of(diagnostic.pointer))
        for diagnostic in graph.diagnostics
    ] == [("ref.dangling", "warning", UD, "/paths/~1orders/post/requestBody/content/application~1json/schema")]


def test_dangling_reference_leaves_the_rest_of_the_graph_produced(golden_document):
    graph = build(golden_document(UD), UD)
    assert sorted(record.id for record in graph.units) == [
        UD + "#",
        UD + "#/components/schemas/Order",
        UD + "#/paths/~1orders",
        UD + "#/paths/~1orders/get",
        UD + "#/paths/~1orders/post",
    ]


# Relative-file references, through files under tmp_path.


@pytest.fixture
def shared_files(tmp_path):
    """tmp_path/root holds schemas.json (Pet) and an unparseable broken.json; outside.json lies beside
    root, outside it."""
    root = tmp_path / "root"
    write_json(root / "schemas.json", {"Pet": {"type": "object"}})
    (root / "broken.json").write_text('{"Pet": {"type": ', encoding="utf-8")
    write_json(tmp_path / "outside.json", {"Pet": {"type": "object"}})
    return tmp_path


def test_relative_file_reference_under_the_root_becomes_a_typed_edge(shared_files):
    root = shared_files / "root"
    path = write_json(root / "api.json", document_referencing("schemas.json#/Pet"))
    graph = build_file(path, OpenApiAdapter(root=root))
    assert [
        (edge.type, edge.reference, (edge.target or "").endswith("schemas.json#/Pet")) for edge in ref_edges(graph)
    ] == [("ref", "schemas.json#/Pet", True)]


def test_relative_file_reference_under_the_root_gets_no_diagnostic(shared_files):
    root = shared_files / "root"
    path = write_json(root / "api.json", document_referencing("schemas.json#/Pet"))
    graph = build_file(path, OpenApiAdapter(root=root))
    assert codes(graph) == []


NAMING_NOTHING = [
    pytest.param("missing.json#/Pet", id="missing-file"),
    pytest.param("schemas.json#/Dog", id="pointer-the-file-lacks"),
    pytest.param("broken.json#/Pet", id="unparseable-file"),
]


@pytest.mark.parametrize("reference", NAMING_NOTHING)
def test_relative_file_reference_naming_nothing_becomes_an_unresolved_edge(reference, shared_files):
    root = shared_files / "root"
    path = write_json(root / "api.json", document_referencing(reference))
    graph = build_file(path, OpenApiAdapter(root=root))
    assert [(edge.reference, edge.target) for edge in ref_edges(graph)] == [(reference, None)]


@pytest.mark.parametrize("reference", NAMING_NOTHING)
def test_relative_file_reference_naming_nothing_gets_a_ref_dangling_warning(reference, shared_files):
    root = shared_files / "root"
    path = write_json(root / "api.json", document_referencing(reference))
    graph = build_file(path, OpenApiAdapter(root=root))
    assert codes(graph) == [("ref.dangling", "warning")]


OUTSIDE_ROOT = [
    pytest.param("root", "root/api.json", "../outside.json#/Pet", id="configured-root"),
    pytest.param(None, "api/api.json", "../outside.json#/Pet", id="default-root-is-the-document-directory"),
    pytest.param("root", "root/api.json", "nested/../../outside.json#/Pet", id="traversal-through-a-subdirectory"),
]


def adapter_rooted_at(base, root):
    """The adapter with its root at base/root, or with no configured root when root is None."""
    return OpenApiAdapter() if root is None else OpenApiAdapter(root=base / root)


@pytest.mark.parametrize(("root", "location", "reference"), OUTSIDE_ROOT)
def test_relative_file_reference_outside_the_root_becomes_an_unresolved_edge(root, location, reference, shared_files):
    path = write_json(shared_files / location, document_referencing(reference))
    graph = build_file(path, adapter_rooted_at(shared_files, root))
    assert [(edge.reference, edge.target) for edge in ref_edges(graph)] == [(reference, None)]


@pytest.mark.parametrize(("root", "location", "reference"), OUTSIDE_ROOT)
def test_relative_file_reference_outside_the_root_gets_a_ref_out_of_root_warning(
    root, location, reference, shared_files
):
    path = write_json(shared_files / location, document_referencing(reference))
    graph = build_file(path, adapter_rooted_at(shared_files, root))
    assert codes(graph) == [("ref.out_of_root", "warning")]


# Cycles: the Stripe-style subset (golden/stripe-cyclic.json) and self-referencing schemas.


def test_cycle_edges_carry_their_cycle_flags(golden_document):
    graph = build(golden_document(UC), UC)
    assert {(edge.source, edge.target): cycle_of(edge) for edge in ref_edges(graph)} == {
        (UC + "#/paths/~1v1~1customers~1{customer}/get", UC + "#/components/schemas/customer"): None,
        (UC + "#/components/schemas/customer", UC + "#/components/schemas/source"): ["array"],
        (UC + "#/components/schemas/source", UC + "#/components/schemas/charge"): ["polymorphic"],
        (UC + "#/components/schemas/charge", UC + "#/components/schemas/account"): ["required_only"],
        (UC + "#/components/schemas/charge", UC + "#/components/schemas/amount"): None,
        (UC + "#/components/schemas/account", UC + "#/components/schemas/customer"): [],
    }


def test_reference_cycle_gets_one_ref_cycle_diagnostic_below_error(golden_document):
    graph = build(golden_document(UC), UC)
    assert [(diagnostic.code, diagnostic.severity, diagnostic.document) for diagnostic in graph.diagnostics] == [
        ("ref.cycle", "info", UC)
    ]


def self_referencing_document(required):
    return {
        "openapi": "3.0.3",
        "info": INFO,
        "paths": {},
        "components": {
            "schemas": {
                "Node": {
                    "type": "object",
                    "required": required,
                    "properties": {"next": {"$ref": "#/components/schemas/Node"}},
                }
            }
        },
    }


SELF_REFERENCES = [
    pytest.param([], [], id="optional-property-ends-it"),
    pytest.param(["next"], ["required_only"], id="required-property-never-ends-it"),
]


@pytest.mark.parametrize(("required", "flags"), SELF_REFERENCES)
def test_self_referencing_schema_edge_carries_its_cycle_flag(required, flags):
    graph = build(self_referencing_document(required), "self-loop.json")
    assert [(edge.source, edge.target, cycle_of(edge)) for edge in ref_edges(graph)] == [
        ("self-loop.json#/components/schemas/Node", "self-loop.json#/components/schemas/Node", flags)
    ]


@pytest.mark.parametrize(("required", "flags"), SELF_REFERENCES)
def test_self_referencing_schema_gets_one_ref_cycle_diagnostic_below_error(required, flags):
    graph = build(self_referencing_document(required), "self-loop.json")
    assert codes(graph) == [("ref.cycle", "info")]
