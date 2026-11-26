"""Parametrize tables for factors the spec names no interaction between (.epf3/spec/test-suite-debloat.md,
requirement 6): the cases pair the factors so each partition of each factor appears in at least one case, and the
count is the longest factor's, never the product."""

import pytest

PARAM = type(pytest.param(0))


def paired(*factors):
    """One pytest.param per index of the longest factor, taking each factor's element at that index modulo its
    length. A factor's element is a value or a pytest.param; its values and ids are carried into the case, in
    the factors' order."""
    cases = []
    for index in range(max(map(len, factors))):
        picks = [factor[index % len(factor)] for factor in factors]
        values = [value for pick in picks for value in (pick.values if isinstance(pick, PARAM) else (pick,))]
        ids = [pick.id if isinstance(pick, PARAM) else str(pick) for pick in picks]
        cases.append(pytest.param(*values, id="-".join(ids)))
    return cases
