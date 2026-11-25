"""The loader: JSON through the standard library, YAML as YAML 1.2 in ruamel's round-trip mode with
line and column kept, so a unit record built from YAML carries the position of its root and one
built from JSON a null position; unparseable input refused naming the document; a YAML value with no
JSON form kept as its string form with a `yaml.not_json` warning, the document not refused; caps on
bytes, nesting depth, unit count and YAML alias expansions refused with a typed error naming the
document and the cap, the alias cap defaulting to 10,000 (.spec/p1-harness-core.md, requirements 1,
33 and 34; ticket criteria 1 and 9).

Positions are 1-based. A unit's root is the value under its key, so a block mapping's position is
its first nested key's, not the key that names the unit; the spec card's is the document's first
line and column. A cap is exceeded when the measure is strictly greater than it; CapError.cap is the
Caps field name. Depth cases sit well inside and well past the cap, so they hold whether or not the
root counts as level one.
"""

import json

import pytest

from jsonrag.contracts import Position
from jsonrag.loader import DEFAULT_CAPS, CapError, Caps, LoadError, load, locate
from jsonrag.openapi import OpenApiAdapter

INFO = {"title": "Pets", "version": "1.0.0"}

# Block style: every unit's key and its value's first key sit on different lines and columns.
POSITIONED_YAML = (
    "openapi: 3.0.3\n"  # line 1: the spec card, column 1
    "info:\n"
    "  title: Pets\n"
    "  version: 1.0.0\n"
    "paths:\n"
    "  /pets:\n"  # line 6: the path item's key, column 3
    "    parameters:\n"  # line 7: the path item's value, column 5
    "      - name: limit\n"
    "        in: query\n"
    "    get:\n"  # line 10: the operation's key, column 5
    "      operationId: listPets\n"  # line 11: the operation's value, column 7
    "      responses:\n"
    "        '200':\n"
    "          description: Pets\n"
    "components:\n"
    "  schemas:\n"
    "    Pet:\n"  # line 17: the schema's key, column 5
    "      type: object\n"  # line 18: the schema's value, column 7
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


def write(root, name, content):
    """Write a document of that name under root, as text or as the exact bytes given."""
    path = root / name
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    else:
        path.write_bytes(content)


def test_yaml_unit_records_carry_the_line_and_column_of_their_root(tmp_path, build_loaded):
    write(tmp_path, "pets.yaml", POSITIONED_YAML)
    graph = build_loaded(tmp_path, "pets.yaml").graph
    assert {record.id: record.position for record in graph.units} == {
        "pets.yaml#": Position(line=1, column=1),
        "pets.yaml#/paths/~1pets": Position(line=7, column=5),
        "pets.yaml#/paths/~1pets/get": Position(line=11, column=7),
        "pets.yaml#/components/schemas/Pet": Position(line=18, column=7),
    }


def test_json_unit_records_have_a_null_source_position(tmp_path, build_loaded):
    write(tmp_path, "pets.json", POSITIONED_JSON)
    graph = build_loaded(tmp_path, "pets.json").graph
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
        pytest.param("1.5", 1.5, id="yaml-1-2-float"),
        pytest.param("&flag true", True, id="anchored-boolean"),
        pytest.param("2024-01-01", "2024-01-01", id="date"),
        pytest.param("2024-02-29", "2024-02-29", id="leap-day"),
        pytest.param("2023-02-30", "2023-02-30", id="thirtieth-of-february"),
        pytest.param("2024-01-01T10:00:00Z", "2024-01-01T10:00:00Z", id="datetime"),
    ],
)
def test_yaml_scalars_load_under_yaml_1_2_rules(scalar, value, tmp_path):
    write(
        tmp_path,
        "scalars.yaml",
        "openapi: 3.0.3\ninfo: {title: Pets, version: 1.0.0}\npaths: {}\nx-value: " + scalar + "\n",
    )
    source = load(tmp_path, "scalars.yaml")
    assert source.document["x-value"] == value


# YAML reads `200:` as an integer key, and JSON Pointer tokens are strings: every key that is not a string becomes the
# JSON text of its value, in its place and with the line and column of its value kept, whatever kind it was.

KEYED_YAML = (
    "openapi: 3.0.3\n"
    "info: {title: Pets, version: 1.0.0}\n"
    "paths:\n"
    "  /pets:\n"
    "    get:\n"
    "      responses:\n"
    "        200:\n"
    "          description: Pets\n"
    "        KEY\n"
    "          description: Other\n"
)


@pytest.mark.parametrize(
    ("key", "text"),
    [
        pytest.param("404:", "404", id="integer"),
        pytest.param("1.5:", "1.5", id="float"),
        pytest.param("true:", "true", id="boolean"),
        pytest.param("null:", "null", id="null"),
        pytest.param("? [a, b]\n        :", "('a', 'b')", id="sequence"),
    ],
)
def test_yaml_keys_that_are_not_strings_load_as_their_text_in_place(key, text, tmp_path):
    write(tmp_path, "keys.yaml", KEYED_YAML.replace("KEY", key))
    responses = load(tmp_path, "keys.yaml").document["paths"]["/pets"]["get"]["responses"]
    assert list(responses) == ["200", text]


def test_yaml_integer_key_keeps_the_position_of_its_value(tmp_path):
    write(tmp_path, "keys.yaml", KEYED_YAML.replace("KEY", "404:"))
    responses = load(tmp_path, "keys.yaml").document["paths"]["/pets"]["get"]["responses"]
    assert (locate(responses, "200"), locate(responses, "404")) == (
        Position(line=8, column=11),
        Position(line=10, column=11),
    )


def test_yaml_integer_keys_reach_the_unit_graph_as_pointer_tokens(tmp_path, build_loaded):
    write(tmp_path, "keys.yaml", KEYED_YAML.replace("KEY", "404:"))
    graph = build_loaded(tmp_path, "keys.yaml").graph
    assert (
        "keys.yaml#/paths/~1pets/get" in {record.id for record in graph.units},
        [diagnostic.code for diagnostic in graph.diagnostics],
    ) == (True, [])


def test_load_reads_a_document_whose_name_has_spaces_and_accents(tmp_path):
    write(tmp_path, "pet store \u00e9t\u00e9.yaml", SMALL_YAML)
    source = load(tmp_path, "pet store \u00e9t\u00e9.yaml")
    assert source.document["info"]["title"] == "Pets"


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
    write(tmp_path, name, content)
    with pytest.raises(LoadError) as refusal:
        load(tmp_path, name)
    assert name in str(refusal.value)


# YAML values with no JSON form: a binary, a set and a scalar with an unknown tag. Each is kept as its
# string form (the base64 text; the members as a JSON list; the scalar's text), classed by its
# nearest key like any string, and warned about at its own pointer. The date beside them is plain
# text and gets no warning.

NOT_JSON_YAML = (
    "openapi: 3.0.3\n"
    "info:\n"
    "  title: Pets\n"
    "  version: 1.0.0\n"
    "x-released: 2020-01-02\n"
    "paths: {}\n"
    "components:\n"
    "  schemas:\n"
    "    Blob:\n"
    "      type: object\n"
    "      properties:\n"
    "        blob:\n"
    "          default: !!binary aGVsbG8=\n"
    "        tags:\n"
    "          default: !!set {a, b}\n"
    "        note:\n"
    "          description: !foo bar\n"
)
BLOB = "not-json.yaml#/components/schemas/Blob"
BLOB_PROPERTIES = "/components/schemas/Blob/properties"


def test_yaml_value_with_no_json_form_keeps_the_document(tmp_path, build_loaded):
    write(tmp_path, "not-json.yaml", NOT_JSON_YAML)
    graph = build_loaded(tmp_path, "not-json.yaml").graph
    assert sorted(record.id for record in graph.units) == ["not-json.yaml#", BLOB]


def test_yaml_value_with_no_json_form_is_held_as_its_string_form(tmp_path, build_loaded):
    write(tmp_path, "not-json.yaml", NOT_JSON_YAML)
    graph = build_loaded(tmp_path, "not-json.yaml").graph
    record = {record.id: record for record in graph.units}[BLOB]
    assert (record.filterable, record.text, record.other) == (
        {"/type": "object"},
        {"/properties/note/description": "bar"},
        {"/properties/blob/default": "aGVsbG8=", "/properties/tags/default": '["a", "b"]'},
    )


def test_yaml_value_with_no_json_form_gets_a_yaml_not_json_warning_at_its_pointer(tmp_path, build_loaded):
    write(tmp_path, "not-json.yaml", NOT_JSON_YAML)
    graph = build_loaded(tmp_path, "not-json.yaml").graph
    assert sorted((diagnostic.code, diagnostic.severity, diagnostic.pointer) for diagnostic in graph.diagnostics) == [
        ("yaml.not_json", "warning", BLOB_PROPERTIES + "/blob/default"),
        ("yaml.not_json", "warning", BLOB_PROPERTIES + "/note/description"),
        ("yaml.not_json", "warning", BLOB_PROPERTIES + "/tags/default"),
    ]


def test_loader_keeps_a_yaml_value_with_no_json_form_as_text_of_its_kind(tmp_path):
    write(tmp_path, "not-json.yaml", NOT_JSON_YAML)
    properties = load(tmp_path, "not-json.yaml").document["components"]["schemas"]["Blob"]["properties"]
    kept = {
        "blob": properties["blob"]["default"],
        "tags": properties["tags"]["default"],
        "note": properties["note"]["description"],
    }
    assert {name: (str(value), value.kind) for name, value in kept.items()} == {
        "blob": ("aGVsbG8=", "binary"),
        "tags": ('["a", "b"]', "set"),
        "note": ("bar", "tagged scalar"),
    }


@pytest.mark.parametrize(("name", "content"), SMALL_DOCUMENTS)
def test_load_accepts_input_at_the_byte_cap(name, content, tmp_path):
    write(tmp_path, name, content)
    source = load(tmp_path, name, Caps(bytes=len(content)))
    assert source.document["info"]["title"] == "Pets"


@pytest.mark.parametrize(("name", "content"), SMALL_DOCUMENTS)
def test_load_refuses_input_one_byte_past_the_byte_cap(name, content, tmp_path):
    write(tmp_path, name, content)
    with pytest.raises(CapError) as refusal:
        load(tmp_path, name, Caps(bytes=len(content) - 1))
    assert (refusal.value.cap, refusal.value.limit, name in str(refusal.value)) == ("bytes", len(content) - 1, True)


@pytest.mark.parametrize(("name", "content"), SMALL_DOCUMENTS)
def test_load_accepts_input_well_inside_the_depth_cap(name, content, tmp_path):
    write(tmp_path, name, content)
    source = load(tmp_path, name, Caps(depth=4))
    assert source.document["info"]["title"] == "Pets"


@pytest.mark.parametrize(("name", "content"), DEEP_DOCUMENTS)
def test_load_refuses_input_nested_past_the_depth_cap(name, content, tmp_path):
    write(tmp_path, name, content)
    with pytest.raises(CapError) as refusal:
        load(tmp_path, name, Caps(depth=4))
    assert (refusal.value.cap, refusal.value.limit, name in str(refusal.value)) == ("depth", 4, True)


def test_load_accepts_yaml_at_the_alias_cap(tmp_path):
    write(tmp_path, "aliased.yaml", ALIASED_YAML)
    source = load(tmp_path, "aliased.yaml", Caps(aliases=3))
    assert source.document["x-third"] == {"owner": "pets-team"}


def test_load_refuses_yaml_one_alias_past_the_alias_cap(tmp_path):
    write(tmp_path, "aliased.yaml", ALIASED_YAML)
    with pytest.raises(CapError) as refusal:
        load(tmp_path, "aliased.yaml", Caps(aliases=2))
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
