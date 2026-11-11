"""A recorded run starts only when the working tree is clean, HEAD is reachable from `development`,
and no contract of the frozen tier is still at a 0.x version; otherwise it refuses to start and
says which condition failed. A git that fails is never read as a clean tree
(.spec/p1-harness-core.md, requirements 24 and 41).

Every frozen-tier contract is at 0.x until PHC-08 sets the tier to 1.0 (the suites in
tests/contracts assert this), so at this commit every recorded run refuses. A test of the tree or of
the branch therefore asserts what the refusal says: the condition that failed is named, and a
condition that holds is not.
"""

import re
import subprocess
from operator import methodcaller

import pytest

from jsonrag.contracts import (
    Diagnostic,
    Edge,
    EmbeddingCacheEntry,
    Hit,
    Segment,
    UnitGraph,
    UnitRecord,
)
from jsonrag.protocols import VERSIONS, Adapter, Embedder, EmbeddingCache
from jsonrag_eval.contracts import RunManifest
from jsonrag_eval.runs import RunRefused, check_recordable

FROZEN_DATA_CONTRACTS = [
    pytest.param("Diagnostic", Diagnostic, id="Diagnostic"),
    pytest.param("Edge", Edge, id="Edge"),
    pytest.param("UnitRecord", UnitRecord, id="UnitRecord"),
    pytest.param("UnitGraph", UnitGraph, id="UnitGraph"),
    pytest.param("Segment", Segment, id="Segment"),
    pytest.param("Hit", Hit, id="Hit"),
    pytest.param("EmbeddingCacheEntry", EmbeddingCacheEntry, id="EmbeddingCacheEntry"),
    pytest.param("RunManifest", RunManifest, id="RunManifest"),
]

FROZEN_PROTOCOLS = [
    pytest.param("Adapter", Adapter, id="Adapter"),
    pytest.param("Embedder", Embedder, id="Embedder"),
    pytest.param("EmbeddingCache", EmbeddingCache, id="EmbeddingCache"),
]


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
def test_recorded_run_refusal_on_a_clean_tree_does_not_call_the_tree_dirty(toy_repo, arrange):
    arrange(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert "dirty" not in str(refusal.value).lower()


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
def test_recorded_run_refusal_at_a_head_reachable_from_development_does_not_name_development(toy_repo, arrange):
    arrange(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert "development" not in str(refusal.value)


def test_recorded_run_refusal_names_every_condition_that_failed(toy_repo):
    toy_repo.commit_off_development()
    toy_repo.modify_tracked_file()
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    message = str(refusal.value)
    assert ("dirty" in message.lower(), "development" in message) == (True, True)


def test_recorded_run_with_no_development_ref_names_it_in_one_refusal_with_the_dirty_tree_and_0x_contracts(
    toy_repo, read_version
):
    version = read_version(UnitRecord)
    assert version.startswith("0."), "this case needs UnitRecord at 0.x; PHC-08 moves the frozen tier to 1.0"
    toy_repo.drop_development()
    toy_repo.modify_tracked_file()
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    message = str(refusal.value)
    assert (
        "dirty" in message.lower(),
        "development" in message,
        "UnitRecord" in read_words(message),
        version in message,
    ) == (True, True, True, True)


@pytest.mark.parametrize(
    "break_git",
    [
        pytest.param(methodcaller("corrupt_index"), id="status-fails-on-a-corrupt-index"),
        pytest.param(methodcaller("unborn_head"), id="rev-parse-fails-on-an-unborn-head"),
        pytest.param(methodcaller("remove_git_directory"), id="not-a-git-repository"),
    ],
)
def test_recorded_run_raises_a_failing_git_instead_of_reading_a_clean_tree(toy_repo, break_git):
    break_git(toy_repo)
    with pytest.raises(subprocess.CalledProcessError, match="git"):
        check_recordable(toy_repo.path)


@pytest.mark.parametrize(("contract", "declared"), FROZEN_DATA_CONTRACTS)
def test_recorded_run_refuses_while_a_frozen_data_contract_is_at_0x_naming_it_and_its_version(
    toy_repo, read_version, contract, declared
):
    version = read_version(declared)
    assert version.startswith("0."), f"this case needs {contract} at 0.x; PHC-08 moves the frozen tier to 1.0"
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    message = str(refusal.value)
    assert (contract in read_words(message), version in message) == (True, True)


@pytest.mark.parametrize(("contract", "protocol"), FROZEN_PROTOCOLS)
def test_recorded_run_refuses_while_a_frozen_protocol_is_at_0x_naming_it_and_its_version(
    toy_repo, contract, protocol
):
    version = VERSIONS[protocol]
    assert version.startswith("0."), f"this case needs {contract} at 0.x; PHC-08 moves the frozen tier to 1.0"
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    message = str(refusal.value)
    assert (contract in read_words(message), version in message) == (True, True)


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
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert contract not in read_words(str(refusal.value))
