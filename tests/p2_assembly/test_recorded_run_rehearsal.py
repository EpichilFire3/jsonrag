"""The recorded P2 run's one command, end to end, in rehearsal mode against a loopback stub (.spec/p2-assembly-card.md,
Technical constraints, requirements 36 to 40, Data flow Stage 2b, Verification, Addendum requirements 45, 56, 63, 64;
ticket #79 criteria 3, 4, 5, 7, 8 and 9).

`python -m p2_assembly.recorded_run --rehearse BASE_URL --scratch SCRATCH --documents ...` runs the approved card on the
plan against the OpenAI-compatible stub at BASE_URL, with stage 2a limited to the named documents, writing everything into
SCRATCH. It runs the stages in the spec's order: preflight, stage 2a, dry run, bridge check, stage 2b, decision rule with
the convergence cell, verdict. Each stage writes its results when it ends. A rehearsal reads no key, sends nothing off the
machine and logs spend of USD 0; it writes the cost log, manifest.json and VERDICT.md into SCRATCH. `--stop-after-2a` ends
the run after the preflight and stage 2a; the same command without it continues from the first unfinished stage, repeats no
finished stage and re-sends no cached call. A stop the spec leaves to the user writes the manifest with status stopped,
chooses no default and exits non-zero, and the same command over a stopped run does not go on by itself: the user decides.
A pause is the same with status partial (run state paused) and the same command resumes it.

The plan is the hand plan of tests/p2_assembly/conftest.py (three request and three factual tasks on the pets document) and
the corpus the pets corpus, so the whole run costs seconds; phase 0's own harness reads that corpus, its one task the pets
query, and the check that phase 0's 40 prompts count as recorded is skipped (cheap_preflight, which also counts tokens as
the harness's model_counter does and embeds with the hash embedder). What the real plan's full task set sends, and what
the committed results record, are the recorded run's. The stub is the shared provider stub standing in for OpenRouter:
every pinned model answered by its pinned provider (tests/p2_assembly/gate_stub.py) at no cost with "not json", gpt-oss-20b
answering the bridge task with a valid reply, each pinned endpoint listed at no cost, and a standing balance of USD 10.
Python is called in-process through main, so the shared connection guard (refuse_off_loopback_with) sees every connection
the run opens and notes any off this machine's loopback. recorded_run.KEYS points at a file that does not exist, so a
rehearsal that read the key could not complete.

What runs: one rehearsal ended after stage 2a (the base), a copy of its scratch directory resumed to completion, and copies
of the completed one run again (nothing left to send), verified, and verified with the recorded decision altered. A copy of
the base is run into each of three stops left to the user (the dry run refused, the bridge check beyond 3 points) and a
pause (Gemma's pinned provider down, so each Gemma call uses all 8 attempts; jsonrag.remote's time.sleep is replaced for
that run, so the backoff is not waited), and each stopped or paused directory is run again under the stub of a run with no
stop. A copy keeps every file's modification time, so a stage whose files keep their times was not run again.

Stage 2b's own records are read from copies of the completed directory as a crash during stage 2b leaves it: the run's
state (recorded_run.STATE, written as the State it reads back) rewound to the bridge check, and stage 2b's rows, status and
every later stage's results not yet written, or its status written back as stopped or as running with a ceiling of 0 minutes
(a stage that resumes, records its own stop before its first call and returns), or Gemma's provider down so the stage
pauses. A run started with --reuse-stage-2a goes on from the dry run over a copy of the base with its run state removed.
Also run from copies of the base or the completed run: a rehearsal over the records of a recorded run (refused), the dry run answered by
another provider than Gemma's pin (logged under that provider), stage 2a with its ceiling spent (a stop), a stopped
run's manifest put back as it stood when the closing balance was asked for (the rerun is refused), a completed run
left as a crash during stage 2b leaves it and resumed under the stub that answered it (no cached call is sent again),
and the closing balance read USD 0.50 under the opening one.
"""

import contextlib
import csv
import dataclasses
import hashlib
import io
import json
import shutil
from collections import Counter
from dataclasses import asdict
from types import SimpleNamespace

import pytest
from gate_stub import GEMMA, GPT_OSS, REPLY_PROVIDER, answer_every_pinned_model, list_pinned_endpoints
from stage_stub import NOT_FOUND_BODY, TRANSIENT_BODY

from jsonrag import remote
from jsonrag_eval.runs import RunRefused
from p2_assembly.ceiling import read_ceiling, write_record
from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN
from p2_assembly.operation_rows import OPERATION_ROWS
from p2_assembly.preflight import PREFLIGHT
from p2_assembly.recorded_run import (
    CEILING,
    COSTS,
    DECISION,
    RESULTS,
    STAGE_2A,
    STATE,
    Stopped,
    main,
    read_state,
    verify,
)
from p2_assembly.stage_2b import CACHE, ROWS, SIX_CELL_STAGE, STATUS, read_rows, read_status
from p2_assembly.stage_2b import RunRefused as StageRunRefused

SMALL_W_GURU = "guru-pets.json"
MANIFEST_FILE = "manifest.json"
VERDICT = "VERDICT.md"
BALANCE = 10.0
HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
ANOTHER_PROVIDER = "Together"
CLOSING_USAGE = 0.5
STAGE_FILES = (PREFLIGHT, OPERATION_ROWS, DRY_RUN, BRIDGE_CHECK, ROWS, DECISION, VERDICT)
EARLY_STAGE_FILES = (PREFLIGHT, CEILING, OPERATION_ROWS)
AFTER_2A_FILES = (DRY_RUN, BRIDGE_CHECK, ROWS, DECISION, VERDICT)
# The results of every stage that ended before a crash during stage 2b: a resumed run leaves these as they were.
FINISHED_FILES = (PREFLIGHT, CEILING, OPERATION_ROWS, DRY_RUN, BRIDGE_CHECK)
PINNED_PAIRS = sorted(REPLY_PROVIDER.items())
SERVED_BY_PINS = sorted((model, provider, provider) for model, provider in REPLY_PROVIDER.items())
THROUGH_2A = ("preflight", "stage 2a")
EVERY_STAGE = ("preflight", "stage 2a", "dry run", "bridge check", "stage 2b", "decision", "verdict")


def answer_as_pinned(stub, bridge):
    """Every pinned model answered by its pinned provider at no cost, gpt-oss-20b with the bridge reply given by user
    turn; each pinned endpoint listed at no cost; a standing balance of USD 10."""
    answer_every_pinned_model(stub)
    stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=bridge)
    list_pinned_endpoints(stub, 0.0, 0.0)
    stub.answer_credits_always(BALANCE, 0.0)


def answer_no_credits(stub, bridge):
    """As answer_as_pinned, with no credits answer at all."""
    answer_every_pinned_model(stub)
    stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=bridge)
    list_pinned_endpoints(stub, 0.0, 0.0)


def answer_no_bridge_task_valid(stub, bridge):
    """As answer_as_pinned, with no valid bridge reply: 0 of 1 valid, 1 from phase 0's first sample."""
    answer_as_pinned(stub, {})


def answer_gemma_off_its_pin(stub, bridge):
    """As answer_as_pinned, with Gemma's replies reporting a provider other than its pin."""
    answer_as_pinned(stub, bridge)
    stub.answer_model(GEMMA, provider=ANOTHER_PROVIDER)


def close_usd_0_50_under(stub, bridge):
    """As answer_as_pinned, with every credits request answered with a balance USD 0.50 under the opening one."""
    answer_as_pinned(stub, bridge)
    stub.answer_credits_always(BALANCE, CLOSING_USAGE)


def refuse_gemma(stub, bridge):
    """As answer_as_pinned, with every Gemma request refused 404, a status that fails the call at once."""
    answer_as_pinned(stub, bridge)
    stub.refuse_model(GEMMA, 404, NOT_FOUND_BODY)


def take_gemma_down(stub, bridge):
    """As answer_as_pinned, with Gemma's pinned provider down: every Gemma request answered 503, a status retried with
    backoff, so each Gemma call uses all 8 attempts and the run pauses (requirement 39)."""
    answer_as_pinned(stub, bridge)
    stub.refuse_model(GEMMA, 503, TRANSIENT_BODY)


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


def rehearse(directory, stub, guard, keys, *options):
    """Run the command in rehearsal mode bound for the stub into directory, stage 2a limited to SMALL_W_GURU, with KEYS at
    keys, Hugging Face offline and the connection guard raised by guard (refuse_off_loopback_with); its exit status, what
    it printed and the refused addresses."""
    argv = ["--rehearse", stub.base_url, "--scratch", str(directory), "--documents", SMALL_W_GURU, *options]
    printed = io.StringIO()
    with pytest.MonkeyPatch.context() as patch:
        attempts = guard(patch)
        patch.setattr("p2_assembly.recorded_run.KEYS", keys)
        for name in HUB_OFFLINE:
            patch.setenv(name, "1")
        with contextlib.redirect_stdout(printed):
            status = exit_status(argv)
    return status, printed.getvalue(), list(attempts)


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


def count_sent_bodies(stub, leaving_out=()):
    """How many times each chat request body reached the stub, by the SHA-256 of the body with its keys sorted; the
    requests for the models left out are not counted."""
    bodies = [body for body in stub.read_chat_requests() if body["model"] not in leaving_out]
    return Counter(hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() for body in bodies)


def note_manifest_reads(stub_class, manifest):
    """A provider stub that, as each credits request reaches it, notes in `manifests` the text of the manifest at manifest
    as it stands on disk then (None when there is none), before answering as stub_class does. The run that asked is
    waiting on the answer, so the file is as the run left it."""

    class ManifestNotingStub(stub_class):
        def __init__(self):
            super().__init__()
            self.manifests = []

        def respond(self, method, path, raw):
            if path.endswith("/credits"):
                self.manifests.append(manifest.read_text(encoding="utf-8") if manifest.is_file() else None)
            return super().respond(method, path, raw)

    return ManifestNotingStub()


def copy_scratch(tmp_path_factory, source, label):
    """A copy of a scratch directory, every file keeping its modification time."""
    target = tmp_path_factory.mktemp(label) / "scratch"
    shutil.copytree(source, target)
    return target


@pytest.fixture(scope="module")
def rehearsal(pets_corpus, hand_plan, cheap_preflight, pets_bridge_replies, tmp_path_factory, make_provider_stub):
    """What a rehearsal needs of the hand inputs: the recorded run reads the plan and the corpus through its own
    constants, the bridge check reads phase 0's first sample of the one task, and a run is bound for a stub."""
    root = tmp_path_factory.mktemp("rehearsal-inputs")
    plan = root / "plan_2b.json"
    plan.write_text(json.dumps(asdict(hand_plan)), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("p2_assembly.recorded_run.PLAN", plan)
        patch.setattr("p2_assembly.recorded_run.CORPUS", pets_corpus)
        patch.setattr("p2_assembly.bridge_check.read_first_sample", lambda: {"guru-0001": True})
        yield SimpleNamespace(plan=plan, keys=root / "keys.env", bridge=pets_bridge_replies)


def run_into(directory, rehearsal, guard, make_provider_stub, arrange=answer_as_pinned, *options):
    """The command over directory under the stub arrange sets up, and what it left: its exit status, what it printed,
    the connections it was refused, the requests the stub received (and the bodies of those for a model that answered),
    the files written, the manifest as it stood when the closing balance was asked for, and the cost log."""
    manifest = directory / MANIFEST_FILE

    def work(stub):
        status, printed, attempts = rehearse(directory, stub, guard, rehearsal.keys, *options)
        costs = read_cost_rows(directory / COSTS) if (directory / COSTS).is_file() else []
        return SimpleNamespace(
            directory=directory,
            status=status,
            printed=printed,
            attempts=attempts,
            requests=len(stub.read_chat_requests()),
            sent=count_sent_bodies(stub),
            answered=count_sent_bodies(stub, leaving_out=(GEMMA,)),
            written=find_latest_writes(directory, STAGE_FILES),
            early=find_latest_writes(directory, EARLY_STAGE_FILES),
            manifest=json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else None,
            manifest_text=manifest.read_text(encoding="utf-8") if manifest.is_file() else None,
            at_closing_read=stub.manifests[-1] if stub.manifests else None,
            state=read_state(directory),
            cost_rows=costs,
            cost_logs=len([path for path in directory.rglob(COSTS) if path.is_file()]),
        )

    return with_stub(lambda: note_manifest_reads(make_provider_stub, manifest), arrange, rehearsal.bridge, work)


@pytest.fixture(scope="module")
def base(tmp_path_factory, rehearsal, make_provider_stub, refuse_off_loopback_with):
    """A rehearsal run with --stop-after-2a into a fresh scratch directory."""
    directory = tmp_path_factory.mktemp("rehearsal-base") / "scratch"
    directory.mkdir()
    results_before = snapshot_files(RESULTS)
    run = run_into(
        directory, rehearsal, refuse_off_loopback_with, make_provider_stub, answer_as_pinned, "--stop-after-2a"
    )
    run.results_unchanged = snapshot_files(RESULTS) == results_before
    return run


@pytest.fixture(scope="module")
def complete(tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with):
    """The same command over a copy of the base, without the option: it continues from the dry run."""
    directory = copy_scratch(tmp_path_factory, base.directory, "rehearsal-complete")
    results_before = snapshot_files(RESULTS)
    run = run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)
    run.results_unchanged = snapshot_files(RESULTS) == results_before
    return run


@pytest.fixture(scope="module")
def rerun(tmp_path_factory, rehearsal, complete, make_provider_stub, refuse_off_loopback_with):
    """The same command over a copy of the completed run, which has nothing left to run."""
    directory = copy_scratch(tmp_path_factory, complete.directory, "rehearsal-rerun")
    return run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)


def stop_from(tmp_path_factory, rehearsal, base, make_provider_stub, guard, arrange, label):
    """The same command over a copy of the base under a stub that arranges a stop, and then again over what it left under
    the stub of a run with no stop."""
    directory = copy_scratch(tmp_path_factory, base.directory, label)
    first = run_into(directory, rehearsal, guard, make_provider_stub, arrange)
    first.again = run_into(directory, rehearsal, guard, make_provider_stub)
    return first


@pytest.fixture(scope="module")
def refused_dry_run(tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with):
    return stop_from(
        tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with, refuse_gemma, "dry"
    )


@pytest.fixture(scope="module")
def failed_bridge_check(tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with):
    return stop_from(
        tmp_path_factory,
        rehearsal,
        base,
        make_provider_stub,
        refuse_off_loopback_with,
        answer_no_bridge_task_valid,
        "bridge",
    )


@pytest.fixture(scope="module")
def paused_run(tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with):
    """The command over a copy of the base while Gemma's pinned provider is down, its backoff not waited, and then again
    over what it left once the provider has recovered."""
    directory = copy_scratch(tmp_path_factory, base.directory, "rehearsal-paused")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(remote.time, "sleep", lambda _seconds: None)
        paused = run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub, take_gemma_down)
    paused.resumed = run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)
    return paused


STOPPED_STATUS = {"state": "stopped", "stage": SIX_CELL_STAGE, "reason": "stage 2b outlasted its measured ceiling"}
# A crash leaves stage 2b with its measured ceiling spent: running, a ceiling of 0 minutes and a minute elapsed.
CEILING_SPENT_STATUS = {
    "state": "running",
    "stage": SIX_CELL_STAGE,
    "reason": "",
    "ceiling_minutes": 0,
    "elapsed_seconds": 60.0,
}
UNWRITTEN_BY_A_CRASH = (ROWS, STATUS, DECISION, VERDICT, MANIFEST_FILE)
STAGES_THROUGH_THE_BRIDGE = ("preflight", "stage 2a", "dry run", "bridge check")


def rewind(tmp_path_factory, source, label, unwritten, finished=STAGES_THROUGH_THE_BRIDGE):
    """A copy of the scratch directory source as a crash leaves it: the run's state rewound to the stages in finished (the
    bridge check by default, a crash during stage 2b), and each file or directory named in unwritten not yet written."""
    directory = copy_scratch(tmp_path_factory, source, label)
    rewound = read_state(directory).model_copy(update={"finished": finished})
    (directory / STATE).write_text(rewound.model_dump_json(), encoding="utf-8")
    for name in unwritten:
        path = directory / name
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
    return directory


def run_after_status(tmp_path_factory, complete, label, unwritten, status_update, rehearsal, make_provider_stub, guard):
    """The command over a rewound copy of the completed run, stage 2b's status written back as the update says."""
    directory = rewind(tmp_path_factory, complete.directory, label, unwritten)
    written = read_status(directory).model_copy(update=status_update)
    (directory / STATUS).write_text(written.model_dump_json(), encoding="utf-8")
    run = run_into(directory, rehearsal, guard, make_provider_stub)
    run.recorded = read_status(directory)
    return run


@pytest.fixture(scope="module")
def stopped_stage_2b(tmp_path_factory, rehearsal, complete, make_provider_stub, refuse_off_loopback_with):
    """A run whose stage 2b recorded a stop in its own status before a crash: the rerun is refused by that stage."""
    return run_after_status(
        tmp_path_factory,
        complete,
        "rehearsal-status-stop",
        (DECISION, VERDICT, MANIFEST_FILE),
        STOPPED_STATUS,
        rehearsal,
        make_provider_stub,
        refuse_off_loopback_with,
    )


@pytest.fixture(scope="module")
def ceiling_spent(tmp_path_factory, rehearsal, complete, make_provider_stub, refuse_off_loopback_with):
    """A run whose stage 2b has spent its ceiling: it resumes, records its own stop before its first call and returns."""
    return run_after_status(
        tmp_path_factory,
        complete,
        "rehearsal-ceiling-spent",
        (ROWS, DECISION, VERDICT, MANIFEST_FILE),
        CEILING_SPENT_STATUS,
        rehearsal,
        make_provider_stub,
        refuse_off_loopback_with,
    )


@pytest.fixture(scope="module")
def paused_stage_2b(tmp_path_factory, rehearsal, complete, make_provider_stub, refuse_off_loopback_with):
    """A crash right after the bridge check, stage 2b's response cache not yet written either, resumed while Gemma's
    pinned provider is down, its backoff not waited, and then again once it has recovered."""
    directory = rewind(tmp_path_factory, complete.directory, "rehearsal-paused-2b", (*UNWRITTEN_BY_A_CRASH, CACHE))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(remote.time, "sleep", lambda _seconds: None)
        paused = run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub, take_gemma_down)
    paused.resumed = run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)
    return paused


@pytest.fixture(scope="module")
def incomplete_scores(tmp_path_factory, rehearsal, complete, make_provider_stub, refuse_off_loopback_with):
    """A crash after stage 2b whose rows lost all but the first: the decision rule is given scores that are not complete."""
    directory = rewind(
        tmp_path_factory,
        complete.directory,
        "rehearsal-incomplete",
        (DECISION, VERDICT, MANIFEST_FILE),
        (*STAGES_THROUGH_THE_BRIDGE, "stage 2b"),
    )
    rows = directory / ROWS
    rows.write_text("".join(rows.read_text(encoding="utf-8").splitlines(keepends=True)[:1]), encoding="utf-8")
    return run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)


@pytest.fixture(scope="module")
def failed_preflight(tmp_path_factory, rehearsal, make_provider_stub, refuse_off_loopback_with):
    """A run whose preflight finds phase 0's prompts no longer count as phase 0 recorded them."""
    directory = tmp_path_factory.mktemp("rehearsal-preflight-fails") / "scratch"
    directory.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            "p2_assembly.preflight.check_input_tokens", lambda phase_0: ["guru-0001: recorded 1 tokens, now 2"]
        )
        return run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)


@pytest.fixture(scope="module")
def stopped_by_the_sixth_cell(tmp_path_factory, rehearsal, make_provider_stub, refuse_off_loopback_with):
    """A run whose plan names another sixth serialisation than the one stage 2a's rows name: stage 2a stops before W-BIG."""
    directory = tmp_path_factory.mktemp("rehearsal-sixth") / "scratch"
    directory.mkdir()
    plan = json.loads(rehearsal.plan.read_text(encoding="utf-8"))
    other = next(name for name in ("ts-like", "yaml", "flat-paths") if name != plan["sixth"])
    changed = directory.parent / "plan_other_sixth.json"
    changed.write_text(json.dumps({**plan, "sixth": other}), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("p2_assembly.recorded_run.PLAN", changed)
        return run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)


@pytest.fixture(scope="module")
def without_a_closing_read(tmp_path_factory, rehearsal, complete, make_provider_stub, refuse_off_loopback_with):
    """A crash after the verdict was written but before the manifest, under a stub that answers no credits request (a
    404, a status that is not retried), so the closing balance cannot be read."""
    directory = rewind(
        tmp_path_factory,
        complete.directory,
        "rehearsal-no-closing-read",
        (MANIFEST_FILE,),
        (*STAGES_THROUGH_THE_BRIDGE, "stage 2b", "decision", "verdict"),
    )

    return run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub, answer_no_credits)


def start_fresh_reusing_2a(tmp_path_factory, base, label, damage=None):
    """A copy of the base with its run state removed, as the directory a stopped run leaves to be reused, damaged as
    damage says when it does."""
    directory = copy_scratch(tmp_path_factory, base.directory, label)
    (directory / STATE).unlink()
    if damage:
        damage(directory)
    return directory


@pytest.fixture(scope="module")
def reused(tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with):
    directory = start_fresh_reusing_2a(tmp_path_factory, base, "rehearsal-reuse")
    run = run_into(
        directory, rehearsal, refuse_off_loopback_with, make_provider_stub, answer_as_pinned, "--reuse-stage-2a"
    )
    run.verdict = (directory / VERDICT).read_text(encoding="utf-8") if (directory / VERDICT).is_file() else ""
    return run


def verify_over(plan, tmp_path_factory, complete, label, alter=None):
    """verify over a copy of the completed scratch directory, its recorded decision, read as a JSON object, written back as
    alter(decision) when alter is given: whether it reproduced, and what it reported."""
    directory = copy_scratch(tmp_path_factory, complete.directory, label)
    if alter:
        decision = json.loads((directory / DECISION).read_text(encoding="utf-8"))
        (directory / DECISION).write_text(json.dumps(alter(decision)), encoding="utf-8")
    report = []
    with contextlib.redirect_stdout(io.StringIO()):
        reproduced = verify(directory, plan, report.append)
    return SimpleNamespace(reproduced=reproduced, report=report)


@pytest.fixture(scope="module")
def killed_in_the_settlement_wait(
    tmp_path_factory, rehearsal, refused_dry_run, make_provider_stub, refuse_off_loopback_with
):
    """The refused dry run's directory with its manifest put back as it stood when the closing balance was asked for, as a
    process killed during the settlement wait leaves it, run again."""
    directory = copy_scratch(tmp_path_factory, refused_dry_run.directory, "rehearsal-killed")
    (directory / MANIFEST_FILE).write_text(refused_dry_run.at_closing_read, encoding="utf-8")
    return run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)


@pytest.fixture(scope="module")
def dry_run_off_the_pin(tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with):
    directory = copy_scratch(tmp_path_factory, base.directory, "rehearsal-off-the-pin")
    return run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub, answer_gemma_off_its_pin)


@pytest.fixture(scope="module")
def outlasted_ceiling(tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with):
    """The base rewound to the preflight, as a crash right after it leaves it, with the preflight's ceiling record written
    back as an estimate of 0 seconds and a ceiling of 0 minutes: stage 2a outlasts it once it starts."""
    directory = rewind(tmp_path_factory, base.directory, "rehearsal-ceiling-2a", (STAGE_2A,), ("preflight",))
    record = read_ceiling(directory / CEILING)
    write_record(dataclasses.replace(record, estimate_seconds=0.0, ceiling_minutes=0), directory / CEILING)
    return run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)


@pytest.fixture(scope="module")
def resumed_after_a_crash(tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with):
    """A run completed under one stub, its directory then left as a crash during stage 2b leaves it once every reply was
    cached (the state rewound to the bridge check, stage 2b's rows and status and every later result not yet written),
    and run again by the same command under that same stub: the response cache is keyed by the endpoint."""
    completed = copy_scratch(tmp_path_factory, base.directory, "rehearsal-crash-first")

    def work(stub):
        rehearse(completed, stub, refuse_off_loopback_with, rehearsal.keys)
        sent_before_the_crash = len(stub.read_chat_requests())
        directory = rewind(tmp_path_factory, completed, "rehearsal-crashed", UNWRITTEN_BY_A_CRASH)
        finished_before = find_latest_writes(directory, FINISHED_FILES)
        status, _, _ = rehearse(directory, stub, refuse_off_loopback_with, rehearsal.keys)
        manifest = directory / MANIFEST_FILE
        return SimpleNamespace(
            status=status,
            requests=len(stub.read_chat_requests()) - sent_before_the_crash,
            finished_before=finished_before,
            finished_after=find_latest_writes(directory, FINISHED_FILES),
            manifest=json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else None,
        )

    return with_stub(make_provider_stub, answer_as_pinned, rehearsal.bridge, work)


@pytest.fixture(scope="module")
def closed_usd_0_50_under(tmp_path_factory, rehearsal, complete, make_provider_stub, refuse_off_loopback_with):
    """A crash after the verdict was written but before the manifest, under a stub whose closing balance is USD 0.50 under
    the opening one."""
    directory = rewind(
        tmp_path_factory,
        complete.directory,
        "rehearsal-closing-lower",
        (MANIFEST_FILE,),
        (*STAGES_THROUGH_THE_BRIDGE, "stage 2b", "decision", "verdict"),
    )
    return run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub, close_usd_0_50_under)


def test_a_rehearsal_stopped_after_2a_runs_the_preflight_and_stage_2a_and_sends_nothing(base):
    assert (base.status, base.requests, base.state.finished) == (0, 0, THROUGH_2A)


def test_a_rehearsal_stopped_after_2a_writes_no_later_stage(base):
    assert [name for name in AFTER_2A_FILES if name in base.written] == []


def test_a_rehearsal_opens_no_connection_off_the_machine_and_writes_nothing_in_the_results_directory(base, complete):
    assert (base.attempts, complete.attempts, base.results_unchanged, complete.results_unchanged) == (
        [],
        [],
        True,
        True,
    )


def test_a_rehearsal_continues_from_the_dry_run_to_the_end_and_records_every_stage_finished(complete):
    assert (complete.status, complete.state.finished) == (0, EVERY_STAGE)


def test_a_rehearsal_repeats_no_finished_stage(base, complete):
    assert {name: complete.early[name] for name in EARLY_STAGE_FILES} == {
        name: base.early[name] for name in EARLY_STAGE_FILES
    }


def test_a_completed_rehearsal_writes_every_stage_file_the_manifest_and_the_verdict(complete):
    assert sorted(complete.written) == sorted(STAGE_FILES)


def test_a_completed_rehearsal_writes_a_complete_manifest_of_a_rehearsal_with_spend_of_zero(complete):
    manifest = complete.manifest
    assert (manifest["status"], manifest["is_rehearsal"], manifest["cost_usd"], manifest["stage"]) == (
        "complete",
        True,
        0.0,
        "verdict",
    )


def test_a_completed_rehearsal_reads_the_closing_balance_and_marks_it_not_estimated(complete):
    manifest = complete.manifest
    assert (manifest["credit_after"], manifest["balance_after_estimated"]) == (BALANCE, False)


def test_a_completed_rehearsal_names_the_provider_that_served_every_model(complete):
    served = {(row["model"], row["provider"]) for row in complete.manifest["served"]}
    assert served == {(model, provider) for model, provider in REPLY_PROVIDER.items()}


def test_a_rehearsal_that_has_nothing_left_to_run_sends_no_call_and_changes_no_file(complete, rerun):
    assert (rerun.status, rerun.requests, rerun.written) == (0, 0, complete.written)


def test_a_dry_run_refused_under_the_routing_stops_the_run_with_status_one(refused_dry_run):
    assert refused_dry_run.status == 1


def test_a_stopped_run_writes_a_manifest_with_status_stopped_naming_the_stage(refused_dry_run):
    manifest = refused_dry_run.manifest
    assert (manifest["status"], manifest["run_state"], manifest["stage"]) == ("stopped", "stopped", "dry run")


def test_a_stopped_run_records_the_stages_before_the_stop_as_finished(refused_dry_run):
    assert refused_dry_run.state.finished == THROUGH_2A


def test_the_same_command_over_a_stopped_run_is_refused_until_the_user_decides(refused_dry_run):
    again = refused_dry_run.again
    assert (again.status, again.requests, again.written) == (1, 0, refused_dry_run.written)


def test_a_bridge_check_beyond_3_points_stops_the_run_at_the_bridge_check(failed_bridge_check):
    assert (failed_bridge_check.status, failed_bridge_check.manifest["stage"]) == (1, "bridge check")


def test_the_same_command_over_a_run_stopped_at_the_bridge_check_is_refused(failed_bridge_check):
    assert failed_bridge_check.again.status == 1


def test_a_pinned_provider_that_never_answers_pauses_the_run_with_status_partial(paused_run):
    manifest = paused_run.manifest
    assert (paused_run.status, manifest["status"], manifest["run_state"]) == (1, "partial", "paused")


def test_a_paused_run_resumes_to_the_end_when_the_provider_has_recovered(paused_run):
    resumed = paused_run.resumed
    assert (resumed.status, resumed.manifest["status"], resumed.state.finished) == (0, "complete", EVERY_STAGE)


def test_verify_reproduces_the_recorded_decision_on_the_recorded_tables(rehearsal, tmp_path_factory, complete):
    assert verify_over(rehearsal.plan, tmp_path_factory, complete, "rehearsal-verify").reproduced is True


def test_verify_reports_a_default_the_decision_rule_does_not_reproduce(rehearsal, tmp_path_factory, complete):
    altered = verify_over(
        rehearsal.plan,
        tmp_path_factory,
        complete,
        "rehearsal-altered",
        lambda decision: {**decision, "default": ["inline-stub", "pretty"]},
    )
    assert (altered.reproduced, any(line.startswith("default: ") and "DIFFERS" in line for line in altered.report)) == (
        False,
        True,
    )


def test_a_stage_2b_that_recorded_a_stop_in_its_own_status_refuses_the_rerun_and_the_run_stops(stopped_stage_2b):
    manifest = stopped_stage_2b.manifest
    assert (stopped_stage_2b.status, manifest["status"], manifest["stage"]) == (1, "stopped", "stage 2b")


def test_a_stage_2b_that_has_spent_its_ceiling_records_its_own_stop_before_its_first_call(ceiling_spent):
    assert (ceiling_spent.status, ceiling_spent.requests, ceiling_spent.recorded.state) == (1, 0, "stopped")


def test_a_stop_stage_2b_records_is_the_stop_the_run_records_with_the_stage_2b_recorded(ceiling_spent):
    manifest = ceiling_spent.manifest
    assert (manifest["status"], SIX_CELL_STAGE in manifest["reason"]) == ("stopped", True)


def test_a_pinned_provider_that_never_answers_in_stage_2b_pauses_the_run_in_that_stage(paused_stage_2b):
    manifest = paused_stage_2b.manifest
    assert (paused_stage_2b.status, manifest["status"], manifest["run_state"]) == (1, "partial", "paused")


def test_a_run_paused_in_stage_2b_resumes_to_the_end_when_the_provider_has_recovered(paused_stage_2b):
    resumed = paused_stage_2b.resumed
    assert (resumed.status, resumed.manifest["status"], resumed.state.finished) == (0, "complete", EVERY_STAGE)


def test_reusing_stage_2a_starts_a_new_run_at_the_dry_run_and_leaves_the_earlier_stages_as_they_were(base, reused):
    assert (reused.status, reused.state.finished, reused.early) == (0, EVERY_STAGE, base.early)


def test_a_run_that_reused_stage_2a_names_the_run_the_tables_come_from_in_its_state_and_its_verdict(reused):
    commit = reused.state.stage_2a_commit
    assert (commit is not None, "Stage 2a was not run again" in reused.verdict, commit in reused.verdict) == (True,) * 3


def test_a_run_that_reused_stage_2a_says_so_when_it_starts(reused):
    assert "stage 2a reused from the run at " in reused.printed


@pytest.mark.parametrize(
    ("label", "damage"),
    [
        pytest.param("no-ceiling", lambda directory: (directory / CEILING).unlink(), id="a-record-is-missing"),
        pytest.param(
            "unfinished",
            lambda directory: (directory / STAGE_2A / "stage_2a_status.tsv").write_text(
                "status\nstopped\n", encoding="utf-8"
            ),
            id="stage-2a-did-not-complete",
        ),
    ],
)
def test_reusing_a_stage_2a_that_is_missing_or_did_not_complete_is_refused_and_writes_no_state(
    label, damage, tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with
):
    directory = start_fresh_reusing_2a(tmp_path_factory, base, f"rehearsal-reuse-{label}", damage)
    run = run_into(
        directory, rehearsal, refuse_off_loopback_with, make_provider_stub, answer_as_pinned, "--reuse-stage-2a"
    )
    assert (run.status, run.state, run.requests) == (1, None, 0)


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["--rehearse", "http://127.0.0.1:1/api/v1"], id="a-rehearsal-without-a-scratch-directory"),
        pytest.param(["--scratch", "scratch"], id="a-scratch-directory-without-a-rehearsal-or-verify"),
        pytest.param(["--documents", SMALL_W_GURU], id="documents-without-a-rehearsal"),
        pytest.param(["--rehearse", "http://example.test/api/v1", "--scratch", "scratch"], id="a-url-off-the-machine"),
    ],
)
def test_the_command_refuses_options_that_do_not_go_together_with_status_two(argv, rehearsal):
    assert exit_status(argv) == 2


def test_the_verify_option_exits_cleanly_over_a_decision_it_reproduces(rehearsal, tmp_path_factory, complete):
    directory = copy_scratch(tmp_path_factory, complete.directory, "rehearsal-verify-main")
    with contextlib.redirect_stdout(io.StringIO()):
        assert exit_status(["--verify", "--scratch", str(directory)]) == 0


def test_the_verify_option_exits_non_zero_over_a_decision_it_does_not_reproduce(rehearsal, tmp_path_factory, complete):
    directory = copy_scratch(tmp_path_factory, complete.directory, "rehearsal-verify-differs")
    decision = json.loads((directory / DECISION).read_text(encoding="utf-8"))
    (directory / DECISION).write_text(json.dumps({**decision, "default": ["inline-stub", "pretty"]}), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        assert exit_status(["--verify", "--scratch", str(directory)]) == 1


def test_a_decision_given_scores_that_are_not_complete_stops_the_run_at_the_decision(incomplete_scores):
    manifest = incomplete_scores.manifest
    assert (incomplete_scores.status, manifest["status"], manifest["stage"]) == (1, "stopped", "decision")


def test_a_preflight_that_fails_stops_the_run_at_the_preflight_before_stage_2a(failed_preflight):
    manifest = failed_preflight.manifest
    assert (failed_preflight.status, manifest["stage"], failed_preflight.state.finished) == (1, "preflight", ())


def test_stage_2a_stops_the_run_when_its_rows_name_another_sixth_cell_than_the_plan(stopped_by_the_sixth_cell):
    manifest = stopped_by_the_sixth_cell.manifest
    assert (stopped_by_the_sixth_cell.status, manifest["stage"], manifest["status"]) == (1, "stage 2a", "stopped")


def test_a_closing_balance_that_cannot_be_read_is_the_opening_one_less_the_logged_cost_marked_estimated(
    without_a_closing_read,
):
    manifest = without_a_closing_read.manifest
    assert (
        without_a_closing_read.status,
        manifest["balance_after_estimated"],
        "the closing balance could not be read" in manifest["reason"],
    ) == (0, True, True)


def test_the_no_estimator_option_runs_stage_2a_under_its_fixed_bound_and_says_so(
    tmp_path_factory, rehearsal, make_provider_stub, refuse_off_loopback_with
):
    directory = tmp_path_factory.mktemp("rehearsal-no-estimator") / "scratch"
    directory.mkdir()
    run = run_into(
        directory,
        rehearsal,
        refuse_off_loopback_with,
        make_provider_stub,
        answer_as_pinned,
        "--stop-after-2a",
        "--no-estimator",
    )
    assert (run.status, "estimator skipped" in run.printed) == (0, True)


def test_the_stop_after_2a_option_over_a_finished_stage_2a_sends_no_call_and_runs_no_stage(
    tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with
):
    directory = copy_scratch(tmp_path_factory, base.directory, "rehearsal-stop-again")
    run = run_into(
        directory, rehearsal, refuse_off_loopback_with, make_provider_stub, answer_as_pinned, "--stop-after-2a"
    )
    assert (run.status, run.requests, run.written) == (0, 0, base.written)


def test_a_completed_rehearsal_records_its_run_state_as_complete(complete):
    assert (complete.manifest["run_state"], complete.state.finished) == ("complete", EVERY_STAGE)


def test_a_completed_rehearsal_logs_every_call_it_sent_once_under_the_model_and_provider_that_served_it(complete):
    pairs = Counter((row["model"], row["provider"]) for row in complete.cost_rows)
    assert (sum(pairs.values()), sorted(pairs)) == (complete.requests, PINNED_PAIRS)


def test_a_completed_rehearsal_keeps_one_cost_log_and_logs_a_spend_of_zero(complete):
    assert (complete.cost_logs, {float(row["cost_usd"]) for row in complete.cost_rows}) == (1, {0.0})


def test_a_completed_rehearsal_names_the_usd_4_cap_and_the_commit_it_ran_at(complete):
    manifest = complete.manifest
    assert (manifest["cap_usd"], manifest["commit"]) == (pytest.approx(4.0), complete.state.commit)


def test_a_completed_rehearsal_records_the_balance_before_and_after_with_no_gap_from_the_logged_cost(complete):
    manifest = complete.manifest
    assert (manifest["credit_before"], manifest["credit_after"], manifest["balance_gap_usd"]) == pytest.approx(
        (BALANCE, BALANCE, 0.0)
    )


def test_a_completed_rehearsal_counts_the_stage_2b_rows_each_pinned_provider_served_and_none_off_its_pin(complete):
    rows = Counter((row.model, row.provider) for row in read_rows(complete.directory))
    manifest = complete.manifest
    assert (
        sorted((each["model"], each["pinned_provider"], each["provider"]) for each in manifest["served"]),
        {(each["model"], each["provider"]): each["rows"] for each in manifest["served"]},
        manifest["mismatched_rows"],
    ) == (SERVED_BY_PINS, dict(rows), 0)


def test_a_stop_is_on_disk_with_an_estimated_closing_balance_when_the_closing_balance_is_read(refused_dry_run):
    on_disk = json.loads(refused_dry_run.at_closing_read)
    assert (
        on_disk["status"],
        on_disk["run_state"],
        on_disk["balance_after_estimated"],
        on_disk["balance_read_at"],
    ) == (
        "stopped",
        "stopped",
        True,
        None,
    )


def test_a_stop_holds_the_balance_read_once_the_closing_balance_has_been_read(refused_dry_run):
    manifest = refused_dry_run.manifest
    assert (manifest["balance_after_estimated"], manifest["credit_after"], manifest["balance_read_at"] is None) == (
        False,
        pytest.approx(BALANCE),
        False,
    )


def test_a_stopped_run_keeps_what_ran_runs_no_later_stage_and_sends_nothing_off_the_machine(refused_dry_run):
    assert (sorted(refused_dry_run.written), refused_dry_run.attempts, bool(refused_dry_run.manifest["reason"])) == (
        sorted((PREFLIGHT, OPERATION_ROWS, DRY_RUN)),
        [],
        True,
    )


def test_a_run_stopped_at_the_bridge_check_keeps_the_stages_before_it_and_runs_no_later_stage(failed_bridge_check):
    assert sorted(failed_bridge_check.written) == sorted((PREFLIGHT, OPERATION_ROWS, DRY_RUN, BRIDGE_CHECK))


def test_a_run_killed_in_the_settlement_wait_is_refused_on_its_rerun_and_the_stop_stays_as_it_was(
    refused_dry_run, killed_in_the_settlement_wait
):
    run = killed_in_the_settlement_wait
    assert (run.status, run.requests, run.manifest_text) == (1, 0, refused_dry_run.at_closing_read)


def test_a_dry_run_answered_by_a_provider_other_than_its_pin_is_logged_under_that_provider(dry_run_off_the_pin):
    assert (GEMMA, ANOTHER_PROVIDER) in {(row["model"], row["provider"]) for row in dry_run_off_the_pin.cost_rows}


def test_a_rehearsal_is_refused_over_the_records_of_a_recorded_run_and_changes_nothing(
    tmp_path_factory, rehearsal, base, make_provider_stub, refuse_off_loopback_with
):
    directory = copy_scratch(tmp_path_factory, base.directory, "rehearsal-over-recorded")
    recorded = read_state(directory).model_copy(update={"is_rehearsal": False})
    (directory / STATE).write_text(recorded.model_dump_json(), encoding="utf-8")
    run = run_into(directory, rehearsal, refuse_off_loopback_with, make_provider_stub)
    assert (run.status, run.requests, run.state.is_rehearsal, run.written) == (1, 0, False, base.written)


def test_stage_2a_outlasting_its_ceiling_stops_the_run_at_stage_2a_and_runs_no_later_stage(outlasted_ceiling):
    manifest = outlasted_ceiling.manifest
    assert (
        outlasted_ceiling.status,
        manifest["status"],
        manifest["run_state"],
        manifest["stage"],
        [name for name in AFTER_2A_FILES if name in outlasted_ceiling.written],
    ) == (1, "stopped", "stopped", "stage 2a", [])


def test_a_stage_2b_that_recorded_a_stop_keeps_its_rows_chooses_no_default_and_gives_its_reason(
    complete, stopped_stage_2b
):
    run = stopped_stage_2b
    assert (
        run.written[ROWS] == complete.written[ROWS],
        DECISION in run.written,
        STOPPED_STATUS["reason"] in run.manifest["reason"],
    ) == (True, False, True)


def test_a_run_resumed_after_a_crash_in_stage_2b_sends_no_cached_call_and_repeats_no_finished_stage(
    resumed_after_a_crash,
):
    run = resumed_after_a_crash
    assert (run.requests, run.finished_after == run.finished_before, run.manifest["status"]) == (0, True, "complete")


def test_a_run_paused_in_stage_2b_estimates_its_closing_balance_reads_none_and_chooses_no_default(paused_stage_2b):
    manifest = paused_stage_2b.manifest
    assert (
        manifest["credit_after"],
        manifest["balance_after_estimated"],
        (manifest["balance_read_at"], manifest["has_settled"], manifest["balance_gap_usd"]),
        [name for name in (DECISION, VERDICT) if name in paused_stage_2b.written],
        paused_stage_2b.state.finished,
    ) == (pytest.approx(BALANCE), True, (None, False, None), [], STAGES_THROUGH_THE_BRIDGE)


def test_a_run_resumed_after_a_pause_sends_no_call_the_pause_had_answered_and_logs_only_the_calls_it_sends(
    complete, paused_stage_2b
):
    resumed = paused_stage_2b.resumed
    resent = paused_stage_2b.answered + resumed.sent - complete.sent
    assert (resent, len(resumed.cost_rows) - len(paused_stage_2b.cost_rows) == resumed.requests) == (Counter(), True)


def test_a_closing_balance_under_the_opening_one_is_the_gap_between_them_less_the_logged_cost(
    closed_usd_0_50_under,
):
    manifest = closed_usd_0_50_under.manifest
    assert (manifest["balance_after_estimated"], manifest["credit_after"], manifest["balance_gap_usd"]) == (
        False,
        pytest.approx(BALANCE - CLOSING_USAGE),
        pytest.approx(CLOSING_USAGE),
    )


def test_verify_reads_the_recorded_decision_by_field_name_not_by_position(rehearsal, tmp_path_factory, complete):
    reordered = verify_over(
        rehearsal.plan,
        tmp_path_factory,
        complete,
        "rehearsal-reordered",
        lambda decision: dict(reversed(decision.items())),
    )
    assert reordered.reproduced is True


def test_verify_reports_a_second_configuration_the_decision_rule_does_not_reproduce(
    rehearsal, tmp_path_factory, complete
):
    altered = verify_over(
        rehearsal.plan,
        tmp_path_factory,
        complete,
        "rehearsal-second",
        lambda decision: {**decision, "second": ["pointers", "minified"]},
    )
    assert (altered.reproduced, any(line.startswith("second: ") and "DIFFERS" in line for line in altered.report)) == (
        False,
        True,
    )


def test_a_scratch_directory_without_a_rehearsal_or_verify_is_refused_and_nothing_is_written_in_it(
    tmp_path, monkeypatch
):
    monkeypatch.setattr("p2_assembly.recorded_run.KEYS", tmp_path / "no-keys" / "keys.env")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    assert (exit_status(["--scratch", str(scratch)]), sorted(scratch.iterdir())) == (2, [])
