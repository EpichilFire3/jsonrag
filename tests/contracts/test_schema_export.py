"""The JSON Schema of every data contract is exported and committed, and a test fails, naming the
contract, when the code and the committed schema disagree (.spec/p1-harness-core.md,
requirement 11)."""

import pytest
from pydantic import create_model

from jsonrag import contracts as product_contracts
from jsonrag.contracts import (
    Diagnostic,
    Edge,
    EmbeddingCacheEntry,
    Hit,
    Segment,
    UnitGraph,
    UnitRecord,
    stale_schemas,
    write_schemas,
)
from jsonrag_eval import contracts as evaluation_contracts
from jsonrag_eval.contracts import RunManifest

DATA_CONTRACTS = [Diagnostic, Edge, UnitRecord, UnitGraph, Segment, Hit, EmbeddingCacheEntry, RunManifest]


def _changed_after_export(contract):
    """The same contract, under the same name, with a field added after its schema was exported."""
    return create_model(contract.__name__, __base__=contract, added_after_export=(str, ""))


def test_committed_product_schemas_agree_with_the_code():
    assert stale_schemas(product_contracts.CONTRACTS, product_contracts.SCHEMAS) == []


def test_committed_evaluation_schemas_agree_with_the_code():
    assert stale_schemas(evaluation_contracts.CONTRACTS, evaluation_contracts.SCHEMAS) == []


@pytest.mark.parametrize(
    ("contract", "name"),
    [
        pytest.param(Diagnostic, "Diagnostic", id="Diagnostic"),
        pytest.param(Edge, "Edge", id="Edge"),
        pytest.param(UnitRecord, "UnitRecord", id="UnitRecord"),
        pytest.param(UnitGraph, "UnitGraph", id="UnitGraph"),
        pytest.param(Segment, "Segment", id="Segment"),
        pytest.param(Hit, "Hit", id="Hit"),
        pytest.param(EmbeddingCacheEntry, "EmbeddingCacheEntry", id="EmbeddingCacheEntry"),
        pytest.param(RunManifest, "RunManifest", id="RunManifest"),
    ],
)
def test_schema_check_names_a_contract_changed_without_re_export(contract, name, tmp_path):
    write_schemas([contract], tmp_path)
    assert stale_schemas([_changed_after_export(contract)], tmp_path) == [name]


def test_schema_check_names_only_the_contract_that_changed(tmp_path):
    write_schemas(DATA_CONTRACTS, tmp_path)
    checked = [
        Diagnostic,
        Edge,
        UnitRecord,
        UnitGraph,
        Segment,
        _changed_after_export(Hit),
        EmbeddingCacheEntry,
        RunManifest,
    ]
    assert stale_schemas(checked, tmp_path) == ["Hit"]


def test_schema_check_names_a_contract_whose_schema_was_never_exported(tmp_path):
    assert stale_schemas([Hit], tmp_path) == ["Hit"]


def test_schema_check_names_a_contract_whose_exported_schema_was_edited(tmp_path):
    write_schemas([Hit], tmp_path)
    (tmp_path / "Hit.json").write_text("{}\n", encoding="utf-8")
    assert stale_schemas([Hit], tmp_path) == ["Hit"]


def test_freshly_exported_schemas_pass_the_schema_check(tmp_path):
    write_schemas(DATA_CONTRACTS, tmp_path)
    assert stale_schemas(DATA_CONTRACTS, tmp_path) == []
