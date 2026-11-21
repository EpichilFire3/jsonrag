"""The tail of a recorded run through its entry point, run_card: a ProviderError from the balance read after the
run no longer loses the finished run, credit_after then being credit_before minus the cost log's total; the read
before the run still stops a bad key before any work; and the analysis is given what remains of the budget, at
most the 12 hours of DEFAULT_TIMEOUT.

A recorded run otherwise needs the git state, R and the whole corpus, so the run's collaborators in
p1_retrieval.run are replaced for one test: the recording gate, the R checks, the run object and the record step.
The stand-in run answers the balance reads it is scripted with and logs its costs in the cost log run_card gives
it; the stand-in record step keeps the RunEnd and the time limit run_card built, which is what these tests read.
What the real record step writes from a RunEnd is tests/p1_retrieval/test_card_recorded_tail.py's.

No clock is pinned. The stand-in run takes no measurable time, so what remains of a budget is the whole budget
less at most 60 seconds, the allowance ANALYSIS_LIMITS is written with.
"""

from collections import deque
from pathlib import Path
from types import SimpleNamespace

import pytest

from jsonrag.remote import ProviderError
from jsonrag_eval.runs import RunPermit
from p1_retrieval.run import Outcome, run_card

CREDIT_BEFORE = 12.5
CLOSING_FAILURE = ProviderError(0, "connection dropped while reading the balance")

LOGGED_COSTS = [
    pytest.param((), 12.5, id="nothing-logged"),
    pytest.param((0.25,), 12.25, id="one-cost-logged"),
    pytest.param((0.25, 0.125), 12.125, id="two-costs-logged"),
    pytest.param((12.5,), 0.0, id="the-whole-balance-logged"),
]

CLOSING_FAILURES = [
    pytest.param(0, "connection dropped while reading the balance", id="no-http-status"),
    pytest.param(401, '{"error": {"message": "No auth credentials found"}}', id="http-401"),
    pytest.param(503, '{"error": {"message": "Provider returned error"}}', id="http-503"),
]

RUN_ENDINGS = [
    pytest.param("complete", id="complete"),
    pytest.param("partial", id="partial"),
    pytest.param("stopped", id="stopped"),
]

# Each budget in minutes, with the least and the most seconds the analysis may be given.
ANALYSIS_LIMITS = [
    pytest.param(240, 14340.0, 14400.0, id="four-hour-budget"),
    pytest.param(300, 17940.0, 18000.0, id="budget-above-the-former-four-hour-cap"),
    pytest.param(720, 43140.0, 43200.0, id="the-cards-720-minutes"),
    pytest.param(1000, 43200.0, 43200.0, id="budget-above-twelve-hours-stops-at-twelve-hours"),
]


class RecordedRunHarness:
    """One recorded run_card with its collaborators replaced; what the run did is kept on the harness."""

    def __init__(self, tmp_path, monkeypatch):
        self.directory = tmp_path / "card-directory"
        self.directory.mkdir()
        self._tmp_path = tmp_path
        self._monkeypatch = monkeypatch
        self.runs_started = 0
        self.recorded = None

    def _configuration(self, budget):
        path = self._tmp_path / "card.toml"
        path.write_text(
            "\n".join(
                [
                    f'directory = "{self.directory}"',
                    f'cache = "{self._tmp_path / "embedding-cache"}"',
                    f"budget_minutes = {budget}",
                    "rulings = []",
                    "ledgers = []",
                    "",
                    "[recheck]",
                    'provider = "local"',
                    'base_url = "http://127.0.0.1:8080/api/v1"',
                    'model = "openai/text-embedding-3-large"',
                    'revision = "stub-recorded"',
                    "input_limit = 8191",
                    'data_collection = "deny"',
                    "cap_usd = 20.0",
                    "price_per_token = 1.3e-7",
                    f'keys = "{self._tmp_path / "keys.env"}"',
                    'key = "RECHECK_API_KEY"',
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        return path

    def start(self, balances, *, costs=(), status="complete", budget=720):
        """Run the entry point on a recorded path; balances are what the read before and the read after answer,
        an exception being raised."""
        harness = self
        script = deque(balances)

        class StandInRun:
            def __init__(self, config, cost_log, report):
                self.cost_log = cost_log
                self.local = SimpleNamespace(
                    model="BAAI/bge-small-en-v1.5", revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
                )
                self.diagnostics = {}

            def read_balance(self):
                answer = script.popleft()
                if isinstance(answer, Exception):
                    raise answer
                return answer

            def run(self):
                harness.runs_started += 1
                for cost in costs:
                    self.cost_log.append(
                        cost, estimated=False, model="openai/text-embedding-3-large", provider="local"
                    )
                return Outcome(status=status, summaries=[], rows={}, failed=[], measured={})

        def keep_record(run, outcome, end, permit, directory, timeout):
            harness.recorded = SimpleNamespace(outcome=outcome, end=end, directory=directory, timeout=timeout)
            return outcome

        def grant_permit(repo, contracts=()):
            return RunPermit(commit="a" * 40, schema_versions={})

        patch = self._monkeypatch
        patch.setattr("p1_retrieval.run.check_recordable", grant_permit)
        patch.setattr("p1_retrieval.run.find_missing_r", list)
        patch.setattr(
            "p1_retrieval.run.read_r_versions", lambda: {"R": "R version 4.4.1", "lme4": "1.1.35.5", "emmeans": "1.10.5"}
        )
        patch.setattr("p1_retrieval.run.CardRun", StandInRun)
        patch.setattr("p1_retrieval.run.record", keep_record)
        return run_card(self._configuration(budget), is_scratch=False, report=[].append)


@pytest.fixture
def recorded_run(tmp_path, monkeypatch):
    return RecordedRunHarness(tmp_path, monkeypatch)


@pytest.mark.parametrize(("costs", "credit_after"), LOGGED_COSTS)
def test_failed_closing_read_sets_credit_after_to_credit_before_minus_the_logged_cost(
    costs, credit_after, recorded_run
):
    recorded_run.start([CREDIT_BEFORE, CLOSING_FAILURE], costs=costs)
    end = recorded_run.recorded.end
    assert (end.credit_before, end.credit_after) == pytest.approx((CREDIT_BEFORE, credit_after))


@pytest.mark.parametrize(("status", "body"), CLOSING_FAILURES)
def test_closing_read_failing_with_any_provider_error_does_not_escape_the_run(status, body, recorded_run):
    recorded_run.start([CREDIT_BEFORE, ProviderError(status, body)], costs=(0.25,))
    assert recorded_run.recorded.end.credit_after == pytest.approx(12.25)


@pytest.mark.parametrize("status", RUN_ENDINGS)
def test_failed_closing_read_still_records_the_run_in_its_directory(status, recorded_run):
    outcome = recorded_run.start([CREDIT_BEFORE, CLOSING_FAILURE], costs=(0.25,), status=status)
    recorded = recorded_run.recorded
    assert (outcome.status, recorded.outcome.status, Path(recorded.directory)) == (
        status,
        status,
        recorded_run.directory,
    )


def test_closing_read_that_answers_sets_credit_after_to_that_balance(recorded_run):
    recorded_run.start([CREDIT_BEFORE, 11.0], costs=(0.25,))
    assert recorded_run.recorded.end.credit_after == pytest.approx(11.0)


def test_failed_read_before_the_run_stops_it_before_any_work(recorded_run):
    with pytest.raises(ProviderError) as raised:
        recorded_run.start([ProviderError(401, "No auth credentials found")])
    assert (raised.value.status, recorded_run.runs_started, recorded_run.recorded) == (401, 0, None)


@pytest.mark.parametrize(("budget", "least", "most"), ANALYSIS_LIMITS)
def test_analysis_is_given_what_remains_of_the_budget_up_to_twelve_hours(budget, least, most, recorded_run):
    recorded_run.start([CREDIT_BEFORE, 11.0], budget=budget)
    timeout = recorded_run.recorded.timeout
    assert (timeout >= least, timeout <= most) == (True, True)
