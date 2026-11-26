"""A recorded run reads the OpenRouter key into the process only, reads the balance before its first paid call and
refuses a balance under USD 4.00 (the cap, Addendum 13 requirement 92), and its manifest names what it ran on (.spec/p2-assembly-card.md, Technical
constraints: "the OpenRouter balance is read before the run and after billing has settled", "A recorded run starts from
a clean tree at a commit reachable from the integration branch", Verification: "Every 2b row names the model and
provider that served it, and no provider differs from its pin"; ticket #79 criteria 2 and 7).

recorded_run.start begins a recorded run (Options with no base URL). Each test points recorded_run.REPO at its own clean
toy repository (tests/conftest.py, toy_repo), whose integration branch is `development`, and recorded_run.KEYS at a
temporary KEY=value file holding a fake key; the real key file is never read (run override 2). The run's directory is
an empty results/ directory inside the toy repository, as the recorded results directory sits inside the real one; git
ignores an empty directory, so the tree stays clean.

The OpenRouter traffic of a recorded run goes to jsonrag_eval.routing.DEFAULT_URLS["openrouter"]; each test points it
at the loopback provider stub (tests/conftest.py), which answers OpenRouter's GET /credits. The balance is the credit
still unspent, total_credits less total_usage; every case answers total_credits 10 with a usage, so a driver reading
total_credits alone shows. refuse_off_loopback refuses any connection off this machine, so nothing reaches OpenRouter.

A run ended with end_run and no paid call reads the balance once for its closing balance (no settle wait). The opening
balance is the stub's one scripted credits answer, USD 4.25, and the closing one its standing answer, USD 4.00: USD 0.25
spent by the balance against USD 0 logged. A run whose closing credits request has no answer (the stub answers 404)
cannot read its closing balance: the manifest records the opening balance less the USD 0 logged, marked estimated,
with no read time, not settled and no gap.

A resumed recorded run starts over a results/ directory that already holds the run state (recorded_run.STATE, written
as the State the driver reads back) of a run begun at the toy repository's HEAD: a recorded run's own state resumes, and
a rehearsal's is refused. The commit matches in both, so only the kind of run tells them apart.

The stage 2b rows the off-pin tests read are written in the run directory as stage 2b writes them, one MeasuredRow per
line in measured_rows.jsonl, each with the request kind the committed plan's own calls carry (read_row_kinds).
"""

import logging
import os
from types import SimpleNamespace

import pytest
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER
from stage_stub import STANDING_USAGE

from jsonrag_eval.routing import DEFAULT_URLS
from jsonrag_eval.runs import RunRefused
from p2_assembly.plan_2b import Cell
from p2_assembly.recorded_run import STATE, Options, State, count_served, end_run, read_state, start
from p2_assembly.stage_2b import ROWS, MeasuredRow

KEY_NAME = "OPENROUTER_API_KEY"
FAKE_KEY = "sk-or-v1-fake-key-79-never-a-real-one-0123456789abcdef"
HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
TOTAL_CREDITS = 10.0
OPENING_USAGE = 5.75  # USD 4.25 unspent
CLOSING_USAGE = 6.0  # USD 4.00 unspent
STOP_STAGE = "dry run"
STOP_REASON = "a stop the test arranges"
OFF_PIN_PROVIDER = "Together"
ANCHOR_LABEL = Cell("inline-stub", "minified").label
FINISHED_THROUGH_2A = ("preflight", "stage 2a")

# total_usage against total_credits 10, and the unspent balance it leaves.
REFUSED_BALANCES = [
    pytest.param(10.5, id="overdrawn"),
    pytest.param(10.0, id="zero"),
    pytest.param(6.01, id="one-cent-under-the-floor"),
]
ACCEPTED_BALANCES = [
    pytest.param(6.0, 4.0, id="at-the-floor"),
    pytest.param(5.99, 4.01, id="one-cent-over-the-floor"),
    pytest.param(0.0, 10.0, id="well-over-the-floor"),
]

# (model, provider that served the row): DeepSeek twice by its pin, Gemma once by its pin and twice by another
# provider, gpt-oss-20b once by its pin.
SERVED_ROWS = [
    (DEEPSEEK, REPLY_PROVIDER[DEEPSEEK]),
    (DEEPSEEK, REPLY_PROVIDER[DEEPSEEK]),
    (GEMMA, REPLY_PROVIDER[GEMMA]),
    (GEMMA, OFF_PIN_PROVIDER),
    (GEMMA, OFF_PIN_PROVIDER),
    (GPT_OSS, REPLY_PROVIDER[GPT_OSS]),
]
SERVED_COUNTS = sorted(
    [
        (DEEPSEEK, "DeepInfra", "DeepInfra", 2),
        (GEMMA, "Novita", "Novita", 1),
        (GEMMA, "Novita", OFF_PIN_PROVIDER, 2),
        (GPT_OSS, "Groq", "Groq", 1),
    ]
)
OFF_PIN_ROWS = 2


def build_rows(kinds):
    """One stage 2b row per SERVED_ROWS entry, each a request task of its own in the anchor."""
    return [
        MeasuredRow(
            task=f"guru-llm-{index:03d}",
            kind=kinds.request,
            cell=ANCHOR_LABEL,
            is_repeat=False,
            model=model,
            served_model=model,
            provider=provider,
            call=f"{model} guru-llm-{index:03d}",
            shared_with=(),
            content="not json",
            finish_reason="stop",
            usage=STANDING_USAGE,
            from_cache=False,
            sent_at=None,
            duration_seconds=None,
            attempts=1,
        )
        for index, (model, provider) in enumerate(SERVED_ROWS)
    ]


def write_rows(directory, rows):
    """The rows in directory's measured_rows.jsonl, one JSON object per line."""
    lines = [row.model_dump_json() for row in rows]
    (directory / ROWS).write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


@pytest.fixture
def recorded(tmp_path, toy_repo, provider_stub, refuse_off_loopback, monkeypatch):
    """A recorded run's setting: REPO at the clean toy repository, KEYS at a temporary file holding FAKE_KEY, OpenRouter
    at the stub, no key in the environment and Hugging Face offline; its Options write into the empty results/
    directory inside the toy repository."""
    directory = toy_repo.path / "results"
    directory.mkdir()
    keys = tmp_path / "keys" / "keys.env"
    keys.parent.mkdir()
    keys.write_text(f"{KEY_NAME}={FAKE_KEY}\n", encoding="utf-8")
    monkeypatch.setattr("p2_assembly.recorded_run.REPO", toy_repo.path)
    monkeypatch.setattr("p2_assembly.recorded_run.KEYS", keys)
    monkeypatch.setitem(DEFAULT_URLS, "openrouter", provider_stub.base_url)
    monkeypatch.delenv(KEY_NAME, raising=False)
    for name in HUB_OFFLINE:
        monkeypatch.setenv(name, "1")
    return SimpleNamespace(stub=provider_stub, directory=directory, options=Options(directory=directory))


@pytest.fixture
def end_recorded_run(recorded):
    """Start the recorded run with an opening balance of USD 4.25, then, once the rows given are written in its
    directory, end it stopped with a closing balance of USD 4.00; the manifest end_run returns."""

    def end(rows=()):
        recorded.stub.answer_credits(TOTAL_CREDITS, OPENING_USAGE)
        recorded.stub.answer_credits_always(TOTAL_CREDITS, CLOSING_USAGE)
        run, is_checked = start(recorded.options, lambda _line: None)
        if rows:
            write_rows(recorded.directory, rows)
        return end_run(run, "stopped", STOP_STAGE, STOP_REASON, is_checked)

    return end


@pytest.fixture
def end_unread_run(recorded):
    """Start the recorded run with an opening balance of USD 4.25 and end it stopped with no answer to the closing
    credits request: once the one scripted answer is used, the stub answers 404 with an error body, a status
    requirement 53 does not retry. The manifest end_run returns."""
    recorded.stub.answer_credits(TOTAL_CREDITS, OPENING_USAGE)
    run, is_checked = start(recorded.options, lambda _line: None)
    return end_run(run, "stopped", STOP_STAGE, STOP_REASON, is_checked)


@pytest.fixture
def resume_recorded(recorded, toy_repo):
    """Start the recorded run over its directory holding the state of a run begun at the toy repository's HEAD with the
    preflight and stage 2a finished, recorded as a rehearsal's or a recorded run's as given, at a balance of USD 10;
    what start returns."""

    def resume(is_rehearsal):
        state = State(
            commit=toy_repo.head(),
            balance_before=TOTAL_CREDITS,
            finished=FINISHED_THROUGH_2A,
            is_rehearsal=is_rehearsal,
        )
        (recorded.directory / STATE).write_text(state.model_dump_json(), encoding="utf-8")
        recorded.stub.answer_credits_always(TOTAL_CREDITS, 0.0)
        return start(recorded.options, lambda _line: None)

    return resume


@pytest.mark.parametrize("usage", REFUSED_BALANCES)
def test_recorded_run_refuses_a_balance_under_usd_4(usage, recorded):
    recorded.stub.answer_credits_always(TOTAL_CREDITS, usage)
    with pytest.raises(RunRefused):
        start(recorded.options, lambda _line: None)


def test_recorded_run_refused_for_its_balance_records_no_run_state(recorded):
    recorded.stub.answer_credits_always(TOTAL_CREDITS, 7.01)
    with pytest.raises(RunRefused):
        start(recorded.options, lambda _line: None)
    assert read_state(recorded.directory) is None


@pytest.mark.parametrize(("usage", "balance"), ACCEPTED_BALANCES)
def test_recorded_run_starts_at_a_balance_of_usd_4_or_more_and_records_it(usage, balance, recorded):
    recorded.stub.answer_credits_always(TOTAL_CREDITS, usage)
    run, _ = start(recorded.options, lambda _line: None)
    assert run.state.balance_before == pytest.approx(balance)


def test_recorded_run_puts_the_key_into_no_environment_variable(recorded):
    recorded.stub.answer_credits_always(TOTAL_CREDITS, CLOSING_USAGE)
    start(recorded.options, lambda _line: None)
    holding = sorted(name for name, value in os.environ.items() if name == KEY_NAME or FAKE_KEY in value)
    assert holding == []


def test_recorded_run_prints_and_logs_no_line_holding_the_key(recorded, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    recorded.stub.answer_credits_always(TOTAL_CREDITS, CLOSING_USAGE)
    report = []
    start(recorded.options, report.append)
    out, err = capsys.readouterr()
    assert FAKE_KEY not in "\n".join([*report, out, err, *caplog.messages])


def test_recorded_run_writes_the_key_into_no_file_of_its_directory(recorded, end_recorded_run):
    end_recorded_run()
    files = [path for path in recorded.directory.rglob("*") if path.is_file()]
    assert [path.name for path in files if FAKE_KEY.encode() in path.read_bytes()] == []


def test_recorded_run_manifest_says_the_tree_was_clean_and_reachable(end_recorded_run):
    manifest = end_recorded_run()
    assert (manifest.was_clean, manifest.is_reachable) == (True, True)


def test_recorded_run_manifest_names_development_as_the_integration_branch(end_recorded_run):
    assert end_recorded_run().integration_branch == "development"


def test_recorded_run_manifest_records_the_balance_before_and_after_the_run(end_recorded_run):
    manifest = end_recorded_run()
    assert (manifest.credit_before, manifest.credit_after) == pytest.approx((4.25, 4.0))


def test_recorded_run_manifest_records_the_gap_between_the_balance_spent_and_the_logged_cost(end_recorded_run):
    assert end_recorded_run().balance_gap_usd in (pytest.approx(0.25), pytest.approx(-0.25))


def test_recorded_run_closing_balance_read_is_not_estimated(end_recorded_run):
    assert end_recorded_run().balance_after_estimated is False


def test_recorded_run_closing_balance_left_unread_is_the_opening_one_estimated(end_unread_run):
    assert (end_unread_run.credit_after, end_unread_run.balance_after_estimated) == (pytest.approx(4.25), True)


def test_recorded_run_closing_balance_left_unread_records_no_read(end_unread_run):
    read = (end_unread_run.balance_read_at, end_unread_run.has_settled, end_unread_run.balance_gap_usd)
    assert read == (None, False, None)


def test_recorded_run_manifest_counts_the_stage_2b_rows_served_off_their_pin(end_recorded_run, read_row_kinds):
    assert end_recorded_run(build_rows(read_row_kinds)).mismatched_rows == OFF_PIN_ROWS


def test_recorded_run_resumes_its_own_records_from_the_stages_they_finished(resume_recorded):
    run, _ = resume_recorded(is_rehearsal=False)
    assert tuple(run.state.finished) == FINISHED_THROUGH_2A


def test_recorded_run_refuses_to_resume_a_rehearsals_records(resume_recorded):
    with pytest.raises(RunRefused):
        resume_recorded(is_rehearsal=True)


def test_served_counts_the_rows_off_their_pin_apart_from_those_on_it(tmp_path, read_row_kinds):
    write_rows(tmp_path, build_rows(read_row_kinds))
    served = count_served(tmp_path)
    assert sorted((each.model, each.pinned_provider, each.provider, each.rows) for each in served) == SERVED_COUNTS
