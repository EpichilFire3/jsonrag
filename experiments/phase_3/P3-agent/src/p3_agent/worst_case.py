"""The preflight's steps on the corpus's worst-case inputs (P3-agent spec, requirement 71): per workload the operation with
the largest unexpanded render, the one with the deepest reference chain, the one whose inline-stub render is largest, and
the specification with the most operations; plus the largest list stage 3a can build (16k). Each is a
`jsonrag.preflight.PreflightStep` under the card's default bound; whoever calls `build_pieces` hands them to the run."""

from collections.abc import Callable, Mapping, Sequence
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


def measure_chain(
    graph: UnitGraph, node: JsonValue, path: frozenset[str] = frozenset(), is_name_map: bool = False
) -> int:
    """The most `$ref`s one chain of them passes through in node; a reference back onto the chain counts as one and is
    not followed. Which sites are references is the adapter's rule: an x- value is opaque and a key of a name-map
    mapping is a name. Follows p2_assembly.tasks._measure_chain_depth, which is private."""
    if isinstance(node, list):
        return max((measure_chain(graph, item, path) for item in node), default=0)
    if not isinstance(node, dict):
        return 0
    depth = max(
        (
            measure_chain(graph, value, path, key in NAME_MAPS and not is_name_map)
            for key, value in node.items()
            if (key != "$ref" or is_name_map) and not (key.startswith("x-") and not is_name_map)
        ),
        default=0,
    )
    ref = node.get("$ref")
    if is_name_map or not isinstance(ref, str) or not ref.startswith("#"):
        return depth
    pointer = unquote(ref[1:])
    try:
        target = graph.resolve(pointer)
    except LookupError:
        return max(depth, 1)
    return max(depth, 1 + (0 if pointer in path else measure_chain(graph, target, path | {pointer})))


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


def spec_step(name: str, graph: UnitGraph) -> PreflightStep:
    """Every operation of the specification as its list result is rendered, as the index of its tools is."""

    def work(progress: Callable[[str], None]) -> None:
        for operation in operations(graph):
            render_default(graph, operation)
            progress(operation)

    return PreflightStep(name=f"{name}: {graph.document}", work=work)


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
