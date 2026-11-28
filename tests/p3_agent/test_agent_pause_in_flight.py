"""A stage limit reached while the agent's paid call is in flight (.epf3/spec/p3-agent-card.md, requirement 47; ticket
#105 criterion 9, "no call is paid twice").

The pinned agent client holds the pause off for the length of a paid call: a stage limit that falls due while a request
is in flight does not interrupt it before its reply is cached, so the pause lands after the call and a resume answers
that request from the response cache. No call is paid for twice.

The provider stub (tests/conftest.py) is the external boundary. A subclass of it holds its one answer back, once the
request has arrived, until the stage's watchdog has read the clock past the limit twice, so the watchdog's interrupt is
due while the request is in flight: the clock is the one boundary of time, it reads 0 until the stub trips it, and it
then reads 1,001 seconds against a limit of 1,000. A wait for the watchdog is bounded by two seconds. The first run is
one kennel task under the stage limits; the stage then takes one long step, which only the watchdog's interrupt ends
early, so the pause is observed whichever way the call ends. The resume is a new factory, cost log and response cache
over the same paths, with no limits, as a second process would build them; the stub has no second answer, so a request
sent again is answered 404 and fails the task.
"""

import threading
from types import SimpleNamespace

import pytest
from agent_fixtures import DEEPSEEK, PLAN, run_task

from jsonrag.stage_limits import RunPaused, StageLimits
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.pinned import ResponseCache
from jsonrag_eval.spend import CostLog

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
STAGE = "screen"
LIMIT_SECONDS = 1000.0
TRIPPED_AT = 1001.0
WATCHDOG_POLL = 0.01
READS_AFTER_TRIP = 2
WATCHDOG_WAIT_SECONDS = 2.0


class TrippableClock:
    """A clock reading 0 until tripped, then TRIPPED_AT; `polled` is set once the watchdog has read it twice after
    the trip."""

    def __init__(self):
        self.tripped = False
        self.reads_after_trip = 0
        self.polled = threading.Event()

    def __call__(self):
        if not self.tripped:
            return 0.0
        self.reads_after_trip += 1
        if self.reads_after_trip >= READS_AFTER_TRIP:
            self.polled.set()
        return TRIPPED_AT


def take_a_long_step():
    """One long step of local work that reports no progress: only a watchdog's interrupt ends it early."""
    total = 0
    for number in range(300_000_000):
        total += number
    return total


@pytest.fixture
def held_back_stub(make_provider_stub, build_completion_body):
    """A provider stub with one scripted answer, the plan at USD 0.5 from DeepInfra, that it sends only once the
    stage's clock has been read past its limit, and the clock it trips when the chat request arrives."""
    clock = TrippableClock()

    class HeldBackStub(make_provider_stub):
        def respond(self, method, path, raw):
            if path.endswith("/chat/completions"):
                clock.tripped = True
                clock.polled.wait(timeout=WATCHDOG_WAIT_SECONDS)
            return super().respond(method, path, raw)

    stub = HeldBackStub()
    stub.start()
    stub.answer("chat/completions", 200, build_completion_body(PLAN, model=DEEPSEEK, provider="DeepInfra", cost=0.5))
    yield SimpleNamespace(stub=stub, clock=clock)
    stub.stop()


def agent_client(tmp_path, stub):
    """One run's agent client for DeepSeek: a new factory, cost log and response cache over the test's paths."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=3.0))
    return factory.pinned_llm(
        api_key=API_KEY,
        model=DEEPSEEK,
        cache=ResponseCache(cache_directory),
        base_url=stub.base_url,
        backoff=0.0,
        is_agent=True,
    )


@pytest.fixture
def paused_in_flight(tmp_path, held_back_stub, kennels_index):
    """The first run: the stage limit fell due while the one request was in flight, and the run paused. The pause it
    raised."""
    limits = StageLimits(limit_seconds=LIMIT_SECONDS, clock=held_back_stub.clock, poll_seconds=WATCHDOG_POLL)
    client = agent_client(tmp_path, held_back_stub.stub)
    with pytest.raises(RunPaused) as paused, limits:
        limits.progress(STAGE)
        run_task(client, "implicit", kennels_index)
        take_a_long_step()
    return paused.value


def test_stage_limit_due_in_flight_pauses_the_run_in_its_stage(paused_in_flight):
    assert (paused_in_flight.reason, paused_in_flight.stage) == ("wall clock", STAGE)


def test_resume_after_a_pause_in_flight_answers_the_request_from_the_cache_and_sends_it_no_second_time(
    tmp_path, held_back_stub, kennels_index, paused_in_flight
):
    row = run_task(agent_client(tmp_path, held_back_stub.stub), "implicit", kennels_index)
    assert (row.plan, len(held_back_stub.stub.read_chat_requests())) == (PLAN, 1)
