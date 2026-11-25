"""A stage 2a run over the pinned corpus (.spec/p2-assembly-card.md, Behaviour 6 and 7; Failure and edge behaviour 40;
Addendum 1, requirement 46; technical constraint: each stage writes its results when it ends; ticket #58 criteria 1,
2, 5 and 6; ticket #59 criterion 1: the run also writes the field reachability tables; ticket #63, Behaviour 10: and
the list cost table, stage_2a_list_cost; ticket #69, Addendum 8 requirement 77: and the per-document p95 table,
stage_2a_document_p95, which holds W-BIG documents only). Each run here is given its own StageLimits, which replace the ceiling record of Addendum 4,
requirement 56 as a test seam.

The corpus is a hand-written one (hand_stage_2a, tests/p2_assembly/conftest.py): W-GURU holds one small document,
guru-pets.json, whose GET /pets is the one gold operation, and two queries, guru-0001 and guru-0002, each with a gold
field pointer. A run counts tokens under FixedModelCounter and embeds with the hash embedder into a temporary cache, so
no tokenizer and no model is loaded and no network or cache is read.

Every run gets its own StageLimits with the test's clock, so none waits on the wall clock. The finished run's clock
never moves. The document has one gold operation, so a run reports progress six times, once per policy. The budget
and stall runs' clock stands at 0 seconds until the limits have held two different render steps, then moves at every
reading: 3,660 seconds against a 3,600-second budget and a stall time it never reaches, or 601 seconds against a
600-second stall time and a budget it never reaches. The clock starts on steps, not readings, so the stop falls at
the second or third of the six renders however often the stage reads it, and the step running is a render. Progress is reported per render
as "2a <workload>/<document> <operation name> <policy>", and the result and the status table hold the step running
when the stage stopped. The document's two gold field queries, guru-0001 and guru-0002, give the finished run's field table seventy-two rows, one per query, policy and serialisation
(Addendum 7, requirement 69), and the run reports "2a <workload>/<document>: N gold fields" for the document. Each run
is made once for the module; the watchdog polls rarely, so the stage's own progress calls meet each limit.
"""

import json
import re

import pytest

from p2_assembly.stage_2a import run_stage_2a
from p2_assembly.stage_2a_tables import DOCUMENT_P95, read_document_p95
from p2_assembly.stage_limits import StageLimits

SMALL_W_GURU = "guru-pets.json"
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
POLICIES = ["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
SORTED_POLICIES = ["budgeted-16k", "budgeted-1k", "budgeted-4k", "deref-control", "inline-stub", "pointers"]
GOLD_FIELD_QUERIES = ["guru-0001", "guru-0002"]
GOLD_FIELD_POINTERS = ["/paths/~1pets/get/responses/200/description", "/paths/~1pets/get/summary"]
TABLES = [
    "stage_2a_cells",
    "stage_2a_document_p95",
    "stage_2a_excluded",
    "stage_2a_fields",
    "stage_2a_list_cost",
    "stage_2a_reachability",
    "stage_2a_shares",
    "stage_2a_status",
]
TOKEN_STATISTICS = [
    f"{statistic}_{name}"
    for name in ("o200k_base", "deepseek-v4.1-flash", "gemma-4-31b", "gpt-oss-20b")
    for statistic in ("median", "p95", "max")
]
RENDER_STEP = re.compile(
    r"2a w-guru/guru-pets\.json .+ "
    r"(deref-control|pointers|inline-stub|budgeted-1k|budgeted-4k|budgeted-16k)"
)
RARE_POLL = 3600.0


class StepClock:
    """A clock that moves `step` seconds at each reading."""

    def __init__(self, step: float) -> None:
        self.now = 0.0
        self.step = step

    def __call__(self) -> float:
        self.now += self.step
        return self.now


class StillUntilTwoStepsClock:
    """A clock that reads 0 seconds until the limits it serves have held two different steps, and from then on moves
    `step` seconds at every reading.

    It notes the step the limits hold at each reading, so it starts on the stage's progress, not on how many times
    it is read; once started, any two readings are at least `step` seconds apart. `limits` is set once the limits it
    serves are built.
    """

    def __init__(self, step: float) -> None:
        self.now = 0.0
        self.step = step
        self.limits: StageLimits | None = None
        self.steps: set[str] = set()

    def __call__(self) -> float:
        held = self.limits.stage if self.limits is not None else ""
        self.steps |= {held} - {""}
        self.now += self.step if len(self.steps) >= 2 else 0.0
        return self.now


def limits_late_after_two_steps(late, budget_seconds, stall_seconds):
    """StageLimits whose clock stands at 0 seconds until the stage has reported two different steps, then moves
    `late` seconds at every reading."""
    clock = StillUntilTwoStepsClock(late)
    limits = StageLimits(
        budget_seconds=budget_seconds, stall_seconds=stall_seconds, clock=clock, poll_seconds=RARE_POLL
    )
    clock.limits = limits
    return limits


@pytest.fixture(scope="module")
def two_field_corpus(tmp_path_factory, hand_stage_2a, build_pets_document):
    """The hand corpus whose W-GURU holds the small document and two queries naming GET /pets, each with a gold field
    pointer."""
    root = hand_stage_2a.build_corpus(
        tmp_path_factory.mktemp("stage-2a-run-corpus"),
        [(SMALL_W_GURU, build_pets_document(), "GET", "/pets", f"list the pets {number}") for number in (1, 2)],
        [],
    )
    workload = root / "w-guru"
    queries = workload / "queries.jsonl"
    rows = [json.loads(line) for line in queries.read_text(encoding="utf-8").splitlines()]
    for row, pointer in zip(rows, GOLD_FIELD_POINTERS, strict=True):
        row["gold_pointer"] = pointer
    hand_stage_2a.write_rows(queries, rows)
    # build_corpus lists a document once per query that names it; the corpus lists it once.
    (workload / "sample.json").write_text(
        json.dumps({"docs": [{"doc": SMALL_W_GURU, "quartile": 1}], "expansion_2026_11_11": {"docs": []}}),
        encoding="utf-8",
    )
    return root


@pytest.fixture(scope="module")
def run_small_document(hand_stage_2a, two_field_corpus):
    """Stage 2a over the small W-GURU document under the limits given, the result and the lines it reported."""

    def run_small_document(limits):
        reported = []
        with hand_stage_2a.patched():
            result = run_stage_2a(
                documents=[SMALL_W_GURU], limits=limits, report=reported.append, root=two_field_corpus
            )
        return result, reported

    return run_small_document


@pytest.fixture(scope="module")
def finished_and_reported(run_small_document):
    """The small document measured to the end, its clock never moving: the run's result and the lines it reported."""
    limits = StageLimits(budget_seconds=3600.0, stall_seconds=600.0, clock=StepClock(0.0), poll_seconds=RARE_POLL)
    return run_small_document(limits)


@pytest.fixture(scope="module")
def finished_run(finished_and_reported):
    """The small document measured to the end: its clock never moves."""
    result, _ = finished_and_reported
    return result


@pytest.fixture(scope="module")
def budget_run(run_small_document):
    """The small document measured until, at its second or third render, 3,660 seconds have passed since the stage
    began: past the 3,600-second budget."""
    limits = limits_late_after_two_steps(late=3660.0, budget_seconds=3600.0, stall_seconds=1_000_000_000.0)
    result, _ = run_small_document(limits)
    return result


@pytest.fixture(scope="module")
def stall_run(run_small_document):
    """The small document measured until, at its second or third render, 601 seconds have passed since the last
    progress report: past the 600-second stall time."""
    limits = limits_late_after_two_steps(late=601.0, budget_seconds=1_000_000_000.0, stall_seconds=600.0)
    result, _ = run_small_document(limits)
    return result


def test_finished_run_ends_with_status_complete(finished_run):
    assert finished_run.status == "complete"


def test_finished_run_writes_the_eight_tables(finished_run):
    assert sorted(finished_run.tables) == TABLES


def test_finished_run_document_p95_table_reads_back_with_no_w_guru_document(finished_run, tmp_path):
    # The per-document p95 table holds W-BIG documents only; this run measured one W-GURU document.
    path = tmp_path / DOCUMENT_P95
    path.write_text(finished_run.tables["stage_2a_document_p95"], encoding="utf-8")
    assert list(read_document_p95(path)) == []


def test_finished_run_reports_every_cell_of_the_measured_workload(finished_run, read_table):
    _, records = read_table(finished_run.tables["stage_2a_cells"])
    assert {(record["policy"], record["serialisation"]) for record in records if record["workload"] == "w-guru"} == {
        (policy, serialisation) for policy in POLICIES for serialisation in SIX
    }


def test_finished_run_judges_each_gold_field_pointer_of_the_document_under_every_policy_and_serialisation(
    finished_run, read_table
):
    _, records = read_table(finished_run.tables["stage_2a_fields"])
    assert sorted(
        (record["workload"], record["document"], record["query"], record["policy"], record["serialisation"])
        for record in records
    ) == [
        ("w-guru", SMALL_W_GURU, query, policy, serialisation)
        for query in GOLD_FIELD_QUERIES
        for policy in SORTED_POLICIES
        for serialisation in SIX
    ]


def test_finished_run_reports_the_gold_field_count_of_the_document(finished_and_reported):
    _, reported = finished_and_reported
    assert [line for line in reported if line.endswith(" gold fields")] == [f"2a w-guru/{SMALL_W_GURU}: 2 gold fields"]


def test_finished_run_reachability_table_counts_the_two_pointers_per_policy(finished_run, read_table):
    _, records = read_table(finished_run.tables["stage_2a_reachability"])
    assert sorted((record["workload"], record["policy"], float(record["pointers"])) for record in records) == [
        ("w-guru", policy, 2.0) for policy in SORTED_POLICIES
    ]


def test_finished_run_counts_tokens_under_the_four_tokenizers(finished_run, read_table):
    # Every cell of the document holds text under all four tokenizers: no statistic is zero or missing.
    _, records = read_table(finished_run.tables["stage_2a_cells"])
    assert {
        all(float(record[column]) > 0 for column in TOKEN_STATISTICS)
        for record in records
        if record["workload"] == "w-guru"
    } == {True}


def test_finished_run_status_table_records_status_complete(finished_run, read_table):
    header, records = read_table(finished_run.tables["stage_2a_status"])
    assert (header, [record["status"] for record in records]) == (
        ["status", "stage_running", "operations_measured"],
        ["complete"],
    )


def test_run_that_outlasts_the_budget_stops_with_status_budget(budget_run):
    assert budget_run.status == "budget"


def is_render_step(step):
    """Whether a recorded step is a render of the small document, as progress names it."""
    return bool(RENDER_STEP.fullmatch(step))


def test_run_stopped_by_the_budget_records_the_render_running(budget_run):
    assert (budget_run.stage, is_render_step(budget_run.stage)) == (budget_run.stage, True)


def test_run_stopped_by_the_budget_writes_the_eight_tables(budget_run):
    assert sorted(budget_run.tables) == TABLES


def test_status_table_of_a_run_stopped_by_the_budget_records_the_stop(budget_run, read_table):
    _, records = read_table(budget_run.tables["stage_2a_status"])
    assert [(record["status"], is_render_step(record["stage_running"])) for record in records] == [("budget", True)]


def test_run_with_no_progress_for_the_stall_time_stops_with_status_stalled(stall_run):
    assert stall_run.status == "stalled"


def test_run_stopped_as_stalled_records_the_render_running(stall_run):
    assert (stall_run.stage, is_render_step(stall_run.stage)) == (stall_run.stage, True)


def test_status_table_of_a_stalled_run_records_the_stop(stall_run, read_table):
    _, records = read_table(stall_run.tables["stage_2a_status"])
    assert [(record["status"], is_render_step(record["stage_running"])) for record in records] == [("stalled", True)]
