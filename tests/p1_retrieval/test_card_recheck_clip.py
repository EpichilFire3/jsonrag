"""The embedding re-check sends a text longer than the re-check model's input limit cut to that limit, and
goes on (.spec/p1-retrieval-build.md, Behaviour 11: the dry run's logged cost projects the total before the
rest runs; CardRun._clip: "the text cut to the re-check model's input limit in its own tokens, as the
model would truncate it"). OpenAI's embedding models read cl100k_base tokens and refuse an input over the
limit, so the runner cuts it before it is sent.

#32's recorded run stalled for hours at the first re-check fill: W-GURU's operation.multi-view.none build
holds 7 texts over 8191 cl100k_base tokens, the longest 19,325 (zoom.us 2.0.0), and the cut never
returned for any of them. The runner is built here as test_card_recorded_tail.py builds it, its re-check
pointed at the loopback provider stub, and the re-check's own embeddings for W-GURU, the ones the dry
run fills, fill one text each. " the" is one cl100k_base token, so a text of n repetitions is n tokens
and a cut at the limit keeps exactly the limit's worth. Each fill is given FILL_SECONDS by an interval
timer, so a cut that never returns fails the test instead of hanging the suite.
"""

import signal
from contextlib import contextmanager

import pytest
import tiktoken
from hub_offline import take_hub_offline

from jsonrag_eval.spend import CostLog
from p1_retrieval.run import CardRun, Config, RecheckConfig

INPUT_LIMIT = 8191
CAP_USD = 4.00
# A fill of one text against the loopback stub takes well under a second, and the deadline only has to
# catch a cut that never returns: 60 s leaves a machine under load (the suite runs in parallel) its room.
FILL_SECONDS = 60
ONE_TOKEN = " the"
ENCODING = tiktoken.get_encoding("cl100k_base")
EMBEDDINGS = ("POST", "/api/v1/embeddings")

LENGTHS = [
    pytest.param(INPUT_LIMIT, id="at-the-limit"),
    pytest.param(INPUT_LIMIT + 1, id="one-token-over"),
    pytest.param(19_325, id="the-longest-w-guru-text"),
]


class FillOutlastedItsTime(Exception):
    pass


@contextmanager
def enforce_deadline(seconds):
    """Raise FillOutlastedItsTime in the block if it runs longer than seconds."""

    def expire(signum, frame):
        raise FillOutlastedItsTime(f"the re-check fill did not return within {seconds} s")

    previous = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


@pytest.fixture
def recheck_run(tmp_path, run_directory, provider_stub, monkeypatch):
    take_hub_offline(monkeypatch)
    keys = tmp_path / "keys.env"
    keys.write_text("RECHECK_API_KEY=sk-stub-recheck\n", encoding="utf-8")
    config = Config(
        directory=str(run_directory),
        cache=str(tmp_path / "embedding-cache"),
        budget_minutes=240,
        rulings=(),
        ledgers=(),
        recheck=RecheckConfig(
            provider="local",
            base_url=provider_stub.base_url,
            model="openai/text-embedding-3-large",
            revision="stub-clip",
            input_limit=INPUT_LIMIT,
            data_collection="deny",
            cap_usd=CAP_USD,
            price_per_token=1.3e-7,
            keys=str(keys),
            key="RECHECK_API_KEY",
        ),
        scratch=None,
    )
    return CardRun(config, CostLog(tmp_path / "costs.tsv", hard_cap=CAP_USD), [].append)


def fill_one(run, stub, text):
    """The text sent to the stub when the re-check's W-GURU embeddings fill it as a document."""
    with enforce_deadline(FILL_SECONDS):
        run.remote["w-guru"].fill([text], "document")
    requests = [received.body for received in stub.received if (received.method, received.path) == EMBEDDINGS]
    [sent] = [text for body in requests for text in body["input"]]
    return sent


@pytest.mark.parametrize("tokens", LENGTHS)
def test_fill_cuts_to_limit(tokens, recheck_run, provider_stub):
    text = ONE_TOKEN * tokens
    sent = fill_one(recheck_run, provider_stub, text)
    assert text.startswith(sent)
    assert len(ENCODING.encode(sent, disallowed_special=())) == min(tokens, INPUT_LIMIT)
