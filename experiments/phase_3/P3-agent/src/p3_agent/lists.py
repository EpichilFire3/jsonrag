"""A ranked list of operations assembled under a list budget by one division rule (the P3-agent spec, requirements
4, 5 and 61), every render P2's own, so a list is byte-identical to what P2 measured."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Literal, NamedTuple, cast

from jsonrag.contracts import UnitGraph
from p1_retrieval.chunkers import count_o200k_tokens
from p2_assembly.operation import BUDGETS, Policy, Render, find_operation, render_operation
from p2_assembly.serialisations import Serialisation

PER_RESULT = BUDGETS["budgeted-4k"]
LIST_BUDGETS = (4_000, 8_000, 16_000)
SELECTABLE_BUDGETS = (4_000, 8_000)  # 16k is measured and reported, never chosen (requirement 57)
SizeClass = Literal["small", "large"]
SIZE_CLASSES: tuple[SizeClass, ...] = ("small", "large")
SMALL_MAX_OPERATIONS = 100  # fixed in the card before the run (requirement 58)
K = 10  # P1's operating point, where P2 measured list costs
Rule = Literal["rank-greedy", "equal-split"]
RULES: tuple[Rule, ...] = ("rank-greedy", "equal-split")
SERIALISATION: Serialisation = "unquoted"


class Entry(NamedTuple):
    """One list result: a render, or a one-line stub when `render` is None. `is_flagged` marks an operation over its
    budget before any expansion, sent unexpanded."""

    operation: str
    text: str
    render: Render | None
    is_flagged: bool = False


def size_class(graph: UnitGraph) -> SizeClass:
    operations = sum(unit.type == "operation" for unit in graph.units)
    return "small" if operations <= SMALL_MAX_OPERATIONS else "large"


def format_stub(graph: UnitGraph, operation_id: str) -> str:
    """Method, path and summary on one line."""
    unit = find_operation(graph, operation_id)
    node = graph.resolve(unit.id.partition("#")[2])
    summary = node.get("summary") if isinstance(node, dict) else None
    return f"{unit.display_name} {summary}" if isinstance(summary, str) and summary else unit.display_name


class Renders:
    """P2's renders and the one-line stubs, each computed once for the life of the run and handed back after that. A
    render is a pure function of the specification, the operation, the policy and the policy's budget (a frozen
    `Render`), so a list built from these is byte-identical to one built fresh. Stage 3a and the agent lists share one;
    the preflight passes none, so its steps time the renders themselves (requirement 71). Each graph is held, so its
    id is never reused while its renders are."""

    def __init__(self) -> None:
        self._graphs: dict[
            int, tuple[UnitGraph, dict[tuple[str, Policy, int | None], dict[Serialisation, Render]]]
        ] = {}
        self._stubs: dict[tuple[int, str], tuple[str, int]] = {}

    def render(self, graph: UnitGraph, operation_id: str, policy: Policy) -> dict[Serialisation, Render]:
        held = self._graphs.setdefault(id(graph), (graph, {}))[1]
        key = (operation_id, policy, BUDGETS.get(policy))
        if key not in held:
            held[key] = render_operation(graph, operation_id, policy)
        return held[key]

    def stub(self, graph: UnitGraph, operation_id: str) -> tuple[str, int]:
        """The stub and its o200k token count."""
        self._graphs.setdefault(id(graph), (graph, {}))
        key = (id(graph), operation_id)
        if key not in self._stubs:
            text = format_stub(graph, operation_id)
            self._stubs[key] = (text, count_o200k_tokens(text))
        return self._stubs[key]


def _render(
    graph: UnitGraph, operation_id: str, policy: Policy, renders: Renders | None
) -> dict[Serialisation, Render]:
    return renders.render(graph, operation_id, policy) if renders else render_operation(graph, operation_id, policy)


def _stub(graph: UnitGraph, operation_id: str, renders: Renders | None) -> tuple[str, int]:
    if renders:
        return renders.stub(graph, operation_id)
    text = format_stub(graph, operation_id)
    return text, count_o200k_tokens(text)


@contextmanager
def _share_policy(budget: int) -> Iterator[Policy]:
    """P2's renderer reads its budgets from a fixed table, and an equal share is none of them. A temporary entry makes
    it write the deepest pass under the share, which is the render requirement 61 names; the table is restored."""
    name = "budgeted-share"
    BUDGETS[name] = budget
    try:
        yield cast(Policy, name)
    finally:
        del BUDGETS[name]


def render_default(
    graph: UnitGraph, operation_id: str, serialisation: Serialisation = SERIALISATION, renders: Renders | None = None
) -> Render:
    """Requirement 4: inline-stub, or budgeted-4k when inline-stub is over the per-result budget. A budgeted render
    over its budget is the operation unexpanded, flagged by `is_over_budget`."""
    stub = _render(graph, operation_id, "inline-stub", renders)[serialisation]
    if stub.fits(PER_RESULT) or stub.tokens is None:
        return stub
    return _render(graph, operation_id, "budgeted-4k", renders)[serialisation]


def render_share(
    graph: UnitGraph,
    operation_id: str,
    share: int,
    serialisation: Serialisation = SERIALISATION,
    renders: Renders | None = None,
) -> Render:
    with _share_policy(share) as policy:
        return _render(graph, operation_id, policy, renders)[serialisation]


def _entry(graph: UnitGraph, operation_id: str, render: Render, renders: Renders | None = None) -> Entry:
    """A render over the line has text only because P2 counted it; it is listed as its one-line stub (requirement 4)."""
    if render.tokens is None or render.is_over_the_line:
        return Entry(operation_id, _stub(graph, operation_id, renders)[0], None)
    return Entry(operation_id, render.text, render, render.is_over_budget)


def build_list(
    graph: UnitGraph,
    ranking: Sequence[str],
    budget: int,
    rule: Rule,
    serialisation: Serialisation = SERIALISATION,
    renders: Renders | None = None,
) -> list[Entry]:
    """The top K of the ranking as entries, in rank order. Rank-greedy renders each result up to the per-result budget
    while it fits what is left of the list budget; that result and every later one is a stub. Equal split gives each
    result budget // K; a result whose unexpanded render exceeds its share is a stub. An operation with no render
    (over the line or the node cap) is a stub and costs its line. Stubs count against the budget, and the list never exceeds it.
    The renders are in `serialisation`: unquoted by default, minified for the minified cell (requirement 27). With
    `renders`, each render and stub is computed once and reused (`Renders`); the list is the same."""
    top = ranking[:K]
    if rule == "equal-split":
        share = budget // K
        shares = [render_share(graph, op, share, serialisation, renders) for op in top]
        return [
            Entry(op, _stub(graph, op, renders)[0], None)
            if render.is_over_budget
            else _entry(graph, op, render, renders)
            for op, render in zip(top, shares, strict=True)
        ]
    pairs = [_stub(graph, op, renders) for op in top]
    stubs, stub_costs = [stub for stub, _ in pairs], [cost for _, cost in pairs]
    entries: list[Entry] = []
    left = budget
    for position, op in enumerate(top):
        entry = _entry(graph, op, render_default(graph, op, serialisation, renders), renders)
        cost = cast(int, entry.render.tokens) if entry.render is not None else count_o200k_tokens(entry.text)
        # A render must leave room for the stubs of every result after it, so the list never exceeds its budget.
        if cost + sum(stub_costs[position + 1 :]) > left:
            entries.extend(Entry(rest, stubs[i], None) for i, rest in enumerate(top[position:], position))
            break
        left -= cost
        entries.append(entry)
    return entries
