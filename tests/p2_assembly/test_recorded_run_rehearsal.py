"""The recorded P2 run's one command, end to end, in rehearsal mode against a loopback stub (.spec/p2-assembly-card.md,
Technical constraints, requirements 36 to 40, Data flow Stage 2b, Verification, Addendum requirements 45, 56, 63, 64;
ticket #79 criteria 3, 4, 5, 7, 8 and 9).

`python -m p2_assembly.recorded_run --rehearse BASE_URL --scratch SCRATCH --documents ...` runs the approved card on the
committed plan (the full task set) against the OpenAI-compatible stub at BASE_URL, with stage 2a limited to the named
documents, writing everything into SCRATCH. It runs the stages in the spec's order: preflight, stage 2a, dry run, bridge
check, stage 2b, decision rule with the convergence cell, verdict. Each stage writes its results when it ends. A rehearsal
reads no key, sends nothing off the machine and logs spend of USD 0; it writes the cost log, manifest.json and VERDICT.md
into SCRATCH. `--stop-after-2a` ends the run after the preflight and stage 2a; the same command without it continues from
the first unfinished stage, repeats no finished stage and re-sends no cached call. A stop the spec leaves to the user
writes the manifest with status stopped, chooses no default and exits non-zero.

The stub is the shared provider stub (tests/conftest.py) standing in for OpenRouter: every pinned model answered by its
pinned provider (tests/p2_assembly/gate_stub.py) at no cost with "not json", gpt-oss-20b answering phase 0's bridge tasks
with valid replies for 33 of the 40 (phase 0's own first sample, tests/p2_assembly/test_bridge_check.py), each pinned
endpoint listed at no cost, and a standing balance of USD 10. Python is called in-process through main, so the shared
connection guard (refuse_connections) sees every connection the run opens and notes any off this machine's loopback.
recorded_run.KEYS points at a file that does not exist, so a rehearsal that read the key could not complete; the real key
file is never read (run override 2). Hugging Face is held offline for each run; the tokenizers load from the populated
cache, as the stage 2a tests need.

What runs: one rehearsal ended after stage 2a (the base), then copies of its scratch directory resumed under different
stub answers: once to completion, and once into each of four stops left to the user (the bridge check beyond 3 points,
the dry run refused, the dry run resolved to another provider, the dry run's projection over USD 3.00). The completed directory is copied
again for a rerun of the same command and for the verify option, and once more for the verify option over a decision
record whose second configuration was altered to one the rerun does not name. A copy keeps every file's modification time, so a stage
whose files keep their times was not run again. Each run is built once for the session across the xdist workers
(tests/build_once.py). Which files a stage writes is read from the names the modules declare (preflight.PREFLIGHT,
operation_rows.OPERATION_ROWS, gates.DRY_RUN and gates.BRIDGE_CHECK, stage_2b.ROWS, recorded_run.DECISION, VERDICT.md),
found anywhere under the scratch directory: the order the stages ended in is the order of their files' latest writes.
"""

import contextlib
import csv
import io
import ipaddress
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from build_once import build_once
from gate_stub import GEMMA, GPT_OSS, REPLY_PROVIDER, answer_every_pinned_model, list_pinned_endpoints
from stage_stub import NOT_FOUND_BODY

from jsonrag_eval.runs import RunRefused
from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN
from p2_assembly.operation_rows import OPERATION_ROWS
from p2_assembly.preflight import PREFLIGHT
from p2_assembly.recorded_run import (
    CEILING,
    COSTS,
    DECISION,
    PLAN,
    RESULTS,
    Manifest,
    Stopped,
    main,
    read_state,
    verify,
)
from p2_assembly.stage_2b import ROWS, read_rows
from p2_assembly.stage_2b import RunRefused as StageRunRefused

pytestmark = pytest.mark.slow  # every run here renders and sends the committed plan's full task set

CHECKOUT = Path(__file__).resolve().parents[2]
SMALL_W_GURU = "sheetlabs.com__vedic-society__1.2__swagger.yaml"
MANIFEST_FILE = "manifest.json"
VERDICT = "VERDICT.md"
BALANCE = 10.0
BRIDGE_VALID = 33
HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
ANOTHER_PROVIDER = "Together"

# Each stage's results, in the spec's order of the stages.
STAGE_FILES = (PREFLIGHT, OPERATION_ROWS, DRY_RUN, BRIDGE_CHECK, ROWS, DECISION, VERDICT)
# What the preflight and stage 2a write: a resumed run that does not repeat them leaves these as they were.
EARLY_STAGE_FILES = (PREFLIGHT, CEILING, OPERATION_ROWS)
PINNED_PAIRS = sorted(REPLY_PROVIDER.items())
SERVED_BY_PINS = sorted((model, provider, provider) for model, provider in REPLY_PROVIDER.items())


def answer_as_pinned(stub, bridge):
    """Every pinned model answered by its pinned provider at no cost, gpt-oss-20b with the bridge replies given by user
    turn; each pinned endpoint listed at no cost; a standing balance of USD 10."""
    answer_every_pinned_model(stub)
    stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=bridge)
    list_pinned_endpoints(stub, 0.0, 0.0)
    stub.answer_credits_always(BALANCE, 0.0)


def answer_every_bridge_task_invalid(stub, bridge):
    """As answer_as_pinned, with no valid bridge reply: 0 of 40 valid, 33 points from phase 0's first sample."""
    answer_as_pinned(stub, {})


def answer_gemma_from_another_provider(stub, bridge):
    """As answer_as_pinned, with Gemma's replies reporting a provider other than its pin."""
    answer_as_pinned(stub, bridge)
    stub.answer_model(GEMMA, provider=ANOTHER_PROVIDER)


def refuse_gemma(stub, bridge):
    """As answer_as_pinned, with every Gemma request refused 404, a status that fails the call at once (Addendum 2
    requirement 53)."""
    answer_as_pinned(stub, bridge)
    stub.refuse_model(GEMMA, 404, NOT_FOUND_BODY)


def list_prices_over_the_cap(stub, bridge):
    """As answer_as_pinned, with each pinned endpoint listed at USD 0.001 per input and output token, so the dry run's
    projection over the run's thousands of calls is far above USD 3.00."""
    answer_as_pinned(stub, bridge)
    list_pinned_endpoints(stub, 0.001, 0.001)


STOP_ARRANGEMENTS = {
    "bridge-check-beyond-3-points": answer_every_bridge_task_invalid,
    "dry-run-refused": refuse_gemma,
    "dry-run-resolved-to-another-provider": answer_gemma_from_another_provider,
    "dry-run-projection-over-the-cap": list_prices_over_the_cap,
}

# The stage files a run stopped this way has written: the stages before the stop and the one that stopped, no later one,
# so no measured row and no decision.
STOP_WRITTEN = {
    "bridge-check-beyond-3-points": [PREFLIGHT, OPERATION_ROWS, DRY_RUN, BRIDGE_CHECK],
    "dry-run-refused": [PREFLIGHT, OPERATION_ROWS, DRY_RUN],
    "dry-run-resolved-to-another-provider": [PREFLIGHT, OPERATION_ROWS, DRY_RUN],
    "dry-run-projection-over-the-cap": [PREFLIGHT, OPERATION_ROWS, DRY_RUN],
}

# The stage each stop records: the dry run's refusal, its other provider and its projection over USD 3.00 stop the dry
# run (requirement 38: "If the dry run projects more than USD 3.00"); validity beyond 3 points stops the bridge check.
STOP_STAGE = {
    "bridge-check-beyond-3-points": "bridge check",
    "dry-run-refused": "dry run",
    "dry-run-resolved-to-another-provider": "dry run",
    "dry-run-projection-over-the-cap": "dry run",
}

# The stages by the names the run records, in the spec's order: preflight, stage 2a, dry run, bridge check, stage 2b,
# decision rule with the convergence cell, verdict.
SPEC_STAGES = ("preflight", "stage 2a", "dry run", "bridge check", "stage 2b", "decision", "verdict")
STAGES_BEFORE_THE_DRY_RUN = ("preflight", "stage 2a")

# A second configuration no rerun of the rehearsal's rule names: its decision records none (second is null).
UNREPRODUCIBLE_SECOND = ["pointers", "minified"]

STOPS = [pytest.param(name, id=name) for name in STOP_ARRANGEMENTS]


def is_loopback_address(address):
    """Whether a socket address names this machine's loopback: 127.0.0.0/8, ::1 or localhost."""
    host = str(address[0]).split("%")[0]
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def exit_status(argv):
    """The status `python -m p2_assembly.recorded_run` would exit with: SystemExit's code (None being 0, any other
    non-integer 1), or 1 for a stop or a refusal raised out of main, as Python exits on an uncaught exception."""
    try:
        main(argv)
    except SystemExit as ended:
        code = ended.code
        return 0 if code is None else code if isinstance(code, int) else 1
    except (Stopped, RunRefused, StageRunRefused):
        return 1
    return 0


def rehearse(directory, stub, refuse_connections, keys, *options):
    """Run the command in rehearsal mode bound for the stub into directory, stage 2a limited to SMALL_W_GURU, with KEYS at
    keys, Hugging Face offline and every connection off the loopback refused; its exit status and the refused addresses."""
    argv = ["--rehearse", stub.base_url, "--scratch", str(directory), "--documents", SMALL_W_GURU, *options]
    with pytest.MonkeyPatch.context() as patch:
        attempts = refuse_connections(patch, allows=is_loopback_address)
        patch.setattr("p2_assembly.recorded_run.KEYS", keys)
        for name in HUB_OFFLINE:
            patch.setenv(name, "1")
        with contextlib.redirect_stdout(io.StringIO()):
            status = exit_status(argv)
    return status, list(attempts)


def with_stub(make_provider_stub, arrange, bridge, work):
    """work(stub) with a provider stub arranged by arrange(stub, bridge), started for the call and stopped after."""
    stub = make_provider_stub()
    arrange(stub, bridge)
    stub.start()
    try:
        return work(stub)
    finally:
        stub.stop()


def find_latest_writes(directory, names):
    """For each name, in the order given, the latest modification time in nanoseconds of any file of that name under
    directory; a name with no such file is left out."""
    found = {}
    for name in names:
        times = [path.stat().st_mtime_ns for path in directory.rglob(name) if path.is_file()]
        found.update({name: max(times)} if times else {})
    return found


def snapshot_files(root):
    """Every file under root, by relative path, with its modification time in nanoseconds; empty when root is absent."""
    files = sorted(root.rglob("*")) if root.is_dir() else []
    return {str(path.relative_to(root)): path.stat().st_mtime_ns for path in files if path.is_file()}


def read_cost_rows(path):
    """The rows of the cost log at path, a tab-separated file with model, provider and cost_usd columns."""
    with path.open(newline="", encoding="utf-8") as log:
        return list(csv.DictReader(log, delimiter="\t"))


def read_text(path):
    """The file's text, or None when there is no such file."""
    return path.read_text(encoding="utf-8") if path.is_file() else None


def count_chat_requests(stub):
    return len(stub.read_chat_requests())


def copy_scratch(tmp_path_factory, source, label):
    """A copy of a scratch directory, every file keeping its modification time."""
    target = tmp_path_factory.mktemp(label) / "scratch"
    shutil.copytree(source, target)
    return target


def build_base(tmp_path_factory, make_provider_stub, refuse_connections, bridge):
    root = tmp_path_factory.mktemp("rehearsal-base")
    directory = root / "scratch"
    directory.mkdir()
    keys = root / "keys.env"
    results_before = snapshot_files(RESULTS)

    def work(stub):
        status, attempts = rehearse(directory, stub, refuse_connections, keys, "--stop-after-2a")
        return SimpleNamespace(
            directory=directory,
            keys=keys,
            status=status,
            attempts=attempts,
            requests=count_chat_requests(stub),
            written=find_latest_writes(directory, STAGE_FILES),
            early=find_latest_writes(directory, EARLY_STAGE_FILES),
            state=read_state(directory),
            results_before=results_before,
        )

    return with_stub(make_provider_stub, answer_as_pinned, bridge, work)


def build_complete(tmp_path_factory, base, make_provider_stub, refuse_connections, bridge):
    directory = copy_scratch(tmp_path_factory, base.directory, "rehearsal-complete")

    def work(stub):
        status, attempts = rehearse(directory, stub, refuse_connections, base.keys)
        costs = read_cost_rows(directory / COSTS) if (directory / COSTS).is_file() else []
        rows = [row for path in directory.rglob(ROWS) if path.is_file() for row in read_rows(path.parent)]
        return SimpleNamespace(
            directory=directory,
            status=status,
            attempts=attempts,
            requests=count_chat_requests(stub),
            written=find_latest_writes(directory, STAGE_FILES),
            early=find_latest_writes(directory, EARLY_STAGE_FILES),
            manifest=read_text(directory / MANIFEST_FILE),
            cost_pairs=Counter((row["model"], row["provider"]) for row in costs),
            cost_total=sum(float(row["cost_usd"]) for row in costs),
            cost_logs=len([path for path in directory.rglob(COSTS) if path.is_file()]),
            outputs=sorted(name for name in (COSTS, MANIFEST_FILE, VERDICT) if (directory / name).is_file()),
            served_rows=Counter((row.model, row.provider) for row in rows),
            results_after=snapshot_files(RESULTS),
            state=read_state(directory),
        )

    return with_stub(make_provider_stub, answer_as_pinned, bridge, work)


def build_rerun(tmp_path_factory, complete, make_provider_stub, refuse_connections, bridge, keys):
    directory = copy_scratch(tmp_path_factory, complete.directory, "rehearsal-rerun")

    def work(stub):
        status, attempts = rehearse(directory, stub, refuse_connections, keys)
        return SimpleNamespace(
            status=status,
            attempts=attempts,
            requests=count_chat_requests(stub),
            written=find_latest_writes(directory, STAGE_FILES),
        )

    return with_stub(make_provider_stub, answer_as_pinned, bridge, work)


def build_verified(tmp_path_factory, complete):
    directory = copy_scratch(tmp_path_factory, complete.directory, "rehearsal-verify")
    report = []
    with contextlib.redirect_stdout(io.StringIO()):
        reproduced = verify(directory, PLAN, report.append)
    return SimpleNamespace(reproduced=reproduced, report=report)


def build_unreproduced(tmp_path_factory, complete):
    """verify over a copy of the completed scratch directory whose recorded decision names UNREPRODUCIBLE_SECOND as its
    second configuration."""
    directory = copy_scratch(tmp_path_factory, complete.directory, "rehearsal-verify-altered")
    decision = json.loads((directory / DECISION).read_text(encoding="utf-8"))
    (directory / DECISION).write_text(json.dumps({**decision, "second": UNREPRODUCIBLE_SECOND}), encoding="utf-8")
    report = []
    with contextlib.redirect_stdout(io.StringIO()):
        reproduced = verify(directory, PLAN, report.append)
    return SimpleNamespace(reproduced=reproduced, report=report)


def build_stop(tmp_path_factory, base, make_provider_stub, refuse_connections, bridge, name):
    directory = copy_scratch(tmp_path_factory, base.directory, "rehearsal-stop")

    def work(stub):
        status, attempts = rehearse(directory, stub, refuse_connections, base.keys)
        costs = read_cost_rows(directory / COSTS) if (directory / COSTS).is_file() else []
        return SimpleNamespace(
            name=name,
            status=status,
            attempts=attempts,
            written=find_latest_writes(directory, STAGE_FILES),
            manifest=read_text(directory / MANIFEST_FILE),
            cost_pairs=sorted({(row["model"], row["provider"]) for row in costs}),
        )

    return with_stub(make_provider_stub, STOP_ARRANGEMENTS[name], bridge, work)


@pytest.fixture(scope="module")
def bridge_replies(build_bridge_contents):
    """Valid replies for the first 33 of phase 0's 40 bridge tasks, by user turn."""
    return build_bridge_contents(BRIDGE_VALID)


@pytest.fixture(scope="module")
def rehearsal_base(tmp_path_factory, make_provider_stub, refuse_connections, bridge_replies):
    """A rehearsal run with --stop-after-2a into a fresh scratch directory."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-base",
        lambda: build_base(tmp_path_factory, make_provider_stub, refuse_connections, bridge_replies),
    )


@pytest.fixture(scope="module")
def complete_rehearsal(tmp_path_factory, rehearsal_base, make_provider_stub, refuse_connections, bridge_replies):
    """The base's scratch directory, copied, resumed by the same command without --stop-after-2a."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-complete",
        lambda: build_complete(tmp_path_factory, rehearsal_base, make_provider_stub, refuse_connections, bridge_replies),
    )


@pytest.fixture(scope="module")
def rerun_rehearsal(
    tmp_path_factory, complete_rehearsal, rehearsal_base, make_provider_stub, refuse_connections, bridge_replies
):
    """The completed scratch directory, copied, run again by the same command against a fresh stub."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-rerun",
        lambda: build_rerun(
            tmp_path_factory,
            complete_rehearsal,
            make_provider_stub,
            refuse_connections,
            bridge_replies,
            rehearsal_base.keys,
        ),
    )


@pytest.fixture(scope="module")
def verified_rehearsal(tmp_path_factory, complete_rehearsal):
    """verify over a copy of the completed scratch directory and the committed plan: its result and its report."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-verify",
        lambda: build_verified(tmp_path_factory, complete_rehearsal),
    )


@pytest.fixture(scope="module")
def unreproduced_rehearsal(tmp_path_factory, complete_rehearsal):
    """verify over a copy of the completed scratch directory with one recorded outcome altered: its result."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-verify-altered",
        lambda: build_unreproduced(tmp_path_factory, complete_rehearsal),
    )


@pytest.fixture(scope="module", params=STOPS)
def stopped_rehearsal(request, tmp_path_factory, rehearsal_base, make_provider_stub, refuse_connections, bridge_replies):
    """The base's scratch directory, copied, resumed against a stub arranged for one stop left to the user."""
    name = request.param
    return build_once(
        tmp_path_factory,
        f"p2-recorded-run-rehearsal-stop-{name}",
        lambda: build_stop(tmp_path_factory, rehearsal_base, make_provider_stub, refuse_connections, bridge_replies, name),
    )


def parse_manifest(text):
    return Manifest.model_validate_json(text)


def read_head():
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=CHECKOUT, capture_output=True, text=True, check=True
    ).stdout.strip()


# Ended after stage 2a (criterion 4).


def test_run_ended_after_stage_2a_sends_no_call(rehearsal_base):
    assert rehearsal_base.requests == 0


def test_run_ended_after_stage_2a_writes_the_preflight_and_stage_2a_results_and_no_later_stages(rehearsal_base):
    assert sorted(rehearsal_base.written) == sorted([PREFLIGHT, OPERATION_ROWS])


def test_preflight_writes_stage_2a_ceiling_record_before_stage_2a(rehearsal_base):
    assert CEILING in rehearsal_base.early


def test_run_ended_after_stage_2a_records_two_finished_stages(rehearsal_base):
    assert len(rehearsal_base.state.finished) == 2


def test_run_ended_after_stage_2a_records_the_preflight_and_stage_2a_as_finished(rehearsal_base):
    assert tuple(rehearsal_base.state.finished) == STAGES_BEFORE_THE_DRY_RUN


def test_run_resumed_after_stage_2a_repeats_neither_the_preflight_nor_stage_2a(rehearsal_base, complete_rehearsal):
    assert complete_rehearsal.early == rehearsal_base.early


# The rehearsal run to its end (criteria 3, 7 and 9).


def test_rehearsal_resumed_without_the_option_exits_0(complete_rehearsal):
    assert complete_rehearsal.status == 0


def test_rehearsal_without_a_key_file_ends_complete(complete_rehearsal):
    assert parse_manifest(complete_rehearsal.manifest).status == "complete"


def test_rehearsal_logs_spend_of_usd_0(complete_rehearsal):
    assert complete_rehearsal.cost_total == pytest.approx(0.0)


def test_rehearsal_opens_no_connection_off_the_machine(rehearsal_base, complete_rehearsal):
    assert [*rehearsal_base.attempts, *complete_rehearsal.attempts] == []


def test_rehearsal_writes_the_cost_log_manifest_and_verdict_into_the_scratch_directory(complete_rehearsal):
    assert complete_rehearsal.outputs == sorted([COSTS, MANIFEST_FILE, VERDICT])


def test_rehearsal_writes_nothing_under_the_recorded_results_directory(rehearsal_base, complete_rehearsal):
    assert complete_rehearsal.results_after == rehearsal_base.results_before


def test_stages_end_in_the_spec_order(complete_rehearsal):
    written = complete_rehearsal.written
    assert sorted(written, key=written.get) == list(STAGE_FILES)


def test_complete_run_records_every_stage_finished_in_the_spec_order(complete_rehearsal):
    assert tuple(complete_rehearsal.state.finished) == SPEC_STAGES


def test_every_paid_call_is_logged_once_in_the_cost_log(complete_rehearsal):
    assert sum(complete_rehearsal.cost_pairs.values()) == complete_rehearsal.requests


def test_every_cost_log_row_names_the_model_and_provider_that_served_it(complete_rehearsal):
    assert sorted(complete_rehearsal.cost_pairs) == PINNED_PAIRS


def test_run_keeps_one_cost_log(complete_rehearsal):
    assert complete_rehearsal.cost_logs == 1


def test_manifest_names_the_usd_3_hard_cap(complete_rehearsal):
    assert parse_manifest(complete_rehearsal.manifest).cap_usd == pytest.approx(3.0)


def test_manifest_names_the_commit_the_run_ran_at(complete_rehearsal):
    assert parse_manifest(complete_rehearsal.manifest).commit == read_head()


def test_manifest_records_the_logged_cost(complete_rehearsal):
    assert parse_manifest(complete_rehearsal.manifest).cost_usd == pytest.approx(0.0)


def test_manifest_records_the_balance_before_and_after_the_run(complete_rehearsal):
    manifest = parse_manifest(complete_rehearsal.manifest)
    assert (manifest.balance_before, manifest.balance_after) == pytest.approx((BALANCE, BALANCE))


def test_manifest_records_no_gap_between_the_balance_and_the_logged_cost(complete_rehearsal):
    assert parse_manifest(complete_rehearsal.manifest).balance_gap_usd == pytest.approx(0.0)


def test_manifest_names_the_pinned_provider_that_served_each_model(complete_rehearsal):
    served = parse_manifest(complete_rehearsal.manifest).served
    assert sorted((each.model, each.pinned_provider, each.provider) for each in served) == SERVED_BY_PINS


def test_manifest_counts_the_stage_2b_rows_each_provider_served(complete_rehearsal):
    served = parse_manifest(complete_rehearsal.manifest).served
    assert {(each.model, each.provider): each.rows for each in served} == dict(complete_rehearsal.served_rows)


def test_every_stage_2b_row_names_its_pinned_model_and_provider(complete_rehearsal):
    assert sorted(complete_rehearsal.served_rows) == PINNED_PAIRS


def test_manifest_counts_no_row_served_off_its_pin(complete_rehearsal):
    assert parse_manifest(complete_rehearsal.manifest).mismatched_rows == 0


# The same command over a finished run (criterion 4).


def test_rerun_of_a_complete_run_sends_no_call(rerun_rehearsal):
    assert rerun_rehearsal.requests == 0


def test_rerun_of_a_complete_run_repeats_no_stage(rerun_rehearsal, complete_rehearsal):
    assert rerun_rehearsal.written == complete_rehearsal.written


# The verify option (criterion 8).


def test_verify_reproduces_every_recorded_outcome_of_an_untouched_run(verified_rehearsal):
    assert verified_rehearsal.reproduced is True


def test_verify_reports_a_recorded_second_configuration_the_rerun_does_not_reproduce(unreproduced_rehearsal):
    assert unreproduced_rehearsal.reproduced is False


# Stops left to the user (criterion 5).


def test_stop_left_to_the_user_writes_the_manifest_with_status_stopped(stopped_rehearsal):
    assert parse_manifest(stopped_rehearsal.manifest).status == "stopped"


def test_stop_left_to_the_user_exits_non_zero(stopped_rehearsal):
    assert stopped_rehearsal.status != 0


def test_stop_left_to_the_user_records_a_reason(stopped_rehearsal):
    assert parse_manifest(stopped_rehearsal.manifest).reason != ""


def test_stop_left_to_the_user_records_the_stage_that_stopped(stopped_rehearsal):
    assert parse_manifest(stopped_rehearsal.manifest).stage == STOP_STAGE[stopped_rehearsal.name]


def test_stop_left_to_the_user_keeps_what_ran_and_runs_no_later_stage(stopped_rehearsal):
    assert sorted(stopped_rehearsal.written) == sorted(STOP_WRITTEN[stopped_rehearsal.name])


def test_stop_left_to_the_user_sends_nothing_off_the_machine(stopped_rehearsal):
    assert stopped_rehearsal.attempts == []


@pytest.mark.parametrize("stopped_rehearsal", ["dry-run-resolved-to-another-provider"], indirect=True)
def test_dry_run_reply_from_another_provider_is_logged_under_that_provider(stopped_rehearsal):
    assert (GEMMA, ANOTHER_PROVIDER) in stopped_rehearsal.cost_pairs
