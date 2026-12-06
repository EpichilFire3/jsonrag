"""The slice's pauses (jsonrag_eval.slice_run.Slice.run with its Guard and pinned Clients): a call that could take spend
past the USD 8.00 cap, a projection over what is left of the cap, and a reply from a provider other than the pinned one.

Spec items (final-comparison): Failure 35 (the run pauses before the call that would pass the cap, or when the projected
remaining spend is over what is left, keeping every row; a resume under the same cap pauses again at the same check),
Failure 36 (an off-pin reply is not used, its cost is logged against the cap, and the run pauses); the technical
constraint that every paid call's cost is logged; Addendum 1 Behaviour 1 (stub clients, no network).

The cost log is the run's own, inside the test's temporary directory; a log that is already there is continued, which is
how a test puts spend on it before the run. Every test runs behind the network guard.
"""

import pytest
from slice_fixtures import (
    ANSWERER,
    ANSWERER_PROVIDER,
    CAP,
    DEAR,
    UNREADABLE,
    build_arms,
    cost_log,
    held_out_question,
    judge_client,
    pinned_client,
)

from jsonrag_eval.slice_run import WHOLE_DOCUMENT, Guard, Slice, read_stored

FIRST = held_out_question("q-first")
SECOND = held_out_question("q-second")
SPENT = 7.5


@pytest.fixture
def arms(tmp_path, hash_embedder, no_hosted_endpoint):
    return build_arms(tmp_path, hash_embedder)


@pytest.fixture
def output(tmp_path):
    directory = tmp_path / "slice"
    directory.mkdir()
    return directory


def run(directory, arms, output, questions, *, prices=None, served_by=None, cost=0.0, initial_row_cost=None):
    """One run of the slice over the whole-document arm, with one answering model at the prices given (free when None)."""
    log = cost_log(directory)
    options = {} if prices is None else {"prices": prices}
    client = pinned_client(ANSWERER, ANSWERER_PROVIDER, log, UNREADABLE, cost=cost, served_by=served_by, **options)
    guard = Guard(log, CAP, initial_row_cost=initial_row_cost)
    return Slice(arms, {ANSWERER: client}, judge_client(log), guard, output).run(
        questions, WHOLE_DOCUMENT, (ANSWERER,)
    )


@pytest.fixture
def near_the_cap(tmp_path, arms, output, read_logged_costs):
    """The first question answered at no cost and stored, then USD 7.50 spent, so USD 0.50 of the cap is left."""
    first = run(tmp_path, arms, output, [FIRST])
    assert first.status == "complete"
    cost_log(tmp_path).append(SPENT, False, ANSWERER, ANSWERER_PROVIDER)
    stored = read_stored(output / "rows.jsonl")
    assert [row.question for row in stored] == ["q-first"]
    return stored, read_logged_costs(tmp_path / "costs.tsv")


def test_call_that_could_pass_the_cap_pauses_the_run(tmp_path, arms, output, near_the_cap):
    assert run(tmp_path, arms, output, [FIRST, SECOND], prices=DEAR).status == "paused"


def test_spend_pause_keeps_every_stored_row(tmp_path, arms, output, near_the_cap):
    stored, _ = near_the_cap
    run(tmp_path, arms, output, [FIRST, SECOND], prices=DEAR)
    assert read_stored(output / "rows.jsonl") == stored


def test_spend_pause_logs_no_cost(tmp_path, arms, output, near_the_cap, read_logged_costs):
    _, logged = near_the_cap
    run(tmp_path, arms, output, [FIRST, SECOND], prices=DEAR)
    assert read_logged_costs(tmp_path / "costs.tsv") == logged


def test_resume_under_the_same_cap_pauses_at_the_same_check(tmp_path, arms, output, near_the_cap):
    paused = run(tmp_path, arms, output, [FIRST, SECOND], prices=DEAR)
    assert paused.status == "paused"
    resumed = run(tmp_path, arms, output, [FIRST, SECOND], prices=DEAR)
    assert (resumed.status, resumed.reason) == ("paused", paused.reason)


def test_projection_over_the_remaining_cap_pauses_before_any_row(tmp_path, arms, output):
    # One row still to come at a projected USD 9.00 is over the USD 8.00 left of the cap.
    result = run(tmp_path, arms, output, [FIRST], initial_row_cost=9.0)
    assert (result.status, result.rows) == ("paused", 0)


def test_off_pin_reply_pauses_the_run(tmp_path, arms, output):
    assert run(tmp_path, arms, output, [FIRST], served_by="ElsewhereAI", cost=0.25).status == "paused"


def test_off_pin_reply_stores_no_row(tmp_path, arms, output):
    assert run(tmp_path, arms, output, [FIRST], served_by="ElsewhereAI", cost=0.25).rows == 0


def test_off_pin_reply_cost_is_logged(tmp_path, arms, output, read_logged_costs):
    run(tmp_path, arms, output, [FIRST], served_by="ElsewhereAI", cost=0.25)
    assert read_logged_costs(tmp_path / "costs.tsv") == [pytest.approx(0.25)]
