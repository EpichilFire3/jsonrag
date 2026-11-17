"""What a run writes when it ends. A scratch run writes no result table, manifest or verdict, from
any tree. A recorded run writes the result tables of the cells that finished and its manifest,
whether it completed, was partial or was stopped, and never a verdict file: VERDICT.md is written
after the R analysis, by the P1 member, and only for a complete run (.spec/p1-harness-core.md,
requirements 24, 25, 40 and 42; .spec/p1-retrieval-build.md, requirement 14 and Data flow step 9;
ticket #34).

A scratch run is finished without a permit. A recorded run is finished with a RunPermit built here,
because check_recordable refuses every repository while the frozen tier is at 0.x.

The spec names no file, so what a run wrote is found by content anywhere under its directory: a
table by its text, the manifest as whatever RunManifest's reader accepts. A verdict file is found
by name: any file under the directory whose name contains "verdict", in any case.
"""

from operator import methodcaller

import pytest
from pydantic import ValidationError

from jsonrag_eval.contracts import FailedCell, RunManifest
from jsonrag_eval.runs import RunEnd, RunPermit, finish_run

OPERATION_CELL = "operation-bge-small"
BASELINE_CELL = "baseline-bge-small"
REMOTE_CELL = "operation-openai-3-small"

OPERATION_TABLE = "query,recall_at_10,ndcg_at_10\nq-001,0.82,0.71\nq-002,0.64,0.58\n"
BASELINE_TABLE = "query,recall_at_10,ndcg_at_10\nq-001,0.55,0.49\nq-002,0.41,0.37\n"
PROVIDER_ERROR = "HTTP 503 Service Unavailable: the embedding provider is overloaded"

COMPLETE = {"tables": {OPERATION_CELL: OPERATION_TABLE, BASELINE_CELL: BASELINE_TABLE}}
FAILED_CELL = {
    "tables": {OPERATION_CELL: OPERATION_TABLE, BASELINE_CELL: BASELINE_TABLE},
    "failed_cells": (FailedCell(cell=REMOTE_CELL, error=PROVIDER_ERROR),),
}
SPEND_CAP = {"tables": {OPERATION_CELL: OPERATION_TABLE}, "stopped": True}
FAILED_CELL_THEN_SPEND_CAP = {
    "tables": {OPERATION_CELL: OPERATION_TABLE},
    "failed_cells": (FailedCell(cell=REMOTE_CELL, error=PROVIDER_ERROR),),
    "stopped": True,
}


def read_written_texts(directory):
    """The content of every file under the run directory."""
    return [
        path.read_bytes().decode("utf-8", errors="replace")
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    ]


def find_written(directory, texts):
    """The texts, in the order given, that some file under the run directory contains."""
    written = read_written_texts(directory)
    return [text for text in texts if any(text in content for content in written)]


def parse_manifest(content):
    """The manifest a file holds, read through RunManifest's reader, or None when it holds another
    thing."""
    try:
        return RunManifest.model_validate_json(content)
    except ValidationError:
        return None


def read_manifests(directory):
    """What each file under the run directory holds as a manifest, None for the others."""
    return [parse_manifest(content) for content in read_written_texts(directory)]


@pytest.mark.parametrize(
    "arrange",
    [
        pytest.param(methodcaller("leave_as_committed"), id="clean-at-development"),
        pytest.param(methodcaller("modify_tracked_file"), id="dirty-tree"),
        pytest.param(methodcaller("commit_off_development"), id="head-not-reachable-from-development"),
    ],
)
def test_scratch_run_writes_no_table_manifest_or_verdict_from_any_tree(
    toy_repo, run_directory, run_end_fields, arrange
):
    arrange(toy_repo)
    end = RunEnd(**run_end_fields(**COMPLETE))
    finish_run(toy_repo.path, run_directory, end, permit=None)
    assert sorted(run_directory.rglob("*")) == []


@pytest.mark.parametrize(
    ("ending", "finished_tables"),
    [
        pytest.param(COMPLETE, [OPERATION_TABLE, BASELINE_TABLE], id="complete"),
        pytest.param(FAILED_CELL, [OPERATION_TABLE, BASELINE_TABLE], id="failed-cell"),
        pytest.param(SPEND_CAP, [OPERATION_TABLE], id="spend-cap"),
    ],
)
def test_recorded_run_writes_the_tables_of_the_cells_that_finished(
    toy_repo, run_directory, run_end_fields, ending, finished_tables
):
    permit = RunPermit(commit=toy_repo.head())
    finish_run(toy_repo.path, run_directory, RunEnd(**run_end_fields(**ending)), permit=permit)
    assert find_written(run_directory, finished_tables) == finished_tables


@pytest.mark.parametrize(
    "ending",
    [
        pytest.param(COMPLETE, id="complete"),
        pytest.param(FAILED_CELL, id="failed-cell"),
        pytest.param(SPEND_CAP, id="spend-cap"),
    ],
)
def test_recorded_run_writes_the_manifest_it_returns(toy_repo, run_directory, run_end_fields, ending):
    permit = RunPermit(commit=toy_repo.head())
    manifest = finish_run(toy_repo.path, run_directory, RunEnd(**run_end_fields(**ending)), permit=permit)
    assert manifest in read_manifests(run_directory)


def list_verdict_files(directory):
    """The names of the files under the run directory whose name contains "verdict", in any case."""
    return sorted(
        path.name for path in directory.rglob("*") if path.is_file() and "verdict" in path.name.lower()
    )


@pytest.mark.parametrize(
    "ending",
    [
        pytest.param(COMPLETE, id="complete"),
        pytest.param(FAILED_CELL, id="partial"),
        pytest.param(SPEND_CAP, id="stopped"),
        pytest.param(FAILED_CELL_THEN_SPEND_CAP, id="stopped-after-a-failed-cell"),
    ],
)
def test_recorded_run_end_writes_no_verdict_file_for_any_status(
    toy_repo, run_directory, run_end_fields, ending
):
    permit = RunPermit(commit=toy_repo.head())
    manifest = finish_run(toy_repo.path, run_directory, RunEnd(**run_end_fields(**ending)), permit=permit)
    assert manifest in read_manifests(run_directory)
    assert list_verdict_files(run_directory) == []
