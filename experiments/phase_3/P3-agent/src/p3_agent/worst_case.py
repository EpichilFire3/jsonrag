"""The preflight's steps on the corpus's worst-case inputs (P3-agent spec, requirement 71): per workload the operation with
the largest unexpanded render, the one with the deepest reference chain, the one whose inline-stub render is largest, and
the specification with the most operations; plus the largest list stage 3a can build (16k). Each is a
`jsonrag.preflight.PreflightStep` under the card's default bound; whoever calls `build_pieces` hands them to the run."""

from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple
from urllib.parse import unquote

from jsonrag.contracts import UnitGraph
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


def chain_depth(found: Found) -> int:
    """The levels of references reached from the operation, breadth first with a visited set so a cycle ends it. The
    longest simple path would be exponential on a shared component graph."""
    graph = found.graph
    seen: set[str] = set()
    level = {found.operation.partition("#")[2]}
    depth = -1
    while level:
        depth += 1
        seen |= level
        pending, level = [graph.resolve(pointer) for pointer in level], set()
        while pending:
            node = pending.pop()
            if isinstance(node, dict):
                ref = node.get("$ref")
                if isinstance(ref, str) and ref.startswith("#") and unquote(ref[1:]) not in seen:
                    level.add(unquote(ref[1:]))
                pending.extend(node.values())
            elif isinstance(node, list):
                pending.extend(node)
    return depth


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


def worst_case_steps(graphs: Mapping[str, Sequence[UnitGraph]]) -> list[PreflightStep]:
    """The steps for the specifications of each workload, in workload order, then the largest 16k list: on the
    specification with the most operations of all, its K operations whose inline-stub renders are largest."""
    steps: list[PreflightStep] = []
    for workload, documents in sorted(graphs.items()):
        found = [Found(graph, operation) for graph in documents for operation in operations(graph)]
        steps += [
            render_step(
                f"{workload} largest unexpanded render", max(found, key=lambda f: size_of(f, "pointers")), "pointers"
            ),
            render_step(f"{workload} deepest reference chain", max(found, key=chain_depth), "budgeted-4k"),
            render_step(
                f"{workload} largest inline-stub render",
                max(found, key=lambda f: size_of(f, "inline-stub")),
                "inline-stub",
            ),
            spec_step(f"{workload} most operations", max(documents, key=lambda graph: len(operations(graph)))),
        ]
    widest = max((graph for documents in graphs.values() for graph in documents), key=lambda g: len(operations(g)))
    heaviest = sorted(
        (Found(widest, operation) for operation in operations(widest)),
        key=lambda f: size_of(f, "inline-stub"),
        reverse=True,
    )
    steps.append(list_step("largest 16k list", widest, [found.operation for found in heaviest[:K]]))
    return steps
