"""A recorded run refuses an unrecordable tree before it reads the key or sends anything (.spec/p2-assembly-card.md,
Technical constraints: "A recorded run starts from a clean tree at a commit reachable from the integration branch";
ticket #79 criterion 1).

recorded_run.start begins a recorded run (Options with no base URL: not a rehearsal). It checks the repository at
recorded_run.REPO through jsonrag_eval.runs.check_recordable, whose refusal, RunRefused, names every failed condition: a
dirty tree in words holding "dirty", a HEAD not reachable from the integration branch in words naming "development"
(tests/runs/test_recorded_run_gate.py). Each test points REPO at its own toy repository (tests/conftest.py, toy_repo),
whose integration branch is `development`.

recorded_run.KEYS points at a file that does not exist, so a driver that read the key before checking the tree would
fail on the missing file instead of refusing; a refusal therefore shows the key was not read. The real key file is never
read (run override 2). no_hosted_endpoint refuses every IPv4 and IPv6 connection, so a driver that sent anything before
refusing would fail on that instead.
"""

from operator import methodcaller

import pytest

from jsonrag_eval.runs import RunRefused
from p2_assembly.recorded_run import STATE, Options, State, start

pytestmark = pytest.mark.usefixtures("no_hosted_endpoint")

DIRTY_TREES = [
    pytest.param(methodcaller("modify_tracked_file"), id="modified-tracked-file"),
    pytest.param(methodcaller("stage_change"), id="staged-change"),
    pytest.param(methodcaller("add_untracked_file"), id="untracked-file"),
]

UNREACHABLE_HEADS = [
    pytest.param(methodcaller("commit_off_development"), id="unmerged-branch-commit"),
    pytest.param(methodcaller("commit_orphan_history"), id="orphan-history"),
]


@pytest.fixture
def recorded_options(tmp_path, toy_repo, monkeypatch):
    """Options of a recorded run into tmp_path / "results", with REPO at the toy repository and KEYS at a missing file."""
    monkeypatch.setattr("p2_assembly.recorded_run.REPO", toy_repo.path)
    monkeypatch.setattr("p2_assembly.recorded_run.KEYS", tmp_path / "no-keys" / "keys.env")
    return Options(directory=tmp_path / "results", base_url=None, documents=None, is_stopping_after_2a=False)


@pytest.mark.parametrize("arrange", DIRTY_TREES)
def test_recorded_run_refuses_a_dirty_tree_saying_it_is_dirty(arrange, toy_repo, recorded_options):
    arrange(toy_repo)
    with pytest.raises(RunRefused, match=r"(?i)dirty"):
        start(recorded_options, [].append)


@pytest.mark.parametrize("arrange", UNREACHABLE_HEADS)
def test_recorded_run_refuses_a_head_not_reachable_from_development_naming_it(arrange, toy_repo, recorded_options):
    arrange(toy_repo)
    with pytest.raises(RunRefused, match="development"):
        start(recorded_options, [].append)


def test_recorded_run_refusal_names_both_failed_conditions(toy_repo, recorded_options):
    toy_repo.commit_off_development()
    toy_repo.modify_tracked_file()
    with pytest.raises(RunRefused) as refusal:
        start(recorded_options, [].append)
    message = str(refusal.value)
    assert ("dirty" in message.lower(), "development" in message) == (True, True)


def test_recorded_run_refuses_a_directory_outside_the_repository(recorded_options):
    with pytest.raises(RunRefused, match="outside the repository"):
        start(recorded_options, [].append)


def test_recorded_run_refuses_to_resume_after_head_moved(toy_repo, recorded_options):
    directory = toy_repo.path / "results"
    directory.mkdir()
    began_at = State(commit="0" * 40, balance_before=10.0, finished=())
    (directory / STATE).write_text(began_at.model_dump_json())
    with pytest.raises(RunRefused, match=f"began at {began_at.commit}, HEAD is {toy_repo.head()}"):
        start(recorded_options._replace(directory=directory), [].append)
