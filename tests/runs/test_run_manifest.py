"""The manifest a recorded run writes: the start commit, the schema version of each data contract,
the digest of the corpus checksum list, model revisions, the run configuration, costs, the credit
balance before and after, diagnostic counts per code per document, and a status of `complete`,
`partial` (a cell failed, listed with the provider's error) or `stopped` (the spend cap); and a
reader that refuses a manifest written under another manifest contract version, naming both
versions (.spec/p1-harness-core.md, requirements 9, 25, 40 and 42).
"""

import json
from dataclasses import replace

import pytest
from pydantic import ValidationError

from jsonrag.contracts import (
    Diagnostic,
    Edge,
    EmbeddingCacheEntry,
    Hit,
    Segment,
    UnitGraph,
    UnitRecord,
)
from jsonrag_eval.contracts import FailedCell, RunManifest
from jsonrag_eval.runs import RunEnd, finish_run, load_manifest

CHECKSUM_LIST_PATH = "eval/corpus/SHA256SUMS"

PETSTORE = "file:///corpus/openapi/petstore.json"
WEBHOOKS = "file:///corpus/openapi/webhooks.yaml"
LEGACY = "file:///corpus/openapi/legacy-swagger.json"
FUTURE = "file:///corpus/openapi/future.json"

OPERATION_CELL = "operation-bge-small"
BASELINE_CELL = "baseline-bge-small"
REMOTE_OPERATION_CELL = "operation-openai-3-small"
REMOTE_BASELINE_CELL = "baseline-openai-3-small"

MODEL_REVISIONS = {
    "BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    "openai/text-embedding-3-small": "2024-01-25",
}
CONFIG = (
    "[run]\n"
    'partition = "operation"\n'
    "breadcrumb = true\n"
    'embedders = ["BAAI/bge-small-en-v1.5", "openai/text-embedding-3-small"]\n'
)
VERDICT = "Operation partitioning beats the fixed-size baseline on every workload."
PROVIDER_ERROR = "HTTP 503 Service Unavailable: the embedding provider is overloaded"
RATE_LIMIT_ERROR = "HTTP 429 Too Many Requests: rate limit exceeded for openai/text-embedding-3-small"
JSON_BODY_ERROR = (
    "HTTP 400 Bad Request\n"
    '{"error": {"message": "input contains a token the model cannot read: \\"\\u0000\\"", "code": 400}}'
)

DATA_CONTRACTS = [
    pytest.param("Diagnostic", Diagnostic, id="Diagnostic"),
    pytest.param("Edge", Edge, id="Edge"),
    pytest.param("UnitRecord", UnitRecord, id="UnitRecord"),
    pytest.param("UnitGraph", UnitGraph, id="UnitGraph"),
    pytest.param("Segment", Segment, id="Segment"),
    pytest.param("Hit", Hit, id="Hit"),
    pytest.param("EmbeddingCacheEntry", EmbeddingCacheEntry, id="EmbeddingCacheEntry"),
    pytest.param("RunManifest", RunManifest, id="RunManifest"),
]

VERSION_CHANGES = [
    pytest.param(0, 1, id="major-newer"),
    pytest.param(1, 1, id="minor-newer"),
    pytest.param(2, 1, id="patch-newer"),
    pytest.param(1, -1, id="minor-older"),
]


def read_version(contract):
    """The version the code declares for a data contract: the default of its schema_version."""
    return contract.model_fields["schema_version"].default


def move_version_part(version, part, step):
    """The version with one dotted part moved by step: the input of a refusal case."""
    parts = version.split(".")
    parts[part] = str(int(parts[part]) + step)
    return ".".join(parts)


def read_refusal_messages(refusal):
    """The error messages of a refusal, without the echoed input, so a version counts as named only
    when the refusal itself names it."""
    return " | ".join(error["msg"] for error in refusal.value.errors())


def recorded_run_end(commit, **changes):
    """A run that finished both of its cells, with a verdict, changed by the given fields."""
    end = RunEnd(
        commit=commit,
        config=CONFIG,
        model_revisions=MODEL_REVISIONS,
        cost_usd=0.4375,
        credit_before=12.5,
        credit_after=12.0625,
        diagnostics=(),
        tables={
            OPERATION_CELL: "query,recall_at_10\nq-001,0.82\n",
            BASELINE_CELL: "query,recall_at_10\nq-001,0.55\n",
        },
        verdict=VERDICT,
    )
    return replace(end, **changes)


def count_pairs(counts):
    """Diagnostic counts as {frozenset({document, code}): count}, whichever of the two the manifest
    nests first, leaving out zero counts."""
    return {
        frozenset((outer, inner)): count
        for outer, counts_by_inner in counts.items()
        for inner, count in counts_by_inner.items()
        if count != 0
    }


def manifest_payload(schema_version):
    """A manifest as a recorded run that lost one cell would write it, at the version given."""
    return {
        "schema_version": schema_version,
        "commit": "626879883ec21bdc3dfbbbe1b81ff281c1fe719d",
        "schema_versions": {"UnitRecord": "7.3.9", "EmbeddingCacheEntry": "7.3.9"},
        "corpus_digest": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "model_revisions": MODEL_REVISIONS,
        "config": CONFIG,
        "cost_usd": 0.4375,
        "credit_before": 12.5,
        "credit_after": 12.0625,
        "diagnostics": {PETSTORE: {"ref.dangling": 2}},
        "status": "partial",
        "failed_cells": [{"cell": REMOTE_OPERATION_CELL, "error": PROVIDER_ERROR}],
    }


DANGLING_IN_PETSTORE = Diagnostic(
    code="ref.dangling",
    severity="warning",
    document=PETSTORE,
    pointer="/paths/~1pets/get/responses/200/content/application~1json/schema",
    message="#/components/schemas/Pets does not resolve",
)
SECOND_DANGLING_IN_PETSTORE = Diagnostic(
    code="ref.dangling",
    severity="warning",
    document=PETSTORE,
    pointer="/paths/~1pets~1{petId}/get/responses/200/content/application~1json/schema",
    message="#/components/schemas/PetDetail does not resolve",
)
CYCLE_IN_PETSTORE = Diagnostic(
    code="ref.cycle",
    severity="info",
    document=PETSTORE,
    pointer="/components/schemas/Pet/properties/parent",
    message="#/components/schemas/Pet refers back to itself",
)
MISSING_PATHS_IN_LEGACY = Diagnostic(
    code="structure.missing_paths",
    severity="warning",
    document=LEGACY,
    pointer="",
    message="swagger 2.0 requires a paths object",
)
MISSING_PATHS_IN_WEBHOOKS = Diagnostic(
    code="structure.missing_paths",
    severity="info",
    document=WEBHOOKS,
    pointer="",
    message="openapi 3.1 makes the paths object optional",
)
UNKNOWN_VERSION_IN_FUTURE = Diagnostic(
    code="version.unknown",
    severity="warning",
    document=FUTURE,
    pointer="/openapi",
    message="openapi 3.9.0 is not a version this adapter reads",
)

DIAGNOSTIC_COUNTS = [
    pytest.param((), {}, id="no-diagnostics"),
    pytest.param(
        (DANGLING_IN_PETSTORE,),
        {frozenset({PETSTORE, "ref.dangling"}): 1},
        id="one-diagnostic",
    ),
    pytest.param(
        (DANGLING_IN_PETSTORE, SECOND_DANGLING_IN_PETSTORE),
        {frozenset({PETSTORE, "ref.dangling"}): 2},
        id="one-code-twice-in-one-document",
    ),
    pytest.param(
        (MISSING_PATHS_IN_LEGACY, MISSING_PATHS_IN_WEBHOOKS),
        {
            frozenset({LEGACY, "structure.missing_paths"}): 1,
            frozenset({WEBHOOKS, "structure.missing_paths"}): 1,
        },
        id="one-code-in-two-documents-at-two-severities",
    ),
    pytest.param(
        (DANGLING_IN_PETSTORE, CYCLE_IN_PETSTORE),
        {
            frozenset({PETSTORE, "ref.dangling"}): 1,
            frozenset({PETSTORE, "ref.cycle"}): 1,
        },
        id="two-codes-in-one-document",
    ),
    pytest.param(
        (
            DANGLING_IN_PETSTORE,
            UNKNOWN_VERSION_IN_FUTURE,
            CYCLE_IN_PETSTORE,
            MISSING_PATHS_IN_LEGACY,
            SECOND_DANGLING_IN_PETSTORE,
        ),
        {
            frozenset({PETSTORE, "ref.dangling"}): 2,
            frozenset({PETSTORE, "ref.cycle"}): 1,
            frozenset({FUTURE, "version.unknown"}): 1,
            frozenset({LEGACY, "structure.missing_paths"}): 1,
        },
        id="mixed-documents-and-codes",
    ),
]


def test_recorded_run_manifest_holds_the_start_commit(toy_repo, run_directory):
    start_commit = toy_repo.head()
    manifest = finish_run(toy_repo.path, run_directory, recorded_run_end(start_commit), recorded=True)
    assert manifest.commit == start_commit


@pytest.mark.parametrize(("name", "contract"), DATA_CONTRACTS)
def test_recorded_run_manifest_holds_the_schema_version_of_each_data_contract(
    toy_repo, run_directory, name, contract
):
    manifest = finish_run(toy_repo.path, run_directory, recorded_run_end(toy_repo.head()), recorded=True)
    assert manifest.schema_versions.get(name) == read_version(contract)


@pytest.mark.parametrize(
    ("checksum_list", "digest"),
    [
        pytest.param(
            "abc",
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
            id="fips-180-2-abc",
        ),
        pytest.param(
            "The quick brown fox jumps over the lazy dog",
            "d7a8fbb307d7809469ca9abcb0082e4f8d5651e46d3cdb762d02d0bf37c9e592",
            id="quick-brown-fox",
        ),
    ],
)
def test_recorded_run_manifest_holds_the_digest_of_the_corpus_checksum_list(
    toy_repo, run_directory, checksum_list, digest
):
    toy_repo.write(CHECKSUM_LIST_PATH, checksum_list)
    start_commit = toy_repo.commit_all("Pin another corpus checksum list")
    manifest = finish_run(toy_repo.path, run_directory, recorded_run_end(start_commit), recorded=True)
    assert manifest.corpus_digest == digest


def test_recorded_run_manifest_holds_the_model_revisions(toy_repo, run_directory):
    manifest = finish_run(toy_repo.path, run_directory, recorded_run_end(toy_repo.head()), recorded=True)
    assert manifest.model_revisions == {
        "BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "openai/text-embedding-3-small": "2024-01-25",
    }


def test_recorded_run_manifest_holds_the_run_configuration(toy_repo, run_directory):
    manifest = finish_run(toy_repo.path, run_directory, recorded_run_end(toy_repo.head()), recorded=True)
    assert manifest.config == CONFIG


@pytest.mark.parametrize(
    ("cost_usd", "credit_before", "credit_after"),
    [
        pytest.param(0.4375, 12.5, 12.0625, id="paid-run"),
        pytest.param(0.0, 12.5, 12.5, id="free-run"),
    ],
)
def test_recorded_run_manifest_holds_the_cost_and_the_credit_balance_before_and_after(
    toy_repo, run_directory, cost_usd, credit_before, credit_after
):
    end = recorded_run_end(
        toy_repo.head(), cost_usd=cost_usd, credit_before=credit_before, credit_after=credit_after
    )
    manifest = finish_run(toy_repo.path, run_directory, end, recorded=True)
    assert (manifest.cost_usd, manifest.credit_before, manifest.credit_after) == pytest.approx(
        (cost_usd, credit_before, credit_after)
    )


@pytest.mark.parametrize(("diagnostics", "counts"), DIAGNOSTIC_COUNTS)
def test_recorded_run_manifest_counts_diagnostics_per_code_per_document(
    toy_repo, run_directory, diagnostics, counts
):
    end = recorded_run_end(toy_repo.head(), diagnostics=diagnostics)
    manifest = finish_run(toy_repo.path, run_directory, end, recorded=True)
    assert count_pairs(manifest.diagnostics) == counts


@pytest.mark.parametrize(
    ("ending", "status"),
    [
        pytest.param({}, "complete", id="every-cell-finished"),
        pytest.param(
            {"failed_cells": (FailedCell(cell=REMOTE_OPERATION_CELL, error=PROVIDER_ERROR),)},
            "partial",
            id="a-cell-failed",
        ),
        pytest.param(
            {
                "failed_cells": (
                    FailedCell(cell=REMOTE_OPERATION_CELL, error=PROVIDER_ERROR),
                    FailedCell(cell=REMOTE_BASELINE_CELL, error=RATE_LIMIT_ERROR),
                ),
                "tables": {},
            },
            "partial",
            id="every-cell-failed",
        ),
        pytest.param(
            {"stopped": True, "tables": {OPERATION_CELL: "query,recall_at_10\nq-001,0.82\n"}},
            "stopped",
            id="spend-cap",
        ),
    ],
)
def test_recorded_run_manifest_status_names_how_the_run_ended(toy_repo, run_directory, ending, status):
    end = recorded_run_end(toy_repo.head(), **ending)
    manifest = finish_run(toy_repo.path, run_directory, end, recorded=True)
    assert manifest.status == status


@pytest.mark.parametrize(
    ("ending", "listed"),
    [
        pytest.param({}, [], id="no-cell-failed"),
        pytest.param(
            {"failed_cells": (FailedCell(cell=REMOTE_OPERATION_CELL, error=PROVIDER_ERROR),)},
            [(REMOTE_OPERATION_CELL, PROVIDER_ERROR)],
            id="one-cell-failed",
        ),
        pytest.param(
            {
                "failed_cells": (
                    FailedCell(cell=REMOTE_OPERATION_CELL, error=PROVIDER_ERROR),
                    FailedCell(cell=REMOTE_BASELINE_CELL, error=RATE_LIMIT_ERROR),
                ),
            },
            [(REMOTE_BASELINE_CELL, RATE_LIMIT_ERROR), (REMOTE_OPERATION_CELL, PROVIDER_ERROR)],
            id="two-cells-failed",
        ),
        pytest.param(
            {"failed_cells": (FailedCell(cell=REMOTE_OPERATION_CELL, error=JSON_BODY_ERROR),)},
            [(REMOTE_OPERATION_CELL, JSON_BODY_ERROR)],
            id="multi-line-json-provider-error",
        ),
    ],
)
def test_recorded_run_manifest_lists_each_failed_cell_with_the_provider_error(
    toy_repo, run_directory, ending, listed
):
    end = recorded_run_end(toy_repo.head(), **ending)
    manifest = finish_run(toy_repo.path, run_directory, end, recorded=True)
    assert sorted((failed.cell, failed.error) for failed in manifest.failed_cells) == listed


def test_manifest_reader_loads_a_manifest_written_at_its_own_contract_version(tmp_path):
    written = manifest_payload(read_version(RunManifest))
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(written), encoding="utf-8")
    loaded = load_manifest(path)
    assert json.loads(loaded.model_dump_json()) == written


@pytest.mark.parametrize(("part", "step"), VERSION_CHANGES)
def test_manifest_reader_refuses_a_manifest_at_another_contract_version_naming_both(tmp_path, part, step):
    reader_version = read_version(RunManifest)
    written_version = move_version_part(reader_version, part, step)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest_payload(written_version)), encoding="utf-8")
    with pytest.raises(ValidationError) as refusal:
        load_manifest(path)
    messages = read_refusal_messages(refusal)
    assert (written_version in messages, reader_version in messages) == (True, True)
