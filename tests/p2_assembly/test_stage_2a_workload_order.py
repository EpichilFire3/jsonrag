"""Stage 2a does all its W-GURU work before any W-BIG work (.spec/p2-assembly-card.md, Addendum 4, requirement 57).

The run is given a W-BIG document first and a small W-GURU document second, so a stage that measured documents in
the order given would start with W-BIG. The corpus is read-only data, read for real through the shared corpus_root
fixture; the run counts tokens under the real model tokenizers, so it needs the network or a populated Hugging Face
cache.

Progress is reported per table render as "2a <workload>/<document> <operation name> <policy>" and per field
reachability judgement as "2a <workload>/<document> <query> field <policy>"; the render-step tests below keep only
the table renders. The run's clock is the
test's own: it notes, at every reading, the step its limits hold, and stands at 0 seconds until it has seen a W-BIG
step; from then on it moves 3,660 seconds at every reading, past a 3,600-second budget, so the stage stops within the
first W-BIG renders instead of measuring a large document whole. The small W-GURU document has one gold operation, so
its renders are six steps, one per policy, and its rows in the cells table are its 36 cells of one operation each.
Its two gold field queries, guru-56-02 and guru-56-06, give 72 W-GURU rows in the field table, one per query, policy
and serialisation (ticket #59; Addendum 7, requirement 69).
"""

import re

import pytest

from p2_assembly.stage_2a import run_stage_2a
from p2_assembly.stage_limits import StageLimits

SMALL_W_GURU = "sheetlabs.com__vedic-society__1.2__swagger.yaml"
W_BIG_DOCUMENT = "kubernetes_swagger.json"
POLICIES = ["budgeted-16k", "budgeted-1k", "budgeted-4k", "deref-control", "inline-stub", "pointers"]
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
GOLD_FIELD_QUERIES = ["guru-56-02", "guru-56-06"]
RENDER_STEP = re.compile(
    r"2a (?P<workload>w-guru|w-big)/\S+ (?P<label>.+) "
    r"(?P<policy>deref-control|pointers|inline-stub|budgeted-1k|budgeted-4k|budgeted-16k)"
)
RARE_POLL = 3600.0


class LateAfterWBigClock:
    """A clock that notes the step its limits hold at every reading, in the order first seen, and reads 0 seconds
    until a W-BIG step has been seen; from then on it moves `late` seconds at every reading. `limits` is set once the
    limits it serves are built."""

    def __init__(self, late: float) -> None:
        self.now = 0.0
        self.late = late
        self.limits: StageLimits | None = None
        self.steps: list[str] = []

    def __call__(self) -> float:
        held = self.limits.stage if self.limits is not None else ""
        self.steps += [held] if held and held not in self.steps else []
        self.now += self.late if any(step.startswith("2a w-big/") for step in self.steps) else 0.0
        return self.now


@pytest.fixture(scope="module")
def ordered_run(corpus_root):
    """The run's result and the steps its limits held, in the order first seen."""
    clock = LateAfterWBigClock(3660.0)
    limits = StageLimits(budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=clock, poll_seconds=RARE_POLL)
    clock.limits = limits
    reported = []
    result = run_stage_2a(
        documents=[W_BIG_DOCUMENT, SMALL_W_GURU], limits=limits, report=reported.append, root=corpus_root
    )
    return result, clock.steps


@pytest.fixture(scope="module")
def render_steps_in_order(ordered_run):
    """The table-render steps the run held, in the order first seen, as (workload, policy) pairs. The field
    reachability steps ("2a <workload>/<document> <query> field <policy>") are left out."""
    _, steps = ordered_run
    matches = [RENDER_STEP.fullmatch(step) for step in steps]
    return [
        (match["workload"], match["policy"])
        for match in matches
        if match is not None and not match["label"].endswith(" field")
    ]


def test_stage_2a_measures_w_guru_before_w_big(render_steps_in_order):
    workloads = [workload for workload, _ in render_steps_in_order]
    changes = [workload for index, workload in enumerate(workloads) if workloads[index - 1 : index] != [workload]]
    assert changes == ["w-guru", "w-big"]


def test_stage_2a_finishes_every_w_guru_render_before_the_first_w_big_render(render_steps_in_order):
    workloads = [workload for workload, _ in render_steps_in_order]
    before_w_big = render_steps_in_order[: workloads.index("w-big")]
    assert sorted(policy for _, policy in before_w_big) == POLICIES


def test_stop_during_w_big_leaves_every_w_guru_row_in_the_tables(ordered_run, read_table):
    # Requirement 57: given a stop at the ceiling during a W-BIG step, every W-GURU row is in the tables.
    result, _ = ordered_run
    _, records = read_table(result.tables["stage_2a_cells"])
    assert sorted(
        (record["policy"], record["serialisation"], float(record["operations"]))
        for record in records
        if record["workload"] == "w-guru"
    ) == [(policy, serialisation, 1.0) for policy in POLICIES for serialisation in SIX]


def test_stop_during_w_big_leaves_every_w_guru_field_row_in_the_tables(ordered_run, read_table):
    # Requirement 57 for the field reachability step: the small W-GURU document's two gold field queries are judged
    # under every policy and serialisation before any W-BIG work, so a stop during W-BIG leaves all 72 rows.
    result, _ = ordered_run
    _, records = read_table(result.tables["stage_2a_fields"])
    assert sorted(
        (record["query"], record["policy"], record["serialisation"])
        for record in records
        if record["workload"] == "w-guru"
    ) == [
        (query, policy, serialisation) for query in GOLD_FIELD_QUERIES for policy in POLICIES for serialisation in SIX
    ]
