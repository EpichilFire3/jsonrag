"""Each data contract is versioned on its own, every serialised object carries the schema_version
of its own contract, and a reader refuses an artifact whose version differs from the code's, in
the major version or in any part while at 0.x, naming both versions and never reinterpreting it
(.spec/p1-harness-core.md, requirements 10 and 11, failure 46)."""

import json

import pytest
from pydantic import ValidationError

from jsonrag.contracts import (
    Diagnostic,
    Edge,
    EmbeddingCacheEntry,
    Hit,
    InheritedValue,
    Position,
    Segment,
    UnitGraph,
    UnitRecord,
)
from jsonrag_eval.contracts import RunManifest

DATA_CONTRACTS = [Diagnostic, Edge, UnitRecord, UnitGraph, Segment, Hit, EmbeddingCacheEntry, RunManifest]

VERSION_CHANGES = [
    pytest.param(0, 1, id="major-newer"),
    pytest.param(1, 1, id="minor-newer"),
    pytest.param(2, 1, id="patch-newer"),
    pytest.param(1, -1, id="minor-older"),
]


def _name(contract):
    return contract.__name__


def _version(contract):
    """The version the code declares for a contract: the default of its schema_version field."""
    return contract.model_fields["schema_version"].default


def _differing(version, part, step):
    """The version with one dotted part moved by step: the input of a refusal case."""
    parts = version.split(".")
    parts[part] = str(int(parts[part]) + step)
    return ".".join(parts)


def _messages(refusal):
    """The error messages of a refusal, without the echoed input."""
    return " | ".join(error["msg"] for error in refusal.value.errors())


class _UnitRecordAfterBump(UnitRecord):
    """The unit record contract after a version bump, declared the way every contract declares it."""

    schema_version: str = _differing(_version(UnitRecord), 1, 1)


@pytest.mark.parametrize("contract", DATA_CONTRACTS, ids=_name)
def test_data_contract_is_at_a_0x_version_while_the_harness_is_built(contract):
    assert _version(contract).startswith("0.")


@pytest.mark.parametrize("contract", DATA_CONTRACTS, ids=_name)
def test_serialised_data_contract_carries_its_own_schema_version(contract, contract_payloads):
    built_without_a_version = dict(contract_payloads[contract])
    del built_without_a_version["schema_version"]
    serialised = json.loads(contract.model_validate(built_without_a_version).model_dump_json())
    assert serialised["schema_version"] == _version(contract)


def test_serialised_unit_graph_carries_each_nested_contracts_own_version():
    document = "file:///corpus/openapi/petstore.json"
    path_item = f"{document}#/paths/~1pets"
    operation = f"{document}#/paths/~1pets/get"
    graph = UnitGraph(
        document=document,
        sha256="9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        units=(
            UnitRecord(
                id=operation,
                type="operation",
                display_name="GET /pets",
                version="3.0.3",
                parent=path_item,
                children=(),
                filterable={},
                text={"/summary": "List all pets"},
                other={"/security": ()},
                inherited=(
                    InheritedValue(source=path_item, path="/parameters/0/name", leaf_class="V", value="limit"),
                ),
                edges=(
                    Edge(type="parent", source=operation, path=None, reference=None, target=path_item, cycle=None),
                ),
                size=87,
                position=Position(line=12, column=7),
            ),
        ),
        diagnostics=(
            Diagnostic(
                code="version.unknown",
                severity="warning",
                document=document,
                pointer="/openapi",
                message="openapi 3.9.0 is not a version this adapter reads",
            ),
        ),
    )
    serialised = json.loads(graph.model_dump_json())
    assert (
        serialised["schema_version"],
        serialised["units"][0]["schema_version"],
        serialised["units"][0]["edges"][0]["schema_version"],
        serialised["diagnostics"][0]["schema_version"],
    ) == (_version(UnitGraph), _version(UnitRecord), _version(Edge), _version(Diagnostic))


@pytest.mark.parametrize("contract", DATA_CONTRACTS, ids=_name)
def test_reader_accepts_an_artifact_at_the_code_version_unchanged(contract, contract_payloads):
    written = contract_payloads[contract]
    loaded = contract.model_validate_json(json.dumps(written))
    assert json.loads(loaded.model_dump_json()) == written


@pytest.mark.parametrize("contract", DATA_CONTRACTS, ids=_name)
@pytest.mark.parametrize(("part", "step"), VERSION_CHANGES)
def test_reader_refuses_an_artifact_at_another_version_naming_both(contract, part, step, contract_payloads):
    code_version = _version(contract)
    artifact_version = _differing(code_version, part, step)
    artifact = json.dumps({**contract_payloads[contract], "schema_version": artifact_version})
    with pytest.raises(ValidationError) as refusal:
        contract.model_validate_json(artifact)
    messages = _messages(refusal)
    assert artifact_version in messages
    assert code_version in messages


def test_reader_refuses_a_unit_graph_holding_a_unit_record_at_another_version(contract_payloads):
    graph = contract_payloads[UnitGraph]
    code_version = _version(UnitRecord)
    record_version = _differing(code_version, 1, 1)
    units = [*graph["units"][:2], {**graph["units"][2], "schema_version": record_version}, *graph["units"][3:]]
    artifact = json.dumps({**graph, "units": units})
    with pytest.raises(ValidationError) as refusal:
        UnitGraph.model_validate_json(artifact)
    messages = _messages(refusal)
    assert record_version in messages
    assert code_version in messages


def test_unit_record_bump_refuses_unit_records_written_before_it(contract_payloads):
    written_before = json.dumps(contract_payloads[UnitRecord])
    with pytest.raises(ValidationError) as refusal:
        _UnitRecordAfterBump.model_validate_json(written_before)
    messages = _messages(refusal)
    assert _version(UnitRecord) in messages
    assert _version(_UnitRecordAfterBump) in messages


def test_unit_record_bump_leaves_embedding_cache_entries_written_before_it_valid(contract_payloads):
    written_before = contract_payloads[EmbeddingCacheEntry]
    loaded = EmbeddingCacheEntry.model_validate_json(json.dumps(written_before))
    assert json.loads(loaded.model_dump_json()) == written_before
