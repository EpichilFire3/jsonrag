"""The re-check's backoff base is read from the configuration's [recheck] table, and is 1.0 s when a configuration
omits it. What the committed P1 card sets (its backoff base, its budget) and the analysis's time limit are data and
constants the card and the recorded run hold, not behaviour, and are not pinned here.

A configuration is parsed with tomllib and validated as JSON, where TOML's arrays are valid for the tuple fields
whichever way the contract validates.
"""

import json
import tomllib

import pytest

from p1_retrieval.run import Config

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


@pytest.mark.parametrize(("line", "expected"), BACKOFF_BASES)
def test_recheck_backoff_base_is_read_from_the_configuration(line, expected):
    configuration = load_configuration(CONFIGURATION + line)
    assert configuration.recheck.backoff_seconds == pytest.approx(expected)
