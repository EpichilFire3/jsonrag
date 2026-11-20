"""The no-spend preflight (.spec/p2-assembly-card.md, Technical constraints, Addendum 4 requirement 56, Addendum 5
requirements 63 and 64; ticket #65 criterion 4, implementer ruling D7).

A no-spend preflight runs every per-operation step of both stages on the corpus's worst-case inputs before the recorded
run, and makes no paid call. It runs the stage 2a estimator over every step stage 2a runs and writes the ceiling record:
the estimate, the ceiling, the steps timed, the sample and the commit it ran at. Stage 2a runs four steps: "tables",
"field-reachability", the list index build and list cost (the last two named by the ceiling module's LIST_INDEX_STEP
and LIST_COST_STEP, which the spec does not name). Stage 2b's per-operation steps that make no call are "render",
"prompts and tokens" and "phase 0 grader"; each step time names its stage, "2a" or "2b". Stage 2b's sample of
requirement 64 runs inside the recorded run, not here, so the preflight sends nothing.

The preflight runs once for the module, on the committed experiments/phase_2/P2-assembly/plan_2b.json and the built
corpus, read-only data read for real, with stage 2a restricted to one small W-GURU document,
sheetlabs.com__vedic-society__1.2__swagger.yaml: W-BIG's documents are too large to run whole in a test. It counts
tokens under the real model tokenizers, which load through their own downloader by pinned revision, not through
Python's sockets, so they need a populated Hugging Face cache or the network, as the stage 2a ceiling tests do. Every
IPv4 and IPv6 connection Python opens during the preflight is refused and noted, loopback included, so a paid call, a
price read or a credit read fails the run and shows in the notes.

Ruling D7: the preflight fails any request that leaves the machine. refuse_off_machine is that guard; its refusal is
checked against documentation addresses (192.0.2.1, 2001:db8::1), so a guard that let the connection through would
send one packet to an address no host answers, never to OpenRouter or Groq, and fail on a socket error or the two-second
timeout.
"""

import socket
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from p2_assembly.ceiling import LIST_COST_STEP, LIST_INDEX_STEP, read_ceiling
from p2_assembly.preflight import OffMachineRequest, refuse_off_machine, run_preflight

CHECKOUT = Path(__file__).resolve().parents[2]
COMMITTED_PLAN = CHECKOUT / "experiments" / "phase_2" / "P2-assembly" / "plan_2b.json"
SMALL_W_GURU = "sheetlabs.com__vedic-society__1.2__swagger.yaml"
STAGE_2A_STEPS = {"tables", "field-reachability", LIST_INDEX_STEP, LIST_COST_STEP}
STAGE_2B_STEPS = {"render", "prompts and tokens", "phase 0 grader"}

OFF_MACHINE = [
    pytest.param(socket.AF_INET, "192.0.2.1", id="ipv4-documentation-address"),
    pytest.param(socket.AF_INET6, "2001:db8::1", id="ipv6-documentation-address"),
]


class ConnectionAttempted(BaseException):
    """The preflight opened a network connection. A BaseException, so no library's `except Exception` fallback can
    swallow it."""


def refuse_every_connection(patch, attempts):
    """Refuse every IPv4 and IPv6 connection, loopback included, noting each address in attempts."""
    network_families = (socket.AF_INET, socket.AF_INET6)

    def guarded(original):
        def attempt(sock, address):
            if sock.family in network_families:
                attempts.append(address)
                raise ConnectionAttempted(f"the preflight tried to connect to {address!r}")
            return original(sock, address)

        return attempt

    patch.setattr(socket.socket, "connect", guarded(socket.socket.connect))
    patch.setattr(socket.socket, "connect_ex", guarded(socket.socket.connect_ex))


@pytest.fixture(scope="module")
def preflight(corpus_root, tmp_path_factory):
    """The preflight run once over the committed plan and the small W-GURU document with every connection refused:
    the step times it returns, the connections it attempted and the path of the ceiling record it wrote."""
    root = tmp_path_factory.mktemp("preflight")
    directory = root / "preflight"
    directory.mkdir()
    ceiling = root / "ceiling.json"
    attempts = []
    reported = []
    with pytest.MonkeyPatch.context() as patch:
        refuse_every_connection(patch, attempts)
        times = run_preflight(
            COMMITTED_PLAN,
            directory,
            ceiling,
            corpus=corpus_root,
            documents=[SMALL_W_GURU],
            report=reported.append,
        )
    return SimpleNamespace(times=times, attempts=attempts, ceiling=ceiling)


def checkout_head():
    """The commit the checkout's HEAD points at, as git reports it."""
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=CHECKOUT, capture_output=True, text=True, check=True
    ).stdout.strip()


def test_preflight_times_every_step_stage_2a_runs(preflight):
    timed = {time.step for time in preflight.times if time.stage == "2a"}
    assert sorted(STAGE_2A_STEPS - timed) == []


def test_preflight_times_every_per_operation_step_stage_2b_runs(preflight):
    timed = {time.step for time in preflight.times if time.stage == "2b"}
    assert sorted(STAGE_2B_STEPS - timed) == []


def test_preflight_times_only_the_two_stages(preflight):
    assert sorted({time.stage for time in preflight.times}) == ["2a", "2b"]


def test_preflight_opens_no_network_connection(preflight):
    assert preflight.attempts == []


def test_preflight_writes_a_ceiling_record_that_timed_every_stage_2a_step(preflight):
    record = read_ceiling(preflight.ceiling, required=())
    assert sorted(record.steps) == sorted(STAGE_2A_STEPS)


def test_preflight_ceiling_record_holds_the_checkout_commit(preflight):
    expected = checkout_head()
    record = read_ceiling(preflight.ceiling, required=())
    assert record.commit == expected


@pytest.mark.parametrize(("family", "host"), OFF_MACHINE)
def test_refuse_off_machine_fails_a_connection_off_the_machine(family, host):
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.settimeout(2.0)
        with refuse_off_machine(), pytest.raises(OffMachineRequest):
            sock.connect((host, 443))


def test_refuse_off_machine_lets_a_loopback_connection_through():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        address = listener.getsockname()
        with refuse_off_machine(), socket.create_connection(address, timeout=2.0) as client:
            peer = client.getpeername()
    assert peer == address
