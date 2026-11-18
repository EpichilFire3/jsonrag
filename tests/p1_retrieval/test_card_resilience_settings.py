"""The settings that let the card's recorded run outlast a slow provider and a slow analysis: the re-check's
backoff base, read from the configuration's [recheck] table, 15.0 s in the P1 card and 1.0 s when a
configuration omits it; and the analysis's time limit, 12 hours, the card's 720-minute budget, so that what
remains of the budget is the limit a recorded run actually gets.

The P1 card is read from the checkout these tests run in. A configuration is parsed with tomllib and validated
as JSON, where TOML's arrays are valid for the tuple fields whichever way the contract validates.
"""

import json
import tomllib
from pathlib import Path

import pytest

from p1_retrieval.analysis import DEFAULT_TIMEOUT
from p1_retrieval.run import Config

P1_CARD = Path(__file__).resolve().parents[2] / "experiments" / "phase_1" / "P1-retrieval" / "card.toml"

CONFIGURATION = """\
directory = "results/p1"
cache = "embedding-cache"
budget_minutes = 240
rulings = []
ledgers = []

[recheck]
provider = "local"
base_url = "http://127.0.0.1:8080/api/v1"
model = "openai/text-embedding-3-large"
revision = "stub-recorded"
input_limit = 8191
data_collection = "deny"
cap_usd = 2.50
price_per_token = 1.3e-7
keys = "keys.env"
key = "RECHECK_API_KEY"
"""

BACKOFF_BASES = [
    pytest.param("", 1.0, id="omitted-gets-the-default"),
    pytest.param("backoff_seconds = 2.5\n", 2.5, id="given-is-read"),
]


def load_configuration(text):
    return Config.model_validate_json(json.dumps(tomllib.loads(text)))


def test_p1_card_sets_the_recheck_backoff_base_to_fifteen_seconds():
    configuration = load_configuration(P1_CARD.read_text(encoding="utf-8"))
    assert configuration.recheck.backoff_seconds == pytest.approx(15.0)


@pytest.mark.parametrize(("line", "expected"), BACKOFF_BASES)
def test_recheck_backoff_base_is_read_from_the_configuration(line, expected):
    configuration = load_configuration(CONFIGURATION + line)
    assert configuration.recheck.backoff_seconds == pytest.approx(expected)


def test_p1_card_budget_is_720_minutes():
    configuration = load_configuration(P1_CARD.read_text(encoding="utf-8"))
    assert configuration.budget_minutes == pytest.approx(720.0)


def test_analysis_time_limit_is_twelve_hours():
    assert DEFAULT_TIMEOUT == pytest.approx(43200.0)
