"""The P1 member's own data contracts, PerQueryRow among them, under the contract rules that apply to
every contract, through the member's own list rather than the harness's frozen tier: the serialised
object carries its own schema_version, a reader refuses another version by Contract's rule (another
major, or any part while at 0.x) naming both, an artifact at the code version reads back unchanged,
and the committed schema matches the code. PerQueryRow's workload, style and retriever take the
repo's own value sets, so a benchmark-style query on w-rest or w-soc is a row
(.spec/p1-harness-core.md, requirements 10 and 11; .spec/p1-retrieval-build.md, requirement 14;
orchestrator rulings R19 e and R21)."""

import json

import pytest
from pydantic import ValidationError

from jsonrag.contracts import find_stale_schemas
from p1_retrieval import contracts as member_contracts
from p1_retrieval.contracts import PerQueryRow


def test_serialised_member_contract_carries_its_own_schema_version(member_contract, member_payloads, read_version):
    unversioned = dict(member_payloads[member_contract])
    del unversioned["schema_version"]
    serialised = json.loads(member_contract.model_validate(unversioned).model_dump_json())
    assert serialised["schema_version"] == read_version(member_contract)


def test_member_contract_reads_an_artifact_at_the_code_version_unchanged(member_contract, member_payloads):
    written = member_payloads[member_contract]
    loaded = member_contract.model_validate_json(json.dumps(written))
    assert json.loads(loaded.model_dump_json()) == written


def test_member_contract_refuses_an_artifact_at_another_version_naming_both(
    member_contract, version_change, member_payloads, read_version, move_version_part, read_refusal_messages
):
    code_version = read_version(member_contract)
    artifact_version = move_version_part(code_version, *version_change)
    artifact = json.dumps({**member_payloads[member_contract], "schema_version": artifact_version})
    with pytest.raises(ValidationError) as refusal:
        member_contract.model_validate_json(artifact)
    messages = read_refusal_messages(refusal)
    assert (artifact_version in messages, code_version in messages) == (True, True)


def test_committed_member_schemas_agree_with_the_code():
    assert find_stale_schemas(member_contracts.CONTRACTS, member_contracts.SCHEMAS) == []


@pytest.mark.parametrize("workload", ["w-rest", "w-soc"])
def test_benchmark_query_on_a_confirmation_workload_is_a_per_query_row(workload, member_payloads):
    written = {
        **member_payloads[PerQueryRow],
        "workload": workload,
        "document": f"{workload}-doc-1",
        "query_id": f"{workload}-q001",
        "style": "benchmark",
        "author": "benchmark",
    }
    loaded = PerQueryRow.model_validate_json(json.dumps(written))
    assert json.loads(loaded.model_dump_json()) == written


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("workload", "w-rest", id="workload-w-rest"),
        pytest.param("workload", "w-soc", id="workload-w-soc"),
        pytest.param("workload", "w-big", id="workload-w-big"),
        pytest.param("workload", "w-guru", id="workload-w-guru"),
        pytest.param("workload", "w-pm", id="workload-w-pm"),
        pytest.param("style", "benchmark", id="style-benchmark"),
        pytest.param("style", "llm", id="style-llm"),
        pytest.param("style", "human", id="style-human"),
        pytest.param("retriever", "bm25-default", id="retriever-bm25-default"),
        pytest.param("retriever", "bm25-ident", id="retriever-bm25-ident"),
        pytest.param("retriever", "dense", id="retriever-dense"),
        pytest.param("retriever", "hybrid", id="retriever-hybrid"),
    ],
)
def test_per_query_row_takes_every_value_of_the_repos_own_value_sets(field, value, member_payloads):
    written = {**member_payloads[PerQueryRow], field: value}
    loaded = PerQueryRow.model_validate_json(json.dumps(written))
    assert json.loads(loaded.model_dump_json())[field] == value
