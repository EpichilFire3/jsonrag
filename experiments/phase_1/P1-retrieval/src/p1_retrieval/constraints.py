"""The one definition of when filterable values meet constraints, shared by the retrievers and the filter."""

from collections.abc import Mapping, Sequence

from jsonrag.contracts import Leaf
from jsonrag.provisional import Constraint


def admits(filterable: Mapping[str, tuple[Leaf, ...]], constraints: Sequence[Constraint]) -> bool:
    """Whether a candidate with these filterable values meets every constraint. Exact compares type and
    value, so True is not 1; a prefix matches whole path segments, so "/pets" admits "/pets/{id}" and not
    "/petstore"."""
    return all(_meets(filterable.get(c.key, ()), c) for c in constraints)


def _meets(values: tuple[Leaf, ...], constraint: Constraint) -> bool:
    wanted = constraint.value
    if constraint.match == "exact":
        return any(type(v) is type(wanted) and v == wanted for v in values)
    segment_prefix = f"{str(wanted).rstrip('/')}/"
    return any(isinstance(v, str) and (v == wanted or v.startswith(segment_prefix)) for v in values)
