"""The projection at the end of the first slice prices converge at the mean per-task cost of the cells that can lead
(.epf3/spec/p3-agent-card.md, Addendum 1 requirement 68, requirement 35; ticket #107 criterion 4).

The cells that can lead are implicit, explicit, card+tools, hybrid and retriever-tool; whole-spec and explicit-pointers
are screened and cannot lead. Each run is the fixture run of p3_run_fixtures.py (12 screen tasks, 100 converge tasks, one
model call a task) under the USD 8.00 cap, with a tariff that charges whole-spec's calls (the one prompt holding the
Kennel component's word) apart from every other cell's. The first slice is 7 cells x 2 models x 10 tasks = 140 calls, 20
of them whole-spec's; what is left of the screen is 28 calls, 4 of them whole-spec's; converge without the runner-up is
900 calls, 600 on the two screen models and 300 on Gemma, which the screen does not run, priced at its listed USD 1e-05
a token each way on the rows' 700 tokens: USD 0.007 a task. Every cell's rows carry the same tokens.

- whole-spec dear: USD 0.08 a whole-spec call, 0.005 any other. The slice spends 0.6 + 1.6 = 2.2, leaving 5.8. Priced at
  the leading cells' mean, converge is 600 x 0.005 + 2.1 = 5.1 and what is left 0.12 + 0.32 + 5.1 = 5.54: it fits, and
  the screen runs on. Priced at the mean of all seven cells, (6 x 0.005 + 0.08) / 7 a task, the screen-model part alone
  is 9.43: it would pause.
- whole-spec cheap: USD 0.001 a whole-spec call, 0.0085 any other. The slice spends 1.02 + 0.02 = 1.04, leaving 6.96.
  Priced at the leading cells' mean, what is left is 0.204 + 0.004 + 600 x 0.0085 + 2.1 = 7.408: over, so the run pauses
  on the projection after the slice's 140 calls. Priced at the mean of all seven, (6 x 0.0085 + 0.001) / 7 a task, it
  would be 6.765 and fit.
"""

import pytest
from agent_fixtures import COMPONENT_WORD
from p3_run_fixtures import (
    RunClock,
    build_harness,
    build_pieces,
    build_run,
    build_task_sets,
    new_observed,
    read_cost_rows,
    read_progress,
)

pytestmark = pytest.mark.usefixtures("no_hosted_endpoint")


def whole_spec_apart(whole_spec_cost, other_cost):
    """A tariff charging whole-spec's calls whole_spec_cost and every other call other_cost."""

    def charge(number, model, prompt):
        return whole_spec_cost if COMPONENT_WORD in prompt else other_cost

    return charge


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    """Phase 0's harness over the kennels corpus, and the plan it grades a success."""
    return build_harness(tmp_path_factory.mktemp("pricing-corpus"))


def run_under(directory, index, harness, charge):
    """A fixture run in directory under the default cap, its model charging by charge."""
    task_sets = build_task_sets()
    pieces = build_pieces(directory, index, harness, task_sets, new_observed(), charge=charge)
    return build_run(directory, pieces, RunClock(), task_sets).run()


def test_dear_non_leading_cell_does_not_tip_the_first_slice_projection_over_the_cap(tmp_path, kennels_index, harness):
    run_under(tmp_path, kennels_index, harness, whole_spec_apart(0.08, 0.005))
    assert "screen" in read_progress(tmp_path).finished


def test_dear_leading_cells_tip_the_first_slice_projection_over_the_cap(tmp_path, kennels_index, harness):
    outcome = run_under(tmp_path, kennels_index, harness, whole_spec_apart(0.001, 0.0085))
    assert (outcome.state, outcome.reason) == ("paused", "projection over cap")


def test_first_slice_projection_pause_on_dear_leading_cells_sends_no_call_past_the_slice(
    tmp_path, kennels_index, harness
):
    run_under(tmp_path, kennels_index, harness, whole_spec_apart(0.001, 0.0085))
    assert len(read_cost_rows(tmp_path)) == 140
