"""Budgeted reference policies: budgeted-1k, 4k and 16k (.spec/p2-assembly-card.md, Behaviour 4; ticket #57
criteria 3 and 4).

A budgeted policy expands one reference level per pass and keeps the deepest pass under its budget, marking each
cut subtree {"$omitted": "<pointer>"}, the pointer being the $ref as written (ledger ruling). The budget applies to
one operation and is counted in o200k_base on the final rendered text of that cell's serialisation. An operation
already over the budget before any reference is expanded is sent unexpanded, flagged in its row, and never
truncated. 1k is 1,000 tokens (the ticket's criterion), 4k and 16k likewise (ledger ruling).

The hand document is built through the real OpenAPI adapter. Each long text is 1,500 words of "hello": o200k_base
reads the first word as one token and each later " hello" as one more (the convention tests/chunking relies on),
so it is 1,500 tokens whatever the serialisation, over 1,000 and under 4,000 with the rest of a small operation.

fileAdoption references Adoption, small, which references History, whose description is the long text. Pass 0 is
the operation unexpanded, pass 1 inlines Adoption and cuts History, pass 2 inlines History and is over 1,000
tokens, so budgeted-1k keeps pass 1 and budgeted-4k and 16k keep pass 2, the whole expansion. annualReport holds
the long text in its own description and references Report, small: unexpanded it is already over 1,000 tokens and
under 4,000. countPlacements holds no reference.
"""

import copy
import json

import pytest
import tiktoken

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import BUDGETS, count_tokens, render_operation

SHA = "fcde2b2edba56bf408601fb721fe9b5c338d10ee429ea04fae5511b68fbf8fb9"
NAME = "adoptions.json"
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
JSON_SERIALISATIONS = ["pretty", "minified"]
BUDGETED = ["budgeted-1k", "budgeted-4k", "budgeted-16k"]
O200K_BASE = tiktoken.get_encoding("o200k_base")

FILE_ADOPTION = "adoptions.json#/paths/~1adoptions/post"
ANNUAL_REPORT = "adoptions.json#/paths/~1reports/get"
COUNT_PLACEMENTS = "adoptions.json#/paths/~1placements/get"

HELLO_1500 = " ".join(["hello"] * 1500)

ADOPTION = {
    "properties": {
        "adopter": {"description": "Adopter name as on the contract", "type": "string"},
        "history": {"$ref": "#/components/schemas/History"},
    },
    "type": "object",
}
HISTORY = {"description": HELLO_1500, "type": "string"}
REPORT = {
    "properties": {"total": {"description": "Dogs placed this year", "type": "integer"}},
    "type": "object",
}

FILE_ADOPTION_OPERATION = {
    "operationId": "fileAdoption",
    "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Adoption"}}}},
    "responses": {"201": {"description": "Filed"}},
}
ANNUAL_REPORT_OPERATION = {
    "description": HELLO_1500,
    "operationId": "annualReport",
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Report"}}},
            "description": "The report",
        },
    },
}
COUNT_PLACEMENTS_OPERATION = {
    "operationId": "countPlacements",
    "responses": {"200": {"description": "The count"}},
}

ADOPTIONS = {
    "openapi": "3.0.3",
    "info": {"title": "Adoption Records Service", "version": "3.0.0"},
    "paths": {
        "/adoptions": {"post": FILE_ADOPTION_OPERATION},
        "/reports": {"get": ANNUAL_REPORT_OPERATION},
        "/placements": {"get": COUNT_PLACEMENTS_OPERATION},
    },
    "components": {"schemas": {"Adoption": ADOPTION, "History": HISTORY, "Report": REPORT}},
}

# Pass 1: Adoption inlined, History one hop deeper cut.
FILE_ADOPTION_CUT = {
    "operationId": "fileAdoption",
    "requestBody": {
        "content": {
            "application/json": {
                "schema": {
                    "properties": {
                        "adopter": {"description": "Adopter name as on the contract", "type": "string"},
                        "history": {"$omitted": "#/components/schemas/History"},
                    },
                    "type": "object",
                },
            },
        },
    },
    "responses": {"201": {"description": "Filed"}},
}
# Pass 2: the whole expansion.
FILE_ADOPTION_WHOLE = {
    "operationId": "fileAdoption",
    "requestBody": {
        "content": {
            "application/json": {
                "schema": {
                    "properties": {
                        "adopter": {"description": "Adopter name as on the contract", "type": "string"},
                        "history": {"description": HELLO_1500, "type": "string"},
                    },
                    "type": "object",
                },
            },
        },
    },
    "responses": {"201": {"description": "Filed"}},
}
# annualReport unexpanded: its reference as written.
ANNUAL_REPORT_UNEXPANDED = {
    "description": HELLO_1500,
    "operationId": "annualReport",
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Report"}}},
            "description": "The report",
        },
    },
}
ANNUAL_REPORT_WHOLE = {
    "description": HELLO_1500,
    "operationId": "annualReport",
    "responses": {
        "200": {
            "content": {
                "application/json": {
                    "schema": {
                        "properties": {"total": {"description": "Dogs placed this year", "type": "integer"}},
                        "type": "object",
                    },
                },
            },
            "description": "The report",
        },
    },
}


@pytest.fixture(scope="module")
def adoptions_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the adoptions document."""
    return OpenApiAdapter().build(copy.deepcopy(ADOPTIONS), NAME, SHA)


def rendered_object(text):
    """The object a JSON render holds below its method-and-path first line."""
    return json.loads(text.split("\n", 1)[1])


def test_budgets_are_one_four_and_sixteen_thousand_tokens():
    assert BUDGETS == {"budgeted-1k": 1000, "budgeted-4k": 4000, "budgeted-16k": 16000}


def test_count_tokens_counts_in_o200k_base():
    assert count_tokens(HELLO_1500) == 1500


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_budgeted_1k_keeps_the_deepest_pass_under_the_budget(serialisation, adoptions_graph):
    text = render_operation(adoptions_graph, FILE_ADOPTION, "budgeted-1k")[serialisation].text
    assert rendered_object(text) == FILE_ADOPTION_CUT


@pytest.mark.parametrize("policy", ["budgeted-4k", "budgeted-16k"])
@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_budgeted_render_expands_every_level_when_the_whole_operation_fits(serialisation, policy, adoptions_graph):
    text = render_operation(adoptions_graph, FILE_ADOPTION, policy)[serialisation].text
    assert rendered_object(text) == FILE_ADOPTION_WHOLE


@pytest.mark.parametrize("serialisation", SIX)
def test_budgeted_1k_cut_render_carries_one_omitted_marker_and_no_cut_text(serialisation, adoptions_graph):
    text = render_operation(adoptions_graph, FILE_ADOPTION, "budgeted-1k")[serialisation].text
    assert (text.count("$omitted"), text.count("#/components/schemas/History"), "hello hello" in text) == (
        1,
        1,
        False,
    )


def test_budgeted_1k_cut_render_is_not_flagged_over_budget(adoptions_graph):
    renders = render_operation(adoptions_graph, FILE_ADOPTION, "budgeted-1k")
    assert {serialisation: render.is_over_budget for serialisation, render in renders.items()} == {
        "flat-paths": False,
        "minified": False,
        "pretty": False,
        "ts-like": False,
        "unquoted": False,
        "yaml": False,
    }


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_budgeted_1k_sends_the_unexpanded_render_of_an_operation_over_the_budget(serialisation, adoptions_graph):
    text = render_operation(adoptions_graph, ANNUAL_REPORT, "budgeted-1k")[serialisation].text
    assert rendered_object(text) == ANNUAL_REPORT_UNEXPANDED


def test_budgeted_1k_flags_an_operation_over_the_budget_before_expansion(adoptions_graph):
    renders = render_operation(adoptions_graph, ANNUAL_REPORT, "budgeted-1k")
    assert {serialisation: render.is_over_budget for serialisation, render in renders.items()} == {
        "flat-paths": True,
        "minified": True,
        "pretty": True,
        "ts-like": True,
        "unquoted": True,
        "yaml": True,
    }


@pytest.mark.parametrize("serialisation", SIX)
def test_budgeted_1k_does_not_truncate_an_operation_over_the_budget(serialisation, adoptions_graph):
    text = render_operation(adoptions_graph, ANNUAL_REPORT, "budgeted-1k")[serialisation].text
    assert HELLO_1500 in text


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_budgeted_4k_expands_an_operation_the_1k_budget_flags(serialisation, adoptions_graph):
    text = render_operation(adoptions_graph, ANNUAL_REPORT, "budgeted-4k")[serialisation].text
    assert rendered_object(text) == ANNUAL_REPORT_WHOLE


def test_budgeted_4k_does_not_flag_an_operation_under_its_budget(adoptions_graph):
    renders = render_operation(adoptions_graph, ANNUAL_REPORT, "budgeted-4k")
    assert {serialisation: render.is_over_budget for serialisation, render in renders.items()} == {
        "flat-paths": False,
        "minified": False,
        "pretty": False,
        "ts-like": False,
        "unquoted": False,
        "yaml": False,
    }


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_budgeted_render_of_an_operation_without_references_is_the_operation(serialisation, adoptions_graph):
    text = render_operation(adoptions_graph, COUNT_PLACEMENTS, "budgeted-1k")[serialisation].text
    assert rendered_object(text) == {
        "operationId": "countPlacements",
        "responses": {"200": {"description": "The count"}},
    }


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(FILE_ADOPTION, id="file-adoption-cut-under-1k"),
        pytest.param(ANNUAL_REPORT, id="annual-report-over-1k-before-expansion"),
    ],
)
@pytest.mark.parametrize("policy", BUDGETED)
@pytest.mark.parametrize("serialisation", SIX)
def test_budgeted_render_token_count_is_the_o200k_base_count_of_its_text(
    serialisation, policy, operation, adoptions_graph
):
    render = render_operation(adoptions_graph, operation, policy)[serialisation]
    assert render.tokens == len(O200K_BASE.encode_ordinary(render.text))
