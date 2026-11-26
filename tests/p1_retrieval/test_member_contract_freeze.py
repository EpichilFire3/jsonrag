"""The per-query result table and per-cell summary contracts are at 1.0 when a recorded run starts, and
the recorded run's version refusal covers them: a member contract still at 0.x refuses the run as a
frozen-tier one does, naming it, and the permit carries the member contracts' versions into the
manifest's schema_versions (ticket #31, criterion 15; orchestrator rulings R21 and R26; implementer
ruling "the member contracts' freeze goes through check_recordable(repo, contracts)";
.spec/p1-retrieval-build.md, Failure 20).

The gate is check_recordable over tests/conftest.py's toy repository, a clean tree at the tip of
`development`, so no other condition fails. The card's entry point calls check_recordable(REPO, CONTRACTS)
on the checkout it is imported from and nothing redirects it (Bundle, round 2, N1), so the gate's
refusals with the member's contracts (criterion 6: dirty tree, HEAD off development) are made here, and
the entry point is never started on a recorded path that could pass the gate. A member contract at another version is declared the way
every contract declares its version, as the schema_version default of a subclass, named so the
refusal can be matched by that name alone.
"""

import re
from operator import methodcaller

import pytest
from pairing import paired

from jsonrag_eval.runs import RunRefused, check_recordable
from p1_retrieval import contracts as member_contracts
from p1_retrieval.contracts import CellSummary, PerQueryRow

FROZEN = "1.0.0"

MEMBER_CONTRACTS = [
    pytest.param(PerQueryRow, id="PerQueryRow"),
    pytest.param(CellSummary, id="CellSummary"),
]

DRAFT_VERSIONS = [
    pytest.param("0.1.0", id="0.1.0-the-version-before-the-freeze"),
    pytest.param("0.9.0", id="0.9.0-any-0x-minor"),
    pytest.param("0.0.1", id="0.0.1"),
]


def read_words(message):
    """The words of a refusal message, so a contract name is matched whole."""
    return re.findall(r"\w+", message)


def declare_at(contract, version):
    """The contract redeclared at another version, as a subclass named <contract>At<version digits>."""

    class Redeclared(contract):
        schema_version: str = version

    Redeclared.__name__ = Redeclared.__qualname__ = f"{contract.__name__}At{version.replace('.', '')}"
    return Redeclared


@pytest.mark.parametrize("contract", MEMBER_CONTRACTS)
def test_member_contract_is_frozen_at_version_1_0(contract, read_version):
    assert read_version(contract) == FROZEN


def test_permit_carries_the_member_contract_versions_for_the_manifest(toy_repo):
    permit = check_recordable(toy_repo.path, member_contracts.CONTRACTS)
    assert {
        contract.__name__: permit.schema_versions[contract.__name__] for contract in member_contracts.CONTRACTS
    } == {contract.__name__: FROZEN for contract in member_contracts.CONTRACTS}


def test_recorded_run_with_member_contracts_at_1_0_gets_a_permit_for_head(toy_repo):
    assert check_recordable(toy_repo.path, member_contracts.CONTRACTS).commit == toy_repo.head()


@pytest.mark.parametrize(("contract", "version"), paired(MEMBER_CONTRACTS, DRAFT_VERSIONS))
def test_recorded_run_refuses_a_member_contract_still_at_0x_naming_it(contract, version, toy_repo):
    draft = declare_at(contract, version)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path, [draft])
    assert draft.__name__ in read_words(str(refusal.value))


@pytest.mark.parametrize(
    ("arrange", "condition"),
    [
        pytest.param(methodcaller("modify_tracked_file"), "dirty", id="dirty-tree"),
        pytest.param(methodcaller("add_untracked_file"), "dirty", id="untracked-file"),
        pytest.param(methodcaller("commit_off_development"), "development", id="head-not-reachable-from-development"),
    ],
)
def test_card_gate_refuses_naming_the_failed_condition(arrange, condition, toy_repo):
    arrange(toy_repo)
    with pytest.raises(RunRefused) as refusal:
        check_recordable(toy_repo.path, member_contracts.CONTRACTS)
    assert condition in str(refusal.value).lower()


def test_recorded_run_accepts_a_member_contract_at_a_later_1_x_version(toy_repo):
    later = declare_at(PerQueryRow, "1.1.0")
    permit = check_recordable(toy_repo.path, [later])
    assert permit.schema_versions[later.__name__] == "1.1.0"
