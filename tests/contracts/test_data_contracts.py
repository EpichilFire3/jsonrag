"""Every data contract is a frozen pydantic v2 model, and each package lists its data contracts so
their schemas are exported and checked (.spec/p1-harness-core.md, requirements 10 and 11)."""

import pytest
from pydantic import BaseModel, ValidationError

from jsonrag import contracts as product_contracts
from jsonrag.contracts import (
    Diagnostic,
    Edge,
    EmbeddingCacheEntry,
    Hit,
    Segment,
    UnitGraph,
    UnitRecord,
)
from jsonrag_eval import contracts as evaluation_contracts
from jsonrag_eval.contracts import RunManifest

DATA_CONTRACTS = [Diagnostic, Edge, UnitRecord, UnitGraph, Segment, Hit, EmbeddingCacheEntry, RunManifest]


def _name(contract):
    return contract.__name__


def test_product_contract_list_names_every_product_data_contract():
    assert set(product_contracts.CONTRACTS) == {
        Diagnostic,
        Edge,
        UnitRecord,
        UnitGraph,
        Segment,
        Hit,
        EmbeddingCacheEntry,
    }


def test_evaluation_contract_list_names_the_run_manifest():
    assert set(evaluation_contracts.CONTRACTS) == {RunManifest}


@pytest.mark.parametrize("contract", DATA_CONTRACTS, ids=_name)
def test_data_contract_is_a_pydantic_model(contract):
    assert issubclass(contract, BaseModel)


@pytest.mark.parametrize("contract", DATA_CONTRACTS, ids=_name)
def test_data_contract_instance_refuses_attribute_assignment(contract, contract_payloads):
    instance = contract.model_validate(contract_payloads[contract])
    with pytest.raises(ValidationError) as refusal:
        instance.schema_version = "9.9.9"
    assert [error["type"] for error in refusal.value.errors()] == ["frozen_instance"]
