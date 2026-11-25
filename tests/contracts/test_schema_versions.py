"""Each data contract is versioned on its own, every serialised object carries the schema_version
of its own contract, and a reader refuses an artifact whose version differs from the code's, in
the major version or in any part while at 0.x, naming both versions and never reinterpreting it
(.spec/p1-harness-core.md, requirements 10 and 11, failure 46)."""

import json

import pytest
from pairing import paired
from pydantic import ValidationError

from jsonrag import contracts as product_contracts
from jsonrag.contracts import (
    Diagnostic,
    Edge,
    EmbeddingCacheEntry,
    InheritedValue,
    Position,
    UnitGraph,
    UnitRecord,
)
from jsonrag_eval import contracts as evaluation_contracts

CODE_VERSION = "1.0.0"

REFUSED_VERSIONS = [
    pytest.param("2.0.0", id="major-newer"),
    pytest.param("0.1.0", id="the-0x-version-before-the-freeze"),
    pytest.param("0.9.0", id="any-0x-minor"),
    pytest.param("0.0.0", id="0.0.0"),
]

ACCEPTED_VERSIONS = [
    pytest.param("1.1.0", id="minor-newer"),
    pytest.param("1.0.1", id="patch-newer"),
    pytest.param("1.7.3", id="minor-and-patch-newer"),
]

# The version rule is one validator every contract inherits, so the contract and the version are paired
# (each contract once, each version once) rather than crossed.
CONTRACTS = [
    pytest.param(contract, id=contract.__name__)
    for contract in (*product_contracts.CONTRACTS, *evaluation_contracts.CONTRACTS)
]


def test_data_contract_is_frozen_at_version_1_0(data_contract, read_version):
    assert read_version(data_contract) == CODE_VERSION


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
                inherited=(InheritedValue(source=path_item, path="/parameters/0/name", leaf_class="V", value="limit"),),
                edges=(Edge(type="parent", source=operation, path=None, reference=None, target=path_item, cycle=None),),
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


@pytest.mark.parametrize(("contract", "artifact_version"), paired(CONTRACTS, REFUSED_VERSIONS))
def test_reader_at_1_0_refuses_an_artifact_at_another_major_or_at_0x_naming_both(
    contract, artifact_version, contract_payloads, read_refusal_messages
):
    artifact = json.dumps({**contract_payloads[contract], "schema_version": artifact_version})
    with pytest.raises(ValidationError) as refusal:
        contract.model_validate_json(artifact)
    messages = read_refusal_messages(refusal)
    assert (artifact_version in messages, CODE_VERSION in messages) == (True, True)


@pytest.mark.parametrize(("contract", "artifact_version"), paired(CONTRACTS, ACCEPTED_VERSIONS))
def test_reader_at_1_0_loads_an_artifact_at_the_same_major_version(contract, artifact_version, contract_payloads):
    written = contract_payloads[contract]
    loaded = contract.model_validate_json(json.dumps({**written, "schema_version": artifact_version}))
    fields = json.loads(loaded.model_dump_json())
    assert {name: value for name, value in fields.items() if name != "schema_version"} == {
        name: value for name, value in written.items() if name != "schema_version"
    }


@pytest.mark.parametrize("record_version", REFUSED_VERSIONS)
def test_reader_refuses_a_unit_graph_holding_a_unit_record_at_another_major_or_at_0x(
    contract_payloads, record_version, read_refusal_messages
):
    graph = contract_payloads[UnitGraph]
    units = [*graph["units"][:2], {**graph["units"][2], "schema_version": record_version}, *graph["units"][3:]]
    artifact = json.dumps({**graph, "units": units})
    with pytest.raises(ValidationError) as refusal:
        UnitGraph.model_validate_json(artifact)
    messages = read_refusal_messages(refusal)
    assert (record_version in messages, CODE_VERSION in messages) == (True, True)


def test_unit_record_major_bump_refuses_unit_records_written_before_it(
    contract_payloads, unit_record_after_bump, read_refusal_messages
):
    written_before = json.dumps(contract_payloads[UnitRecord])
    with pytest.raises(ValidationError) as refusal:
        unit_record_after_bump.model_validate_json(written_before)
    messages = read_refusal_messages(refusal)
    assert ("1.0.0" in messages, "2.0.0" in messages) == (True, True)


def test_unit_record_minor_bump_loads_unit_records_written_before_it(contract_payloads, unit_record_after_minor_bump):
    written_before = contract_payloads[UnitRecord]
    loaded = unit_record_after_minor_bump.model_validate_json(json.dumps(written_before))
    assert loaded.id == written_before["id"]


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
