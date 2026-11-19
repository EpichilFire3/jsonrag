"""A render past the node cap (.spec/p2-assembly-card.md, Failure and edge behaviour 31; ticket #57 criterion 5).

A render that passes 2,000,000 nodes is recorded as over the cap, counts as fitting no budget, and does not stop
the run: render_operation returns its renders instead of raising. Reporting it in the stage tables is ASM-04's.
It is reported apart from the token statistics, so it carries no token count, and it carries no round-trip result,
since a round-trip failure of pretty, minified or unquoted stops the run (spec 32): both are None in every
serialisation (Render.fits: "An over-cap render has no text and no token count, and fits no budget"). What its
text holds is not asserted.

The hand document is a fan-out: Tier0 to Tier21 each reference the next tier twice, as left and right, and Tier22
is a string schema. Deref-control inlines every occurrence, so the expansion of listTiers copies Tier22
2^22 = 4,194,304 times, past 2,000,000 nodes whatever a node is taken to be. Inline-stub inlines each tier once and
marks every right-hand revisit $seen, so its render stays small. The deref-control render is made once for the
module, as tests/p2_assembly/test_w_guru_operation_renders.py renders its corpus once, because reaching the cap is
the expensive part and no test changes it.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import NODE_CAP, render_operation

SHA = "b5bb9d8014a0f9b1d61e21e796d78dccdf1352f23cd32812f4850b878ae4944c"
NAME = "fanout.json"
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
FAN_OUT_TIERS = 22

LIST_TIERS = "fanout.json#/paths/~1tiers/get"

FAN_OUT = {
    "openapi": "3.0.3",
    "info": {"title": "Tier Fan-out Service", "version": "0.9.0"},
    "paths": {
        "/tiers": {
            "get": {
                "operationId": "listTiers",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Tier0"}}},
                        "description": "The tiers",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            **{
                f"Tier{tier}": {
                    "properties": {
                        "left": {"$ref": f"#/components/schemas/Tier{tier + 1}"},
                        "right": {"$ref": f"#/components/schemas/Tier{tier + 1}"},
                    },
                    "type": "object",
                }
                for tier in range(FAN_OUT_TIERS)
            },
            f"Tier{FAN_OUT_TIERS}": {"type": "string"},
        },
    },
}


@pytest.fixture(scope="module")
def fan_out_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the fan-out document."""
    return OpenApiAdapter().build(copy.deepcopy(FAN_OUT), NAME, SHA)


@pytest.fixture(scope="module")
def over_cap_renders(fan_out_graph):
    """listTiers rendered under deref-control: an expansion past the node cap."""
    return render_operation(fan_out_graph, LIST_TIERS, "deref-control")


def test_node_cap_is_two_million_nodes():
    assert NODE_CAP == 2_000_000


def test_render_past_the_node_cap_returns_all_six_serialisations(over_cap_renders):
    assert sorted(over_cap_renders) == SIX


def test_render_past_the_node_cap_is_recorded_over_the_cap(over_cap_renders):
    assert {serialisation: render.is_over_cap for serialisation, render in over_cap_renders.items()} == {
        "flat-paths": True,
        "minified": True,
        "pretty": True,
        "ts-like": True,
        "unquoted": True,
        "yaml": True,
    }


def test_render_past_the_node_cap_has_no_token_count(over_cap_renders):
    assert {serialisation: render.tokens for serialisation, render in over_cap_renders.items()} == {
        "flat-paths": None,
        "minified": None,
        "pretty": None,
        "ts-like": None,
        "unquoted": None,
        "yaml": None,
    }


def test_render_past_the_node_cap_has_no_round_trip_result(over_cap_renders):
    assert {serialisation: render.is_round_trip for serialisation, render in over_cap_renders.items()} == {
        "flat-paths": None,
        "minified": None,
        "pretty": None,
        "ts-like": None,
        "unquoted": None,
        "yaml": None,
    }


@pytest.mark.parametrize("budget", [1000, 4000, 16000], ids=["1k", "4k", "16k"])
def test_render_past_the_node_cap_fits_no_budget(budget, over_cap_renders):
    assert {serialisation: render.fits(budget) for serialisation, render in over_cap_renders.items()} == {
        "flat-paths": False,
        "minified": False,
        "pretty": False,
        "ts-like": False,
        "unquoted": False,
        "yaml": False,
    }


def test_inline_stub_render_of_the_fan_out_operation_stays_under_the_cap(fan_out_graph):
    renders = render_operation(fan_out_graph, LIST_TIERS, "inline-stub")
    assert {serialisation: render.is_over_cap for serialisation, render in renders.items()} == {
        "flat-paths": False,
        "minified": False,
        "pretty": False,
        "ts-like": False,
        "unquoted": False,
        "yaml": False,
    }


def test_render_under_the_cap_fits_the_largest_budget(fan_out_graph):
    # Inline-stub writes 22 inlined tiers, 22 $seen markers and one string schema: far under 16,000 tokens in
    # every serialisation.
    renders = render_operation(fan_out_graph, LIST_TIERS, "inline-stub")
    assert {serialisation: render.fits(16000) for serialisation, render in renders.items()} == {
        "flat-paths": True,
        "minified": True,
        "pretty": True,
        "ts-like": True,
        "unquoted": True,
        "yaml": True,
    }
