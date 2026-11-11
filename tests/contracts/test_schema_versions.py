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
    InheritedValue,
    Position,
    UnitGraph,
    UnitRecord,
)

VERSION_CHANGES = [
    pytest.param(0, 1, id="major-newer"),
    pytest.param(1, 1, id="minor-newer"),
    pytest.param(2, 1, id="patch-newer"),
    pytest.param(1, -1, id="minor-older"),
]


def read_refusal_messages(refusal):
    """The error messages of a refusal, without the echoed input."""
    return " | ".join(error["msg"] for error in refusal.value.errors())


def test_data_contract_is_at_a_0x_version_while_the_harness_is_built(data_contract, read_version):
    assert read_version(data_contract).startswith("0.")


def test_serialised_data_contract_carries_its_own_schema_version(data_contract, contract_payloads, read_version):
    unversioned = dict(contract_payloads[data_contract])
    del unversioned["schema_version"]
    serialised = json.loads(data_contract.model_validate(unversioned).model_dump_json())
    assert serialised["schema_version"] == read_version(data_contract)


def test_serialised_unit_graph_carries_each_nested_contracts_own_version(read_version):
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
    ) == (read_version(UnitGraph), read_version(UnitRecord), read_version(Edge), read_version(Diagnostic))


def test_reader_accepts_an_artifact_at_the_code_version_unchanged(data_contract, contract_payloads):
    written = contract_payloads[data_contract]
    loaded = data_contract.model_validate_json(json.dumps(written))
    assert json.loads(loaded.model_dump_json()) == written


@pytest.mark.parametrize(("part", "step"), VERSION_CHANGES)
def test_reader_refuses_an_artifact_at_another_version_naming_both(
    data_contract, part, step, contract_payloads, read_version, move_version_part
):
    code_version = read_version(data_contract)
    artifact_version = move_version_part(code_version, part, step)
    artifact = json.dumps({**contract_payloads[data_contract], "schema_version": artifact_version})
    with pytest.raises(ValidationError) as refusal:
        data_contract.model_validate_json(artifact)
    messages = read_refusal_messages(refusal)
    assert artifact_version in messages
    assert code_version in messages


def test_reader_refuses_a_unit_graph_holding_a_unit_record_at_another_version(
    contract_payloads, read_version, move_version_part
):
    graph = contract_payloads[UnitGraph]
    code_version = read_version(UnitRecord)
    record_version = move_version_part(code_version, 1, 1)
    units = [*graph["units"][:2], {**graph["units"][2], "schema_version": record_version}, *graph["units"][3:]]
    artifact = json.dumps({**graph, "units": units})
    with pytest.raises(ValidationError) as refusal:
        UnitGraph.model_validate_json(artifact)
    messages = read_refusal_messages(refusal)
    assert record_version in messages
    assert code_version in messages


def test_unit_record_bump_refuses_unit_records_written_before_it(
    contract_payloads, read_version, unit_record_after_bump
):
    written_before = json.dumps(contract_payloads[UnitRecord])
    with pytest.raises(ValidationError) as refusal:
        unit_record_after_bump.model_validate_json(written_before)
    messages = read_refusal_messages(refusal)
    assert read_version(UnitRecord) in messages
    assert read_version(unit_record_after_bump) in messages


def test_unit_record_bump_leaves_embedding_cache_entries_written_before_it_valid(
    contract_payloads, read_version, unit_record_after_bump
):
    # Given: the bump is in effect, so a unit record at the new version reads. Under one version
    # shared by every contract this raises and the test fails.
    bumped_record = {**contract_payloads[UnitRecord], "schema_version": read_version(unit_record_after_bump)}
    unit_record_after_bump.model_validate_json(json.dumps(bumped_record))
    written_before = contract_payloads[EmbeddingCacheEntry]
    loaded = EmbeddingCacheEntry.model_validate_json(json.dumps(written_before))
    assert json.loads(loaded.model_dump_json()) == written_before
