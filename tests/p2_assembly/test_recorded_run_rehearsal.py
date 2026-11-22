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
writes the manifest with status stopped, chooses no default and exits non-zero; the manifest is written when the stop
happens, before the closing balance is read, and rewritten once it is read. The user decides, so the same command
over a stopped run does not go on by itself. The manifest's run_state says what the run reached (complete, paused or
stopped) beside the contract's status (partial for a pause); a closing balance that is not read (a pause, or a read
that fails) is the opening one less the logged cost, marked estimated. `--scratch` names the rehearsal's or the verified run's directory; a
recorded run's results go under the recorded results directory, so `--scratch` alone is refused.

The stub is the shared provider stub (tests/conftest.py) standing in for OpenRouter: every pinned model answered by its
pinned provider (tests/p2_assembly/gate_stub.py) at no cost with "not json", gpt-oss-20b answering phase 0's bridge tasks
with valid replies for 33 of the 40 (phase 0's own first sample, tests/p2_assembly/test_bridge_check.py), each pinned
endpoint listed at no cost, and a standing balance of USD 10. Python is called in-process through main, so the shared
connection guard (refuse_off_loopback_with) sees every connection the run opens and notes any off this machine's
loopback. recorded_run.KEYS points at a file that does not exist, so a rehearsal that read the key could not complete;
the real key file is never read (run override 2). Hugging Face is held offline for each run; the tokenizers load from
the populated cache, as the stage 2a tests need.

What runs: one rehearsal ended after stage 2a (the base), then copies of its scratch directory resumed under different
stub answers: once to completion, once with --stop-after-2a again, and once into each of four stops left to the user
(the bridge check beyond 3 points, the dry run refused, the dry run resolved to another provider, the dry run's
projection over USD 3.00). Each stopped directory is copied and run again by the same command under the stub of a run
with no stop. The completed directory is copied again for a rerun of the same command, for a crash, and for the verify
option: untouched, with the recorded second configuration altered to one the rerun does not name, with the recorded
default removed, and with the recorded decision's fields in reverse order. The crash is a copy of the completed
directory as a crash during stage 2b leaves it once every reply is in the response cache: the run's state
(recorded_run.STATE, written as the State it reads back) rewound to the bridge check, and stage 2b's rows and status,
the decision, VERDICT.md and the manifest not yet written. The pause is a copy of the completed directory as a crash
right after the bridge check leaves it (the same, with stage 2b's response cache not yet written either), resumed while
Gemma's pinned provider answers every request 503, so each Gemma call uses all 8 attempts; jsonrag.remote's time.sleep
is replaced for that run, so the backoff between attempts is not waited. The paused directory is copied and run again
once the provider has recovered. The stage ceiling stop is a copy of the base rewound to the preflight (stage 2a's
directory not yet written) whose ceiling record is written back, through p2_assembly.ceiling, as an estimate of 0
seconds and a ceiling of 0 minutes. The stage 2b stop is a copy of the completed directory rewound to the bridge
check, as a crash leaves it once stage 2b has recorded a stop in its own status (stage_2b.STATUS written back as
stopped by its measured ceiling, its rows and response cache kept, the decision, VERDICT.md and the manifest not yet
written); its stub notes, as each GET /credits reaches it, the manifest on disk at that moment, so the last note shows
what the closing read found written. That directory is copied once more with the manifest put back as it stood at the
closing read, as a process killed during the settlement wait leaves it, and run again by the same command. The stop
stage 2b makes in the run is a copy of the completed directory rewound to the bridge check as a crash during stage 2b
leaves it once its measured ceiling is spent (its status written back as running with a ceiling of 0 minutes and a
minute elapsed, its rows, the decision, VERDICT.md and the manifest not yet written): stage 2b resumes, records its own
stop before its first call and returns, and the driver reads that status. A
rehearsal is also started over a scratch directory holding only a run state, once a rehearsal's and once a recorded
run's, and over an empty scratch directory, then ended by end_run after one paid call of USD 0.125 is appended to its
cost log, with the closing balance read as USD 9.50 or left unanswered (a rehearsal does not wait for settlement). A
copy keeps every file's modification time, so a stage
whose files keep their times was not run again. Each run is built once for the session across the xdist workers
(tests/build_once.py). Which files a stage writes is read from the names the modules declare (preflight.PREFLIGHT,
operation_rows.OPERATION_ROWS, gates.DRY_RUN and gates.BRIDGE_CHECK, stage_2b.ROWS, recorded_run.DECISION, VERDICT.md),
found anywhere under the scratch directory: the order the stages ended in is the order of their files' latest writes.
"""

import contextlib
import csv
import dataclasses
import hashlib
import io
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from build_once import build_once
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER, answer_every_pinned_model, list_pinned_endpoints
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
    PLAN,
    RESULTS,
    STAGE_2A,
    STATE,
    Manifest,
    Options,
    State,
    Stopped,
    end_run,
    main,
    read_state,
    start,
    verify,
)
from p2_assembly.stage_2b import CACHE, ROWS, SIX_CELL_STAGE, STATUS, read_rows, read_status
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
# The results of every stage that ended before a crash during stage 2b: a resumed run leaves these as they were.
FINISHED_FILES = (PREFLIGHT, CEILING, OPERATION_ROWS, DRY_RUN, BRIDGE_CHECK)
# What a crash during stage 2b leaves unwritten: stage 2b's rows and status and every later stage's results.
UNWRITTEN_FILES = (ROWS, STATUS, DECISION, VERDICT, MANIFEST_FILE)
# What a crash right after the bridge check leaves unwritten: the same, and stage 2b's response cache, no call yet sent.
BEFORE_STAGE_2B = (*UNWRITTEN_FILES, CACHE)
# The results of every stage after stage 2a: a run stopped in stage 2a writes none of them.
AFTER_2A_FILES = (DRY_RUN, BRIDGE_CHECK, ROWS, DECISION, VERDICT)
PINNED_PAIRS = sorted(REPLY_PROVIDER.items())
SERVED_BY_PINS = sorted((model, provider, provider) for model, provider in REPLY_PROVIDER.items())


def answer_as_pinned(stub, bridge):
    """Every pinned model answered by its pinned provider at no cost, gpt-oss-20b with the bridge replies given by user
    turn; each pinned endpoint listed at no cost; a standing balance of USD 10."""
    answer_every_pinned_model(stub)
    stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=bridge)
    list_pinned_endpoints(stub, 0.0, 0.0)
    stub.answer_credits_always(BALANCE, 0.0)


def answer_no_bridge_task_valid(stub, bridge):
    """As answer_as_pinned, with no valid bridge reply: 0 of 40 valid, 33 points from phase 0's first sample."""
    answer_as_pinned(stub, {})


def answer_gemma_off_its_pin(stub, bridge):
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


def take_gemma_down(stub, bridge):
    """As answer_as_pinned, with Gemma's pinned provider down: every Gemma request answered 503, a status retried with
    backoff (Addendum 2 requirement 53), so each Gemma call uses all 8 attempts and the run pauses (requirement 39)."""
    answer_as_pinned(stub, bridge)
    stub.refuse_model(GEMMA, 503, TRANSIENT_BODY)


def close_at_usd_9_50(stub):
    """Every credits request after the scripted ones answered with a balance of USD 9.50."""
    stub.answer_credits_always(BALANCE, CLOSING_USAGE)


def answer_no_closing_read(stub):
    """No standing credits answer: once the scripted ones are used, the stub answers a credits request 404 with an
    error body, a status requirement 53 does not retry, so the closing balance cannot be read."""


def note_manifest_reads(stub_class, manifest):
    """A provider stub that, as each credits request reaches it, notes in `manifests` the text of the manifest at
    manifest as it stands on disk then (None when there is none), before answering as stub_class does. The run that
    asked is waiting on the answer, so the file is as the run left it."""

    class ManifestNotingStub(stub_class):
        def __init__(self):
            super().__init__()
            self.manifests = []

        def respond(self, method, path, raw):
            if path.endswith("/credits"):
                self.manifests.append(manifest.read_text(encoding="utf-8") if manifest.is_file() else None)
            return super().respond(method, path, raw)

    return ManifestNotingStub()


STOP_ARRANGEMENTS = {
    "bridge-check-beyond-3-points": answer_no_bridge_task_valid,
    "dry-run-refused": refuse_gemma,
    "dry-run-resolved-to-another-provider": answer_gemma_off_its_pin,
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
STAGES_THROUGH_THE_BRIDGE = ("preflight", "stage 2a", "dry run", "bridge check")

# A second configuration no rerun of the rehearsal's rule names: its decision records none (second is null).
UNREPRODUCIBLE_SECOND = ["pointers", "minified"]

# A stop stage 2b records in its own status (by its measured ceiling here; the spend cap and a stall are recorded the
# same way), and the stage names the driver may record it under: its own, or the status's.
STATUS_STOP_REASON = "stage 2b outlasted its measured ceiling"
STOPPED_STATUS = {"state": "stopped", "stage": SIX_CELL_STAGE, "reason": STATUS_STOP_REASON}
STAGE_2B_NAMES = ("stage 2b", SIX_CELL_STAGE)

# Stage 2b's status as a crash leaves it once its measured ceiling is spent: running in the six-cell stage, a ceiling
# of 0 minutes and a minute elapsed, so the resumed stage records its own stop on its first call and returns it.
CEILING_SPENT_STATUS = {
    "state": "running",
    "stage": SIX_CELL_STAGE,
    "reason": "",
    "ceiling_minutes": 0,
    "elapsed_seconds": 60.0,
}

# A run ended by end_run after one paid call: the opening balance USD 10, the call's logged cost, the closing balance
# USD 9.50 (total_usage 0.5 of total_credits 10) when it is read, and the stop it ends with.
LOGGED_COST = 0.125
CLOSING_USAGE = 0.5
END_STAGE = "stage 2b"
END_REASON = "a stop the test arranges"

STOPS = [pytest.param(name, id=name) for name in STOP_ARRANGEMENTS]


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
    keys, Hugging Face offline and the connection guard raised by guard (refuse_off_loopback_with); its exit status
    and the refused addresses."""
    argv = ["--rehearse", stub.base_url, "--scratch", str(directory), "--documents", SMALL_W_GURU, *options]
    with pytest.MonkeyPatch.context() as patch:
        attempts = guard(patch)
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


def count_sent_bodies(stub, leaving_out=()):
    """How many times each chat request body reached the stub, by the SHA-256 of the body with its keys sorted; the
    requests for the models left out are not counted."""
    bodies = [body for body in stub.read_chat_requests() if body["model"] not in leaving_out]
    return Counter(hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() for body in bodies)


def copy_scratch(tmp_path_factory, source, label):
    """A copy of a scratch directory, every file keeping its modification time."""
    target = tmp_path_factory.mktemp(label) / "scratch"
    shutil.copytree(source, target)
    return target


def rewind(tmp_path_factory, source, label, finished, unwritten):
    """A copy of the scratch directory source as a crash leaves it once the stages in finished have ended: the run's
    state (recorded_run.STATE, written as the State it reads back) rewound to them, and each file or directory named in
    unwritten not yet written."""
    directory = copy_scratch(tmp_path_factory, source, label)
    rewound = read_state(directory).model_copy(update={"finished": finished})
    (directory / STATE).write_text(rewound.model_dump_json(), encoding="utf-8")
    for name in unwritten:
        path = directory / name
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    return directory


def build_base(tmp_path_factory, make_provider_stub, guard, bridge):
    root = tmp_path_factory.mktemp("rehearsal-base")
    directory = root / "scratch"
    directory.mkdir()
    keys = root / "keys.env"
    results_before = snapshot_files(RESULTS)

    def work(stub):
        status, attempts = rehearse(directory, stub, guard, keys, "--stop-after-2a")
        return SimpleNamespace(
            directory=directory,
            keys=keys,
            status=status,
            attempts=attempts,
            requests=len(stub.read_chat_requests()),
            written=find_latest_writes(directory, STAGE_FILES),
            early=find_latest_writes(directory, EARLY_STAGE_FILES),
            state=read_state(directory),
            results_before=results_before,
        )

    return with_stub(make_provider_stub, answer_as_pinned, bridge, work)


def build_complete(tmp_path_factory, base, make_provider_stub, guard, bridge):
    directory = copy_scratch(tmp_path_factory, base.directory, "rehearsal-complete")
    manifest = directory / MANIFEST_FILE

    def work(stub):
        status, attempts = rehearse(directory, stub, guard, base.keys)
        costs = read_cost_rows(directory / COSTS) if (directory / COSTS).is_file() else []
        rows = [row for path in directory.rglob(ROWS) if path.is_file() for row in read_rows(path.parent)]
        return SimpleNamespace(
            directory=directory,
            status=status,
            attempts=attempts,
            requests=len(stub.read_chat_requests()),
            sent=count_sent_bodies(stub),
            written=find_latest_writes(directory, STAGE_FILES),
            early=find_latest_writes(directory, EARLY_STAGE_FILES),
            manifest=manifest.read_text(encoding="utf-8") if manifest.is_file() else None,
            cost_pairs=Counter((row["model"], row["provider"]) for row in costs),
            cost_total=sum(float(row["cost_usd"]) for row in costs),
            cost_logs=len([path for path in directory.rglob(COSTS) if path.is_file()]),
            outputs=sorted(name for name in (COSTS, MANIFEST_FILE, VERDICT) if (directory / name).is_file()),
            served_rows=Counter((row.model, row.provider) for row in rows),
            results_after=snapshot_files(RESULTS),
            state=read_state(directory),
        )

    return with_stub(make_provider_stub, answer_as_pinned, bridge, work)


def build_rerun(tmp_path_factory, source, label, make_provider_stub, guard, bridge, keys, *options):
    """The same command, with the options given, over a copy of the scratch directory source, under the stub of a
    run with no stop."""
    directory = copy_scratch(tmp_path_factory, source, label)
    manifest = directory / MANIFEST_FILE

    def work(stub):
        status, attempts = rehearse(directory, stub, guard, keys, *options)
        return SimpleNamespace(
            status=status,
            attempts=attempts,
            requests=len(stub.read_chat_requests()),
            sent=count_sent_bodies(stub),
            cost_rows=len(read_cost_rows(directory / COSTS)) if (directory / COSTS).is_file() else 0,
            written=find_latest_writes(directory, STAGE_FILES),
            manifest=manifest.read_text(encoding="utf-8") if manifest.is_file() else None,
        )

    return with_stub(make_provider_stub, answer_as_pinned, bridge, work)


def build_crashed(tmp_path_factory, base, make_provider_stub, guard, bridge, keys):
    """The same command, bound for the same provider stub (a response cache is keyed by the endpoint), over a copy of a
    completed scratch directory left as a crash during stage 2b would leave it once every reply was in the response
    cache: the state rewound to the bridge check, and stage 2b's rows and status and every later stage's results not yet
    written. The completed run is the base's scratch directory run to its end under the same stub, so the cache the
    crash leaves was filled under the endpoint the resume passes; the requests counted are those of the resume alone."""
    completed = copy_scratch(tmp_path_factory, base.directory, "rehearsal-crashed-first")

    def work(stub):
        rehearse(completed, stub, guard, keys)
        sent_before_the_crash = len(stub.read_chat_requests())
        directory = rewind(tmp_path_factory, completed, "rehearsal-crashed", STAGES_THROUGH_THE_BRIDGE, UNWRITTEN_FILES)
        finished_before = find_latest_writes(directory, FINISHED_FILES)
        manifest = directory / MANIFEST_FILE
        status, attempts = rehearse(directory, stub, guard, keys)
        return SimpleNamespace(
            status=status,
            attempts=attempts,
            requests=len(stub.read_chat_requests()) - sent_before_the_crash,
            finished_before=finished_before,
            finished_after=find_latest_writes(directory, FINISHED_FILES),
            manifest=manifest.read_text(encoding="utf-8") if manifest.is_file() else None,
        )

    return with_stub(make_provider_stub, answer_as_pinned, bridge, work)


def build_paused(tmp_path_factory, complete, make_provider_stub, guard, bridge, keys):
    """The same command over a copy of the completed scratch directory left as a crash right after the bridge check
    leaves it, before stage 2b sent any call (stage 2b's response cache included in what is not yet written), with
    Gemma's pinned provider down. The waits between a call's attempts are not waited: jsonrag.remote's time.sleep is
    replaced for the run, as tests/remote/test_pinned_backoff_waits.py replaces it."""
    directory = rewind(
        tmp_path_factory, complete.directory, "rehearsal-paused", STAGES_THROUGH_THE_BRIDGE, BEFORE_STAGE_2B
    )
    manifest = directory / MANIFEST_FILE

    def work(stub):
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(remote.time, "sleep", lambda _seconds: None)
            status, attempts = rehearse(directory, stub, guard, keys)
        return SimpleNamespace(
            directory=directory,
            status=status,
            attempts=attempts,
            answered=count_sent_bodies(stub, leaving_out=(GEMMA,)),
            cost_rows=len(read_cost_rows(directory / COSTS)),
            written=find_latest_writes(directory, STAGE_FILES),
            manifest=manifest.read_text(encoding="utf-8") if manifest.is_file() else None,
            state=read_state(directory),
        )

    return with_stub(make_provider_stub, take_gemma_down, bridge, work)


def build_ceiling_stop(tmp_path_factory, base, make_provider_stub, guard, bridge):
    """The same command over a copy of the base's scratch directory left as a crash right after the preflight leaves it
    (stage 2a's directory not yet written), with the preflight's ceiling record written back as an estimate of 0
    seconds and its ceiling, 120% of that rounded up to the whole minute, 0 minutes: stage 2a outlasts it once it
    starts."""
    directory = rewind(tmp_path_factory, base.directory, "rehearsal-ceiling", ("preflight",), (STAGE_2A,))
    record = read_ceiling(directory / CEILING)
    write_record(dataclasses.replace(record, estimate_seconds=0.0, ceiling_minutes=0), directory / CEILING)
    manifest = directory / MANIFEST_FILE

    def work(stub):
        status, attempts = rehearse(directory, stub, guard, base.keys)
        return SimpleNamespace(
            status=status,
            attempts=attempts,
            written=find_latest_writes(directory, STAGE_FILES),
            manifest=manifest.read_text(encoding="utf-8") if manifest.is_file() else None,
        )

    return with_stub(make_provider_stub, answer_as_pinned, bridge, work)


def build_status_stop(tmp_path_factory, complete, make_provider_stub, guard, bridge, keys):
    """The same command over a copy of the completed scratch directory as a crash leaves it once stage 2b has
    recorded a stop in its own status: the state rewound to the bridge check, stage 2b's rows and response cache kept,
    its status written back as STOPPED_STATUS, and the decision, VERDICT.md and the manifest not yet written. The stub
    notes the manifest on disk at each credits request; the last note is the closing read's."""
    directory = rewind(
        tmp_path_factory,
        complete.directory,
        "rehearsal-status-stop",
        STAGES_THROUGH_THE_BRIDGE,
        (DECISION, VERDICT, MANIFEST_FILE),
    )
    stopped = read_status(directory).model_copy(update=STOPPED_STATUS)
    (directory / STATUS).write_text(stopped.model_dump_json(), encoding="utf-8")
    manifest = directory / MANIFEST_FILE
    rows_before = find_latest_writes(directory, (ROWS,))

    def work(stub):
        status, attempts = rehearse(directory, stub, guard, keys)
        return SimpleNamespace(
            directory=directory,
            status=status,
            attempts=attempts,
            written=find_latest_writes(directory, STAGE_FILES),
            rows_before=rows_before,
            rows_after=find_latest_writes(directory, (ROWS,)),
            manifest=manifest.read_text(encoding="utf-8") if manifest.is_file() else None,
            at_closing_read=stub.manifests[-1] if stub.manifests else None,
        )

    return with_stub(lambda: note_manifest_reads(make_provider_stub, manifest), answer_as_pinned, bridge, work)


def build_in_run_stop(tmp_path_factory, complete, make_provider_stub, guard, bridge, keys):
    """The same command over a copy of the completed scratch directory as a crash during stage 2b leaves it once its
    measured ceiling is spent: the state rewound to the bridge check, stage 2b's response cache kept, its rows, the
    decision, VERDICT.md and the manifest not yet written, and its status written back as CEILING_SPENT_STATUS. Stage
    2b resumes (a running status is not refused), records its own stop and returns; what it recorded is read after."""
    directory = rewind(
        tmp_path_factory,
        complete.directory,
        "rehearsal-in-run-stop",
        STAGES_THROUGH_THE_BRIDGE,
        (ROWS, DECISION, VERDICT, MANIFEST_FILE),
    )
    running = read_status(directory).model_copy(update=CEILING_SPENT_STATUS)
    (directory / STATUS).write_text(running.model_dump_json(), encoding="utf-8")
    manifest = directory / MANIFEST_FILE

    def work(stub):
        status, attempts = rehearse(directory, stub, guard, keys)
        return SimpleNamespace(
            status=status,
            attempts=attempts,
            requests=len(stub.read_chat_requests()),
            written=find_latest_writes(directory, STAGE_FILES),
            recorded=read_status(directory),
            manifest=manifest.read_text(encoding="utf-8") if manifest.is_file() else None,
        )

    return with_stub(make_provider_stub, answer_as_pinned, bridge, work)


def restore_manifest(directory, text):
    """The manifest in directory put back as text, or removed when text is None (no manifest was on disk)."""
    (directory / MANIFEST_FILE).unlink(missing_ok=True)
    if text is not None:
        (directory / MANIFEST_FILE).write_text(text, encoding="utf-8")


def build_killed(tmp_path_factory, stopped, make_provider_stub, guard, bridge, keys):
    """The same command, under the stub of a run with no stop, over a copy of a stopped scratch directory as a process
    killed during its settlement wait leaves it: the manifest as it stood when the closing balance was asked for."""
    killed = copy_scratch(tmp_path_factory, stopped.directory, "rehearsal-killed")
    restore_manifest(killed, stopped.at_closing_read)
    return build_rerun(tmp_path_factory, killed, "rehearsal-killed-rerun", make_provider_stub, guard, bridge, keys)


def build_verified(tmp_path_factory, complete):
    directory = copy_scratch(tmp_path_factory, complete.directory, "rehearsal-verify")
    report = []
    with contextlib.redirect_stdout(io.StringIO()):
        reproduced = verify(directory, PLAN, report.append)
    return SimpleNamespace(reproduced=reproduced, report=report)


def build_altered(tmp_path_factory, complete, label, alter):
    """verify over a copy of the completed scratch directory whose recorded decision, read as a JSON object, is
    written back as alter(decision)."""
    directory = copy_scratch(tmp_path_factory, complete.directory, label)
    decision = json.loads((directory / DECISION).read_text(encoding="utf-8"))
    (directory / DECISION).write_text(json.dumps(alter(decision)), encoding="utf-8")
    report = []
    with contextlib.redirect_stdout(io.StringIO()):
        reproduced = verify(directory, PLAN, report.append)
    return SimpleNamespace(reproduced=reproduced, report=report)


def build_stop(tmp_path_factory, base, make_provider_stub, guard, bridge, name):
    directory = copy_scratch(tmp_path_factory, base.directory, "rehearsal-stop")
    manifest = directory / MANIFEST_FILE

    def work(stub):
        status, attempts = rehearse(directory, stub, guard, base.keys)
        costs = read_cost_rows(directory / COSTS) if (directory / COSTS).is_file() else []
        return SimpleNamespace(
            name=name,
            directory=directory,
            status=status,
            attempts=attempts,
            written=find_latest_writes(directory, STAGE_FILES),
            manifest=manifest.read_text(encoding="utf-8") if manifest.is_file() else None,
            cost_pairs=sorted({(row["model"], row["provider"]) for row in costs}),
        )

    return with_stub(make_provider_stub, STOP_ARRANGEMENTS[name], bridge, work)


@pytest.fixture(scope="module")
def bridge_replies(build_bridge_contents):
    """Valid replies for the first 33 of phase 0's 40 bridge tasks, by user turn."""
    return build_bridge_contents(BRIDGE_VALID)


@pytest.fixture(scope="module")
def rehearsal_base(tmp_path_factory, make_provider_stub, refuse_off_loopback_with, bridge_replies):
    """A rehearsal run with --stop-after-2a into a fresh scratch directory."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-base",
        lambda: build_base(tmp_path_factory, make_provider_stub, refuse_off_loopback_with, bridge_replies),
    )


@pytest.fixture(scope="module")
def complete_rehearsal(
    tmp_path_factory,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The base's scratch directory, copied, resumed by the same command without --stop-after-2a."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-complete",
        lambda: build_complete(
            tmp_path_factory,
            rehearsal_base,
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
        ),
    )


@pytest.fixture(scope="module")
def rerun_rehearsal(
    tmp_path_factory,
    complete_rehearsal,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The completed scratch directory, copied, run again by the same command against a fresh stub."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-rerun",
        lambda: build_rerun(
            tmp_path_factory,
            complete_rehearsal.directory,
            "rehearsal-rerun",
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            rehearsal_base.keys,
        ),
    )


@pytest.fixture(scope="module")
def rerun_after_2a_rehearsal(
    tmp_path_factory,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The base's scratch directory, whose stage 2a has finished, copied, run again by the same command with
    --stop-after-2a."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-rerun-after-2a",
        lambda: build_rerun(
            tmp_path_factory,
            rehearsal_base.directory,
            "rehearsal-rerun-after-2a",
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            rehearsal_base.keys,
            "--stop-after-2a",
        ),
    )


@pytest.fixture(scope="module")
def crashed_rehearsal(
    tmp_path_factory,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """A run completed under one stub, its scratch directory as a crash during stage 2b leaves it, copied, resumed by
    the same command under the same stub."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-crashed",
        lambda: build_crashed(
            tmp_path_factory,
            rehearsal_base,
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            rehearsal_base.keys,
        ),
    )


@pytest.fixture(scope="module")
def paused_rehearsal(
    tmp_path_factory,
    complete_rehearsal,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The completed scratch directory as a crash right after the bridge check leaves it, copied, resumed by the same
    command while Gemma's pinned provider is down."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-paused",
        lambda: build_paused(
            tmp_path_factory,
            complete_rehearsal,
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            rehearsal_base.keys,
        ),
    )


@pytest.fixture(scope="module")
def resumed_after_pause(
    tmp_path_factory,
    paused_rehearsal,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The paused scratch directory, copied, run again by the same command once the provider has recovered."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-resumed-after-pause",
        lambda: build_rerun(
            tmp_path_factory,
            paused_rehearsal.directory,
            "rehearsal-resumed-after-pause",
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            rehearsal_base.keys,
        ),
    )


@pytest.fixture(scope="module")
def ceiling_stopped_rehearsal(
    tmp_path_factory,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The base's scratch directory rewound to the preflight with a ceiling of 0 minutes, copied, resumed by the same
    command."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-ceiling-stop",
        lambda: build_ceiling_stop(
            tmp_path_factory,
            rehearsal_base,
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
        ),
    )


@pytest.fixture(scope="module")
def status_stopped_rehearsal(
    tmp_path_factory,
    complete_rehearsal,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The completed scratch directory rewound to the bridge check with stage 2b's status recorded stopped, copied,
    resumed by the same command."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-status-stop",
        lambda: build_status_stop(
            tmp_path_factory,
            complete_rehearsal,
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            rehearsal_base.keys,
        ),
    )


@pytest.fixture(scope="module")
def in_run_stopped_rehearsal(
    tmp_path_factory,
    complete_rehearsal,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The completed scratch directory rewound into stage 2b with its ceiling spent, copied, resumed by the same
    command: stage 2b stops itself in the run."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-in-run-stop",
        lambda: build_in_run_stop(
            tmp_path_factory,
            complete_rehearsal,
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            rehearsal_base.keys,
        ),
    )


@pytest.fixture(scope="module")
def killed_rehearsal(
    tmp_path_factory,
    status_stopped_rehearsal,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The stage 2b stopped scratch directory as a kill during its settlement wait leaves it, copied, run again by the
    same command."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-killed",
        lambda: build_killed(
            tmp_path_factory,
            status_stopped_rehearsal,
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            rehearsal_base.keys,
        ),
    )


@pytest.fixture
def end_rehearsal(tmp_path, provider_stub, refuse_off_loopback, monkeypatch):
    """Start a rehearsal bound for the stub into an empty scratch directory, stage 2a limited to SMALL_W_GURU, at an
    opening balance of USD 10 (KEYS at a file that does not exist, Hugging Face offline); log one paid call of
    LOGGED_COST in its cost log, arrange the closing read with close(stub), and end the run stopped. What end_run
    returns."""
    monkeypatch.setattr("p2_assembly.recorded_run.KEYS", tmp_path / "no-keys" / "keys.env")
    for name in HUB_OFFLINE:
        monkeypatch.setenv(name, "1")
    answer_every_pinned_model(provider_stub)
    list_pinned_endpoints(provider_stub, 0.0, 0.0)
    directory = tmp_path / "scratch"
    directory.mkdir()

    def end(close):
        provider_stub.answer_credits(BALANCE, 0.0)
        close(provider_stub)
        options = Options(directory=directory, base_url=provider_stub.base_url, documents=(SMALL_W_GURU,))
        run, is_checked = start(options, lambda _line: None)
        run.cost_log.append(LOGGED_COST, False, DEEPSEEK, REPLY_PROVIDER[DEEPSEEK])
        return end_run(run, "stopped", END_STAGE, END_REASON, is_checked)

    return end


@pytest.fixture
def resume_scratch(tmp_path, provider_stub, refuse_off_loopback, monkeypatch):
    """Start a rehearsal bound for the stub, stage 2a limited to SMALL_W_GURU, over a scratch directory holding the
    state of a run begun at this checkout's HEAD with the preflight and stage 2a finished, recorded as a rehearsal's
    or a recorded run's as given; KEYS at a file that does not exist, Hugging Face offline. What start returns."""
    monkeypatch.setattr("p2_assembly.recorded_run.KEYS", tmp_path / "no-keys" / "keys.env")
    for name in HUB_OFFLINE:
        monkeypatch.setenv(name, "1")
    answer_as_pinned(provider_stub, {})
    directory = tmp_path / "scratch"
    directory.mkdir()

    def resume(is_rehearsal):
        state = State(
            commit=read_head(),
            balance_before=BALANCE,
            finished=STAGES_BEFORE_THE_DRY_RUN,
            is_rehearsal=is_rehearsal,
        )
        (directory / STATE).write_text(state.model_dump_json(), encoding="utf-8")
        options = Options(directory=directory, base_url=provider_stub.base_url, documents=(SMALL_W_GURU,))
        return start(options, lambda _line: None)

    return resume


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
    """verify over a copy of the completed scratch directory whose recorded decision names UNREPRODUCIBLE_SECOND as its
    second configuration: its result."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-verify-altered",
        lambda: build_altered(
            tmp_path_factory,
            complete_rehearsal,
            "rehearsal-verify-altered",
            lambda decision: {**decision, "second": UNREPRODUCIBLE_SECOND},
        ),
    )


@pytest.fixture(scope="module")
def default_altered_rehearsal(tmp_path_factory, complete_rehearsal):
    """verify over a copy of the completed scratch directory whose recorded decision names no default, where the
    complete run's rule names one: its result."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-verify-default-altered",
        lambda: build_altered(
            tmp_path_factory,
            complete_rehearsal,
            "rehearsal-verify-default-altered",
            lambda decision: {**decision, "default": None},
        ),
    )


@pytest.fixture(scope="module")
def reordered_rehearsal(tmp_path_factory, complete_rehearsal):
    """verify over a copy of the completed scratch directory whose recorded decision holds the same fields and values
    in reverse order: its result."""
    return build_once(
        tmp_path_factory,
        "p2-recorded-run-rehearsal-verify-reordered",
        lambda: build_altered(
            tmp_path_factory,
            complete_rehearsal,
            "rehearsal-verify-reordered",
            lambda decision: dict(reversed(decision.items())),
        ),
    )


@pytest.fixture(scope="module", params=STOPS)
def stopped_rehearsal(
    request,
    tmp_path_factory,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """The base's scratch directory, copied, resumed against a stub arranged for one stop left to the user."""
    name = request.param
    return build_once(
        tmp_path_factory,
        f"p2-recorded-run-rehearsal-stop-{name}",
        lambda: build_stop(
            tmp_path_factory,
            rehearsal_base,
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            name,
        ),
    )


@pytest.fixture(scope="module")
def rerun_stopped_rehearsal(
    tmp_path_factory,
    stopped_rehearsal,
    rehearsal_base,
    make_provider_stub,
    refuse_off_loopback_with,
    bridge_replies,
):
    """A stopped run's scratch directory, copied, run again by the same command against the stub of a run with no
    stop."""
    return build_once(
        tmp_path_factory,
        f"p2-recorded-run-rehearsal-rerun-stop-{stopped_rehearsal.name}",
        lambda: build_rerun(
            tmp_path_factory,
            stopped_rehearsal.directory,
            "rehearsal-rerun-stop",
            make_provider_stub,
            refuse_off_loopback_with,
            bridge_replies,
            rehearsal_base.keys,
        ),
    )


def read_head():
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=CHECKOUT, capture_output=True, text=True, check=True
    ).stdout.strip()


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


def test_stop_after_2a_over_a_finished_stage_2a_sends_no_call(rerun_after_2a_rehearsal):
    assert rerun_after_2a_rehearsal.requests == 0


def test_stop_after_2a_over_a_finished_stage_2a_runs_no_stage(rerun_after_2a_rehearsal, rehearsal_base):
    assert rerun_after_2a_rehearsal.written == rehearsal_base.written


def test_rehearsal_resumed_without_the_option_exits_0(complete_rehearsal):
    assert complete_rehearsal.status == 0


def test_rehearsal_without_a_key_file_ends_complete(complete_rehearsal):
    assert Manifest.model_validate_json(complete_rehearsal.manifest).status == "complete"


def test_complete_run_records_its_run_state_as_complete(complete_rehearsal):
    assert Manifest.model_validate_json(complete_rehearsal.manifest).run_state == "complete"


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
    assert Manifest.model_validate_json(complete_rehearsal.manifest).cap_usd == pytest.approx(3.0)


def test_manifest_names_the_commit_the_run_ran_at(complete_rehearsal):
    assert Manifest.model_validate_json(complete_rehearsal.manifest).commit == read_head()


def test_manifest_records_the_logged_cost(complete_rehearsal):
    assert Manifest.model_validate_json(complete_rehearsal.manifest).cost_usd == pytest.approx(0.0)


def test_manifest_records_the_balance_before_and_after_the_run(complete_rehearsal):
    manifest = Manifest.model_validate_json(complete_rehearsal.manifest)
    assert (manifest.credit_before, manifest.credit_after) == pytest.approx((BALANCE, BALANCE))


def test_manifest_records_no_gap_between_the_balance_and_the_logged_cost(complete_rehearsal):
    assert Manifest.model_validate_json(complete_rehearsal.manifest).balance_gap_usd == pytest.approx(0.0)


def test_manifest_names_the_pinned_provider_that_served_each_model(complete_rehearsal):
    served = Manifest.model_validate_json(complete_rehearsal.manifest).served
    assert sorted((each.model, each.pinned_provider, each.provider) for each in served) == SERVED_BY_PINS


def test_manifest_counts_the_stage_2b_rows_each_provider_served(complete_rehearsal):
    served = Manifest.model_validate_json(complete_rehearsal.manifest).served
    assert {(each.model, each.provider): each.rows for each in served} == dict(complete_rehearsal.served_rows)


def test_every_stage_2b_row_names_its_pinned_model_and_provider(complete_rehearsal):
    assert sorted(complete_rehearsal.served_rows) == PINNED_PAIRS


def test_manifest_counts_no_row_served_off_its_pin(complete_rehearsal):
    assert Manifest.model_validate_json(complete_rehearsal.manifest).mismatched_rows == 0


def test_rerun_of_a_complete_run_sends_no_call(rerun_rehearsal):
    assert rerun_rehearsal.requests == 0


def test_rerun_of_a_complete_run_repeats_no_stage(rerun_rehearsal, complete_rehearsal):
    assert rerun_rehearsal.written == complete_rehearsal.written


def test_run_resumed_after_a_crash_sends_no_cached_call(crashed_rehearsal):
    assert crashed_rehearsal.requests == 0


def test_run_resumed_after_a_crash_repeats_no_finished_stage(crashed_rehearsal):
    assert crashed_rehearsal.finished_after == crashed_rehearsal.finished_before


def test_run_resumed_after_a_crash_continues_to_complete(crashed_rehearsal):
    assert Manifest.model_validate_json(crashed_rehearsal.manifest).status == "complete"


def test_run_paused_by_a_provider_down_is_marked_paused_not_stopped(paused_rehearsal):
    manifest = Manifest.model_validate_json(paused_rehearsal.manifest)
    assert (manifest.status, manifest.run_state) == ("partial", "paused")


def test_run_paused_by_a_provider_down_estimates_its_closing_balance(paused_rehearsal):
    manifest = Manifest.model_validate_json(paused_rehearsal.manifest)
    assert (manifest.credit_after, manifest.balance_after_estimated) == (pytest.approx(BALANCE), True)


def test_run_paused_by_a_provider_down_records_no_closing_balance_read(paused_rehearsal):
    manifest = Manifest.model_validate_json(paused_rehearsal.manifest)
    assert (manifest.balance_read_at, manifest.has_settled, manifest.balance_gap_usd) == (None, False, None)


def test_run_paused_by_a_provider_down_chooses_no_default(paused_rehearsal):
    assert [name for name in (DECISION, VERDICT) if name in paused_rehearsal.written] == []


def test_run_paused_by_a_provider_down_records_stage_2b_unfinished(paused_rehearsal):
    assert tuple(paused_rehearsal.state.finished) == STAGES_THROUGH_THE_BRIDGE


def test_run_resumed_after_a_pause_continues_to_complete(resumed_after_pause):
    assert Manifest.model_validate_json(resumed_after_pause.manifest).status == "complete"


def test_run_resumed_after_a_pause_resends_no_call_the_pause_had_answered(
    paused_rehearsal, resumed_after_pause, complete_rehearsal
):
    resent = paused_rehearsal.answered + resumed_after_pause.sent - complete_rehearsal.sent
    assert resent == Counter()


def test_run_resumed_after_a_pause_logs_a_cost_only_for_the_calls_it_sends(paused_rehearsal, resumed_after_pause):
    assert resumed_after_pause.cost_rows - paused_rehearsal.cost_rows == resumed_after_pause.requests


def test_stage_outlasting_its_ceiling_writes_the_manifest_with_status_stopped(ceiling_stopped_rehearsal):
    assert Manifest.model_validate_json(ceiling_stopped_rehearsal.manifest).status == "stopped"


def test_stage_outlasting_its_ceiling_records_its_run_state_as_stopped(ceiling_stopped_rehearsal):
    assert Manifest.model_validate_json(ceiling_stopped_rehearsal.manifest).run_state == "stopped"


def test_stage_outlasting_its_ceiling_records_stage_2a_as_the_stage_running(ceiling_stopped_rehearsal):
    assert Manifest.model_validate_json(ceiling_stopped_rehearsal.manifest).stage == "stage 2a"


def test_stage_outlasting_its_ceiling_exits_non_zero(ceiling_stopped_rehearsal):
    assert ceiling_stopped_rehearsal.status != 0


def test_stage_outlasting_its_ceiling_runs_no_later_stage(ceiling_stopped_rehearsal):
    assert [name for name in AFTER_2A_FILES if name in ceiling_stopped_rehearsal.written] == []


def test_stage_2b_recorded_stopped_writes_the_manifest_with_status_stopped(status_stopped_rehearsal):
    assert Manifest.model_validate_json(status_stopped_rehearsal.manifest).status == "stopped"


def test_stage_2b_recorded_stopped_records_its_run_state_as_stopped(status_stopped_rehearsal):
    assert Manifest.model_validate_json(status_stopped_rehearsal.manifest).run_state == "stopped"


def test_stage_2b_recorded_stopped_records_stage_2b_as_the_stage(status_stopped_rehearsal):
    assert Manifest.model_validate_json(status_stopped_rehearsal.manifest).stage in STAGE_2B_NAMES


def test_stage_2b_recorded_stopped_records_the_reason_stage_2b_gave(status_stopped_rehearsal):
    assert STATUS_STOP_REASON in Manifest.model_validate_json(status_stopped_rehearsal.manifest).reason


def test_stage_2b_recorded_stopped_chooses_no_default(status_stopped_rehearsal):
    assert [name for name in (DECISION, VERDICT) if name in status_stopped_rehearsal.written] == []


def test_stage_2b_recorded_stopped_keeps_the_rows_it_wrote(status_stopped_rehearsal):
    assert status_stopped_rehearsal.rows_after == status_stopped_rehearsal.rows_before


def test_stage_2b_recorded_stopped_exits_non_zero(status_stopped_rehearsal):
    assert status_stopped_rehearsal.status != 0


def test_stage_2b_stopping_in_the_run_records_its_stop_in_its_status(in_run_stopped_rehearsal):
    assert (in_run_stopped_rehearsal.recorded.state, in_run_stopped_rehearsal.requests) == ("stopped", 0)


def test_stage_2b_stopping_in_the_run_writes_the_manifest_with_status_stopped(in_run_stopped_rehearsal):
    manifest = Manifest.model_validate_json(in_run_stopped_rehearsal.manifest)
    assert (manifest.status, manifest.run_state) == ("stopped", "stopped")


def test_stage_2b_stopping_in_the_run_records_stage_2b_as_the_stage(in_run_stopped_rehearsal):
    assert Manifest.model_validate_json(in_run_stopped_rehearsal.manifest).stage in STAGE_2B_NAMES


def test_stage_2b_stopping_in_the_run_records_the_reason_stage_2b_gave(in_run_stopped_rehearsal):
    reason = Manifest.model_validate_json(in_run_stopped_rehearsal.manifest).reason
    assert in_run_stopped_rehearsal.recorded.reason in reason


def test_stage_2b_stopping_in_the_run_chooses_no_default_and_exits_non_zero(in_run_stopped_rehearsal):
    decided = [name for name in (DECISION, VERDICT) if name in in_run_stopped_rehearsal.written]
    assert (decided, in_run_stopped_rehearsal.status != 0) == ([], True)


def test_stop_manifest_is_on_disk_when_the_closing_balance_is_read(status_stopped_rehearsal):
    manifest = Manifest.model_validate_json(status_stopped_rehearsal.at_closing_read)
    assert (manifest.status, manifest.run_state) == ("stopped", "stopped")


def test_stop_manifest_before_the_closing_read_estimates_the_closing_balance(status_stopped_rehearsal):
    manifest = Manifest.model_validate_json(status_stopped_rehearsal.at_closing_read)
    assert (manifest.balance_after_estimated, manifest.balance_read_at) == (True, None)


def test_stop_manifest_after_the_closing_read_holds_the_balance_read(status_stopped_rehearsal):
    assert Manifest.model_validate_json(status_stopped_rehearsal.manifest).balance_after_estimated is False


def test_rerun_after_a_kill_in_the_settlement_wait_exits_non_zero(killed_rehearsal):
    assert killed_rehearsal.status != 0


def test_rerun_after_a_kill_in_the_settlement_wait_leaves_the_stop_as_it_was(
    killed_rehearsal, status_stopped_rehearsal
):
    assert killed_rehearsal.manifest == status_stopped_rehearsal.at_closing_read


def test_balance_gap_is_the_balance_spent_less_the_logged_cost(end_rehearsal):
    assert end_rehearsal(close_at_usd_9_50).balance_gap_usd == pytest.approx(0.375)


def test_closing_balance_left_unread_is_the_opening_one_less_the_logged_cost(end_rehearsal):
    manifest = end_rehearsal(answer_no_closing_read)
    assert (manifest.credit_after, manifest.balance_after_estimated) == (pytest.approx(9.875), True)


def test_rehearsal_resumes_its_own_records_from_the_stages_they_finished(resume_scratch):
    run, _ = resume_scratch(is_rehearsal=True)
    assert tuple(run.state.finished) == STAGES_BEFORE_THE_DRY_RUN


def test_rehearsal_refuses_to_resume_a_recorded_runs_records(resume_scratch):
    with pytest.raises(RunRefused):
        resume_scratch(is_rehearsal=False)


def test_verify_reproduces_every_recorded_outcome_of_an_untouched_run(verified_rehearsal):
    assert verified_rehearsal.reproduced is True


def test_verify_reports_a_recorded_second_configuration_the_rerun_does_not_reproduce(unreproduced_rehearsal):
    assert unreproduced_rehearsal.reproduced is False


def test_verify_reports_a_recorded_default_the_rerun_does_not_reproduce(default_altered_rehearsal):
    assert default_altered_rehearsal.reproduced is False


def test_verify_reads_the_recorded_decision_by_field_name(reordered_rehearsal):
    assert reordered_rehearsal.reproduced is True


def test_stop_left_to_the_user_writes_the_manifest_with_status_stopped(stopped_rehearsal):
    assert Manifest.model_validate_json(stopped_rehearsal.manifest).status == "stopped"


def test_stop_left_to_the_user_records_its_run_state_as_stopped(stopped_rehearsal):
    assert Manifest.model_validate_json(stopped_rehearsal.manifest).run_state == "stopped"


def test_stop_left_to_the_user_exits_non_zero(stopped_rehearsal):
    assert stopped_rehearsal.status != 0


def test_stop_left_to_the_user_records_a_reason(stopped_rehearsal):
    assert Manifest.model_validate_json(stopped_rehearsal.manifest).reason != ""


def test_stop_left_to_the_user_records_the_stage_that_stopped(stopped_rehearsal):
    assert Manifest.model_validate_json(stopped_rehearsal.manifest).stage == STOP_STAGE[stopped_rehearsal.name]


def test_stop_left_to_the_user_keeps_what_ran_and_runs_no_later_stage(stopped_rehearsal):
    assert sorted(stopped_rehearsal.written) == sorted(STOP_WRITTEN[stopped_rehearsal.name])


def test_stop_left_to_the_user_sends_nothing_off_the_machine(stopped_rehearsal):
    assert stopped_rehearsal.attempts == []


@pytest.mark.parametrize("stopped_rehearsal", ["dry-run-resolved-to-another-provider"], indirect=True)
def test_dry_run_reply_from_another_provider_is_logged_under_that_provider(stopped_rehearsal):
    assert (GEMMA, ANOTHER_PROVIDER) in stopped_rehearsal.cost_pairs


def test_rerun_of_a_stopped_run_sends_no_call(rerun_stopped_rehearsal):
    assert rerun_stopped_rehearsal.requests == 0


def test_rerun_of_a_stopped_run_repeats_no_stage(rerun_stopped_rehearsal, stopped_rehearsal):
    assert rerun_stopped_rehearsal.written == stopped_rehearsal.written


def test_rerun_of_a_stopped_run_keeps_it_stopped_at_its_stage(rerun_stopped_rehearsal, stopped_rehearsal):
    manifest = Manifest.model_validate_json(rerun_stopped_rehearsal.manifest)
    assert (manifest.status, manifest.stage) == ("stopped", STOP_STAGE[stopped_rehearsal.name])


@pytest.mark.usefixtures("no_hosted_endpoint")
def test_scratch_without_rehearse_or_verify_is_refused_writing_nothing(tmp_path, toy_repo, monkeypatch):
    monkeypatch.setattr("p2_assembly.recorded_run.REPO", toy_repo.path)
    monkeypatch.setattr("p2_assembly.recorded_run.KEYS", tmp_path / "no-keys" / "keys.env")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    status = exit_status(["--scratch", str(scratch)])
    assert (status != 0, sorted(scratch.iterdir())) == (True, [])
