"""The leaf partition's text: the leaf's RFC 9535 Normalized Path and its value, as phase 0 embedded it,
under the breadcrumb (.spec/p1-retrieval-build.md, Behaviour 4 and 5; ticket criterion 7; orchestrator
ruling R1).

A leaf segment names the one unit holding the leaf and the leaf's JSON Pointer relative to that unit's root
(the Segment contract). The leaf's full pointer is the unit's pointer followed by that relative one; the
Normalized Path and the long breadcrumb are of the full pointer, never the relative one.

A Normalized Path (RFC 9535, section 2.7) is "$" and one bracketed selector per reference token of the
leaf's full JSON Pointer: a member name in single quotes, with RFC 6901's ~1 and ~0 undone, an apostrophe and
a backslash escaped by a backslash, and a double quote and non-ASCII text as they are; an array index as a
bare number. The value follows after ": ", the format of the implementation's printed examples. A string
value is written as it is, and any other value as its JSON text, as phase 0 wrote it.

- long adds one line above the text: the document title, the owning operation's "<METHOD> <path>" when the
  leaf lies inside one operation's subtree, and the leaf's full JSON Pointer, joined by " > ". An empty
  part is left out. A leaf keeps ruling R1 even where the operation's path item has a summary: /alerts
  has one, "Alert collection", and it is not part of a leaf's breadcrumb (orchestrator ruling R24b).
- short is the owning operation's "<METHOD> <path>" alone; a leaf outside every operation gets nothing.

An operation's subtree is /paths/<path>/<method>, compared by whole reference tokens: a leaf under
/paths/~1alerts~1{id}/get belongs to GET /alerts/{id}, never to GET /alerts. A path-level parameter, a
component and the spec card's members lie in no operation's subtree. The documents are conftest.py's.
"""

import pytest

from p1_retrieval.texts import LeafText

NONE = "none"
SHORT = "short"
LONG = "long"

SPEC_CARD = "alerts.json#"
LIST_ALERTS = "alerts.json#/paths/~1alerts/get"
ALERT_PATH_ITEM = "alerts.json#/paths/~1alerts~1{id}"
SHOW_ALERT = "alerts.json#/paths/~1alerts~1{id}/get"
UPDATE_ALERT = "alerts.json#/paths/~1alerts~1{id}/patch"
STORE_FILE = "alerts.json#/paths/~1~0user~1files~1{path}/put"
ALERT_SCHEMA = "alerts.json#/components/schemas/Alert"


@pytest.mark.parametrize(
    ("holder", "leaf", "text"),
    [
        pytest.param(
            LIST_ALERTS,
            "/summary",
            "$['paths']['/alerts']['get']['summary']: List alerts",
            id="operation-member",
        ),
        pytest.param(
            LIST_ALERTS,
            "/parameters/0/name",
            "$['paths']['/alerts']['get']['parameters'][0]['name']: since",
            id="array-index-inside-an-operation",
        ),
        pytest.param(
            ALERT_PATH_ITEM,
            "/parameters/1/name",
            "$['paths']['/alerts/{id}']['parameters'][1]['name']: id",
            id="path-level-parameter",
        ),
        pytest.param(
            ALERT_SCHEMA,
            "/type",
            "$['components']['schemas']['Alert']['type']: object",
            id="component-member",
        ),
        pytest.param(
            ALERT_SCHEMA,
            "/properties/level/enum/1",
            "$['components']['schemas']['Alert']['properties']['level']['enum'][1]: critical",
            id="array-index-inside-a-component",
        ),
        pytest.param(SPEC_CARD, "/openapi", "$['openapi']: 3.0.3", id="root-member"),
        pytest.param(
            STORE_FILE,
            "/summary",
            "$['paths']['/~user/files/{path}']['put']['summary']: Store one file",
            id="tilde-slashes-and-braces-unescaped-from-the-unit-pointer",
        ),
        pytest.param(SPEC_CARD, "/info/x-a~01b", "$['info']['x-a~1b']: tilde one", id="literal-tilde-one-in-a-key"),
        pytest.param(
            SPEC_CARD,
            "/info/x-o'brien",
            "$['info']['x-o\\'brien']: apostrophe",
            id="apostrophe-escaped",
        ),
        pytest.param(
            SPEC_CARD,
            "/info/x-back\\slash",
            "$['info']['x-back\\\\slash']: backslash",
            id="backslash-escaped",
        ),
        pytest.param(
            SPEC_CARD,
            '/info/x-say "hi"',
            "$['info']['x-say \"hi\"']: double quote",
            id="double-quote-as-it-is",
        ),
        pytest.param(
            SPEC_CARD,
            "/info/x-café-東京",
            "$['info']['x-café-東京']: Zeige ein Café, ü ö ß",
            id="non-ascii-as-it-is",
        ),
    ],
)
def test_leaf_text_is_its_normalized_path_and_value(holder, leaf, text, alerts_graph, leaf_segment):
    texts = LeafText(NONE).build(leaf_segment(holder, leaf), alerts_graph)
    assert texts == (text,)


@pytest.mark.parametrize(
    ("graph", "holder", "leaf", "text"),
    [
        pytest.param(
            "alerts_graph",
            LIST_ALERTS,
            "/summary",
            "Alert service > GET /alerts > /paths/~1alerts/get/summary\n"
            "$['paths']['/alerts']['get']['summary']: List alerts",
            id="operation-member-without-its-path-item-summary",
        ),
        pytest.param(
            "alerts_graph",
            LIST_ALERTS,
            "/parameters/0/name",
            "Alert service > GET /alerts > /paths/~1alerts/get/parameters/0/name\n"
            "$['paths']['/alerts']['get']['parameters'][0]['name']: since",
            id="deep-inside-an-operation",
        ),
        pytest.param(
            "alerts_graph",
            SHOW_ALERT,
            "/summary",
            "Alert service > GET /alerts/{id} > /paths/~1alerts~1{id}/get/summary\n"
            "$['paths']['/alerts/{id}']['get']['summary']: Show one alert",
            id="operation-of-a-path-extending-another",
        ),
        pytest.param(
            "alerts_graph",
            STORE_FILE,
            "/summary",
            "Alert service > PUT /~user/files/{path} > /paths/~1~0user~1files~1{path}/put/summary\n"
            "$['paths']['/~user/files/{path}']['put']['summary']: Store one file",
            id="tilde-and-slash-escaped-in-the-pointer",
        ),
        pytest.param(
            "alerts_graph",
            ALERT_PATH_ITEM,
            "/parameters/1/name",
            "Alert service > /paths/~1alerts~1{id}/parameters/1/name\n"
            "$['paths']['/alerts/{id}']['parameters'][1]['name']: id",
            id="path-level-parameter-without-an-operation",
        ),
        pytest.param(
            "alerts_graph",
            ALERT_SCHEMA,
            "/type",
            "Alert service > /components/schemas/Alert/type\n$['components']['schemas']['Alert']['type']: object",
            id="component-without-an-operation",
        ),
        pytest.param(
            "alerts_graph",
            SPEC_CARD,
            "/openapi",
            "Alert service > /openapi\n$['openapi']: 3.0.3",
            id="root-member-without-an-operation",
        ),
        pytest.param(
            "untitled_graph",
            "untitled.json#/paths/~1alerts/get",
            "/summary",
            "untitled.json > GET /alerts > /paths/~1alerts/get/summary\n"
            "$['paths']['/alerts']['get']['summary']: List alerts",
            id="document-without-a-title-named-by-its-uri",
        ),
    ],
)
def test_long_breadcrumb_of_a_leaf_names_title_owning_operation_and_full_pointer(
    graph, holder, leaf, text, leaf_segment, request
):
    texts = LeafText(LONG).build(leaf_segment(holder, leaf), request.getfixturevalue(graph))
    assert texts == (text,)


@pytest.mark.parametrize(
    ("holder", "leaf", "text"),
    [
        pytest.param(
            LIST_ALERTS,
            "/summary",
            "GET /alerts\n$['paths']['/alerts']['get']['summary']: List alerts",
            id="operation-member",
        ),
        pytest.param(
            SHOW_ALERT,
            "/summary",
            "GET /alerts/{id}\n$['paths']['/alerts/{id}']['get']['summary']: Show one alert",
            id="operation-of-a-path-extending-another",
        ),
        pytest.param(
            ALERT_PATH_ITEM,
            "/parameters/1/name",
            "$['paths']['/alerts/{id}']['parameters'][1]['name']: id",
            id="path-level-parameter-gets-nothing",
        ),
        pytest.param(
            ALERT_SCHEMA,
            "/type",
            "$['components']['schemas']['Alert']['type']: object",
            id="component-member-gets-nothing",
        ),
    ],
)
def test_short_breadcrumb_of_a_leaf_is_its_owning_operation(holder, leaf, text, alerts_graph, leaf_segment):
    texts = LeafText(SHORT).build(leaf_segment(holder, leaf), alerts_graph)
    assert texts == (text,)


# Phase 0 wrote a value that is not a string as its JSON text (json.dumps with ensure_ascii off): false,
# 0, null, [] and true.


@pytest.mark.parametrize(
    ("holder", "leaf", "text"),
    [
        pytest.param(
            UPDATE_ALERT,
            "/deprecated",
            "$['paths']['/alerts/{id}']['patch']['deprecated']: false",
            id="false",
        ),
        pytest.param(
            UPDATE_ALERT,
            "/x-rate-limit",
            "$['paths']['/alerts/{id}']['patch']['x-rate-limit']: 0",
            id="zero",
        ),
        pytest.param(UPDATE_ALERT, "/x-note", "$['paths']['/alerts/{id}']['patch']['x-note']: null", id="null"),
        pytest.param(
            UPDATE_ALERT,
            "/security",
            "$['paths']['/alerts/{id}']['patch']['security']: []",
            id="empty-array",
        ),
        pytest.param(
            ALERT_PATH_ITEM,
            "/parameters/1/required",
            "$['paths']['/alerts/{id}']['parameters'][1]['required']: true",
            id="true",
        ),
    ],
)
def test_leaf_text_of_a_non_string_value_is_its_normalized_path_and_json_text(
    holder, leaf, text, alerts_graph, leaf_segment
):
    texts = LeafText(NONE).build(leaf_segment(holder, leaf), alerts_graph)
    assert texts == (text,)
