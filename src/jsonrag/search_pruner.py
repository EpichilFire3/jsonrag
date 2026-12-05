"""The pruned tree of one unit of a direct search: the route to every match, then what the cap leaves room for."""

from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple

from pydantic import JsonValue

from jsonrag.pointers import resolve, unescape
from jsonrag.render import CAP, Renderer, find_fitting, name_references, walk_breadth_first
from jsonrag.serialise import write
from jsonrag.tokens import count_tokens, load_encoding


class Pruned(NamedTuple):
    """What a Pruner gives back: the tree, the header it is written under (cut when not even the unit's shell fit
    beside it), and whether the cap cost the tree a route, a cut string or contents."""

    tree: JsonValue
    header: str
    is_pruned: bool


class Pruner:
    """The pruned tree of one unit: the route to every match first, the matched strings cut as far as that needs, then
    the contents of matched objects and arrays breadth first, all under the cap in unquoted notation with the header."""

    def __init__(self, document: JsonValue, root: str, header: str, name: str = "") -> None:
        self.base = resolve(document, root)
        self.root = root
        self.header = header
        self.name = name

    def prune(self, targets: Sequence[str]) -> Pruned:
        routes = [self._read_route(target) for target in targets]
        values = [self._read_value(route) for route in routes]
        strings = {route: value for route, value in zip(routes, values, strict=True) if isinstance(value, str)}
        cutters = {route: _prepare_cut(text) for route, text in strings.items()}
        lengths = {route: length for route, (length, _) in cutters.items()}

        def attempt(paths: Sequence[tuple[str | int, ...]], level: int | None) -> JsonValue | None:
            cuts = {
                path: cutters[path][1](level)
                for path in paths
                if level is not None and path in strings and lengths[path] > level
            }
            tree = self._build(paths, cuts)
            return tree if self._fits(tree) else None

        if (tree := attempt(routes, None)) is not None:
            return self._add_contents(tree, routes, values)
        longest = max(lengths.values(), default=0)
        level = self._find_level(routes, attempt, longest)
        if level is not None:
            return Pruned(attempt(routes, level), self.header, True)
        kept = self._find_prefix(routes, attempt)
        level = self._find_level(routes[:kept], attempt, longest)
        tree = attempt(routes[:kept], level or 0)
        if tree is None:  # not even the unit's shell fits beside the header, which is then cut as a long string is
            tree = self._build([], {})
            cut = Renderer.cut(self.header, lambda text: count_tokens(f"{text}\n{write(tree)}") <= CAP, is_forced=True)
            assert cut is not None, "a cut header and the unit's shell fit the cap"
            self.header = cut
        return Pruned(tree, self.header, True)

    @staticmethod
    def _find_level(
        paths: Sequence[tuple[str | int, ...]],
        attempt: Callable[[Sequence[tuple[str | int, ...]], int | None], JsonValue | None],
        longest: int,
    ) -> int | None:
        """The most tokens a matched string keeps so that the routes fit, None when not even the marker alone does."""
        if attempt(paths, 0) is None:
            return None
        low, high = 0, longest
        while high - low > 1:
            middle = (low + high) // 2
            if attempt(paths, middle) is None:
                high = middle
            else:
                low = middle
        return low

    @staticmethod
    def _find_prefix(
        routes: Sequence[tuple[str | int, ...]],
        attempt: Callable[[Sequence[tuple[str | int, ...]], int | None], JsonValue | None],
    ) -> int:
        """The most routes, from the first, that fit with every matched string cut to its marker."""
        low, high = 0, len(routes)
        while high - low > 1:
            middle = (low + high) // 2
            if attempt(routes[:middle], 0) is None:
                high = middle
            else:
                low = middle
        return low

    def _add_contents(
        self, routes_tree: JsonValue, routes: Sequence[tuple[str | int, ...]], values: Sequence[JsonValue]
    ) -> Pruned:
        containers = [route for route, value in zip(routes, values, strict=True) if isinstance(value, dict | list)]
        source = walk_breadth_first([self._read_value(route) for route in containers])
        next(source)  # the list of matched containers itself
        places: list[tuple[str | int, ...]] = [()]
        nodes: list[tuple[str | int, ...]] = []

        def load(count: int) -> int:
            while len(nodes) < count and (following := next(source, None)):
                parent, slot, _ = following
                path = containers[int(slot)] if parent == 0 else (*places[parent], slot)
                places.append(path)
                if parent != 0:
                    nodes.append(path)
            return len(nodes)

        def fits(count: int) -> bool:
            return self._fits(self._build([*routes, *nodes[:count]], {}))

        fitting = find_fitting(load, fits)
        return Pruned(self._build([*routes, *nodes[:fitting]], {}), self.header, load(fitting + 1) > fitting)

    def _fits(self, tree: JsonValue) -> bool:
        return count_tokens(f"{self.header}\n{write(tree)}") <= CAP

    def _read_route(self, pointer: str) -> tuple[str | int, ...]:
        """The keys and indexes from the unit's root to the node."""
        node, route = self.base, []
        for token in pointer[len(self.root) :].split("/")[1:]:
            step: str | int = int(token) if isinstance(node, list) else unescape(token)
            node = node[step]
            route.append(step)
        return tuple(route)

    def _read_value(self, route: tuple[str | int, ...]) -> JsonValue:
        node = self.base
        for step in route:
            node = node[step]
        return node

    def _build(self, paths: Sequence[tuple[str | int, ...]], cuts: Mapping[tuple[str | int, ...], str]) -> JsonValue:
        """The unit's node with only the members on the paths and the `$ref` of every reference on the way, in document
        order, and a count of what was left out."""
        slots: dict[tuple[str | int, ...], set[str | int]] = {}
        for path in paths:
            for depth in range(len(path)):
                slots.setdefault(path[:depth], set()).add(path[depth])

        def shape(node: JsonValue, path: tuple[str | int, ...]) -> JsonValue:
            if isinstance(node, dict):
                kept = slots.get(path, set()) | ({"$ref"} if isinstance(node.get("$ref"), str) else set())
                members = {key: shape(item, (*path, key)) for key, item in node.items() if key in kept}
                return {**members, "$elided": len(node) - len(members)} if len(members) < len(node) else members
            if isinstance(node, list):
                kept = slots.get(path, set())
                items = [shape(item, (*path, index)) for index, item in enumerate(node) if index in kept]
                return [*items, {"$elided": len(node) - len(items)}] if len(items) < len(node) else items
            return cuts.get(path, node)

        return name_references(self.name, shape(self.base, ()))


def _prepare_cut(text: str) -> tuple[int, Callable[[int], str]]:
    """The string's tokens, and the function that gives its first `keep` tokens and a marker with the number cut."""
    encoding = load_encoding()
    tokens = encoding.encode_ordinary(text)
    starts = encoding.decode_with_offsets(tokens)[1]
    return len(tokens), lambda keep: f"{text[: starts[keep]]}... [{len(tokens) - keep} tokens cut]"
