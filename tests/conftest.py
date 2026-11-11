"""Shared by every test directory: how a test reads the version the code declares for a data
contract (.spec/p1-harness-core.md, requirement 10: each subclass declares its version as the
schema_version default)."""

import pytest


def read_declared_version(contract):
    """The version the code declares for a data contract: the default of its schema_version field."""
    return contract.model_fields["schema_version"].default


@pytest.fixture(name="read_version")
def read_version_fixture():
    """read_version, for tests: the version the code declares for a data contract."""
    return read_declared_version
