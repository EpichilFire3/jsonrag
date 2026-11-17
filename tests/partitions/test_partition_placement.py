"""The three graph partitions live in the card's experiment code, not in the product package, and implement
the provisional partition strategy contract they import from the product package
(.spec/p1-retrieval-build.md, Technical constraints: "Variant code imports the product package's contracts and
lives outside the product package until promoted"; ticket criterion 10).

The experiment code is the p1_retrieval workspace package; the product package is jsonrag, and
PartitionStrategy is in its provisional tier, jsonrag.provisional. The contract is a typing.Protocol that is
not declared runtime-checkable, so a strategy's subclassing is read from its MRO, as
tests/contracts/test_behaviour_contracts.py reads typing.Protocol from a contract's.
"""

import inspect
from pathlib import Path

import pytest

import jsonrag
from jsonrag import provisional
from p1_retrieval import partitions

STRATEGIES = [
    pytest.param(partitions.OperationPartition, id="operation"),
    pytest.param(partitions.OperationComponentPartition, id="operation-component"),
    pytest.param(partitions.LeafPartition, id="leaf"),
]


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_partition_strategy_lives_in_the_card_experiment_package(strategy):
    source = Path(inspect.getsourcefile(strategy)).resolve()
    product_directories = [Path(location).resolve() for location in jsonrag.__path__]
    assert (strategy.__module__, [directory for directory in product_directories if directory in source.parents]) == (
        "p1_retrieval.partitions",
        [],
    )


def test_partitions_module_imports_the_partition_strategy_contract_from_the_product_package():
    assert partitions.PartitionStrategy is provisional.PartitionStrategy


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_partition_strategy_subclasses_the_product_provisional_contract(strategy):
    assert provisional.PartitionStrategy in strategy.__mro__
