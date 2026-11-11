"""A recorded run starts only when the working tree is clean, HEAD is reachable from `development`,
and no contract of the frozen tier is still at a 0.x version; otherwise it refuses to start and
says which condition failed (.spec/p1-harness-core.md, requirements 24 and 41).

Every frozen-tier contract is at 0.x until PHC-08 sets the tier to 1.0 (the suites in
tests/contracts assert this), so at this commit every recorded run refuses. A test of the tree or of
the branch therefore asserts what the refusal says: the condition that failed is named, and a
condition that holds is not.
"""

import re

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


def read_version(contract):
    """The version the code declares for a data contract: the default of its schema_version."""
    return contract.model_fields["schema_version"].default


def read_words(message):
    """The words of a refusal message, so a contract name is matched whole."""
    return re.findall(r"\w+", message)


FROZEN_TIER = [
    pytest.param("Diagnostic", read_version(Diagnostic), id="Diagnostic"),
    pytest.param("Edge", read_version(Edge), id="Edge"),
    pytest.param("UnitRecord", read_version(UnitRecord), id="UnitRecord"),
    pytest.param("UnitGraph", read_version(UnitGraph), id="UnitGraph"),
    pytest.param("Segment", read_version(Segment), id="Segment"),
    pytest.param("Hit", read_version(Hit), id="Hit"),
    pytest.param("EmbeddingCacheEntry", read_version(EmbeddingCacheEntry), id="EmbeddingCacheEntry"),
    pytest.param("RunManifest", read_version(RunManifest), id="RunManifest"),
    pytest.param("Adapter", VERSIONS[Adapter], id="Adapter"),
    pytest.param("Embedder", VERSIONS[Embedder], id="Embedder"),
    pytest.param("EmbeddingCache", VERSIONS[EmbeddingCache], id="EmbeddingCache"),
]


# Working trees. Each leaves HEAD at the tip of development.


def modify_a_tracked_file(repo):
    repo.write("README.md", "Edited after the last commit.\n")


def stage_a_change(repo):
    repo.write("README.md", "Edited and staged, never committed.\n")
    repo.git("add", "README.md")


def add_an_untracked_file(repo):
    repo.write("notes.txt", "Scratch notes, never added.\n")


def delete_a_tracked_file(repo):
    (repo.path / "README.md").unlink()


def leave_the_tree_as_committed(repo):
    """The tree exactly as the last commit left it."""


def add_a_file_under_the_ignored_corpus_directory(repo):
    repo.write("eval/corpus/data/openapi/petstore.json", '{"openapi": "3.0.3"}\n')


# HEAD positions. Each leaves the tree clean.


def commit_on_a_branch_development_has_not_merged(repo):
    repo.git("checkout", "--quiet", "-b", "feat/toy-experiment")
    repo.write("experiment.toml", 'partition = "operation"\n')
    repo.commit_all("Try an experiment development has not merged")


def commit_on_an_orphan_history(repo):
    repo.git("checkout", "--quiet", "--orphan", "unrelated")
    repo.write("unrelated.txt", "A history that shares no commit with development.\n")
    repo.commit_all("Start a history unrelated to development")


def rename_development_to_main(repo):
    repo.git("branch", "--move", "development", "main")


def stay_at_the_tip_of_development(repo):
    """HEAD is the commit development points at."""


def detach_at_an_older_commit_of_development(repo):
    repo.write("CHANGELOG.md", "A second commit on development.\n")
    repo.commit_all("Move development on")
    repo.git("checkout", "--quiet", "--detach", "HEAD~1")


def check_out_a_branch_development_merged_and_moved_past(repo):
    repo.git("checkout", "--quiet", "-b", "feat/merged-experiment")
    repo.write("experiment.toml", 'partition = "operation"\n')
    repo.commit_all("Add an experiment development will merge")
    repo.git("checkout", "--quiet", "development")
    repo.git("merge", "--quiet", "--ff-only", "feat/merged-experiment")
    repo.write("CHANGELOG.md", "Development moved past the merge.\n")
    repo.commit_all("Move development past the merge")
    repo.git("checkout", "--quiet", "feat/merged-experiment")


@pytest.mark.parametrize(
    "make_the_tree_dirty",
    [
        pytest.param(modify_a_tracked_file, id="modified-tracked-file"),
        pytest.param(stage_a_change, id="staged-change"),
        pytest.param(add_an_untracked_file, id="untracked-file"),
        pytest.param(delete_a_tracked_file, id="deleted-tracked-file"),
    ],
)
def test_recorded_run_refuses_a_dirty_tree_saying_the_tree_is_dirty(toy_repo, make_the_tree_dirty):
    make_the_tree_dirty(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert "dirty" in str(refusal.value).lower()


@pytest.mark.parametrize(
    "keep_the_tree_clean",
    [
        pytest.param(leave_the_tree_as_committed, id="as-committed"),
        pytest.param(add_a_file_under_the_ignored_corpus_directory, id="ignored-corpus-file"),
    ],
)
def test_recorded_run_refusal_on_a_clean_tree_does_not_call_the_tree_dirty(toy_repo, keep_the_tree_clean):
    keep_the_tree_clean(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert "dirty" not in str(refusal.value).lower()


@pytest.mark.parametrize(
    "move_head_off_development",
    [
        pytest.param(commit_on_a_branch_development_has_not_merged, id="unmerged-branch-commit"),
        pytest.param(commit_on_an_orphan_history, id="orphan-history"),
        pytest.param(rename_development_to_main, id="no-development-branch"),
    ],
)
def test_recorded_run_refuses_a_head_not_reachable_from_development_naming_development(
    toy_repo, move_head_off_development
):
    move_head_off_development(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert "development" in str(refusal.value)


@pytest.mark.parametrize(
    "keep_head_reachable",
    [
        pytest.param(stay_at_the_tip_of_development, id="development-tip"),
        pytest.param(detach_at_an_older_commit_of_development, id="older-development-commit"),
        pytest.param(check_out_a_branch_development_merged_and_moved_past, id="branch-development-merged"),
    ],
)
def test_recorded_run_refusal_at_a_head_reachable_from_development_does_not_name_development(
    toy_repo, keep_head_reachable
):
    keep_head_reachable(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    assert "development" not in str(refusal.value)


def test_recorded_run_refusal_names_every_condition_that_failed(toy_repo):
    commit_on_a_branch_development_has_not_merged(toy_repo)
    modify_a_tracked_file(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path)
    message = str(refusal.value)
    assert ("dirty" in message.lower(), "development" in message) == (True, True)


@pytest.mark.parametrize(("contract", "version"), FROZEN_TIER)
def test_recorded_run_refuses_while_a_frozen_contract_is_at_0x_naming_the_contract_and_its_version(
    toy_repo, contract, version
):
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
