"""The fixes a refusal proposes, shared by the tests that build a refused document once its fixes are approved (the
Postman corpus refusals of tests/codegen and the shipped mappings' real documents of tests/retriever)."""


def list_proposed_fixes(refusal):
    """Every fix the refusal proposes."""
    return [failure.fix for failure in refusal.failures if failure.fix is not None]
