"""The default render of a list result (.epf3/spec/p3-agent-card.md, Behaviour 4; ticket #101 criterion 1).

An operation whose inline-stub render exceeds the 4k per-result budget (4,000 o200k_base tokens) renders as
budgeted-4k: the deepest reference pass under 4k, with $omitted markers for cut subtrees. An operation over 4k before
any reference is expanded is sent unexpanded and flagged, never truncated. An operation whose unexpanded render is over
the line (above 131,072 o200k_base tokens) appears in a list only as its one-line stub.

The hand document is built through the real OpenAPI adapter. Each long text is words of "hello": o200k_base reads the
first word as one token and each later " hello" as one more (tests/p2_assembly/test_budgeted_renders.py relies on the
same), so a text of n words is n tokens in any serialisation. Inline-stub inlines the first occurrence of every
component (tests/p2_assembly/test_reference_policy_renders.py).

- fileIntake references Intake, small, which references Record, 5,000 words: inline-stub is over 4,000, pass 1
  (Intake inlined, Record cut) is far under it, pass 2 is the whole expansion and over.
- fileVisit references Visit, small, which references Summary, 3,000 words: inline-stub is under 4,000.
- annualReport holds 4,500 words in its own description and references Report, small: over 4,000 unexpanded.
- getArchive holds 132,000 words in its own description: over the line unexpanded.

An operation is named <document>#<pointer of the operation>, as P2's renders take it (ledger ruling R1).
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p3_agent.lists import build_list, render_default

NAME = "intakes.json"
SHA = "3b1f0c9d8e7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a2b1c"

FILE_INTAKE = f"{NAME}#/paths/~1intakes/post"
FILE_VISIT = f"{NAME}#/paths/~1visits/post"
ANNUAL_REPORT = f"{NAME}#/paths/~1reports/get"
GET_ARCHIVE = f"{NAME}#/paths/~1archive/get"


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


HELLO_3000 = hello(3000)
HELLO_4500 = hello(4500)


def posted(operation_id, summary, component):
    """A POST operation whose request body references the component named."""
    return {
        "operationId": operation_id,
        "summary": summary,
        "requestBody": {"content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{component}"}}}},
        "responses": {"201": {"description": "Filed"}},
    }


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter Intake Service", "version": "1.0.0"},
    "paths": {
        "/intakes": {"post": posted("fileIntake", "File an intake", "Intake")},
        "/visits": {"post": posted("fileVisit", "File a visit", "Visit")},
        "/reports": {
            "get": {
                "operationId": "annualReport",
                "summary": "Read the annual report",
                "description": HELLO_4500,
                "responses": {
                    "200": {
                        "description": "The report",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Report"}}},
                    }
                },
            }
        },
        "/archive": {
            "get": {
                "operationId": "getArchive",
                "summary": "Read the archive",
                "description": hello(132_000),
                "responses": {"200": {"description": "The archive"}},
            }
        },
    },
    "components": {
        "schemas": {
            "Intake": {
                "type": "object",
                "properties": {
                    "notes": {"type": "string", "description": "Intake notes"},
                    "record": {"$ref": "#/components/schemas/Record"},
                },
            },
            "Record": {"type": "string", "description": hello(5000)},
            "Visit": {
                "type": "object",
                "properties": {
                    "notes": {"type": "string", "description": "Visit notes"},
                    "summary": {"$ref": "#/components/schemas/Summary"},
                },
            },
            "Summary": {"type": "string", "description": HELLO_3000},
            "Report": {
                "type": "object",
                "properties": {"total": {"type": "integer", "description": "Dogs placed this year"}},
            },
        }
    },
}


@pytest.fixture(scope="module")
def intakes_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the intakes document."""
    return OpenApiAdapter().build(copy.deepcopy(DOCUMENT), NAME, SHA)


def test_default_render_cuts_an_operation_whose_inline_stub_render_exceeds_4k_to_an_omitted_marker(intakes_graph):
    # Pass 1 keeps Intake's own notes and marks Record cut; the 5,000 words are not in it.
    text = render_default(intakes_graph, FILE_INTAKE).text
    assert (
        text.count("$omitted"),
        "#/components/schemas/Record" in text,
        "Intake notes" in text,
        "hello hello" in text,
    ) == (1, True, True, False)


def test_default_render_keeps_the_whole_inline_stub_render_of_an_operation_under_4k(intakes_graph):
    text = render_default(intakes_graph, FILE_VISIT).text
    assert (HELLO_3000 in text, "$omitted" in text) == (True, False)


def test_default_render_sends_an_operation_over_4k_before_expansion_unexpanded(intakes_graph):
    # Unexpanded: its own 4,500 words whole, Report not inlined.
    text = render_default(intakes_graph, ANNUAL_REPORT).text
    assert (HELLO_4500 in text, "Dogs placed this year" in text) == (True, False)


@pytest.mark.parametrize(
    ("operation", "flagged"),
    [
        pytest.param(ANNUAL_REPORT, True, id="over-4k-before-expansion-flagged"),
        pytest.param(FILE_INTAKE, False, id="cut-to-budgeted-4k-not-flagged"),
        pytest.param(FILE_VISIT, False, id="inline-stub-under-4k-not-flagged"),
    ],
)
def test_default_render_flags_only_an_operation_over_4k_before_expansion(operation, flagged, intakes_graph):
    assert render_default(intakes_graph, operation).is_over_budget is flagged


@pytest.mark.parametrize(
    ("operation", "flagged"),
    [
        pytest.param(ANNUAL_REPORT, True, id="over-4k-before-expansion-flagged"),
        pytest.param(FILE_INTAKE, False, id="cut-to-budgeted-4k-not-flagged"),
    ],
)
def test_list_entry_is_flagged_only_for_an_operation_over_4k_before_expansion(operation, flagged, intakes_graph):
    entries = build_list(intakes_graph, [operation], 16_000, "rank-greedy")
    assert [entry.is_flagged for entry in entries] == [flagged]


def test_rank_greedy_list_entry_of_an_operation_over_4k_is_its_budgeted_4k_render(intakes_graph):
    # The 16k list budget leaves room for the whole expansion; the per-result budget of 4k still cuts Record.
    (entry,) = build_list(intakes_graph, [FILE_INTAKE], 16_000, "rank-greedy")
    assert (entry.text.count("$omitted"), "hello hello" in entry.text) == (1, False)


@pytest.mark.parametrize("rule", ["rank-greedy", "equal-split"])
def test_list_shows_an_operation_over_the_line_only_as_its_one_line_stub(rule, intakes_graph):
    (entry,) = build_list(intakes_graph, [GET_ARCHIVE], 16_000, rule)
    assert (entry.render, "\n" in entry.text, "hello hello" in entry.text, "/archive" in entry.text) == (
        None,
        False,
        False,
        True,
    )
