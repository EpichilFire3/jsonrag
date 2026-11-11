"""What a run writes when it ends. A scratch run writes no result table, manifest or verdict, from
any tree. A recorded run writes the result tables of its cells, its manifest and, when every cell
finished, its verdict. A recorded run in which a cell failed with a provider's error, or which the
spend cap stopped, writes the tables of the cells that finished and its manifest, and no verdict
(.spec/p1-harness-core.md, requirements 24, 25, 40 and 42).

The spec names no file, so what a run wrote is found by content anywhere under its directory: a
table by its text, the verdict by its text, the manifest as a parsed JSON document.
"""

import json
from dataclasses import replace

import pytest

from jsonrag.contracts import Diagnostic
from jsonrag_eval.contracts import FailedCell
from jsonrag_eval.runs import RunEnd, finish_run

OPERATION_CELL = "operation-bge-small"
BASELINE_CELL = "baseline-bge-small"
REMOTE_CELL = "operation-openai-3-small"

OPERATION_TABLE = "query,recall_at_10,ndcg_at_10\nq-001,0.82,0.71\nq-002,0.64,0.58\n"
BASELINE_TABLE = "query,recall_at_10,ndcg_at_10\nq-001,0.55,0.49\nq-002,0.41,0.37\n"
VERDICT = "Operation partitioning beats the fixed-size baseline on every workload."
PROVIDER_ERROR = "HTTP 503 Service Unavailable: the embedding provider is overloaded"

FAILED_CELL_ENDING = {"failed_cells": (FailedCell(cell=REMOTE_CELL, error=PROVIDER_ERROR),)}
SPEND_CAP_ENDING = {"stopped": True, "tables": {OPERATION_CELL: OPERATION_TABLE}}


def complete_run_end(commit):
    """A run that finished both of its cells, with a verdict."""
    return RunEnd(
        commit=commit,
        config='partition = "operation"\nembedder = "BAAI/bge-small-en-v1.5"\n',
        model_revisions={"BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"},
        cost_usd=0.4375,
        credit_before=12.5,
        credit_after=12.0625,
        diagnostics=(
            Diagnostic(
                code="ref.dangling",
                severity="warning",
                document="file:///corpus/openapi/petstore.json",
                pointer="/paths/~1pets/get/responses/200/content/application~1json/schema",
                message="#/components/schemas/Pets does not resolve",
            ),
        ),
        tables={OPERATION_CELL: OPERATION_TABLE, BASELINE_CELL: BASELINE_TABLE},
        verdict=VERDICT,
    )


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


def parse_json(content):
    """The JSON document a file holds, or None when it holds something else."""
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return None


def read_json_documents(directory):
    """What each file under the run directory holds as a JSON document, None for the others."""
    return [parse_json(content) for content in read_written_texts(directory)]


# Working trees for a scratch run.


def leave_the_tree_as_committed(repo):
    """A clean tree at the tip of development."""


def modify_a_tracked_file(repo):
    repo.write("README.md", "Edited after the last commit.\n")


def commit_on_a_branch_development_has_not_merged(repo):
    repo.git("checkout", "--quiet", "-b", "feat/toy-experiment")
    repo.write("experiment.toml", 'partition = "operation"\n')
    repo.commit_all("Try an experiment development has not merged")


@pytest.mark.parametrize(
    "shape_the_tree",
    [
        pytest.param(leave_the_tree_as_committed, id="clean-at-development"),
        pytest.param(modify_a_tracked_file, id="dirty-tree"),
        pytest.param(commit_on_a_branch_development_has_not_merged, id="head-not-reachable-from-development"),
    ],
)
def test_scratch_run_writes_no_table_manifest_or_verdict_from_any_tree(toy_repo, run_directory, shape_the_tree):
    shape_the_tree(toy_repo)
    end = complete_run_end(toy_repo.head())
    finish_run(toy_repo.path, run_directory, end, recorded=False)
    assert sorted(run_directory.rglob("*")) == []


@pytest.mark.parametrize(
    ("ending", "finished_tables"),
    [
        pytest.param({}, [OPERATION_TABLE, BASELINE_TABLE], id="complete"),
        pytest.param(FAILED_CELL_ENDING, [OPERATION_TABLE, BASELINE_TABLE], id="failed-cell"),
        pytest.param(SPEND_CAP_ENDING, [OPERATION_TABLE], id="spend-cap"),
    ],
)
def test_recorded_run_writes_the_tables_of_the_cells_that_finished(toy_repo, run_directory, ending, finished_tables):
    end = replace(complete_run_end(toy_repo.head()), **ending)
    finish_run(toy_repo.path, run_directory, end, recorded=True)
    assert find_written(run_directory, finished_tables) == finished_tables


@pytest.mark.parametrize(
    "ending",
    [
        pytest.param({}, id="complete"),
        pytest.param(FAILED_CELL_ENDING, id="failed-cell"),
        pytest.param(SPEND_CAP_ENDING, id="spend-cap"),
    ],
)
def test_recorded_run_writes_the_manifest_it_returns(toy_repo, run_directory, ending):
    end = replace(complete_run_end(toy_repo.head()), **ending)
    manifest = finish_run(toy_repo.path, run_directory, end, recorded=True)
    assert json.loads(manifest.model_dump_json()) in read_json_documents(run_directory)


def test_recorded_run_that_finished_every_cell_writes_its_verdict(toy_repo, run_directory):
    end = complete_run_end(toy_repo.head())
    finish_run(toy_repo.path, run_directory, end, recorded=True)
    assert find_written(run_directory, [VERDICT]) == [VERDICT]


@pytest.mark.parametrize(
    "ending",
    [
        pytest.param(FAILED_CELL_ENDING, id="failed-cell"),
        pytest.param(SPEND_CAP_ENDING, id="spend-cap"),
    ],
)
def test_recorded_run_that_did_not_finish_every_cell_writes_no_verdict(toy_repo, run_directory, ending):
    end = replace(complete_run_end(toy_repo.head()), **ending)
    finish_run(toy_repo.path, run_directory, end, recorded=True)
    assert find_written(run_directory, [VERDICT]) == []
