"""What the frozen 2b plan's report says (.spec/p2-assembly-card.md, Addendum 6 requirement 65; ticket #62 Demo).

The demo prints the frozen cell list, the sixth cell's name and the candidates' p95 tokens. Requirement 65: a
candidate that fails round-trip is not eligible for the sixth cell, and the plan keeps its p95 tokens and its result;
a render over the node cap counts as over the cap, not as a round-trip failure, and the plan names it. report(plan)
gives the task counts, the cells, each candidate's p95 tokens with its round-trip result, the renders over the cap,
the sixth cell and the size of the Holm family.

report reads only the plan it is given, so the plan is built here by hand: yaml is the cheapest candidate but failed
round-trip, so ts-like, the cheapest that passed, is the sixth, with six cells and five Holm contrasts. Its p95 values
share no run of digits with each other or with the seed, so each is found in the report only where it was printed.
How the report spells a pass or a fail is not stated, so it is not asserted.
"""

import pytest

from p2_assembly.plan_2b import Cell, Plan2b, report

OVER_CAP = [
    "w-guru-orders.json#/paths/~1orders/post pointers minified",
    "w-guru-orders.json#/paths/~1orders~1{id}/get budgeted-1k minified",
]


@pytest.fixture
def yaml_failed_plan():
    """A frozen plan whose cheapest candidate, yaml, failed round-trip, with two renders over the cap."""
    return Plan2b(
        seed=20261109,
        request_tasks=[],
        factual_tasks=[],
        cells=[
            Cell("inline-stub", "minified"),
            Cell("pointers", "minified"),
            Cell("budgeted-1k", "minified"),
            Cell("inline-stub", "pretty"),
            Cell("inline-stub", "unquoted"),
            Cell("inline-stub", "ts-like"),
        ],
        p95_tokens={"ts-like": 455.0, "yaml": 382.0, "flat-paths": 617.0},
        round_trip={
            "pretty": True,
            "minified": True,
            "unquoted": True,
            "ts-like": True,
            "yaml": False,
            "flat-paths": True,
        },
        over_cap=list(OVER_CAP),
        sixth="ts-like",
        holm_contrasts=5,
    )


@pytest.mark.parametrize(
    ("candidate", "p95_text"),
    [
        pytest.param("ts-like", "455", id="ts-like"),
        pytest.param("yaml", "382", id="yaml-failed-round-trip"),
        pytest.param("flat-paths", "617", id="flat-paths"),
    ],
)
def test_report_gives_the_p95_tokens_of_each_candidate(candidate, p95_text, yaml_failed_plan):
    reported = report(yaml_failed_plan)
    assert [text for text in (candidate, p95_text) if text not in reported] == []


def test_report_names_every_render_over_the_cap(yaml_failed_plan):
    reported = report(yaml_failed_plan)
    assert [render for render in OVER_CAP if render not in reported] == []
