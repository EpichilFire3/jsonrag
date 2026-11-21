"""How the 2b cell list is decided from stage 2a's measurements (.spec/p2-assembly-card.md, Behaviour 11 and 16,
Failure 32; ticket #62 criteria 1, 2 and 3).

Stage 2b runs six cells against the anchor, inline-stub + minified: the anchor itself, pointers + minified,
budgeted-1k + minified, inline-stub + pretty, inline-stub + unquoted, and inline-stub + the serialisation stage 2a
names. That sixth serialisation is the cheapest of ts-like, yaml and flat-paths by p95 o200k_base tokens over the 2b
task operations, among those that pass round-trip. A serialisation that fails round-trip cannot be the sixth cell. If
none of the three passes, 2b runs five cells and the Holm family has four contrasts; with a sixth cell the family is
every cell but the anchor, five contrasts. If pretty, minified or unquoted fails round-trip, the run stops, because
that failure means a harness bug.

decide_cells takes the measurements as two maps and renders nothing, so every case here is hand-built: `round_trip`
says whether each serialisation round-tripped on every task operation, and a serialisation absent from it counts as
failing; `p95_tokens` gives each serialisation's p95, and only candidates that round-tripped are read from it.
"""

import pytest

from p2_assembly.plan_2b import Cell, HarnessBugError, decide_cells

FIVE_CELLS = [
    Cell("inline-stub", "minified"),
    Cell("pointers", "minified"),
    Cell("budgeted-1k", "minified"),
    Cell("inline-stub", "pretty"),
    Cell("inline-stub", "unquoted"),
]
ANCHOR = Cell("inline-stub", "minified")

ALL_PASS = {
    "pretty": True,
    "minified": True,
    "unquoted": True,
    "ts-like": True,
    "yaml": True,
    "flat-paths": True,
}
REQUIRED_PASS_CANDIDATES_FAIL = {
    "pretty": True,
    "minified": True,
    "unquoted": True,
    "ts-like": False,
    "yaml": False,
    "flat-paths": False,
}
CANDIDATE_P95 = {"ts-like": 410.0, "yaml": 455.0, "flat-paths": 530.0}


@pytest.mark.parametrize(
    ("p95_tokens", "sixth"),
    [
        pytest.param({"ts-like": 410.0, "yaml": 455.0, "flat-paths": 530.0}, "ts-like", id="ts-like-cheapest"),
        pytest.param({"ts-like": 455.0, "yaml": 410.0, "flat-paths": 530.0}, "yaml", id="yaml-cheapest"),
        pytest.param({"ts-like": 530.0, "yaml": 455.0, "flat-paths": 410.0}, "flat-paths", id="flat-paths-cheapest"),
        pytest.param({"ts-like": 512.5, "yaml": 512.4, "flat-paths": 980.0}, "yaml", id="yaml-cheaper-by-a-tenth"),
    ],
)
def test_decision_names_the_cheapest_candidate_as_the_sixth_cell(p95_tokens, sixth):
    decision = decide_cells(ALL_PASS, p95_tokens)
    assert (sorted(decision.cells), decision.sixth, decision.holm_contrasts) == (
        sorted([*FIVE_CELLS, Cell("inline-stub", sixth)]),
        sixth,
        5,
    )


@pytest.mark.parametrize(
    ("round_trip", "p95_tokens", "sixth"),
    [
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "ts-like": False, "yaml": True, "flat-paths": True},
            {"ts-like": 300.0, "yaml": 450.0, "flat-paths": 400.0},
            "flat-paths",
            id="cheapest-fails-next-cheapest-wins",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "ts-like": False, "yaml": True, "flat-paths": False},
            {"ts-like": 300.0, "yaml": 450.0, "flat-paths": 400.0},
            "yaml",
            id="two-cheapest-fail-dearest-wins",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "ts-like": True, "yaml": False, "flat-paths": False},
            {"ts-like": 600.0, "yaml": 200.0, "flat-paths": 300.0},
            "ts-like",
            id="only-the-dearest-passes",
        ),
    ],
)
def test_decision_skips_a_candidate_that_fails_round_trip(round_trip, p95_tokens, sixth):
    assert decide_cells(round_trip, p95_tokens).sixth == sixth


def test_decision_treats_a_candidate_missing_from_round_trip_as_failing():
    round_trip = {"pretty": True, "minified": True, "unquoted": True, "ts-like": True, "flat-paths": True}
    p95_tokens = {"ts-like": 500.0, "yaml": 200.0, "flat-paths": 450.0}
    assert decide_cells(round_trip, p95_tokens).sixth == "flat-paths"


@pytest.mark.parametrize(
    ("round_trip", "p95_tokens", "sixth"),
    [
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "ts-like": False, "yaml": True, "flat-paths": True},
            {"yaml": 450.0, "flat-paths": 400.0},
            "flat-paths",
            id="failed-candidate-has-no-p95",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": True, "yaml": True},
            {"yaml": 450.0},
            "yaml",
            id="unmeasured-candidates-have-no-p95",
        ),
    ],
)
def test_decision_reads_no_p95_for_a_candidate_that_failed(round_trip, p95_tokens, sixth):
    assert decide_cells(round_trip, p95_tokens).sixth == sixth


@pytest.mark.parametrize(
    "p95_tokens",
    [
        pytest.param({"pretty": 120.0, **CANDIDATE_P95}, id="pretty-cheapest"),
        pytest.param({"minified": 120.0, **CANDIDATE_P95}, id="minified-cheapest"),
        pytest.param({"unquoted": 120.0, **CANDIDATE_P95}, id="unquoted-cheapest"),
    ],
)
def test_decision_never_names_a_required_serialisation_as_the_sixth(p95_tokens):
    assert decide_cells(ALL_PASS, p95_tokens).sixth == "ts-like"


@pytest.mark.parametrize(
    "round_trip",
    [
        pytest.param(ALL_PASS, id="with-a-sixth"),
        pytest.param(REQUIRED_PASS_CANDIDATES_FAIL, id="without-a-sixth"),
    ],
)
def test_decision_puts_the_anchor_first(round_trip):
    assert decide_cells(round_trip, CANDIDATE_P95).cells[0] == ANCHOR


@pytest.mark.parametrize(
    ("round_trip", "p95_tokens"),
    [
        pytest.param(REQUIRED_PASS_CANDIDATES_FAIL, CANDIDATE_P95, id="all-three-fail"),
        pytest.param({"pretty": True, "minified": True, "unquoted": True}, {}, id="none-of-the-three-measured"),
        pytest.param(REQUIRED_PASS_CANDIDATES_FAIL, {}, id="all-three-fail-with-no-p95"),
    ],
)
def test_decision_without_a_passing_candidate_has_five_cells_and_four_contrasts(round_trip, p95_tokens):
    decision = decide_cells(round_trip, p95_tokens)
    assert (sorted(decision.cells), decision.sixth, decision.holm_contrasts) == (sorted(FIVE_CELLS), None, 4)


@pytest.mark.parametrize(
    "round_trip",
    [
        pytest.param(
            {"pretty": False, "minified": True, "unquoted": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="pretty-fails",
        ),
        pytest.param(
            {"pretty": True, "minified": False, "unquoted": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="minified-fails",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "unquoted": False, "ts-like": True, "yaml": True, "flat-paths": True},
            id="unquoted-fails",
        ),
    ],
)
def test_decision_stops_with_a_harness_bug_when_a_required_serialisation_fails(round_trip):
    with pytest.raises(HarnessBugError):
        decide_cells(round_trip, CANDIDATE_P95)


@pytest.mark.parametrize(
    "round_trip",
    [
        pytest.param(
            {"minified": True, "unquoted": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="pretty-missing",
        ),
        pytest.param(
            {"pretty": True, "unquoted": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="minified-missing",
        ),
        pytest.param(
            {"pretty": True, "minified": True, "ts-like": True, "yaml": True, "flat-paths": True},
            id="unquoted-missing",
        ),
    ],
)
def test_decision_stops_with_a_harness_bug_when_a_required_serialisation_is_missing(round_trip):
    with pytest.raises(HarnessBugError):
        decide_cells(round_trip, CANDIDATE_P95)


@pytest.mark.parametrize(
    ("round_trip", "p95_tokens"),
    [
        pytest.param(
            {"pretty": True, "minified": False, "unquoted": True, "ts-like": False, "yaml": False, "flat-paths": False},
            CANDIDATE_P95,
            id="no-candidate-passes-and-minified-fails",
        ),
        pytest.param({}, {}, id="nothing-measured"),
    ],
)
def test_decision_stops_with_a_harness_bug_before_choosing_cells(round_trip, p95_tokens):
    with pytest.raises(HarnessBugError):
        decide_cells(round_trip, p95_tokens)
