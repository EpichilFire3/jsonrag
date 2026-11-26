"""The re-check's backoff base reaches the HTTP embedder the runner builds: `[recheck] backoff_seconds` sets the
waits between the re-check's five attempts, and a configuration that omits it waits from the routine's 1.0 s.

The runner is built as tests/p1_retrieval/test_card_recheck_clip.py builds it, its re-check pointed at the
loopback provider stub, and the re-check's own W-GURU embeddings fill one text against a stub that answers 503
on every attempt. The clock and the jitter are replaced only after the runner is built, so the waits recorded
are the re-check's alone.
"""

import pytest
from hub_offline import take_hub_offline

from jsonrag import remote
from jsonrag.remote import ProviderError
from jsonrag_eval.spend import CostLog
from p1_retrieval.run import CardRun, Config, RecheckConfig

CAP_USD = 4.00
FAILURE_BODY = '{"error": {"message": "No endpoints available for this model", "code": 503}}'

BACKOFF_BASES = [
    pytest.param({"backoff_seconds": 15.0}, [15.0, 30.0, 60.0, 120.0], id="the-cards-fifteen-seconds"),
    pytest.param({}, [1.0, 2.0, 4.0, 8.0], id="omitted-waits-from-one-second"),
]


def build_run(tmp_path, stub, backoff):
    """A card run whose re-check is the stub as a local model, with the backoff settings given."""
    directory = tmp_path / "run"
    directory.mkdir()
    keys = tmp_path / "keys.env"
    keys.write_text("RECHECK_API_KEY=sk-stub-recheck\n", encoding="utf-8")
    config = Config(
        directory=str(directory),
        cache=str(tmp_path / "embedding-cache"),
        budget_minutes=240,
        rulings=(),
        ledgers=(),
        recheck=RecheckConfig(
            provider="local",
            base_url=stub.base_url,
            model="openai/text-embedding-3-large",
            revision="stub-backoff",
            input_limit=8191,
            data_collection="deny",
            cap_usd=CAP_USD,
            price_per_token=1.3e-7,
            keys=str(keys),
            key="RECHECK_API_KEY",
            **backoff,
        ),
        scratch=None,
    )
    return CardRun(config, CostLog(tmp_path / "costs.tsv", hard_cap=CAP_USD), [].append)


@pytest.mark.parametrize(("backoff", "expected"), BACKOFF_BASES)
def test_recheck_waits_between_attempts_from_the_configured_backoff_base(
    backoff, expected, tmp_path, provider_stub, monkeypatch
):
    take_hub_offline(monkeypatch)
    run = build_run(tmp_path, provider_stub, backoff)
    waits = []
    monkeypatch.setattr(remote.time, "sleep", waits.append)
    monkeypatch.setattr(remote.random, "uniform", lambda low, high: 1.0)
    provider_stub.answer("embeddings", 503, FAILURE_BODY, times=5)
    with pytest.raises(ProviderError):
        run.remote["w-guru"].fill(["list all pets"], "document")
    assert waits == pytest.approx(expected)
