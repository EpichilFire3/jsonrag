"""The exported schema of the validation module's contracts (CoercionDiagnostic is one) agrees with the code. The
schemas are committed files, so a contract changed without a new export fails here."""

from jsonrag import contracts as product_contracts
from jsonrag import validation
from jsonrag.contracts import find_stale_schemas


def test_committed_validation_schemas_agree_with_the_code():
    assert find_stale_schemas(validation.CONTRACTS, product_contracts.SCHEMAS) == []
