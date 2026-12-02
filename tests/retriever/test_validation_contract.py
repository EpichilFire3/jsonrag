"""The exported schema of the validation module's contracts (CoercionDiagnostic is one) agrees with the code
(core-promotion spec, requirement 5: each coercion is a diagnostic; the product's schemas are committed beside the
others and checked for drift, as the mapping's are)."""

from jsonrag import contracts as product_contracts
from jsonrag import validation
from jsonrag.contracts import find_stale_schemas


def test_committed_validation_schemas_agree_with_the_code():
    assert find_stale_schemas(validation.CONTRACTS, product_contracts.SCHEMAS) == []
