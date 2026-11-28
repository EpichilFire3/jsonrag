"""The preflight's steps on the corpus's worst-case inputs (P3-agent spec, requirement 71): per workload the operation with
the largest unexpanded render, the one with the deepest reference chain, the one whose inline-stub render is largest, and
the specification with the most operations; plus the largest list stage 3a can build (16k). Each is a
`jsonrag.preflight.PreflightStep` under the card's default bound; whoever calls `build_pieces` hands them to the run."""

from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple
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


class Pick(NamedTuple):
    """One worst-case input: `kind` is the step's name after its workload, `operation` the unit id it names (None for a
    specification-wide pick), `workload` None for the 16k list's, which is taken across all workloads."""

    workload: str | None
    kind: str
    graph: UnitGraph
    operation: str | None


RENDER_POLICIES: dict[str, Policy] = {
    "largest unexpanded render": "pointers",
    "deepest reference chain": "budgeted-4k",
    "largest inline-stub render": "inline-stub",
}
MOST_OPERATIONS = "most operations"
LARGEST_LIST = "largest 16k list"


def worst_case_picks(graphs: Mapping[str, Sequence[UnitGraph]]) -> list[Pick]:
    """The input each worst-case step takes, in step order: per workload, sorted, the operation with the largest
    unexpanded render, the deepest reference chain and the largest inline-stub render, and the specification with the
    most operations; then the specification with the most operations of all, for the largest 16k list."""
    picks: list[Pick] = []
    for workload, documents in sorted(graphs.items()):
        found = [Found(graph, operation) for graph in documents for operation in operations(graph)]
        largest = max(found, key=lambda f: size_of(f, "pointers"))
        deepest = max(found, key=chain_depth)
        stubbed = max(found, key=lambda f: size_of(f, "inline-stub"))
        widest = max(documents, key=lambda graph: len(operations(graph)))
        picks += [
            Pick(workload, "largest unexpanded render", largest.graph, largest.operation),
            Pick(workload, "deepest reference chain", deepest.graph, deepest.operation),
            Pick(workload, "largest inline-stub render", stubbed.graph, stubbed.operation),
            Pick(workload, MOST_OPERATIONS, widest, None),
        ]
    widest = max((graph for documents in graphs.values() for graph in documents), key=lambda g: len(operations(g)))
    return [*picks, Pick(None, LARGEST_LIST, widest, None)]


def worst_case_steps(graphs: Mapping[str, Sequence[UnitGraph]]) -> list[PreflightStep]:
    """The steps for the picks of `worst_case_picks`; the largest 16k list is on the specification with the most
    operations of all, its K operations whose inline-stub renders are largest."""
    steps: list[PreflightStep] = []
    for pick in worst_case_picks(graphs):
        name = f"{pick.workload} {pick.kind}" if pick.workload is not None else pick.kind
        if pick.kind in RENDER_POLICIES and pick.operation is not None:
            steps.append(render_step(name, Found(pick.graph, pick.operation), RENDER_POLICIES[pick.kind]))
        elif pick.kind == MOST_OPERATIONS:
            steps.append(spec_step(name, pick.graph))
        else:
            heaviest = sorted(
                (Found(pick.graph, operation) for operation in operations(pick.graph)),
                key=lambda f: size_of(f, "inline-stub"),
                reverse=True,
            )
            steps.append(list_step(name, pick.graph, [found.operation for found in heaviest[:K]]))
    return steps
