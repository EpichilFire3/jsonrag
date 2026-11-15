"""The card's entry point on a machine without Rscript, lme4 or emmeans: a recorded run refuses before any
embedding or paid call and names the missing one (ticket #31, criterion 7; .spec/p1-retrieval-build.md,
Failure 22; implementer ruling "a recorded run checks the gate first, then R (find_missing_r), each
refusing with its own RunRefused, both before the embedder loads or any client is built").

run_card checks the recording gate on p1_retrieval.run.REPO, the checkout it is imported from, before the
R check (Bundle, round 2, N1). Here REPO is pointed at tests/conftest.py's toy repository, a clean tree at
the tip of `development` with the corpus checksum list, where check_recordable with the member's contracts
gives a permit (test_member_contract_freeze.py), so the gate passes and the R check is the one that
refuses. With R absent the run cannot pass its R check, so no recorded run can start.

R is made absent the ways tests/p1_retrieval/test_r_presence_check.py makes it: Rscript by a PATH that
holds git (the gate runs it) and no Rscript; a package by an R library holding every installed package
but that one. The re-check endpoint is the loopback provider stub, so a paid call would be a request it
records; an embedding would be a file in the run's own embedding cache.
"""

import re
import shutil

import pytest

from jsonrag_eval.runs import RunRefused
from p1_retrieval.run import run_card

GIT = shutil.which("git")


def hide_rscript(r_library_without, monkeypatch, tmp_path):
    """A PATH holding git and no Rscript."""
    path = tmp_path / "bin"
    path.mkdir()
    (path / "git").symlink_to(GIT)
    monkeypatch.setenv("PATH", str(path))


def hide_lme4(r_library_without, monkeypatch, tmp_path):
    r_library_without("lme4")


def hide_emmeans(r_library_without, monkeypatch, tmp_path):
    r_library_without("emmeans")


MISSING = [
    pytest.param(hide_rscript, "Rscript", id="no-rscript"),
    pytest.param(hide_lme4, "lme4", id="no-lme4"),
    pytest.param(hide_emmeans, "emmeans", id="no-emmeans"),
]


@pytest.fixture
def recorded_start(tmp_path, toy_repo, provider_stub, r_library_without, monkeypatch):
    """Start a recorded run of a configuration with no [scratch] table, the gate on the toy repository and
    the named piece of R hidden; return where it could have written or embedded."""
    workspace = tmp_path / "run-config"
    workspace.mkdir()
    card_directory = workspace / "card-directory"
    card_directory.mkdir()
    cache = workspace / "embedding-cache"
    keys = workspace / "keys.env"
    keys.write_text("RECHECK_API_KEY=sk-stub-recheck\n", encoding="utf-8")
    path = workspace / "card.toml"
    path.write_text(
        "\n".join(
            [
                f'directory = "{card_directory}"',
                f'cache = "{cache}"',
                "budget_minutes = 240",
                "rulings = []",
                "ledgers = []",
                "",
                "[recheck]",
                'provider = "local"',
                f'base_url = "{provider_stub.base_url}"',
                'model = "openai/text-embedding-3-large"',
                'revision = "stub-recorded"',
                "input_limit = 8191",
                'data_collection = "deny"',
                "cap_usd = 2.50",
                "price_per_token = 1.3e-7",
                f'keys = "{keys}"',
                'key = "RECHECK_API_KEY"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("p1_retrieval.run.REPO", toy_repo.path)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")

    def start(hide):
        hide(r_library_without, monkeypatch, tmp_path)
        with pytest.raises(RunRefused) as refusal:
            run_card(path, is_scratch=False, report=[].append)
        return refusal

    start.card_directory = card_directory
    start.cache = cache
    return start


@pytest.mark.parametrize(("hide", "missing"), MISSING)
def test_recorded_run_on_a_machine_without_r_refuses_naming_the_missing_one(hide, missing, recorded_start):
    refusal = recorded_start(hide)
    assert missing in re.findall(r"\w+", str(refusal.value))


@pytest.mark.parametrize(("hide", "missing"), MISSING)
def test_recorded_run_refused_for_missing_r_sends_nothing_to_the_recheck_endpoint(
    hide, missing, recorded_start, provider_stub
):
    recorded_start(hide)
    assert provider_stub.received == []


@pytest.mark.parametrize(("hide", "missing"), MISSING)
def test_recorded_run_refused_for_missing_r_embeds_nothing(hide, missing, recorded_start):
    recorded_start(hide)
    assert sorted(path for path in recorded_start.cache.rglob("*") if path.is_file()) == []


@pytest.mark.parametrize(("hide", "missing"), MISSING)
def test_recorded_run_refused_for_missing_r_writes_nothing_in_the_card_directory(hide, missing, recorded_start):
    recorded_start(hide)
    assert sorted(recorded_start.card_directory.rglob("*")) == []
