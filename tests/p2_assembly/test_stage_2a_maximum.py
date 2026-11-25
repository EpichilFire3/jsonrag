"""Stage 2a's maximum (.spec/p2-assembly-card.md, Addendum 9, requirement 81; Data flow, Preflight, step 2).

Stage 2a's measured ceiling has a maximum of 300 minutes (Addendum 12, requirement 91, raised it from 240). The estimator's record holds the maximum beside the
ceiling: estimate, ceiling, maximum, steps, sample, commit. When the ceiling exceeds the maximum, the preflight fails,
printing each step's projected minutes, the ceiling and the maximum, and stage 2a refuses to start from that record.
Requirement 91's Given: an estimate of 250 minutes gives exactly the maximum, 300, which does not exceed it, and passes;
251 minutes gives 301.2, which fails. 210 minutes gives 252 and 180 minutes gives 216, which both pass.

The estimator is given hand-built steps and the test's own clock, which moves only when a unit's work runs. Each
document below holds 10 units, so its seeded 10% sample is one unit and its time is that unit's cost times 10: a
document of 1,260-second units extrapolates to 12,600 seconds (210 minutes), one of 1,080-second units to 10,800
seconds (180 minutes). With one sampled unit in all, that unit is the estimator's last, so its estimate is final and
the record holds it for the preflight to judge.

Stage 2a is run on the small W-GURU document guru-pets.json of the hand pets corpus (pets_corpus), from a hand-written
record that timed every step stage 2a runs. A run that is not refused counts under FixedModelCounter and embeds with the
hash embedder into a temporary cache (hand_stage_2a), as the other stage 2a ceiling tests do.

A maximum changes only by an addendum, never by a command-line option: the help each of the three commands prints
(the preflight, stage 2a and the recorded run) names no option for a maximum.
"""

import pytest

from p2_assembly.ceiling import (
    LIST_COST_STEP,
    LIST_INDEX_STEP,
    CeilingError,
    CeilingRecord,
    TimedStep,
    ceiling_minutes,
    describe_projection,
    estimate_ceiling,
    write_record,
)
from p2_assembly.preflight import main as preflight_main
from p2_assembly.recorded_run import main as recorded_run_main
from p2_assembly.stage_2a import main as stage_2a_main
from p2_assembly.stage_2a import run_stage_2a

COMMIT = "6303862f4b1e0c2d9a7b5e3f1c8d6a4b2e0f9c7d"
SMALL_W_GURU = "guru-pets.json"
STAGE_2A_STEPS = ("tables", "field-reachability", LIST_INDEX_STEP, LIST_COST_STEP)
MAXIMUM = 300

UNITS = [f"op-{letter}" for letter in "abcdefghij"]

FINAL_ESTIMATES = [
    pytest.param(1260.0, 252, id="210-minutes-gives-252"),
    pytest.param(1080.0, 216, id="180-minutes-gives-216"),
]


class WorkClock:
    """A clock that reads the seconds of work done so far; each unit's work moves it by `unit_seconds`."""

    def __init__(self, unit_seconds: float) -> None:
        self.unit_seconds = unit_seconds
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def work(self, _first: str, _second: str) -> None:
        self.now += self.unit_seconds


def estimate_one_document(unit_seconds):
    """The estimator's record for a "tables" step over one document of 10 units, each costing unit_seconds."""
    clock = WorkClock(unit_seconds)
    steps = [TimedStep(name="tables", units={"a.json": UNITS}, run=clock.work)]
    reported = []
    return estimate_ceiling(steps, COMMIT, clock=clock, report=reported.append)


def record_of(minutes):
    """A record that timed every step stage 2a runs, holding a ceiling of `minutes` and the 300-minute maximum."""
    return CeilingRecord(
        estimate_seconds=minutes * 50.0,
        ceiling_minutes=minutes,
        steps=STAGE_2A_STEPS,
        sample={step: {SMALL_W_GURU: ["GET /resources"]} for step in STAGE_2A_STEPS},
        commit=COMMIT,
        maximum_minutes=MAXIMUM,
        step_seconds=dict.fromkeys(STAGE_2A_STEPS, minutes * 50.0 / len(STAGE_2A_STEPS)),
    )


@pytest.fixture(scope="module")
def run_small_document(hand_stage_2a, pets_corpus):
    """Stage 2a over the small W-GURU document, its ceiling read from the record at the path given and no limits given."""

    def run_small_document(ceiling):
        reported = []
        with hand_stage_2a.patched():
            return run_stage_2a(documents=[SMALL_W_GURU], report=reported.append, root=pets_corpus, ceiling=ceiling)

    return run_small_document


@pytest.mark.parametrize(
    ("estimate_seconds", "minutes"),
    [
        pytest.param(12600.0, 252, id="estimate-210-minutes-gives-252"),
        pytest.param(10800.0, 216, id="estimate-180-minutes-gives-216"),
        pytest.param(12000.0, 240, id="estimate-200-minutes-gives-the-240-maximum"),
        pytest.param(12001.0, 241, id="a-second-over-200-minutes-gives-241"),
        pytest.param(15000.0, 300, id="estimate-250-minutes-gives-the-300-maximum"),
    ],
)
def test_ceiling_from_an_estimate_is_120_percent_rounded_up_to_the_whole_minute(estimate_seconds, minutes):
    assert ceiling_minutes(estimate_seconds) == minutes


@pytest.mark.parametrize(("unit_seconds", "minutes"), FINAL_ESTIMATES)
def test_estimator_record_holds_the_ceiling_of_its_final_estimate(unit_seconds, minutes):
    assert estimate_one_document(unit_seconds).ceiling_minutes == minutes


@pytest.mark.parametrize(("unit_seconds", "minutes"), FINAL_ESTIMATES)
def test_estimator_record_holds_stage_2a_maximum_of_300_minutes(unit_seconds, minutes):
    assert estimate_one_document(unit_seconds).maximum_minutes == 300


def test_written_ceiling_record_holds_the_maximum_beside_the_ceiling(tmp_path):
    # The 210-minute record: ceiling 252, maximum 300. No other field of it holds the digits 300.
    path = tmp_path / "ceiling.json"
    write_record(estimate_one_document(1260.0), path)
    text = path.read_text(encoding="utf-8")
    assert ("252" in text, "300" in text) == (True, True)


def test_projection_names_each_steps_projected_minutes_the_ceiling_and_the_maximum():
    # tables projects 7,500 seconds (125 minutes), field reachability 5,100 seconds (85 minutes).
    text = describe_projection({"tables": 7500.0, "field-reachability": 5100.0}, 252, 240)
    parts = ["tables", "125", "field-reachability", "85", "252", "240"]
    assert [part for part in parts if part not in text] == []


@pytest.mark.parametrize(
    "minutes",
    [
        pytest.param(306, id="ceiling-306-from-a-255-minute-estimate"),
        pytest.param(301, id="ceiling-301-one-over-the-maximum"),
    ],
)
def test_stage_2a_refuses_to_start_from_a_record_whose_ceiling_exceeds_the_maximum(
    minutes, run_small_document, tmp_path
):
    path = tmp_path / "ceiling.json"
    write_record(record_of(minutes), path)
    with pytest.raises(CeilingError):
        run_small_document(path)


@pytest.mark.parametrize(
    "main",
    [
        pytest.param(preflight_main, id="preflight"),
        pytest.param(stage_2a_main, id="stage-2a"),
        pytest.param(recorded_run_main, id="recorded-run"),
    ],
)
def test_command_line_offers_no_option_for_the_maximum(main, capsys):
    # Requirement 81: a maximum changes only by an addendum to the card, never by an option on the command line.
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "maximum" not in capsys.readouterr().out.lower()


def test_stage_2a_starts_from_a_record_whose_ceiling_equals_the_maximum(run_small_document, tmp_path):
    # Requirement 81 refuses a ceiling that exceeds the maximum; 300 does not, so the stage runs the document through.
    path = tmp_path / "ceiling.json"
    write_record(record_of(300), path)
    assert run_small_document(path).status == "complete"
