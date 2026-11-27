"""The free run-start checks (.epf3/spec/p3-agent-card.md, requirements 41 and 51, and the Run start data flow;
ticket #99 criteria 5 and 6).

After the preflight, corpus verification passes, the OpenRouter balance is at least the cap, and the drift check
passes; any failed run-start check prevents the first paid call. The drift check is itself the first spend (its
re-embedding costs under USD 0.01), so a failed corpus or balance check that never reaches it made no paid call.
Corpus verification, the balance read and the drift check are the test's own callables; each notes in `ran` that it
ran. The drift pause case runs the real drift check over the shared arrangement (conftest.py).

The remaining cap here is USD 5.00: 4.99 fails, 5.00 and 5.01 pass ("at least").
"""

import re

import pytest

from jsonrag.run_start import RunStartFailed, check_drift, check_run_start
from jsonrag.stage_limits import RunPaused

REMAINING_CAP = 5.0
CORPUS_PROBLEM = "openapi/petstore.json: sha256 does not match SHA256SUMS"


def build_checks(ran, problems=(), balance=10.0):
    """The three injected checks, each noting in `ran` that it ran: corpus verification returning `problems`, a
    balance read returning `balance`, and a drift check that passes."""

    def verify_corpus():
        ran.append("corpus")
        return list(problems)

    def read_balance():
        ran.append("balance")
        return balance

    def run_drift_check():
        ran.append("drift")

    return {"verify_corpus": verify_corpus, "read_balance": read_balance, "run_drift_check": run_drift_check}


def test_run_start_checks_refuse_a_balance_below_the_remaining_cap_saying_why():
    with pytest.raises(RunStartFailed, match=r"(?i)balance|credit"):
        check_run_start(remaining_cap=REMAINING_CAP, **build_checks([], balance=4.99))


def test_run_start_checks_refuse_a_corpus_that_fails_verification():
    with pytest.raises(RunStartFailed, match=re.escape(CORPUS_PROBLEM)):
        check_run_start(remaining_cap=REMAINING_CAP, **build_checks([], problems=[CORPUS_PROBLEM]))


@pytest.mark.parametrize(
    "failing",
    [
        pytest.param({"balance": 4.99}, id="balance-below-cap"),
        pytest.param({"problems": [CORPUS_PROBLEM]}, id="corpus-problem"),
    ],
)
def test_failed_run_start_check_runs_no_drift_check(failing):
    ran = []
    with pytest.raises(RunStartFailed):
        check_run_start(remaining_cap=REMAINING_CAP, **build_checks(ran, **failing))
    assert "drift" not in ran


@pytest.mark.parametrize(
    "balance",
    [
        pytest.param(5.0, id="balance-at-the-cap"),
        pytest.param(5.01, id="balance-above-the-cap"),
    ],
)
def test_run_start_checks_pass_at_a_balance_of_at_least_the_remaining_cap(balance):
    ran = []
    check_run_start(remaining_cap=REMAINING_CAP, **build_checks(ran, balance=balance))
    assert ran.count("drift") == 1


def test_run_start_checks_run_the_drift_check_last():
    ran = []
    check_run_start(remaining_cap=REMAINING_CAP, **build_checks(ran))
    assert (sorted(ran), ran[-1]) == (["balance", "corpus", "drift"], "drift")


def test_run_start_checks_pause_on_drift_with_reason_drift(drift_arrangement):
    arranged = drift_arrangement(
        {"GET /owners": [1.0, 0.0, 0.0], "GET /pets/{petId}": [0.0, 1.0, 0.0]},
        {"GET /owners": [1.0, 0.0, 0.0], "GET /pets/{petId}": [0.019999, 0.9998, 0.0]},
    )

    def run_drift_check():
        check_drift(arranged.embedder, arranged.cache, arranged.texts, "document")

    with pytest.raises(RunPaused) as paused:
        check_run_start(
            verify_corpus=list,
            read_balance=lambda: 10.0,
            remaining_cap=REMAINING_CAP,
            run_drift_check=run_drift_check,
        )
    assert paused.value.reason == "drift"
