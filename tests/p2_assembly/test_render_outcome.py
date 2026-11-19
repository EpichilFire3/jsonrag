"""What became of a render (.spec/p2-assembly-card.md, Addendum 6 requirement 66: a row says whether its render was
over the node cap or a library failure).

A render has text, or none because it passed the node cap, or none because the dereferencing library could not
process the operation. Render.outcome names which: "rendered", "over the node cap" or "library failure". The renders
here are hand-built: one over the cap or a library failure carries no text, no round-trip result and no token count.
"""

import pytest

from p2_assembly.operation import Render


@pytest.mark.parametrize(
    ("render", "outcome"),
    [
        pytest.param(Render(text="{}", is_round_trip=True, tokens=382), "rendered", id="round-tripping"),
        pytest.param(Render(text="{}", is_round_trip=False, tokens=382), "rendered", id="failing-round-trip"),
        pytest.param(
            Render(text="{}", is_round_trip=True, tokens=1400, is_over_budget=True), "rendered", id="over-budget"
        ),
        pytest.param(
            Render(text="", is_round_trip=None, tokens=None, is_over_cap=True), "over the node cap", id="over-the-cap"
        ),
        pytest.param(
            Render(text="", is_round_trip=None, tokens=None, library_failure="dereference_refs could not resolve"),
            "library failure",
            id="library-failure",
        ),
    ],
)
def test_render_outcome_names_what_became_of_the_render(render, outcome):
    assert render.outcome == outcome
