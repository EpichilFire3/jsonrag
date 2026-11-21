"""The JSON Schema of every data contract is exported and committed, and a test fails, naming the
contract, when the code and the committed schema disagree (.spec/p1-harness-core.md,
requirement 11)."""

from pydantic import create_model

from jsonrag import contracts as product_contracts
from jsonrag.contracts import Hit, find_stale_schemas, write_schemas
from jsonrag_eval import contracts as evaluation_contracts


def add_field_after_export(contract):
    """The same contract, under the same name, with a field added after its schema was exported."""
    return create_model(contract.__name__, __base__=contract, added_after_export=(str, ""))


def test_committed_product_schemas_agree_with_the_code():
    assert find_stale_schemas(product_contracts.CONTRACTS, product_contracts.SCHEMAS) == []


def test_committed_evaluation_schemas_agree_with_the_code():
    assert find_stale_schemas(evaluation_contracts.CONTRACTS, evaluation_contracts.SCHEMAS) == []


def test_schema_check_names_a_contract_changed_without_re_export(data_contract, tmp_path):
    write_schemas([data_contract], tmp_path)
    assert find_stale_schemas([add_field_after_export(data_contract)], tmp_path) == [data_contract.__name__]


def test_schema_check_names_only_the_contract_that_changed(data_contracts, tmp_path):
    write_schemas(data_contracts, tmp_path)
    checked = [*(set(data_contracts) - {Hit}), add_field_after_export(Hit)]
    assert find_stale_schemas(checked, tmp_path) == ["Hit"]


def test_schema_check_names_a_contract_whose_schema_was_never_exported(tmp_path):
    assert find_stale_schemas([Hit], tmp_path) == ["Hit"]


def test_schema_check_names_a_contract_whose_exported_schema_was_edited(tmp_path):
    write_schemas([Hit], tmp_path)
    (tmp_path / "Hit.json").write_text("{}\n", encoding="utf-8")
    assert find_stale_schemas([Hit], tmp_path) == ["Hit"]


def test_freshly_exported_schemas_pass_the_schema_check(data_contracts, tmp_path):
    write_schemas(data_contracts, tmp_path)
    assert find_stale_schemas(data_contracts, tmp_path) == []
