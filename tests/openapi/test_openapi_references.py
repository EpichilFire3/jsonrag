"""The resolver: local and root-relative references become typed edges; a `$ref` inside an `x-`
extension stays an opaque value; a reference naming nothing, or whose fragment is not a JSON
Pointer, becomes an unresolved edge plus a `ref.dangling` warning; a relative-file reference outside
the configured root, or with no root configured, becomes an unresolved edge plus a `ref.out_of_root`
warning; a remote reference becomes an unresolved edge plus a `ref.remote` warning; reference cycles
are found, each cycle edge carries its required-only, array or polymorphic flag, and `ref.cycle` is
reported below error (.spec/p1-harness-core.md, requirements 7, 8, 9, 35, 36 and 37; ticket
criteria 5, 6 and 7).

A ref edge's path, and a reference diagnostic's pointer, name the `$ref` member itself. Relative-file
cases go through the loader, as a document enters the adapter, named by its path under the root it
is loaded from.
"""

import json

import pytest

from jsonrag.openapi import OpenApiAdapter

SHA = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
INFO = {"title": "Pets", "version": "1.0.0"}

UD = "dangling-ref.json"
CREATE_ORDER = UD + "#/paths/~1orders/post"
UC = "stripe-cyclic.json"


# The `$ref` member of document_referencing's one reference, by its document pointer.
RESPONSE_SCHEMA_REF = "/paths/~1pets/get/responses/200/content/application~1json/schema/$ref"


def build(document, uri):
    return OpenApiAdapter().build(document, uri, SHA)


def ref_edges(graph):
    return [edge for record in graph.units for edge in record.edges if edge.type == "ref"]


def codes(graph):
    return [(diagnostic.code, diagnostic.severity) for diagnostic in graph.diagnostics]


def diagnosed(graph):
    return [(diagnostic.code, diagnostic.severity, diagnostic.pointer) for diagnostic in graph.diagnostics]


def cycle_of(edge):
    """An edge's cycle flags as a list, or None for an edge in no cycle."""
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
        (edge.type, edge.target, edge.reference, edge.path) for edge in record.edges if edge.type == "ref"
    ] == [("ref", None, "#/components/schemas/OrderInput", "/requestBody/content/application~1json/schema/$ref")]


def test_dangling_reference_gets_one_ref_dangling_warning(golden_document):
    graph = build(golden_document(UD), UD)
    assert diagnosed(graph) == [
        ("ref.dangling", "warning", "/paths/~1orders/post/requestBody/content/application~1json/schema/$ref")
    ]


def test_reference_whose_fragment_is_not_a_pointer_is_dangling():
    graph = build(document_referencing("#Pet"), "fragment.json")
    assert (diagnosed(graph), [(edge.reference, edge.target) for edge in ref_edges(graph)]) == (
        [("ref.dangling", "warning", RESPONSE_SCHEMA_REF)],
        [("#Pet", None)],
    )


# Remote references: a URL scheme or a host is never followed.

REMOTE = [
    pytest.param("https://schemas.example.test/pet.json#/Pet", id="https-url"),
    pytest.param("//schemas.example.test/pet.json#/Pet", id="host-without-scheme"),
]


@pytest.mark.parametrize("reference", REMOTE)
def test_remote_reference_stays_an_unresolved_edge(reference):
    graph = build(document_referencing(reference), "remote.json")
    assert [(edge.reference, edge.target, edge.cycle) for edge in ref_edges(graph)] == [(reference, None, None)]


@pytest.mark.parametrize("reference", REMOTE)
def test_remote_reference_gets_a_ref_remote_warning(reference):
    graph = build(document_referencing(reference), "remote.json")
    assert diagnosed(graph) == [("ref.remote", "warning", RESPONSE_SCHEMA_REF)]


def test_dangling_reference_leaves_the_rest_of_the_graph_produced(golden_document):
    graph = build(golden_document(UD), UD)
    assert sorted(record.id for record in graph.units) == [
        UD + "#",
        UD + "#/components/schemas/Order",
        UD + "#/paths/~1orders",
        UD + "#/paths/~1orders/get",
        UD + "#/paths/~1orders/post",
    ]


# Relative-file references: documents under tmp_path/root, loaded and built with that root. A
# reference is resolved against its document's own directory under the root, and the target's
# document part is the target file's path relative to the root.


@pytest.fixture
def root(tmp_path):
    """tmp_path/root holds schemas.json and common/schemas.json (each with Pet) and an unparseable
    broken.json; outside.json lies beside root, outside it."""
    workload = tmp_path / "root"
    write_json(workload / "schemas.json", {"Pet": {"type": "object"}})
    write_json(workload / "common" / "schemas.json", {"Pet": {"type": "object"}})
    (workload / "broken.json").write_text('{"Pet": {"type": ', encoding="utf-8")
    write_json(tmp_path / "outside.json", {"Pet": {"type": "object"}})
    return workload


def build_under(root, document, reference, build_loaded):
    """The graph of a document at root/document whose one operation references `reference`."""
    write_json(root / document, document_referencing(reference))
    return build_loaded(root, document, OpenApiAdapter(root=root)).graph


UNDER_ROOT = [
    pytest.param("api.json", "schemas.json#/Pet", "schemas.json#/Pet", id="beside-the-document"),
    pytest.param(
        "specs/api.json",
        "../common/schemas.json#/Pet",
        "common/schemas.json#/Pet",
        id="from-a-subdirectory-up-and-across",
    ),
]


@pytest.mark.parametrize(("document", "reference", "target"), UNDER_ROOT)
def test_relative_file_reference_under_the_root_becomes_a_typed_edge(
    document, reference, target, root, build_loaded
):
    graph = build_under(root, document, reference, build_loaded)
    assert [(edge.type, edge.reference, edge.target) for edge in ref_edges(graph)] == [("ref", reference, target)]


@pytest.mark.parametrize(("document", "reference", "target"), UNDER_ROOT)
def test_relative_file_reference_under_the_root_gets_no_diagnostic(document, reference, target, root, build_loaded):
    graph = build_under(root, document, reference, build_loaded)
    assert codes(graph) == []


NAMING_NOTHING = [
    pytest.param("missing.json#/Pet", id="missing-file"),
    pytest.param("schemas.json#/Dog", id="pointer-the-file-lacks"),
    pytest.param("broken.json#/Pet", id="unparseable-file"),
]


@pytest.mark.parametrize("reference", NAMING_NOTHING)
def test_relative_file_reference_naming_nothing_becomes_an_unresolved_edge(reference, root, build_loaded):
    graph = build_under(root, "api.json", reference, build_loaded)
    assert [(edge.reference, edge.target) for edge in ref_edges(graph)] == [(reference, None)]


@pytest.mark.parametrize("reference", NAMING_NOTHING)
def test_relative_file_reference_naming_nothing_gets_a_ref_dangling_warning(reference, root, build_loaded):
    graph = build_under(root, "api.json", reference, build_loaded)
    assert codes(graph) == [("ref.dangling", "warning")]


OUTSIDE_ROOT = [
    pytest.param("../outside.json#/Pet", id="parent-of-the-root"),
    pytest.param("nested/../../outside.json#/Pet", id="traversal-through-a-subdirectory"),
]


@pytest.mark.parametrize("reference", OUTSIDE_ROOT)
def test_relative_file_reference_outside_the_root_becomes_an_unresolved_edge(reference, root, build_loaded):
    graph = build_under(root, "api.json", reference, build_loaded)
    assert [(edge.reference, edge.target) for edge in ref_edges(graph)] == [(reference, None)]


@pytest.mark.parametrize("reference", OUTSIDE_ROOT)
def test_relative_file_reference_outside_the_root_gets_a_ref_out_of_root_warning(reference, root, build_loaded):
    graph = build_under(root, "api.json", reference, build_loaded)
    assert codes(graph) == [("ref.out_of_root", "warning")]


def test_relative_file_reference_with_no_root_configured_becomes_an_unresolved_edge():
    graph = build(document_referencing("schemas.json#/Pet"), "api.json")
    assert [(edge.reference, edge.target) for edge in ref_edges(graph)] == [("schemas.json#/Pet", None)]


def test_relative_file_reference_with_no_root_configured_gets_a_ref_out_of_root_warning():
    graph = build(document_referencing("schemas.json#/Pet"), "api.json")
    assert diagnosed(graph) == [("ref.out_of_root", "warning", RESPONSE_SCHEMA_REF)]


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
