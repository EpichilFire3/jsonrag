"""The loader: JSON through the standard library, YAML as YAML 1.2 in ruamel's round-trip mode with
line and column kept, so a unit record built from YAML carries the position of its root and one
built from JSON a null position; unparseable input refused naming the document; caps on bytes,
nesting depth, unit count and YAML alias expansions refused with a typed error naming the document
and the cap, the alias cap defaulting to 10,000 (.spec/p1-harness-core.md, requirements 1, 33 and
34; ticket criteria 1 and 9).

Positions are 1-based (the loader's locate docstring). The spec does not say whether a unit root's
position is its key's or its value's, so units other than the spec card are written in flow style on
their key's line and only their line is asserted (ledger ruling R10). A cap is exceeded when the
measure is strictly greater than it; CapError.cap is the Caps field name (ruling R11). Depth cases sit
well inside and well past the cap because the spec does not say whether the root counts as level one.
"""

import json

import pytest

from jsonrag.contracts import Position
from jsonrag.loader import DEFAULT_CAPS, CapError, Caps, LoadError, load
from jsonrag.openapi import OpenApiAdapter

INFO = {"title": "Pets", "version": "1.0.0"}

POSITIONED_YAML = (
    "openapi: 3.0.3\n"
    "info: {title: Pets, version: 1.0.0}\n"
    "paths:\n"
    "  /pets: {get: {operationId: listPets, responses: {'200': {description: Pets}}}}\n"
    "components:\n"
    "  schemas:\n"
    "    Pet: {type: object}\n"
)
POSITIONED_JSON = json.dumps(
    {
        "openapi": "3.0.3",
        "info": INFO,
        "paths": {"/pets": {"get": {"operationId": "listPets", "responses": {"200": {"description": "Pets"}}}}},
        "components": {"schemas": {"Pet": {"type": "object"}}},
    },
    indent=2,
)

SMALL_JSON = b'{"openapi": "3.0.3", "info": {"title": "Pets", "version": "1.0.0"}, "paths": {}}'
SMALL_YAML = b"openapi: 3.0.3\ninfo: {title: Pets, version: 1.0.0}\npaths: {}\n"
SMALL_DOCUMENTS = [
    pytest.param("small.json", SMALL_JSON, id="json"),
    pytest.param("small.yaml", SMALL_YAML, id="yaml"),
]

# Eight nested containers counting the root: x-deep, a, b, c, d, e and the empty object under f.
DEEP_JSON = json.dumps(
    {
        "openapi": "3.0.3",
        "info": INFO,
        "paths": {},
        "x-deep": {"a": {"b": {"c": {"d": {"e": {"f": {}}}}}}},
    }
).encode()
DEEP_YAML = (
    b"openapi: 3.0.3\n"
    b"info: {title: Pets, version: 1.0.0}\n"
    b"paths: {}\n"
    b"x-deep:\n"
    b"  a:\n"
    b"    b:\n"
    b"      c:\n"
    b"        d:\n"
    b"          e:\n"
    b"            f: {}\n"
)
DEEP_DOCUMENTS = [
    pytest.param("deep.json", DEEP_JSON, id="json"),
    pytest.param("deep.yaml", DEEP_YAML, id="yaml"),
]

# Three alias expansions of one anchor.
ALIASED_YAML = (
    b"openapi: 3.0.3\n"
    b"info: {title: Pets, version: 1.0.0}\n"
    b"paths: {}\n"
    b"x-shared: &shared {owner: pets-team}\n"
    b"x-first: *shared\n"
    b"x-second: *shared\n"
    b"x-third: *shared\n"
)

# Five units: the spec card, one path item and its three operations.
FIVE_UNIT_DOCUMENT = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {
        "/pets": {
            "get": {"operationId": "listPets", "responses": {"200": {"description": "Pets"}}},
            "post": {"operationId": "createPet", "responses": {"201": {"description": "Created"}}},
            "delete": {"operationId": "deletePets", "responses": {"204": {"description": "Deleted"}}},
        }
    },
}


def write(tmp_path, name, content):
    path = tmp_path / name
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    else:
        path.write_bytes(content)
    return path


def build_loaded(path, uri):
    source = load(path)
    return OpenApiAdapter().build(source.document, uri, source.sha256)


# Source positions.


def test_yaml_unit_records_carry_the_line_of_their_root(tmp_path):
    graph = build_loaded(write(tmp_path, "pets.yaml", POSITIONED_YAML), "pets.yaml")
    assert {record.id: getattr(record.position, "line", None) for record in graph.units} == {
        "pets.yaml#": 1,
        "pets.yaml#/paths/~1pets": 4,
        "pets.yaml#/paths/~1pets/get": 4,
        "pets.yaml#/components/schemas/Pet": 7,
    }


def test_yaml_spec_card_carries_line_1_column_1(tmp_path):
    graph = build_loaded(write(tmp_path, "pets.yaml", POSITIONED_YAML), "pets.yaml")
    positions = {record.id: record.position for record in graph.units}
    assert positions["pets.yaml#"] == Position(line=1, column=1)


def test_json_unit_records_have_a_null_source_position(tmp_path):
    graph = build_loaded(write(tmp_path, "pets.json", POSITIONED_JSON), "pets.json")
    assert {record.id: record.position for record in graph.units} == {
        "pets.json#": None,
        "pets.json#/paths/~1pets": None,
        "pets.json#/paths/~1pets/get": None,
        "pets.json#/components/schemas/Pet": None,
    }


# YAML 1.2: the YAML 1.1 booleans are strings, 0o is octal, and a date stays the text it was
# written as (the loader's constructor docstring), even one that names no calendar day.


@pytest.mark.parametrize(
    ("scalar", "value"),
    [
        pytest.param("yes", "yes", id="yaml-1-1-boolean-yes"),
        pytest.param("No", "No", id="yaml-1-1-boolean-no"),
        pytest.param("on", "on", id="yaml-1-1-boolean-on"),
        pytest.param("OFF", "OFF", id="yaml-1-1-boolean-off"),
        pytest.param("y", "y", id="yaml-1-1-boolean-y"),
        pytest.param("true", True, id="yaml-1-2-boolean"),
        pytest.param("null", None, id="yaml-1-2-null"),
        pytest.param("0o10", 8, id="yaml-1-2-octal"),
        pytest.param("2024-01-01", "2024-01-01", id="date"),
        pytest.param("2024-02-29", "2024-02-29", id="leap-day"),
        pytest.param("2023-02-30", "2023-02-30", id="thirtieth-of-february"),
        pytest.param("2024-01-01T10:00:00Z", "2024-01-01T10:00:00Z", id="datetime"),
    ],
)
def test_yaml_scalars_load_under_yaml_1_2_rules(scalar, value, tmp_path):
    content = "openapi: 3.0.3\ninfo: {title: Pets, version: 1.0.0}\npaths: {}\nx-value: " + scalar + "\n"
    source = load(write(tmp_path, "scalars.yaml", content))
    assert source.document["x-value"] == value


def test_load_reads_a_document_whose_name_has_spaces_and_accents(tmp_path):
    source = load(write(tmp_path, "pet store \u00e9t\u00e9.yaml", SMALL_YAML))
    assert source.document["info"]["title"] == "Pets"


# Unparseable input.


@pytest.mark.parametrize(
    ("name", "content"),
    [
        pytest.param("truncated.json", b'{"openapi": "3.0.3", "info": {', id="truncated-json"),
        pytest.param("empty.json", b"", id="empty-json-file"),
        pytest.param("latin1.json", b'{"openapi": "3.0.3", "info": {"title": "P\xe9ts"}}', id="json-not-utf-8"),
        pytest.param("unclosed.yaml", b"openapi: 3.0.3\npaths: {/pets: [\n", id="unclosed-yaml-flow"),
        pytest.param("tabbed.yaml", b"openapi: 3.0.3\npaths:\n\t/pets: {}\n", id="tab-indented-yaml"),
        pytest.param("latin1.yaml", b"openapi: 3.0.3\ninfo: {title: P\xe9ts}\n", id="yaml-not-utf-8"),
    ],
)
def test_load_refuses_unparseable_input_naming_the_document(name, content, tmp_path):
    path = write(tmp_path, name, content)
    with pytest.raises(LoadError) as refusal:
        load(path)
    assert name in str(refusal.value)


# Caps.


@pytest.mark.parametrize(("name", "content"), SMALL_DOCUMENTS)
def test_load_accepts_input_at_the_byte_cap(name, content, tmp_path):
    source = load(write(tmp_path, name, content), Caps(bytes=len(content)))
    assert source.document["info"]["title"] == "Pets"


@pytest.mark.parametrize(("name", "content"), SMALL_DOCUMENTS)
def test_load_refuses_input_one_byte_past_the_byte_cap(name, content, tmp_path):
    path = write(tmp_path, name, content)
    with pytest.raises(CapError) as refusal:
        load(path, Caps(bytes=len(content) - 1))
    assert (refusal.value.cap, refusal.value.limit, name in str(refusal.value)) == ("bytes", len(content) - 1, True)


@pytest.mark.parametrize(("name", "content"), SMALL_DOCUMENTS)
def test_load_accepts_input_well_inside_the_depth_cap(name, content, tmp_path):
    source = load(write(tmp_path, name, content), Caps(depth=4))
    assert source.document["info"]["title"] == "Pets"


@pytest.mark.parametrize(("name", "content"), DEEP_DOCUMENTS)
def test_load_refuses_input_nested_past_the_depth_cap(name, content, tmp_path):
    path = write(tmp_path, name, content)
    with pytest.raises(CapError) as refusal:
        load(path, Caps(depth=4))
    assert (refusal.value.cap, refusal.value.limit, name in str(refusal.value)) == ("depth", 4, True)


def test_load_accepts_yaml_at_the_alias_cap(tmp_path):
    source = load(write(tmp_path, "aliased.yaml", ALIASED_YAML), Caps(aliases=3))
    assert source.document["x-third"] == {"owner": "pets-team"}


def test_load_refuses_yaml_one_alias_past_the_alias_cap(tmp_path):
    path = write(tmp_path, "aliased.yaml", ALIASED_YAML)
    with pytest.raises(CapError) as refusal:
        load(path, Caps(aliases=2))
    assert (refusal.value.cap, refusal.value.limit, "aliased.yaml" in str(refusal.value)) == ("aliases", 2, True)


def test_build_accepts_a_document_at_the_unit_count_cap():
    graph = OpenApiAdapter(caps=Caps(units=5)).build(FIVE_UNIT_DOCUMENT, "units.json", "0" * 64)
    assert sorted(record.id for record in graph.units) == [
        "units.json#",
        "units.json#/paths/~1pets",
        "units.json#/paths/~1pets/delete",
        "units.json#/paths/~1pets/get",
        "units.json#/paths/~1pets/post",
    ]


def test_build_refuses_a_document_one_unit_past_the_unit_count_cap():
    adapter = OpenApiAdapter(caps=Caps(units=4))
    with pytest.raises(CapError) as refusal:
        adapter.build(FIVE_UNIT_DOCUMENT, "units.json", "0" * 64)
    assert (refusal.value.cap, refusal.value.limit, "units.json" in str(refusal.value)) == ("units", 4, True)


def test_default_alias_cap_is_ten_thousand_expansions():
    assert DEFAULT_CAPS.aliases == 10_000
