"""The preflight's steps on the corpus's worst-case inputs (P3-agent spec, requirement 71): per workload the operation with
the largest unexpanded render, the one with the deepest reference chain, the one whose inline-stub render is largest, and
the specification with the most operations; plus the largest list stage 3a can build (16k). Each is a
`jsonrag.preflight.PreflightStep` under the card's default bound; whoever calls `build_pieces` hands them to the run."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Literal, NamedTuple
from urllib.parse import unquote

from pydantic import JsonValue

from jsonrag.contracts import UnitGraph
from jsonrag.openapi import NAME_MAPS
from jsonrag.preflight import PreflightStep
from p2_assembly.operation import Policy, render_operation
from p3_agent.lists import LIST_BUDGETS, RULES, K, build_list, render_default


class Found(NamedTuple):
    graph: UnitGraph
    operation: str


def operations(graph: UnitGraph) -> list[str]:
    return [unit.id for unit in graph.units if unit.type == "operation"]


def size_of(found: Found, policy: Policy) -> tuple[bool, int]:
    """A render with no token count (past the node cap) is the largest there is."""
    tokens = render_operation(found.graph, found.operation, policy)["unquoted"].tokens
    return tokens is None, tokens or 0


def find_references(node: JsonValue) -> Iterator[str]:
    """The pointers of node's own `#` references, none of them followed. Which sites are references is the adapter's
    rule, as in p2_assembly.tasks._measure_chain_depth: an x- value is opaque and a key of a name-map mapping is a
    name."""
    pending: list[tuple[JsonValue, bool]] = [(node, False)]
    while pending:
        item, is_name_map = pending.pop()
        if isinstance(item, list):
            pending.extend((value, False) for value in item)
        elif isinstance(item, dict):
            ref = item.get("$ref")
            if not is_name_map and isinstance(ref, str) and ref.startswith("#"):
                yield unquote(ref[1:])
            pending.extend(
                (value, key in NAME_MAPS and not is_name_map)
                for key, value in item.items()
                if (key != "$ref" or is_name_map) and not (key.startswith("x-") and not is_name_map)
            )


def measure_chain(graph: UnitGraph, node: JsonValue) -> int:
    """The deepest reference chain from node (P3-agent spec, requirement 71), as breadth-first reference levels: the
    number of levels that reach a component not yet seen, the components node refers to being level 1, those they refer
    to level 2, and so on. One visited set serves the whole document, so a reference back to a component already reached
    (a cycle) or one that does not resolve adds no level and is not followed. This is not P2's measure
    (p2_assembly.tasks._measure_chain_depth), the longest simple chain: that search is exponential on a shared, cyclic
    component graph, and on stripe_spec3.json, where one operation reaches about 900 components, it never ends. Here
    each pointer is resolved and read once."""
    seen: set[str] = set()
    level, depth = [node], 0
    while level:
        reached = []
        for pointer in (pointer for item in level for pointer in find_references(item)):
            if pointer in seen:
                continue
            seen.add(pointer)
            try:
                reached.append(graph.resolve(pointer))
            except LookupError:
                continue
        if reached:
            depth += 1
        level = reached
    return depth


def chain_depth(found: Found) -> int:
    return measure_chain(found.graph, found.graph.resolve(found.operation.partition("#")[2]))


def render_step(name: str, found: Found, policy: Policy) -> PreflightStep:
    def work(progress: Callable[[str], None]) -> None:
        render_operation(found.graph, found.operation, policy)
        progress(name)

    return PreflightStep(name=f"{name}: {found.operation}", work=work)


def list_step(name: str, graph: UnitGraph, ranking: Sequence[str]) -> PreflightStep:
    def work(progress: Callable[[str], None]) -> None:
        for rule in RULES:
            build_list(graph, ranking, max(LIST_BUDGETS), rule)
            progress(f"{name} {rule}")

    return PreflightStep(name=f"{name}: {graph.document}", work=work)


# The card's bound for a most-operations step (requirement 79, Addendum 6): rendering every operation of
# github_api.github.com.json took 138 s on the development machine (2026-11-29), over the 60-second default, and failed
# the recorded run's preflight. 300 s is about twice that; every other step keeps the default.
MOST_OPERATIONS_BOUND_SECONDS = 300.0


def spec_step(name: str, graph: UnitGraph) -> PreflightStep:
    """Every operation of the specification as its list result is rendered, as the index of its tools is."""

    def work(progress: Callable[[str], None]) -> None:
        for operation in operations(graph):
            render_default(graph, operation)
            progress(operation)

    return PreflightStep(name=f"{name}: {graph.document}", work=work, bound_seconds=MOST_OPERATIONS_BOUND_SECONDS)


RenderKind = Literal["largest unexpanded render", "deepest reference chain", "largest inline-stub render"]
RENDER_POLICIES: dict[RenderKind, Policy] = {
    "largest unexpanded render": "pointers",
    "deepest reference chain": "budgeted-4k",
    "largest inline-stub render": "inline-stub",
}
MOST_OPERATIONS = "most operations"
LARGEST_LIST = "largest 16k list"


class RenderPick(NamedTuple):
    """The operation of one workload that a render step takes, by `kind`."""

    workload: str
    kind: RenderKind
    found: Found

    def step(self) -> PreflightStep:
        return render_step(f"{self.workload} {self.kind}", self.found, RENDER_POLICIES[self.kind])


class SpecPick(NamedTuple):
    """The specification of one workload with the most operations."""

    workload: str
    graph: UnitGraph

    def step(self) -> PreflightStep:
        return spec_step(f"{self.workload} {MOST_OPERATIONS}", self.graph)


class ListPick(NamedTuple):
    """The specification with the most operations of all, and the `ranking` its largest 16k list is built from: the K
    operations whose inline-stub renders are largest, in descending order."""

    graph: UnitGraph
    ranking: tuple[str, ...]

    def step(self) -> PreflightStep:
        return list_step(LARGEST_LIST, self.graph, self.ranking)


Pick = RenderPick | SpecPick | ListPick


def worst_case_picks(graphs: Mapping[str, Sequence[UnitGraph]]) -> list[Pick]:
    """The input each worst-case step takes, in step order: per workload, sorted, the operation with the largest
    unexpanded render, the deepest reference chain and the largest inline-stub render, and the specification with the
    most operations; then the specification with the most operations of all, for the largest 16k list."""
    unexpanded, stub = RENDER_POLICIES["largest unexpanded render"], RENDER_POLICIES["largest inline-stub render"]
    picks: list[Pick] = []
    for workload, documents in sorted(graphs.items()):
        found = [Found(graph, operation) for graph in documents for operation in operations(graph)]
        picks += [
            RenderPick(workload, "largest unexpanded render", max(found, key=lambda f: size_of(f, unexpanded))),
            RenderPick(workload, "deepest reference chain", max(found, key=chain_depth)),
            RenderPick(workload, "largest inline-stub render", max(found, key=lambda f: size_of(f, stub))),
            SpecPick(workload, max(documents, key=lambda graph: len(operations(graph)))),
        ]
    widest = max((graph for documents in graphs.values() for graph in documents), key=lambda g: len(operations(g)))
    heaviest = sorted(
        (Found(widest, operation) for operation in operations(widest)),
        key=lambda f: size_of(f, stub),
        reverse=True,
    )
    return [*picks, ListPick(widest, tuple(found.operation for found in heaviest[:K]))]


def worst_case_steps(graphs: Mapping[str, Sequence[UnitGraph]]) -> list[PreflightStep]:
    """The steps for the picks of `worst_case_picks`, one a pick."""
    return [pick.step() for pick in worst_case_picks(graphs)]
