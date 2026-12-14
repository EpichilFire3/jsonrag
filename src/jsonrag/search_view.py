"""The reference-transparent view of a document that a JSONPath runs over, and the pointers it selects.

The view follows the revisit rule of the renders lazily, so that a path pays only for the nodes it visits. Nothing here
names a key of any family: the name maps and the units come in as arguments.
"""

from collections.abc import Iterator, Mapping, Sequence

from jsonpath_rfc9535 import JSONPathEnvironment, JSONPathError, JSONPathNode, JSONPathRecursionError, _ast
from pydantic import JsonValue

from jsonrag.pointers import escape, follow_references, read_reference, resolve
from jsonrag.render import NODE_CAP
from jsonrag.search_arguments import SearchRefused

# A reference chain of the revisit rule can run past the library's default depth of 100 (Stripe's deepest is 77, and
# the nesting of the schemas it passes through adds to it). The abstract resolver reads the view's Mapping and Sequence.
# The expression limit counts every expression of a path, not its nesting: the library's 30 ends a filter at 9 conditions.
ENVIRONMENT = JSONPathEnvironment(max_recursion_depth=900, max_expression_depth=900, composite_types="abstract")


class _OverLimit(Exception):
    pass


class _View:
    """One evaluation's lazy reference-transparent view. It holds the nodes counted so far, which is what the limit is
    over, and the revisit sets of the units it has entered."""

    def __init__(self, document: JsonValue, name_maps: frozenset[str], units: frozenset[str]) -> None:
        self.document = document
        self.name_maps = name_maps
        self.units = units
        self.nodes = 0

    def count(self) -> None:
        self.nodes += 1
        if self.nodes > NODE_CAP:
            raise _OverLimit

    def wrap(
        self,
        value: JsonValue,
        pointer: str,
        seen: dict[str, str],
        trail: frozenset[str],
        *,
        is_via_ref: bool,
        is_name_map: bool = False,
    ) -> object:
        """The node as the view shows it. `seen` holds the targets this evaluation has followed in the unit, each with the
        site that followed it: reading that site again follows it again, and any other site is `$seen`. `trail` holds the
        ones on the way down. A unit root reached without a reference starts a revisit set of its own."""
        if not isinstance(value, dict | list):
            return value
        if not is_via_ref and pointer in self.units:
            seen = {}
        if isinstance(value, list):
            return _List(self, value, pointer, seen, trail, is_via_ref)
        reference = None if is_name_map else read_reference(self.document, value)
        if reference is None:
            return _Dict(self, value, pointer, seen, trail, is_via_ref, is_name_map=is_name_map)
        ref, target, node = reference
        if target in trail or seen.setdefault(target, pointer) != pointer:
            marker = {"$circular" if target in trail else "$seen": ref}
            return _Dict(self, marker, pointer, seen, trail, is_via_ref, is_marker=True)
        inlined = self.wrap(node, target, seen, trail | {target}, is_via_ref=True)
        if not isinstance(inlined, _Dict):
            return inlined
        siblings = {key: item for key, item in value.items() if key != "$ref"}
        return _Dict(self, siblings, pointer, seen, trail, is_via_ref, target=inlined)


class _Node:
    """`is_via_ref` is True below a reference: a unit root there starts no revisit set."""

    __slots__ = ("is_via_ref", "pointer", "seen", "trail", "view")

    def __init__(
        self, view: _View, pointer: str, seen: dict[str, str], trail: frozenset[str], is_via_ref: bool
    ) -> None:
        self.view, self.pointer, self.seen, self.trail, self.is_via_ref = view, pointer, seen, trail, is_via_ref


class _Dict(_Node, Mapping[str, object]):
    """An object of the view: its own members, and when it is a reference the target's members behind them, the
    siblings of the `$ref` taking the place of the target's members of the same name."""

    __slots__ = ("is_marker", "is_name_map", "own", "site", "target")

    def __init__(
        self,
        view: _View,
        own: dict[str, JsonValue],
        pointer: str,
        seen: dict[str, str],
        trail: frozenset[str],
        is_via_ref: bool,
        *,
        is_name_map: bool = False,
        is_marker: bool = False,
        target: "_Dict | None" = None,
    ) -> None:
        super().__init__(view, pointer if target is None else target.pointer, seen, trail, is_via_ref)
        self.own, self.is_name_map, self.is_marker, self.target = own, is_name_map, is_marker, target
        self.site = pointer

    def __getitem__(self, key: str) -> object:
        self.view.count()
        if key in self.own:
            item = self.own[key]
            if key.startswith("x-") and not self.is_name_map:
                return item
            return self.view.wrap(
                item,
                self.pointer_of(key),
                self.seen,
                self.trail,
                is_via_ref=self.is_via_ref,
                is_name_map=key in self.view.name_maps and not self.is_name_map,
            )
        if self.target is None:
            raise KeyError(key)
        return self.target[key]

    def __contains__(self, key: object) -> bool:
        """The resolver tests a name before it reads it. A miss counts as the read that raised KeyError did, and a hit
        not at all, because the read that follows counts it."""
        found = key in self.own or (self.target is not None and key in self.target)
        if not found:
            self.view.count()
        return found

    def __iter__(self) -> Iterator[str]:
        return iter(self.own if self.target is None else dict.fromkeys([*self.target, *self.own]))

    def __len__(self) -> int:
        return len(self.own) if self.target is None else len(dict.fromkeys([*self.target, *self.own]))

    def pointer_of(self, key: str) -> str:
        """The place in the document of the member, which for a target's member is the target's own."""
        if self.is_marker:
            return self.site
        if key not in self.own and self.target is not None:
            return self.target.pointer_of(key)
        return f"{self.site}/{escape(key)}"


class _List(_Node, Sequence[object]):
    __slots__ = ("items",)

    def __init__(
        self,
        view: _View,
        items: list[JsonValue],
        pointer: str,
        seen: dict[str, str],
        trail: frozenset[str],
        is_via_ref: bool,
    ) -> None:
        super().__init__(view, pointer, seen, trail, is_via_ref)
        self.items = items

    def __getitem__(self, index: int | slice) -> object:  # a slice gives a list, as the library asks
        if isinstance(index, slice):
            return [self[position] for position in range(*index.indices(len(self.items)))]
        self.view.count()
        return self.view.wrap(
            self.items[index],
            self.pointer_of(index),
            self.seen,
            self.trail,
            is_via_ref=self.is_via_ref,
        )

    def __len__(self) -> int:
        return len(self.items)

    def pointer_of(self, index: int | str) -> str:
        return f"{self.pointer}/{index}"


def _find_pointer(match: JSONPathNode) -> str:
    """The match's place in the document: the pointer of the nearest node of the view above it, then the keys below."""
    below: list[str | int] = []
    node = match
    while not isinstance(node.value, _Node) and (parent := node.parent()) is not None:
        below.append(node.location[-1])
        node = parent
    if not isinstance(node.value, _Node):
        return ""
    if not below:
        return node.value.pointer
    first = below.pop()
    pointer = node.value.pointer_of(first if isinstance(node.value, _Dict) else int(first))
    # a reference that ends at a scalar shows only the scalar
    if not below and not isinstance(match.value, dict | list):
        member = resolve(node.value.view.document, pointer)
        chain = follow_references(node.value.view.document, member) if isinstance(member, dict) else None
        if chain is not None and chain[0] is not None:
            return chain[0]
    return pointer + "".join(f"/{escape(str(part))}" for part in reversed(below))


def _list_members(node: JsonValue) -> Iterator[tuple[str | int, JsonValue]]:
    if isinstance(node, list):
        return enumerate(node)
    return iter(node.items() if isinstance(node, dict) else ())


def _find_named(document: JsonValue, name: str, name_maps: frozenset[str]) -> list[str]:
    """The pointers of the members called `name` at any depth of the document, each once, in the document order of the
    pointers. As in the view, a reference that navigates is not a member and a member whose value is one is given by the
    pointer where its chain ends, and an x- value is opaque (a reference in it is plain data) and a name map's keys are
    names. The document is walked once: the walk over the view takes 36 seconds on Stripe, because every unit expands
    the components it reaches again. Not recursive, so no depth or node count refuses it."""
    order = {"": 0}  # the document order of every member: a scalar target of a reference is given by its own pointer
    given: list[str] = []
    stack = [("", document, _list_members(document), False, False)]
    while stack:
        pointer, node, members, is_name_map, is_opaque = stack[-1]
        for key, value in members:
            is_container = isinstance(value, dict | list)
            place = f"{pointer}/{escape(str(key))}"
            is_value_opaque = is_opaque or (isinstance(key, str) and key.startswith("x-") and not is_name_map)
            is_value_map = isinstance(value, dict) and not is_value_opaque and key in name_maps and not is_name_map
            order.setdefault(place, len(order))
            if key == name and not (
                key == "$ref"
                and isinstance(node, dict)
                and not (is_name_map or is_opaque)
                and read_reference(document, node) is not None
            ):
                chain = (
                    follow_references(document, value)
                    if isinstance(value, dict) and not is_value_opaque and not is_value_map
                    else None
                )
                given.append(place if chain is None or chain[0] is None else chain[0])
            if is_container:
                stack.append((place, value, _list_members(value), is_value_map, is_value_opaque))
                break
        else:
            stack.pop()
    return sorted(dict.fromkeys(given), key=order.__getitem__)


def find_pointers(
    document: JsonValue,
    path: str,
    *,
    name_maps: frozenset[str] = frozenset(),
    units: frozenset[str] = frozenset(),
) -> list[str]:
    """The pointers into the document of what the JSONPath selects in its reference-transparent view, in the order
    found and without repeats. A reference whose target is on the way down, or was followed already in the unit this
    evaluation is in, ends the walk there. A path of the form `$..name` is the exception: it has no revisit rule and no
    node limit, and answers in the document order of the pointers. Raises SearchRefused for a path that does not parse,
    one whose filters are too long or too deeply nested for the path library, an evaluation over the node limit and a
    descent too deep for the path library to follow (never for that form)."""
    try:
        compiled = ENVIRONMENT.compile(path)
    except JSONPathRecursionError as error:
        raise SearchRefused(
            f"jsonpath: {path!r} has too many filter conditions, or nests them too deeply; split it into several paths"
        ) from error
    except JSONPathError as error:
        token = getattr(error, "token", None)
        position = len(path) if token is None else token[1]
        raise SearchRefused(f"jsonpath: {path!r} does not parse at position {position}: {error.args[0]}") from error
    match compiled.segments:
        case ((_ast.DESCENDANT_SEGMENT, _, ((_ast.NAME_SELECTOR, _, name),)),):
            return _find_named(document, name, name_maps)
    view = _View(document, name_maps, units)
    root = view.wrap(document, "", {}, frozenset(), is_via_ref=False)
    try:
        return list(dict.fromkeys(_find_pointer(match) for match in compiled.finditer(root)))
    except _OverLimit:
        raise SearchRefused(f"jsonpath: {path!r} passes the limit of {NODE_CAP:,} nodes; narrow it") from None
    except (RecursionError, JSONPathRecursionError) as error:  # the library's own limit on a descent is the second
        raise SearchRefused(f"jsonpath: {path!r} descends deeper than the path library can follow") from error
