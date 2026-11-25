"""A recorded run starts only when the working tree is clean, HEAD is reachable from `development`,
and no contract of the frozen tier is still at a 0.x version; otherwise it refuses to start and
says which condition failed. A git that fails is never read as a clean tree
(.spec/p1-harness-core.md, requirements 24 and 41).

Every frozen-tier contract is at 1.0 since PHC-08 (the suites in tests/contracts assert this), so a
clean tree at a commit reachable from `development` gets a permit, and a refusal never names a
contract. No contract of the frozen tier can be at 0.x from a black box, so the refusal for a 0.x
contract is not tested here.
"""

import re
import subprocess
from operator import methodcaller

import pytest

from jsonrag_eval.runs import RunRefused, check_recordable


def read_words(message):
    """The words of a refusal message, so a contract name is matched whole."""
    return re.findall(r"\w+", message)


@pytest.mark.parametrize(
    "arrange",
    [
        pytest.param(methodcaller("modify_tracked_file"), id="modified-tracked-file"),
        pytest.param(methodcaller("stage_change"), id="staged-change"),
        pytest.param(methodcaller("add_untracked_file"), id="untracked-file"),
        pytest.param(methodcaller("delete_tracked_file"), id="deleted-tracked-file"),
    ],
)
def test_recorded_run_refuses_a_dirty_tree_saying_the_tree_is_dirty(toy_repo, arrange):
    arrange(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert "dirty" in str(refusal.value).lower()


@pytest.mark.parametrize(
    "arrange",
    [
        pytest.param(methodcaller("leave_as_committed"), id="as-committed"),
        pytest.param(methodcaller("add_ignored_corpus_file"), id="ignored-corpus-file"),
    ],
)
def test_recorded_run_on_a_clean_tree_at_development_gets_a_permit_for_head(toy_repo, arrange):
    arrange(toy_repo)
    assert check_recordable(toy_repo.path).commit == toy_repo.head()


@pytest.mark.parametrize(
    "arrange",
    [
        pytest.param(methodcaller("commit_off_development"), id="unmerged-branch-commit"),
        pytest.param(methodcaller("commit_orphan_history"), id="orphan-history"),
        pytest.param(methodcaller("drop_development"), id="no-development-branch"),
    ],
)
def test_recorded_run_refuses_a_head_not_reachable_from_development_naming_development(toy_repo, arrange):
    arrange(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert "development" in str(refusal.value)


@pytest.mark.parametrize(
    "arrange",
    [
        pytest.param(methodcaller("leave_as_committed"), id="development-tip"),
        pytest.param(methodcaller("detach_at_older_commit"), id="older-development-commit"),
        pytest.param(methodcaller("check_out_merged_branch"), id="branch-development-merged"),
    ],
)
def test_recorded_run_at_a_head_reachable_from_development_gets_a_permit_for_head(toy_repo, arrange):
    arrange(toy_repo)
    assert check_recordable(toy_repo.path).commit == toy_repo.head()


def test_recorded_run_refusal_names_every_condition_that_failed(toy_repo):
    toy_repo.commit_off_development()
    toy_repo.modify_tracked_file()
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    message = str(refusal.value)
    assert ("dirty" in message.lower(), "development" in message) == (True, True)


def test_recorded_run_with_no_development_ref_names_it_in_one_refusal_with_the_dirty_tree(toy_repo):
    toy_repo.drop_development()
    toy_repo.modify_tracked_file()
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    message = str(refusal.value)
    assert ("dirty" in message.lower(), "development" in message) == (True, True)


@pytest.mark.parametrize(
    "break_git",
    [
        pytest.param(methodcaller("corrupt_index"), id="status-fails-on-a-corrupt-index"),
        pytest.param(methodcaller("unborn_head"), id="unborn-head"),
        pytest.param(methodcaller("remove_git_directory"), id="not-a-git-repository"),
    ],
)
def test_recorded_run_raises_a_failing_git_instead_of_reading_a_clean_tree(toy_repo, break_git):
    break_git(toy_repo)
    with pytest.raises(subprocess.CalledProcessError, match="git"):
        check_recordable(toy_repo.path)


def test_recorded_run_refusal_does_not_name_a_frozen_data_contract(toy_repo, data_contracts):
    toy_repo.modify_tracked_file()
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert {contract.__name__ for contract in data_contracts} & set(read_words(str(refusal.value))) == set()


@pytest.mark.parametrize("contract", ["Adapter", "Embedder", "EmbeddingCache"])
def test_recorded_run_refusal_does_not_name_a_frozen_protocol(toy_repo, contract):
    toy_repo.modify_tracked_file()
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert contract not in read_words(str(refusal.value))


@pytest.mark.parametrize(
    "contract",
    [
        pytest.param("PartitionStrategy", id="PartitionStrategy"),
        pytest.param("TextBuilder", id="TextBuilder"),
        pytest.param("Retriever", id="Retriever"),
        pytest.param("Filter", id="Filter"),
    ],
)
def test_recorded_run_refusal_does_not_name_a_provisional_contract(toy_repo, contract):
    toy_repo.modify_tracked_file()
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert contract not in read_words(str(refusal.value))
