"""Renders of a document's nodes: the revisit-rule expansion, its budgeted passes, and the pruned tree that keeps a
render under the cap.

The expander and the passes are copies of the experiment record's (p2_assembly.operation) with the family's facts
read from the mapping; the product never imports an experiment. A render is a header line, then the node in
unquoted notation.
"""

from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import NamedTuple
from urllib.parse import unquote

from pydantic import JsonValue

from jsonrag.contracts import UnitGraph, UnitRecord
from jsonrag.mapping import Mapping
from jsonrag.pointers import escape, resolve
from jsonrag.serialise import write
from jsonrag.tokens import count_tokens, load_encoding
from jsonrag.unit_graph import write_line

CAP = 4_000  # o200k_base tokens in one render
NODE_CAP = 2_000_000  # an expansion past this is abandoned
MARKERS = ("$circular", "$seen", "$omitted")
# The smallest ratio of unquoted tokens to minified tokens that P2 measured over 2,716 renders (0.80), rounded down. A
# tree whose minified text is over the cap by more than it cannot fit unquoted, so its unquoted text is not written:
# on a cyclic specification most passes are hundreds of thousands of nodes.
UNQUOTED_RATIO = 0.75
PREFIX = 40_000  # characters, about 10,000 tokens of JSON
PREFIX_MARGIN = 8  # tokens: a cut can split one pretoken


@dataclass(frozen=True)
class Result:
    """A node as the retriever returns it. `value` is the structure `text` serialises; `stubs` are the references
    the render left closed or marked, as written."""

    pointer: str
    text: str
    tokens: int
    value: JsonValue
    is_pruned: bool
    stubs: tuple[str, ...]


class _OverCap(Exception):
    pass


class _Expansion(NamedTuple):
    tree: JsonValue
    has_omitted: bool


class _Expander:
    """Inlines the document's own `$ref`s in a node. A reference on the expansion path becomes `$circular` and any
    other revisit `$seen`; with a depth limit a reference that many hops deep becomes `$omitted`. A marker carries the
    `$ref` as written. An x- value is opaque, and a key in a name-map mapping is a name. The revisit sets belong to one
    unit: they start empty at each unit root the walk reaches without passing through a reference."""

    def __init__(
        self, document: JsonValue, name_maps: frozenset[str], unit_pointers: frozenset[str], depth_limit: int | None
    ) -> None:
        self.document = document
        self.name_maps = name_maps
        self.unit_pointers = unit_pointers
        self.depth_limit = depth_limit
        self.has_omitted = False
        self.nodes = 0
        self.seen: set[str] = set()
        self.path: set[str] = set()

    def expand(self, node: JsonValue, pointer: str | None, hops: int = 0, is_name_map: bool = False) -> JsonValue:
        """`pointer` is the node's place in the document while the walk has not passed through a reference, else None.
        A unit root takes an empty revisit set and gives the enclosing unit's back when the walk leaves it."""
        if pointer not in self.unit_pointers:
            return self.expand_node(node, pointer, hops, is_name_map)
        enclosing, self.seen = self.seen, set()
        try:
            return self.expand_node(node, pointer, hops, is_name_map)
        finally:
            self.seen = enclosing

    def expand_node(self, node: JsonValue, pointer: str | None, hops: int, is_name_map: bool) -> JsonValue:
        self.nodes += 1
        if self.nodes > NODE_CAP:
            raise _OverCap
        if isinstance(node, list):
            return [
                self.expand(item, None if pointer is None else f"{pointer}/{index}", hops)
                for index, item in enumerate(node)
            ]
        if not isinstance(node, dict):
            return node
        members = {
            k: v
            if k.startswith("x-") and not is_name_map
            else self.expand(
                v, None if pointer is None else f"{pointer}/{escape(k)}", hops, k in self.name_maps and not is_name_map
            )
            for k, v in node.items()
            if k != "$ref" or is_name_map
        }
        ref = node.get("$ref")
        if is_name_map or not isinstance(ref, str) or not ref.startswith("#"):
            return members if is_name_map or "$ref" not in node else {"$ref": ref, **members}
        pointer = unquote(ref[1:])
        try:
            target = resolve(self.document, pointer)
        except LookupError:
            return {"$ref": ref, **members}
        return self.follow(ref, pointer, target, members, hops)

    def follow(self, ref: str, pointer: str, target: JsonValue, siblings: dict[str, JsonValue], hops: int) -> JsonValue:
        if pointer in self.path:
            return {"$circular": ref}
        if pointer in self.seen:
            return {"$seen": ref}
        if self.depth_limit is not None and hops >= self.depth_limit:
            self.has_omitted = True
            return {"$omitted": ref}
        self.seen.add(pointer)
        self.path.add(pointer)
        try:
            inlined = self.expand(target, None, hops + 1)
            # Siblings of a $ref (OpenAPI 3.1) stay beside the inlined target; a marker stands alone.
            return {**inlined, **siblings} if isinstance(inlined, dict) else inlined
        finally:
            self.path.discard(pointer)


def _walk_breadth_first(node: JsonValue) -> Iterator[tuple[int, str | int | None, JsonValue]]:
    """Every node as (its parent's place in this order, its key or index, the node), level by level and in document
    order within a level."""
    queue: deque[tuple[int, str | int | None, JsonValue]] = deque([(-1, None, node)])
    place = 0
    while queue:
        parent, slot, value = queue.popleft()
        yield parent, slot, value
        if isinstance(value, dict):
            queue.extend((place, key, item) for key, item in value.items())
        elif isinstance(value, list):
            queue.extend((place, index, item) for index, item in enumerate(value))
        place += 1


def _find_stubs(value: JsonValue) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            if (key in MARKERS or key == "$ref") and isinstance(item, str):
                yield item
            else:
                yield from _find_stubs(item)
    elif isinstance(value, list):
        for item in value:
            yield from _find_stubs(item)


class Renderer:
    """The renders of one document's nodes, each written once. A node's default render is inline-stub, or the deepest
    pass that fits the cap when that is over it, or a pruned tree when no pass fits; expand takes the passes alone,
    to a depth when one is given."""

    def __init__(self, document: JsonValue, graph: UnitGraph, mapping: Mapping) -> None:
        self.document = document
        self.mapping = mapping
        self.units: dict[str, UnitRecord] = {unit.id.partition("#")[2]: unit for unit in graph.units}
        self.name_maps = frozenset(mapping.name_map_keys)
        self.defaults: dict[str, Result] = {}
        self.expansions: dict[tuple[str, int | None], Result] = {}

    def render_primary(self) -> None:
        for pointer, unit in self.units.items():
            if unit.type == self.mapping.primary_unit_type:
                self.get(pointer)

    def get(self, pointer: str) -> Result:
        if pointer not in self.defaults:
            node, header = self.read(pointer)
            expansion = self.expand_tree(node, pointer, None)
            if expansion is None:
                result = self.prune(pointer, header, node)
            elif self.is_over_cap(header, expansion.tree):
                result = self.budget(pointer, header, node, None, is_from_zero=False)
            else:
                result = self.render(pointer, header, expansion.tree)
                if result.tokens > CAP:
                    result = self.budget(pointer, header, node, None, is_from_zero=False)
            self.defaults[pointer] = result
        return self.defaults[pointer]

    def expand(self, pointer: str, depth: int | None) -> Result:
        if (pointer, depth) not in self.expansions:
            node, header = self.read(pointer)
            self.expansions[pointer, depth] = self.budget(pointer, header, node, depth, is_from_zero=True)
        return self.expansions[pointer, depth]

    def read(self, pointer: str) -> tuple[JsonValue, str]:
        """The node to render, with an inherited list copied in ahead of its own, and the header it is written under:
        the mapping's for a unit and the pointer for any other node."""
        raw = resolve(self.document, pointer)
        unit = self.units.get(pointer)
        if unit is None:
            return raw, f"#{pointer}"
        header = write_line(
            self.mapping.render_header,
            display_name=unit.display_name,
            pointer=pointer,
            node=raw,
            document=self.document,
        )
        return self.copy_inherited(unit, raw), header

    def copy_inherited(self, unit: UnitRecord, node: JsonValue) -> JsonValue:
        for rule in self.mapping.inherited_context:
            if rule.unit_type != unit.type or not isinstance(node, dict):
                continue
            items = dict.fromkeys(
                (value.source.partition("#")[2], "/".join(value.path.split("/")[:3]))
                for value in unit.inherited
                if value.path.split("/")[1:2] == [escape(rule.key)]
            )
            values = [resolve(self.document, source + item) for source, item in items if item.count("/") == 2]
            if values:
                own = node.get(rule.key, [])
                node = {**node, rule.key: [*values, *(own if isinstance(own, list) else [own])]}
        return node

    def expand_tree(self, node: JsonValue, pointer: str, depth_limit: int | None) -> _Expansion | None:
        """The node with its references handled, None when that passes the node cap."""
        expander = _Expander(self.document, self.name_maps, frozenset(self.units), depth_limit)
        try:
            return _Expansion(expander.expand(node, pointer), expander.has_omitted)
        except _OverCap:
            return None

    def is_over_cap(self, header: str, tree: JsonValue) -> bool:
        """Whether the tree cannot fit the cap, judged from its minified text, which is much cheaper to write. A text
        longer than PREFIX characters is judged by its first PREFIX characters, cut after a comma: they alone hold
        more tokens than the cap allows, with room over for the cut."""
        text = f"{header}\n{write(tree, 'minified')}"
        limit = CAP / UNQUOTED_RATIO
        if len(text) > PREFIX and count_tokens(text[: text.rfind(",", 0, PREFIX) + 1]) > limit + PREFIX_MARGIN:
            return True
        return count_tokens(text) > limit

    def render(self, pointer: str, header: str, tree: JsonValue, is_pruned: bool = False) -> Result:
        text = f"{header}\n{write(tree)}"
        return Result(pointer, text, count_tokens(text), tree, is_pruned, tuple(dict.fromkeys(_find_stubs(tree))))

    def budget(self, pointer: str, header: str, node: JsonValue, max_depth: int | None, is_from_zero: bool) -> Result:
        """The deepest pass within the cap: the shallowest pass, then expanded one hop deeper per pass until nothing
        is cut or a pass passes the node cap. The shallowest pass is the node as written, or with `is_from_zero` the
        expansion at depth limit 0, where every reference that would be followed is an `$omitted` stub. A pass is not
        always larger than the one before (a reference cut at one depth is met again, shallower, in a later place), so
        every pass is judged and the last one that fits is kept. With no pass that fits, the shallowest is pruned."""
        shallowest, has_omitted = node, True
        if is_from_zero:
            start = self.expand_tree(node, pointer, 0)
            if start is not None:
                shallowest, has_omitted = start.tree, start.has_omitted
        kept = self.render(pointer, header, shallowest)
        if kept.tokens > CAP:
            return self.prune(pointer, header, shallowest)
        depth = 1
        while (
            has_omitted
            and (max_depth is None or depth <= max_depth)
            and (expansion := self.expand_tree(node, pointer, depth))
        ):
            if not self.is_over_cap(header, expansion.tree):
                candidate = self.render(pointer, header, expansion.tree)
                if candidate.tokens <= CAP:
                    kept = candidate
            if not expansion.has_omitted:
                break
            depth += 1
        return kept

    def prune(self, pointer: str, header: str, node: JsonValue) -> Result:
        """The node's first nodes, breadth first and in document order within a level, as many as fit the cap with
        the header; each parent's elided children are one `$elided` count. A string over the cap by itself that
        comes next is cut to the room left, its marker included, and the walk ends there."""
        nodes: list[tuple[int, str | int | None, JsonValue]] = []
        source = _walk_breadth_first(node)

        def have(count: int) -> bool:
            while len(nodes) < count and (following := next(source, None)):
                nodes.append(following)
            return len(nodes) >= count

        def build_tree(count: int, last: JsonValue | None = None) -> JsonValue:
            """The first count nodes, the last one replaced by `last` when that is given."""
            shells: list[JsonValue] = []
            kept = [0] * count
            for place, (parent, slot, value) in enumerate(nodes[:count]):
                shell = {} if isinstance(value, dict) else [] if isinstance(value, list) else value
                if last is not None and place == count - 1:
                    shell = last
                shells.append(shell)
                parent_shell = shells[parent] if parent >= 0 else None
                if isinstance(parent_shell, dict):
                    parent_shell[str(slot)] = shell
                elif isinstance(parent_shell, list):
                    parent_shell.append(shell)
                if parent >= 0:
                    kept[parent] += 1
            for place, shell in enumerate(shells):
                value = nodes[place][2]
                elided = len(value) - kept[place] if isinstance(value, dict | list) else 0
                if elided and isinstance(shell, dict):
                    shell["$elided"] = elided
                elif elided and isinstance(shell, list):
                    shell.append({"$elided": elided})
            return shells[0]

        def fits(tree: JsonValue) -> bool:
            return count_tokens(f"{header}\n{write(tree)}") <= CAP

        fitting, failing = 0, None
        step = 1
        while failing is None:
            if not have(step):
                if fits(build_tree(len(nodes))):
                    fitting = len(nodes)
                else:
                    failing = len(nodes)
                break
            if fits(build_tree(step)):
                fitting, step = step, step * 2
            else:
                failing = step
        while failing is not None and failing - fitting > 1:
            middle = (fitting + failing) // 2
            if fits(build_tree(middle)):
                fitting = middle
            else:
                failing = middle
        tree = build_tree(fitting) if fitting else None
        if have(fitting + 1) and isinstance(following := nodes[fitting][2], str):
            cut = self.cut(following, lambda text: fits(build_tree(fitting + 1, text)))
            if cut is not None:
                tree = build_tree(fitting + 1, cut)
        assert tree is not None, "a pointer's header alone is over the cap"
        return self.render(pointer, header, tree, is_pruned=True)

    def cut(self, text: str, fits: Callable[[str], bool]) -> str | None:
        """The start of a string that is over the cap by itself, ending in a marker that gives the tokens cut, as
        long as still fits; None when the string is not over the cap or not even the marker fits."""
        encoding = load_encoding()
        tokens = encoding.encode_ordinary(text)
        if len(tokens) <= CAP:
            return None
        starts = encoding.decode_with_offsets(tokens)[1]

        def cut_at(count: int) -> str:
            return f"{text[: starts[count]]}... [{len(tokens) - count} tokens cut]"

        low, high = -1, len(tokens)
        while high - low > 1:
            middle = (low + high) // 2
            if fits(cut_at(middle)):
                low = middle
            else:
                high = middle
        return cut_at(low) if low >= 0 else None
