"""The frozen tier is at version 1.0, the provisional contracts stay provisional, and the rule for a
breaking change after the freeze is written where contract changes are made
(.spec/p1-harness-core.md, requirements 11 and 12; ticket PHC-08 criteria 1, 4 and 5)."""

from pathlib import Path

import pytest

from jsonrag import contracts, protocols, provisional
from jsonrag_eval.runs import read_contract_versions

REPOSITORY = Path(__file__).parents[2]

PROVISIONAL_CONTRACTS = [
    pytest.param("PartitionStrategy", id="PartitionStrategy"),
    pytest.param("TextBuilder", id="TextBuilder"),
    pytest.param("Retriever", id="Retriever"),
    pytest.param("Filter", id="Filter"),
]


def states_the_breaking_change_rule(text):
    """Whether the text names a major version bump and a note: the spec's rule is only that a breaking
    change requires a major version bump with a note."""
    lowered = text.lower()
    return all(word in lowered for word in ("major", "bump", "note"))


def test_every_frozen_contract_the_run_reads_is_at_1_0_0(data_contracts):
    expected = {contract.__name__: "1.0.0" for contract in data_contracts}
    expected.update({"Adapter": "1.0.0", "Embedder": "1.0.0", "EmbeddingCache": "1.0.0"})
    assert read_contract_versions() == expected


@pytest.mark.parametrize("contract", PROVISIONAL_CONTRACTS)
def test_provisional_contract_stays_in_the_provisional_module(contract):
    assert (hasattr(provisional, contract), hasattr(protocols, contract), hasattr(contracts, contract)) == (
        True,
        False,
        False,
    )


@pytest.mark.parametrize("contract", PROVISIONAL_CONTRACTS)
def test_provisional_contract_is_not_given_a_frozen_version(contract):
    assert contract not in read_contract_versions()


def test_the_breaking_change_rule_is_written_in_the_contracts_module():
    assert states_the_breaking_change_rule(contracts.__doc__ or "") is True


def test_the_breaking_change_rule_is_written_in_the_architecture_document():
    text = (REPOSITORY / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    assert states_the_breaking_change_rule(text) is True
