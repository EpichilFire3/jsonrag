"""The texts a primary unit is ranked by, written from the mapping's view recipes.

The strings are the ones the experiment record embedded (p1_retrieval.texts, multi-view under no breadcrumb), copied
here with the family's facts read from the mapping: the vector cache is keyed by the hash of the exact text, so a
differing byte is a cache miss.
"""

from pydantic import JsonValue

from jsonrag.mapping import JSONPATH, JsonPart, ValuesPart, View, ViewPart
from jsonrag.render import Renderer
from jsonrag.serialise import write
from jsonrag.unit_graph import write_line


def _omit(
    node: JsonValue,
    part: JsonPart,
    places: set[tuple[str | int, ...]],
    path: tuple[str | int, ...] = (),
    parent: str = "",
) -> JsonValue:
    """The node without the places the part's paths select and the keys it omits at any depth, except directly under
    a key that holds names."""
    if isinstance(node, dict):
        return {
            key: _omit(value, part, places, (*path, key), key)
            for key, value in node.items()
            if (*path, key) not in places and (key not in part.omit_keys or parent in part.keep_under)
        }
    if isinstance(node, list):
        return [
            _omit(item, part, places, (*path, index), parent)
            for index, item in enumerate(node)
            if (*path, index) not in places
        ]
    return node


def _write_json(part: JsonPart, node: JsonValue) -> str:
    places = {match.location for path in part.omit for match in JSONPATH.finditer(path, node)}
    return write(_omit(node, part, places), "minified")


def write_views(renderer: Renderer, pointer: str) -> tuple[str, ...]:
    """One text per view of the mapping, in its order, for the unit at the pointer: a line per part that has a value.
    A part reads the unit with its inherited lists copied in (Renderer.read) and each reference replaced by its target, one hop deep
    unless the part states two (a view path reaches a referenced parameter's name, never further); a json part reads it with references as written.
    A field unit has the one view of its name and what its list render shows."""
    unit = renderer.units[pointer]
    if (field := renderer.read_field(pointer)) is not None:
        return (f"{unit.display_name}\n{write(field, 'minified')}",)
    own, _ = renderer.read(pointer)
    trees: dict[int, JsonValue] = {}

    def read_transparent(hops: int) -> JsonValue:
        if hops not in trees:
            expansion = renderer.expand_tree(own, pointer, hops)
            trees[hops] = own if expansion is None else expansion.tree
        return trees[hops]

    def write_part(part: ViewPart) -> str:
        if isinstance(part, JsonPart):
            return _write_json(part, own)
        node = read_transparent(part.hops if isinstance(part, ValuesPart) else 1)
        return write_line(
            [part], display_name=unit.display_name, pointer=pointer, node=node, document=renderer.document
        )

    def write_view(view: View) -> str:
        return "\n".join(filter(None, map(write_part, view)))

    return tuple(write_view(view) for view in renderer.mapping.views.values())


def write_lexical(renderer: Renderer, pointer: str) -> str:
    """The unit's whole text as minified JSON, which the bm25-ident index reads and the embedder never does, for a
    unit that no view of its mapping writes in full (a derived mapping's short view holds the name and the top-level
    scalars, so a word that sits in a nested value, a GeoJSON feature's properties, is in no view). "" for a unit whose
    views already hold its values."""
    if any(isinstance(part, JsonPart) for view in renderer.mapping.views.values() for part in view):
        return ""  # checked first: a load reads no document for a mapping whose views already hold the values
    if renderer.read_field(pointer) is not None:
        return ""
    return write(renderer.read(pointer)[0], "minified")
