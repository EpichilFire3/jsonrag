"""One whole operation written in each serialisation (the P2-assembly spec, requirements 1 and 5), its $refs left as
pointers. ASM-03 adds the policies that expand them."""

from dataclasses import dataclass

from jsonrag.contracts import UnitGraph
from p1_retrieval.partitions import copy_inherited
from p2_assembly.serialisations import SERIALISATIONS, Serialisation, is_round_trip, write


@dataclass(frozen=True)
class Render:
    text: str
    is_round_trip: bool


def render_operation(graph: UnitGraph, operation_id: str) -> dict[Serialisation, Render]:
    """The operation's method and path on a first line, then its object with the path-level parameters copied in and
    every `x-` key and example kept, in each serialisation. The method and path are the unit's display name; no
    breadcrumb line follows. Round-trip is checked on the text as returned, its first line cut off."""
    unit = next(unit for unit in graph.units if unit.id == operation_id and unit.type == "operation")
    node = copy_inherited(unit, graph)
    renders = {}
    for serialisation in SERIALISATIONS:
        body = write(node, serialisation)
        renders[serialisation] = Render(f"{unit.display_name}\n{body}", is_round_trip(body, node, serialisation))
    return renders
