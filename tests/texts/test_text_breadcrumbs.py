"""The breadcrumb levels none, short and long, as the P1 card's section 2.1 defines them, on the texts of
operation and component segments (.spec/p1-retrieval-build.md, Behaviour 5; ticket criteria 5 and 6).

The card's H row: "none; long (method + path + full pointer + parent titles)"; short (method + path) is
conditional, and which cells run it is PRB-07's and PRB-08's, not this ticket's.

- long is one line above each text: the parent titles, the owning operation's "<METHOD> <path>" and the
  segment's full JSON Pointer, joined by " > ". The pointer is the unit's own pointer, escapes and all. The
  parent titles are the titles of the operation's ancestors (orchestrator ruling R24b): the document title,
  then the path item's summary when it has one. A path item's description is not a title. Leaves and chunks
  keep ruling R1, with no path item summary (test_leaf_texts.py, test_chunk_texts.py).
- short is the owning operation's "<METHOD> <path>" alone, on one line above each text.
- none adds nothing, so each text is the builder's own output; test_operation_texts.py asserts that, every
  text there being under none.

A part that is empty is left out: a component schema (the only component that becomes a segment, R22b) lies
in no operation's subtree, so its long breadcrumb is
the title and its pointer, and its short breadcrumb is nothing. The document title is the spec card's
display name, info.title, else the document's URI (orchestrator ruling R17e). The " > " separator and the
one line above the text are the format of the implementation's printed examples (the ledger's surface
facts).

The embedded text and the BM25 text are the same string: a builder returns one texts tuple per segment,
which the provisional Entry holds for both indexes, so an assertion on that tuple is an assertion on both.
The card's breadcrumb fallback (none for the dense text, the breadcrumb kept in the BM25 field) pairs two
levels' texts in the runner; each level's own text is what is tested here. Under multi-view each of the
three texts carries the same breadcrumb.
"""

import pytest

from jsonrag.contracts import Segment
from p1_retrieval.texts import UnitText

TERSE = "terse"
DESCRIPTIVE = "descriptive"
FULL = "full"
MULTI_VIEW = "multi-view"
SHORT = "short"
LONG = "long"

LIST_ALERTS = Segment(units=("alerts.json#/paths/~1alerts/get",), leaf=None)
UPDATE_ALERT = Segment(units=("alerts.json#/paths/~1alerts~1{id}/patch",), leaf=None)
STORE_FILE = Segment(units=("alerts.json#/paths/~1~0user~1files~1{path}/put",), leaf=None)
LIST_UNTITLED_ALERTS = Segment(units=("untitled.json#/paths/~1alerts/get",), leaf=None)
LIST_PETS = Segment(units=("petstore-2.0.json#/paths/~1pets/get",), leaf=None)

ALERT_SCHEMA = Segment(units=("alerts.json#/components/schemas/Alert",), leaf=None)
PAGE_SCHEMA = Segment(units=("alerts.json#/components/schemas/Page",), leaf=None)

UPDATE_ALERT_LONG = "Alert service > PATCH /alerts/{id} > /paths/~1alerts~1{id}/patch"
UPDATE_ALERT_SHORT = "PATCH /alerts/{id}"


@pytest.mark.parametrize(
    ("graph", "segment", "text"),
    [
        pytest.param(
            "alerts_graph",
            UPDATE_ALERT,
            "Alert service > PATCH /alerts/{id} > /paths/~1alerts~1{id}/patch\nPATCH /alerts/{id}\nUpdate one alert",
            id="path-item-description-is-not-a-title",
        ),
        pytest.param(
            "alerts_graph",
            LIST_ALERTS,
            "Alert service > Alert collection > GET /alerts > /paths/~1alerts/get\nGET /alerts\nList alerts",
            id="path-item-summary-is-a-parent-title",
        ),
        pytest.param(
            "alerts_graph",
            STORE_FILE,
            "Alert service > PUT /~user/files/{path} > /paths/~1~0user~1files~1{path}/put\n"
            "PUT /~user/files/{path}\n"
            "Store one file",
            id="tilde-and-slash-escaped-in-the-pointer",
        ),
        pytest.param(
            "untitled_graph",
            LIST_UNTITLED_ALERTS,
            "untitled.json > GET /alerts > /paths/~1alerts/get\nGET /alerts\nList alerts",
            id="document-without-a-title-named-by-its-uri",
        ),
        pytest.param(
            "swagger_graph",
            LIST_PETS,
            "Petstore > GET /pets > /paths/~1pets/get\nGET /pets\nList pets",
            id="swagger-2-operation",
        ),
    ],
)
def test_long_breadcrumb_names_title_method_path_and_the_unit_pointer_above_the_text(graph, segment, text, request):
    texts = UnitText(TERSE, LONG).build(segment, request.getfixturevalue(graph))
    assert texts == (text,)


@pytest.mark.parametrize(
    ("level", "heads"),
    [
        pytest.param(TERSE, [[UPDATE_ALERT_LONG, "PATCH /alerts/{id}"]], id="terse"),
        pytest.param(DESCRIPTIVE, [[UPDATE_ALERT_LONG, "Alert service"]], id="descriptive"),
        pytest.param(FULL, [[UPDATE_ALERT_LONG, "PATCH /alerts/{id}"]], id="full"),
        pytest.param(
            MULTI_VIEW,
            [
                [UPDATE_ALERT_LONG, "PATCH /alerts/{id}"],
                [UPDATE_ALERT_LONG, "Alert service"],
                [UPDATE_ALERT_LONG, "PATCH /alerts/{id}"],
            ],
            id="multi-view",
        ),
    ],
)
def test_long_breadcrumb_heads_every_text_of_every_level(level, heads, alerts_graph):
    texts = UnitText(level, LONG).build(UPDATE_ALERT, alerts_graph)
    assert [text.split("\n")[:2] for text in texts] == heads


def test_short_breadcrumb_is_method_and_path_above_the_text(alerts_graph):
    texts = UnitText(TERSE, SHORT).build(UPDATE_ALERT, alerts_graph)
    assert texts == ("PATCH /alerts/{id}\nPATCH /alerts/{id}\nUpdate one alert",)


@pytest.mark.parametrize(
    ("level", "heads"),
    [
        pytest.param(TERSE, [[UPDATE_ALERT_SHORT, "PATCH /alerts/{id}"]], id="terse"),
        pytest.param(DESCRIPTIVE, [[UPDATE_ALERT_SHORT, "Alert service"]], id="descriptive"),
        pytest.param(FULL, [[UPDATE_ALERT_SHORT, "PATCH /alerts/{id}"]], id="full"),
        pytest.param(
            MULTI_VIEW,
            [
                [UPDATE_ALERT_SHORT, "PATCH /alerts/{id}"],
                [UPDATE_ALERT_SHORT, "Alert service"],
                [UPDATE_ALERT_SHORT, "PATCH /alerts/{id}"],
            ],
            id="multi-view",
        ),
    ],
)
def test_short_breadcrumb_heads_every_text_of_every_level(level, heads, alerts_graph):
    texts = UnitText(level, SHORT).build(UPDATE_ALERT, alerts_graph)
    assert [text.split("\n")[:2] for text in texts] == heads


@pytest.mark.parametrize(
    ("segment", "breadcrumb"),
    [
        pytest.param(ALERT_SCHEMA, "Alert service > /components/schemas/Alert", id="titled-schema"),
        pytest.param(PAGE_SCHEMA, "Alert service > /components/schemas/Page", id="untitled-schema"),
    ],
)
def test_long_breadcrumb_of_a_component_names_title_and_pointer_without_an_operation(
    segment, breadcrumb, alerts_graph
):
    texts = UnitText(DESCRIPTIVE, LONG).build(segment, alerts_graph)
    assert [text.split("\n")[:2] for text in texts] == [[breadcrumb, "Alert service"]]


@pytest.mark.parametrize(
    ("segment", "display_name"),
    [
        pytest.param(ALERT_SCHEMA, "schema:Alert", id="titled-schema"),
        pytest.param(PAGE_SCHEMA, "schema:Page", id="untitled-schema"),
    ],
)
def test_short_breadcrumb_adds_nothing_to_a_component_text(segment, display_name, alerts_graph):
    texts = UnitText(DESCRIPTIVE, SHORT).build(segment, alerts_graph)
    assert [text.split("\n")[:2] for text in texts] == [["Alert service", display_name]]
