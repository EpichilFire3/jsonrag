"""The layout of the ts-like and yaml serialisations (.spec/p2-assembly-card.md, Addendum 2, Behaviour 48 and 49;
ticket #56).

Ts-like is a TypeScript object literal: keys that are identifiers are written bare and every other key quoted,
scalars and strings as in JSON, one member per line. It is not a type declaration. Yaml is block style, keeps each
object's members in their own order, does not fold long strings onto further lines, and writes no version
directive line and no anchors or aliases.

Round-trip compares data, not layout, so these rules are checked on the text itself: through write, and through
render_operation on a hand document whose operation has an identifier key, an x- key, members out of
alphabetical order and a description over 200 characters. The spec fixes neither the indentation nor which quote
a quoted key takes, nor a trailing comma, so the patterns below accept any of them.
"""

import copy
import re

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import render_operation
from p2_assembly.serialisations import write

SHA = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
NAME = "reports.json"
GET_REPORT = "reports.json#/paths/~1reports/get"

LONG_DESCRIPTION = (
    "Builds the monthly report for one kennel, listing every dog that stayed during the month with its arrival "
    "date, its departure date, the run it was housed in, the meals it was served and any treatment the duty vet "
    "gave it, so that owners can check the bill line by line"
)

# The operation's members are in document order, which is not alphabetical order.
REPORTS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Reports", "version": "1.0.0"},
    "paths": {
        "/reports": {
            "get": {
                "summary": "Kennel report",
                "operationId": "getKennelReport",
                "x-rate-limit": 30,
                "description": LONG_DESCRIPTION,
                "responses": {"200": {"description": "The report"}},
            },
        },
    },
}

IDENTIFIER_KEYS = [
    pytest.param("operationId", r"^[ \t]*operationId[ \t]*:", id="camel-case"),
    pytest.param("_links", r"^[ \t]*_links[ \t]*:", id="leading-underscore"),
    pytest.param("schema2", r"^[ \t]*schema2[ \t]*:", id="trailing-digit"),
    pytest.param("x", r"^[ \t]*x[ \t]*:", id="one-letter"),
]

NON_IDENTIFIER_KEYS = [
    pytest.param("x-rate-limit", r"""^[ \t]*(["'])x-rate-limit\1[ \t]*:""", id="hyphen"),
    pytest.param("200", r"""^[ \t]*(["'])200\1[ \t]*:""", id="digits-only"),
    pytest.param("2xx", r"""^[ \t]*(["'])2xx\1[ \t]*:""", id="digit-first"),
    pytest.param("application/json", r"""^[ \t]*(["'])application/json\1[ \t]*:""", id="slash"),
    pytest.param("a b", r"""^[ \t]*(["'])a b\1[ \t]*:""", id="space"),
    pytest.param("", r"""^[ \t]*(["'])\1[ \t]*:""", id="empty"),
]

# Each member as a whole line: the bare key, the value as JSON writes it, an optional trailing comma.
JSON_SCALARS = [
    pytest.param({"flag": True}, r"^[ \t]*flag[ \t]*:[ \t]*true[ \t]*,?[ \t]*$", id="true"),
    pytest.param({"flag": False}, r"^[ \t]*flag[ \t]*:[ \t]*false[ \t]*,?[ \t]*$", id="false"),
    pytest.param({"owner": None}, r"^[ \t]*owner[ \t]*:[ \t]*null[ \t]*,?[ \t]*$", id="null"),
    pytest.param({"count": 0}, r"^[ \t]*count[ \t]*:[ \t]*0[ \t]*,?[ \t]*$", id="zero"),
    pytest.param({"offset": -1.5}, r"^[ \t]*offset[ \t]*:[ \t]*-1\.5[ \t]*,?[ \t]*$", id="negative-decimal"),
    pytest.param({"big": 9007199254740993}, r"^[ \t]*big[ \t]*:[ \t]*9007199254740993[ \t]*,?[ \t]*$", id="above-2-53"),
    pytest.param({"name": "Rex"}, r'^[ \t]*name[ \t]*:[ \t]*"Rex"[ \t]*,?[ \t]*$', id="plain-string"),
    pytest.param(
        {"note": 'say "hi"\nbye'},
        r'^[ \t]*note[ \t]*:[ \t]*"say \\"hi\\"\\nbye"[ \t]*,?[ \t]*$',
        id="string-with-quotes-and-newline",
    ),
    pytest.param({"note": ""}, r'^[ \t]*note[ \t]*:[ \t]*""[ \t]*,?[ \t]*$', id="empty-string"),
    pytest.param({"code": "0"}, r'^[ \t]*code[ \t]*:[ \t]*"0"[ \t]*,?[ \t]*$', id="numeric-string"),
    pytest.param({"word": "null"}, r'^[ \t]*word[ \t]*:[ \t]*"null"[ \t]*,?[ \t]*$', id="keyword-string"),
]

NESTED = {"operationId": "listDogs", "responses": {"200": {"description": "OK", "x-cache": False}}, "tags": ["dogs"]}

# Every member of NESTED, each starting a line of its own; scalar members fill their line.
NESTED_MEMBERS = [
    pytest.param(r'^[ \t]*operationId[ \t]*:[ \t]*"listDogs"[ \t]*,?[ \t]*$', id="operation-id"),
    pytest.param(r"^[ \t]*responses[ \t]*:", id="responses"),
    pytest.param(r"""^[ \t]*(["'])200\1[ \t]*:""", id="status-code"),
    pytest.param(r'^[ \t]*description[ \t]*:[ \t]*"OK"[ \t]*,?[ \t]*$', id="description"),
    pytest.param(r"""^[ \t]*(["'])x-cache\1[ \t]*:[ \t]*false[ \t]*,?[ \t]*$""", id="x-key"),
    pytest.param(r"^[ \t]*tags[ \t]*:", id="tags"),
]

UNSORTED_MEMBERS = [
    pytest.param({"zeta": 1, "alpha": 2, "mid": 3}, id="top-level"),
    pytest.param({"outer": {"zeta": 1, "alpha": 2, "mid": 3}}, id="nested-object"),
    pytest.param({"items": [{"zeta": 1, "alpha": 2, "mid": 3}]}, id="object-in-a-list"),
]

LONG_201 = "dog " * 50 + "x"
LONG_1003 = "word " * 200 + "end"
LONG_NEEDING_QUOTES = "Usage: " + "dog #tag " * 27 + "end"

LONG_STRINGS = [
    pytest.param({"description": LONG_201}, LONG_201, id="201-characters-plain"),
    pytest.param({"parameters": [{"description": LONG_1003}]}, LONG_1003, id="1003-characters-nested-in-a-list"),
    pytest.param({"description": LONG_NEEDING_QUOTES}, LONG_NEEDING_QUOTES, id="253-characters-needing-quotes"),
]

SCHEMA = {"type": "string"}
# The same object, SCHEMA, appears twice.
REPEATED = {"parameters": [{"name": "breed", "schema": SCHEMA}, {"name": "colour", "schema": SCHEMA}]}


@pytest.fixture(scope="module")
def reports_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the reports document."""
    return OpenApiAdapter().build(copy.deepcopy(REPORTS), NAME, SHA)


@pytest.mark.parametrize(("key", "pattern"), IDENTIFIER_KEYS)
def test_ts_like_writes_an_identifier_key_bare(key, pattern):
    text = write({key: "v"}, "ts-like")
    assert len(re.findall(pattern, text, re.MULTILINE)) == 1


@pytest.mark.parametrize(("key", "pattern"), NON_IDENTIFIER_KEYS)
def test_ts_like_quotes_a_key_that_is_not_an_identifier(key, pattern):
    text = write({key: "v"}, "ts-like")
    assert len(re.findall(pattern, text, re.MULTILINE)) == 1


@pytest.mark.parametrize(("value", "pattern"), JSON_SCALARS)
def test_ts_like_writes_scalars_and_strings_as_json(value, pattern):
    text = write(value, "ts-like")
    assert len(re.findall(pattern, text, re.MULTILINE)) == 1


@pytest.mark.parametrize("pattern", NESTED_MEMBERS)
def test_ts_like_writes_each_member_on_its_own_line(pattern):
    text = write(NESTED, "ts-like")
    assert len(re.findall(pattern, text, re.MULTILINE)) == 1


@pytest.mark.parametrize(
    "pattern",
    [
        pytest.param(r"^[ \t]*operationId[ \t]*:", id="operation-id-bare"),
        pytest.param(r"""^[ \t]*(["'])x-rate-limit\1[ \t]*:""", id="x-rate-limit-quoted"),
    ],
)
def test_ts_like_render_writes_identifier_keys_bare_and_other_keys_quoted(pattern, reports_graph):
    text = render_operation(reports_graph, GET_REPORT)["ts-like"].text
    assert len(re.findall(pattern, text, re.MULTILINE)) == 1


@pytest.mark.parametrize("value", UNSORTED_MEMBERS)
def test_yaml_keeps_members_in_the_object_s_own_order(value):
    text = write(value, "yaml")
    assert sorted(["alpha", "mid", "zeta"], key=text.index) == ["zeta", "alpha", "mid"]


@pytest.mark.parametrize(("value", "long_string"), LONG_STRINGS)
def test_yaml_writes_a_long_string_on_one_line(value, long_string):
    # A folded string has a line break in place of one of its blanks, so it is no longer a run of the text.
    text = write(value, "yaml")
    assert long_string in text


def test_yaml_writes_no_version_directive_line():
    text = write({"operationId": "listDogs", "responses": {"ok": {"description": "OK"}}}, "yaml")
    assert "%YAML" not in text


def test_yaml_writes_no_anchor_or_alias_for_a_repeated_object():
    text = write(REPEATED, "yaml")
    assert ("&" in text, "*" in text) == (False, False)


def test_yaml_writes_nested_containers_in_block_style():
    text = write({"responses": {"ok": {"description": "OK"}}, "tags": ["dogs", "kennels"]}, "yaml")
    assert ("{" in text, "[" in text) == (False, False)


def test_yaml_render_keeps_the_operation_s_member_order(reports_graph):
    text = render_operation(reports_graph, GET_REPORT)["yaml"].text
    assert sorted(["description", "operationId", "responses", "summary", "x-rate-limit"], key=text.index) == [
        "summary",
        "operationId",
        "x-rate-limit",
        "description",
        "responses",
    ]


def test_yaml_render_keeps_the_long_description_on_one_line(reports_graph):
    text = render_operation(reports_graph, GET_REPORT)["yaml"].text
    assert LONG_DESCRIPTION in text
