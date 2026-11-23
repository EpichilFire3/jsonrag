"""A return of every-pass writing is caught by observation, not by time (.spec/p2-assembly-card.md, Addendum 10,
requirement 89; ticket #87 criterion 2).

Requirement 80: a pass is over budget b in serialisation s, unwritten, when its minified o200k_base count exceeds b / r,
where r is 0.75 for unquoted and 0.95 for pretty, yaml, ts-like and flat-paths. render_operation reports, through
on_write, the serialisation and the pass number each time a budgeted search writes a pass's text for judging.

The operation here is made up and holds no third-party data. GET /big answers with one schema, a reference to a
component whose example is one string of 30,000 words. Unexpanded, the operation is a few dozen tokens, far under every
budget's bound, so each budgeted search writes that pass in every serialisation to judge it. Expanded one level, it
holds the 30,000-word string, at least 30,000 minified o200k_base tokens (o200k_base splits before every word, so each
word is at least one token): more than b / r for every budgeted policy and every serialisation r is given for, the
largest being 16,000 / 0.75 = 21,333.3. The bound rules that pass out in pretty, yaml, ts-like, flat-paths and unquoted,
so none of them may be written there. A search that wrote every pass in every serialisation writes it in all five, and
fails here.

Minified is not asserted: the bound is stated over the minified count, so judging a pass writes it there.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import render_operation

NAME = "big.json"
SHA = "0" * 64
OPERATION = f"{NAME}#/paths/~1big/get"
WORDS = 30_000
BUDGETS = {"budgeted-1k": 1_000, "budgeted-4k": 4_000, "budgeted-16k": 16_000}
RATIOS = {"unquoted": 0.75, "pretty": 0.95, "yaml": 0.95, "ts-like": 0.95, "flat-paths": 0.95}
DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "t", "version": "1"},
    "paths": {
        "/big": {
            "get": {
                "operationId": "getBig",
                "responses": {
                    "200": {
                        "description": "ok",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Big"}}},
                    }
                },
            }
        }
    },
    "components": {"schemas": {"Big": {"type": "string", "example": " ".join(["alpha"] * WORDS)}}},
}


@pytest.fixture(scope="module")
def graph():
    return OpenApiAdapter().build(copy.deepcopy(DOCUMENT), NAME, SHA)


@pytest.mark.parametrize("policy", sorted(BUDGETS))
def test_a_budgeted_search_writes_no_pass_the_bound_rules_out(policy, graph):
    written = []

    def note(serialisation, number):
        written.append((serialisation, number))

    render_operation(graph, OPERATION, policy, on_write=note)
    expanded_tokens = render_operation(graph, OPERATION, "deref-control")["minified"].tokens
    unexpanded = min((number for _, number in written), default=None)
    passes = {
        serialisation: sorted({number for s, number in written if s == serialisation}) for serialisation in RATIOS
    }
    largest_bound = max(BUDGETS[policy] / ratio for ratio in RATIOS.values())
    expected = {serialisation: [unexpanded] for serialisation in RATIOS}
    detail = f"{policy} wrote {sorted(set(written))}; expanded operation: {expanded_tokens} minified tokens"
    assert (expanded_tokens > largest_bound, passes) == (True, expected), detail
