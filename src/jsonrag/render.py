"""Renders of a document's nodes: the revisit-rule expansion, its budgeted passes, and the pruned tree that keeps a
render under the cap.

The expander and the passes are copies of the experiment record's (p2_assembly.operation) with the family's facts
read from the mapping; the product never imports an experiment. A render is a header line, then the node in
unquoted notation.
"""

import re
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Annotated, Literal, NamedTuple

from pydantic import JsonValue, SkipValidation

from jsonrag.contracts import UnitGraph, UnitRecord
from jsonrag.mapping import InheritedContext, Mapping
from jsonrag.pointers import escape, read_pointer, resolve, unescape
from jsonrag.schema_fields import shallow
from jsonrag.serialise import write
from jsonrag.tokens import count_tokens, load_encoding
from jsonrag.unit_graph import write_line

CAP = 4_000  # o200k_base tokens in one render
# The rest-of-document unit's pointer: the root, which is also the pointer of the root unit a mapping may declare (a
# card). Only the Context's ranked ids read it as the rest unit; a tool given it reads the mapping's root unit.
REST = ""
REST_NAME = "rest of document"
NODE_CAP = 2_000_000  # an expansion past this is abandoned
MARKERS = ("$circular", "$seen", "$omitted")
# The smallest ratio of unquoted tokens to minified tokens that P2 measured over 2,716 renders (0.80), rounded down. A
# tree whose minified text is over the cap by more than it cannot fit unquoted, so its unquoted text is not written:
# on a cyclic specification most passes are hundreds of thousands of nodes.
UNQUOTED_RATIO = 0.75
PREFIX = 40_000  # characters, about 10,000 tokens of JSON
PREFIX_MARGIN = 8  # tokens: a cut can split one pretoken
_RUNS = re.compile(r"[^\s!-/:-@\[-`{-~]+").findall
_HAS_ALNUM = re.compile(r"[^\W_]").search


@dataclass(frozen=True)
class Result:
    """A node as the retriever returns it. `value` is the structure `text` serialises; `closed_references` are the
    references the render did not inline, left as `$ref` or marked, each as written."""

    pointer: str
    text: str
    tokens: int
    # Pydantic checks JsonValue only to 254 nested containers, which a render that inlines $refs can pass. The build
    # never validated this field, and a saved render's comes out of json.loads, so it is JSON already.
    value: Annotated[JsonValue, SkipValidation]
    is_pruned: bool
    closed_references: tuple[str, ...]


Policy = Literal["default", "share"]


class Stub(NamedTuple):
    """A unit's one-line stub and its tokens."""

    text: str
    tokens: int


class _Walk(NamedTuple):
    """What the unlimited walk of a unit found, for a later render under a smaller budget: `reach` as in _Expansion, and
    its render's tokens, None when that was judged over the cap."""

    reach: int
    tokens: int | None


@dataclass(frozen=True)
class PrimaryRenders:
    """What `render_primary` fills: a field unit's list render under `listed`, any other unit's default render under
    `default` with its walk."""

    listed: dict[str, Result]
    default: dict[str, Result]
    walks: dict[str, _Walk]


class _OverCap(Exception):
    pass


class _Gone:
    """What the strip of a node that lies in a primary unit, or of a container left empty by it, gives."""


GONE = _Gone()


class _Hopeless(Exception):
    """The partial tree already holds more tokens than the cap."""


class _Expansion(NamedTuple):
    """`reach` is the least depth limit that leaves nothing omitted: one more than the most hops of any reference the
    walk followed. A hopeless pass was abandoned: its tree is None and `has_omitted` is what it had seen so far."""

    tree: JsonValue
    has_omitted: bool
    reach: int
    is_hopeless: bool = False


def _floor_text(text: str) -> int:
    """A lower bound of the o200k_base tokens in a string or key. A run is a stretch with no space and no ASCII
    punctuation mark that holds a letter or a digit. No token holds the letters or digits of two runs, except that a
    contraction ('s, 't, 're, 've, 'm, 'll, 'd) joins the run after an apostrophe to the run before it. A stretch with
    no letter or digit counts nothing: one token can hold two of them (one token is two CJK brackets with a comma
    between them). A run is not cut at another character: `\\w` stops at the combining marks of Thai, Devanagari and
    Arabic, which the tokenizer keeps inside a word, and the runs it counted there were more than the tokens. A string
    with a run has at least one token."""
    runs = sum(1 for run in _RUNS(text) if _HAS_ALNUM(run))
    return max(runs - text.count("'"), 1) if runs else 0


def _floor_scalar(value: JsonValue) -> int:
    return _floor_text(value) if isinstance(value, str) else 1


def _floor_tokens(value: JsonValue) -> int:
    """A lower bound of the tokens in the value's text, in any notation: the bound of each scalar and each key. The
    text between two scalars or keys (a colon, a comma, a bracket, a quote) holds only spaces and ASCII punctuation,
    which no token of letters or digits crosses."""
    if isinstance(value, dict):
        return sum(_floor_text(key) + _floor_tokens(item) for key, item in value.items())
    if isinstance(value, list):
        return sum(map(_floor_tokens, value))
    return _floor_scalar(value)


def name_references(name: str, node: JsonValue) -> JsonValue:
    """The node as a set shows it: every local `$ref` and the target of every marker written `<document>#<pointer>`, the
    form a call takes. A document alone (no name) keeps the `#<fragment>` it was written with and the node itself."""
    if not name or not isinstance(node, dict | list):
        return node
    if isinstance(node, list):
        return [name_references(name, item) for item in node]
    return {
        key: f"{name}#{read_pointer(item)}"
        if (key in MARKERS or key == "$ref") and isinstance(item, str) and item.startswith("#")
        else name_references(name, item)
        for key, item in node.items()
    }


class _Expander:
    """Inlines the document's own `$ref`s in a node. A reference on the expansion path becomes `$circular` and any
    other revisit `$seen`; with a depth limit a reference that many hops deep becomes `$omitted`. A marker carries the
    `$ref` as written. An x- value is opaque, and a key in a name-map mapping is a name. The revisit sets belong to one
    unit: they start empty at each unit root the walk reaches without passing through a reference."""

    def __init__(
        self,
        document: JsonValue,
        name_maps: frozenset[str],
        unit_pointers: frozenset[str],
        depth_limit: int | None,
        floor_cap: int | None = None,
    ) -> None:
        self.document = document
        self.name_maps = name_maps
        self.unit_pointers = unit_pointers
        self.depth_limit = depth_limit
        self.has_omitted = False
        self.reach = 0
        self.nodes = 0
        # With a floor_cap the walk raises _Hopeless once the tokens it has surely written pass it. `floor` is a lower
        # bound of the final tree's tokens; what a reference site's siblings hold may still be dropped (a marker
        # stands alone, a sibling key replaces the target's), so nothing is judged while a site is open (`pending`).
        self.floor_cap = floor_cap
        self.floor = 0
        self.pending = 0
        self.is_marker = False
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
            items: list[JsonValue] = []
            for index, item in enumerate(node):
                if isinstance(item, dict | list):
                    items.append(self.expand(item, None if pointer is None else f"{pointer}/{index}", hops))
                else:
                    items.append(self.keep_scalar(item))
            return items
        if not isinstance(node, dict):
            if self.floor_cap is not None:
                self.add_floor(_floor_scalar(node))
            return node
        ref = node.get("$ref")
        site_ref = ref if not is_name_map and isinstance(ref, str) and ref.startswith("#") else None
        is_open = site_ref is not None and self.floor_cap is not None and len(node) > 1
        start = self.floor
        if is_open:
            self.pending += 1
        if self.floor_cap is not None:
            self.add_floor(sum(_floor_text(key) for key in node if key != "$ref" or is_name_map))
        members: dict[str, JsonValue] = {}
        for key, value in node.items():
            if key == "$ref" and not is_name_map:
                continue
            if key.startswith("x-") and not is_name_map:
                members[key] = value
            elif isinstance(value, dict | list):
                members[key] = self.expand(
                    value,
                    None if pointer is None else f"{pointer}/{escape(key)}",
                    hops,
                    key in self.name_maps and not is_name_map,
                )
            else:
                members[key] = self.keep_scalar(value)
        if site_ref is None:
            return members if is_name_map or "$ref" not in node else {"$ref": ref, **members}
        pointer = read_pointer(site_ref)
        try:
            target = resolve(self.document, pointer)
        except LookupError:
            if is_open:
                self.close_site()
            return {"$ref": site_ref, **members}
        members_floor = self.floor - start
        self.is_marker = False
        result = self.follow(site_ref, pointer, target, members, hops)
        if is_open:
            if self.is_marker:
                self.floor = start + 1
            elif not isinstance(result, dict):
                self.floor -= members_floor
            self.close_site()
        return result

    def keep_scalar(self, value: JsonValue) -> JsonValue:
        """A scalar member, counted as the walk of a node would count it without the call."""
        self.nodes += 1
        if self.nodes > NODE_CAP:
            raise _OverCap
        if self.floor_cap is not None:
            self.add_floor(_floor_scalar(value))
        return value

    def add_floor(self, tokens: int) -> None:
        self.floor += tokens
        if self.floor_cap is not None and self.floor > self.floor_cap and not self.pending:
            raise _Hopeless

    def close_site(self) -> None:
        self.pending -= 1
        self.add_floor(0)

    def follow(self, ref: str, pointer: str, target: JsonValue, siblings: dict[str, JsonValue], hops: int) -> JsonValue:
        if pointer in self.path:
            self.is_marker = True
            return {"$circular": ref}
        if pointer in self.seen:
            self.is_marker = True
            return {"$seen": ref}
        if self.depth_limit is not None and hops >= self.depth_limit:
            self.has_omitted = True
            self.is_marker = True
            return {"$omitted": ref}
        self.reach = max(self.reach, hops + 1)
        self.seen.add(pointer)
        self.path.add(pointer)
        try:
            inlined = self.expand(target, None, hops + 1)
            self.is_marker = False
            if not isinstance(inlined, dict):
                return inlined
            if self.floor_cap is not None:
                for key in siblings.keys() & inlined.keys():
                    self.floor -= _floor_tokens(inlined[key]) + _floor_text(key)
            # Siblings of a $ref (OpenAPI 3.1) stay beside the inlined target.
            return {**inlined, **siblings}
        finally:
            self.path.discard(pointer)


def walk_breadth_first(node: JsonValue) -> Iterator[tuple[int, str | int | None, JsonValue]]:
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


def find_fitting(load: Callable[[int], int], fits: Callable[[int], bool]) -> int:
    """The most items, from the first, whose tree still fits the cap: the count doubles until one fails, then is
    bisected. `load(count)` reads items up to `count` and gives how many there are so far, fewer than `count` when
    the source has no more; `fits(count)` is whether the first `count` fit."""
    fitting, failing, step = 0, None, 1
    while failing is None:
        if (loaded := load(step)) < step:
            if fits(loaded):
                fitting = loaded
            else:
                failing = loaded
            break
        if fits(step):
            fitting, step = step, step * 2
        else:
            failing = step
    while failing is not None and failing - fitting > 1:
        middle = (fitting + failing) // 2
        if fits(middle):
            fitting = middle
        else:
            failing = middle
    return fitting


def _find_closed_references(value: JsonValue) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            if (key in MARKERS or key == "$ref") and isinstance(item, str):
                yield item
            else:
                yield from _find_closed_references(item)
    elif isinstance(value, list):
        for item in value:
            yield from _find_closed_references(item)


class Renderer:
    """The renders of one document's nodes, each written once. A node's default render is inline-stub, or the deepest
    pass that fits the cap when that is over it, or a pruned tree when no pass fits; expand takes the passes alone,
    to a depth when one is given."""

    def __init__(self, document: JsonValue, graph: UnitGraph, mapping: Mapping, name: str = "") -> None:
        """`name` is the document's, which a set puts before the `#` of the header of a node that is no unit."""
        self.document = document
        self.mapping = mapping
        self.name = name
        self.units: dict[str, UnitRecord] = {unit.id.partition("#")[2]: unit for unit in graph.units}
        self.name_maps = frozenset(mapping.name_map_keys)
        self.unit_pointers = frozenset(self.units)
        # A render is a function of its unit, policy and budget: the default is the cap's, a share is the equal-split
        # list's, None where the unit as written is over it (the list sends a stub).
        self.memo: dict[tuple[str, Policy, int], Result | None] = {}
        self.expansions: dict[tuple[str, int | None], Result] = {}
        self.components: dict[str, Result] = {}
        self.listings: dict[str, Result] = {}
        self.walks: dict[str, _Walk] = {}
        self.stub_memo: dict[str, Stub] = {}
        self.unexpanded: dict[str, Result] = {}
        self.rest_memo: list[Result | None] = []

    def list_primary(self) -> list[str]:
        types = self.mapping.primary_unit_types
        return [pointer for pointer, unit in self.units.items() if unit.type in types]

    def render_primary(self) -> None:
        for pointer in self.list_primary():
            self.listed(pointer)

    def dump_primary(self) -> PrimaryRenders:
        """What `render_primary` filled. A `get` or `expand` of a primary unit a query asked for, a share and a stub are
        not in it: a build leaves them to be written when first asked for."""
        renders = PrimaryRenders({}, {}, {})
        for pointer in self.list_primary():
            if self.read_field(pointer) is not None:
                renders.listed[pointer] = self.listings[pointer]
                continue
            renders.default[pointer] = self.get(pointer)
            if pointer in self.walks:
                renders.walks[pointer] = self.walks[pointer]
        return renders

    def restore_primary(self, renders: PrimaryRenders) -> None:
        """Fill what `dump_primary` returned, so that no unit is rendered again."""
        self.listings |= renders.listed
        self.memo |= {(pointer, "default", CAP): result for pointer, result in renders.default.items()}
        self.walks |= renders.walks

    def read_field(self, pointer: str) -> dict[str, JsonValue] | None:
        """The own keywords of a field unit and the names of its children, None for a unit of any other type."""
        node = resolve(self.document, pointer)
        return (
            shallow(node)
            if isinstance(node, dict) and self.units[pointer].type == self.mapping.field_unit_type
            else None
        )

    def listed(self, pointer: str) -> Result:
        """The unit's render in a ranked list: for a field the keywords it owns and its children's names, whose subtrees
        are what `get` adds; for any other unit its default render."""
        if pointer == REST:
            result = self.find_rest()
            assert result is not None, "only a document with a rest has its rest listed"
            return result
        tree = self.read_field(pointer)
        if tree is None:
            return self.get(pointer)
        if pointer not in self.listings:
            header = self.read(pointer)[1]
            result = self.render(pointer, header, tree)
            self.listings[pointer] = result if result.tokens <= CAP else self.prune(pointer, header, tree)
        return self.listings[pointer]

    def share_listed(self, pointer: str, tokens: int) -> Result | None:
        """The unit's render in an equal share of a ranked list, None when it is over the share and the list sends a
        stub."""
        if pointer != REST and self.read_field(pointer) is None:
            return self.share(pointer, tokens)
        result = self.listed(pointer)
        return result if result.tokens <= tokens else None

    def get(self, pointer: str) -> Result:
        key = (pointer, "default", CAP)
        if key not in self.memo:
            self.memo[key] = self.write_default(pointer)
        result = self.memo[key]
        assert result is not None, "only a share render is None"
        return result

    def write_default(self, pointer: str) -> Result:
        node, header = self.read(pointer)
        expansion = self.expand_tree(node, pointer, None)
        if expansion is None:
            return self.prune(pointer, header, node)
        if self.is_over_cap(header, expansion.tree):
            self.walks[pointer] = _Walk(expansion.reach, None)
            return self.budget(pointer, header, node, None, is_from_zero=False, reach=expansion.reach)
        result = self.render(pointer, header, expansion.tree)
        if result.tokens > CAP:
            self.walks[pointer] = _Walk(expansion.reach, None)
            return self.budget(pointer, header, node, None, is_from_zero=False, reach=expansion.reach)
        self.walks[pointer] = _Walk(expansion.reach, result.tokens)
        return result

    def share(self, pointer: str, tokens: int) -> Result | None:
        """The unit's render in an equal share of a list: the deepest pass within `tokens`, None when the unit as written
        is over it. From the cap up the share is the default render, pruned when it must be."""
        if tokens >= CAP:
            return self.get(pointer)
        key = (pointer, "share", tokens)
        if key not in self.memo:
            self.memo[key] = self.write_share(pointer, tokens)
        return self.memo[key]

    def write_share(self, pointer: str, tokens: int) -> Result | None:
        default = self.get(pointer)
        node, header = self.read(pointer)
        if pointer not in self.unexpanded:  # once for every share the unit is listed under
            self.unexpanded[pointer] = self.render(pointer, header, node)
        if self.unexpanded[pointer].tokens > tokens:
            return None
        walk = self.walks.get(pointer)
        if walk is not None and walk.tokens is not None and walk.tokens <= tokens:
            return default
        reach = None if walk is None else walk.reach
        return self.budget(pointer, header, node, None, is_from_zero=False, reach=reach, cap=tokens)

    def stub(self, pointer: str) -> Stub:
        """The unit's one-line stub, ending in its id, and its tokens."""
        if pointer not in self.stub_memo:
            if pointer == REST:
                text = REST_NAME
            else:
                text = write_line(
                    self.mapping.stub_line,
                    display_name=self.units[pointer].display_name,
                    pointer=pointer,
                    node=resolve(self.document, pointer),
                    document=self.document,
                )
            text = f"{text} {self.write_id(pointer)}"
            self.stub_memo[pointer] = Stub(text, count_tokens(text))
        return self.stub_memo[pointer]

    def strip_units(self, node: JsonValue, pointer: str, primary: frozenset[str]) -> JsonValue | _Gone:
        """The node without the primary units in it, a container they emptied removed with them."""
        if pointer in primary:
            return GONE
        if isinstance(node, dict):
            members = {key: self.strip_units(item, f"{pointer}/{escape(key)}", primary) for key, item in node.items()}
            kept = {key: item for key, item in members.items() if not isinstance(item, _Gone)}
            return kept if kept or not node else GONE
        if isinstance(node, list):
            items = [self.strip_units(item, f"{pointer}/{index}", primary) for index, item in enumerate(node)]
            kept_items = [item for item in items if not isinstance(item, _Gone)]
            return kept_items if kept_items or not node else GONE
        return node

    def find_rest(self) -> Result | None:
        """The rest-of-document unit's render, None when the document has none: every node lies in a primary unit."""
        if not self.rest_memo:
            tree = self.strip_units(self.document, "", frozenset(self.list_primary()))
            if isinstance(tree, _Gone):
                self.rest_memo.append(None)
            else:
                header = f"{REST_NAME} {self.write_id(REST)}"
                result = self.render(REST, header, tree)
                self.rest_memo.append(result if result.tokens <= CAP else self.prune(REST, header, tree))
        return self.rest_memo[0]

    def expand(self, pointer: str, depth: int | None) -> Result:
        if (pointer, depth) not in self.expansions:
            node, header = self.read(pointer)
            self.expansions[pointer, depth] = self.budget(pointer, header, node, depth, is_from_zero=True)
        return self.expansions[pointer, depth]

    def expand_component(self, pointer: str) -> Result:
        """The deepest expansion within the cap of a node a reference names, as P3 sent it: headed by its pointer, the
        cap fitted with that header, and the node as written (a reference and its sibling keys kept) when no deeper
        pass fits."""
        if pointer not in self.components:
            node, _ = self.read(pointer)
            self.components[pointer] = self.budget(pointer, f"{self.name}#{pointer}", node, None, is_from_zero=False)
        return self.components[pointer]

    def display_name(self, pointer: str) -> str:
        """The name of a unit, or of the rest-of-document unit."""
        return REST_NAME if pointer == REST else self.units[pointer].display_name

    def write_id(self, pointer: str) -> str:
        """The id a call takes for the node: its pointer, and in a set `<document>#<pointer>`."""
        return f"{self.name}#{pointer}" if self.name else pointer or "#"

    def read(self, pointer: str) -> tuple[JsonValue, str]:
        """The node to render, with an inherited list copied in ahead of its own, and the header it is written under:
        the mapping's for a unit and the pointer for any other node."""
        raw = resolve(self.document, pointer)
        unit = self.units.get(pointer)
        if unit is None:
            return raw, f"{self.name}#{pointer}"
        header = write_line(
            self.mapping.render_header,
            display_name=unit.display_name,
            pointer=pointer,
            node=raw,
            document=self.document,
        )
        return self.copy_inherited(unit, raw), f"{header} {self.write_id(pointer)}"

    def copy_inherited(self, unit: UnitRecord, node: JsonValue) -> JsonValue:
        for rule in self.mapping.inherited_context:
            if rule.unit_type != unit.type or not isinstance(node, dict):
                continue
            if rule.mode == "nearest":
                node = self.copy_nearest(rule, unit, node)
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

    def copy_nearest(
        self, rule: InheritedContext, unit: UnitRecord, node: dict[str, JsonValue]
    ) -> dict[str, JsonValue]:
        """The node with the value its nearest ancestor gave it, set where the unit would hold its own. A member on the
        way that the unit holds as anything but an object, a Postman request written as a URL, is left as it is."""
        sources = {value.source for value in unit.inherited if value.path.split("/")[1:2] == [escape(rule.key)]}
        if not sources:
            return node
        (source,) = sources
        given = resolve(self.document, f"{source.partition('#')[2]}/{escape(rule.key)}")
        names = rule.unit_path or (rule.key,)
        copy = dict(node)
        holder = copy
        for name in names[:-1]:
            member = holder.get(name, {})
            if not isinstance(member, dict):
                return node
            inner = dict(member)
            holder[name] = inner
            holder = inner
        holder[names[-1]] = given
        return copy

    def expand_tree(
        self, node: JsonValue, pointer: str, depth_limit: int | None, floor_cap: int | None = None
    ) -> _Expansion | None:
        """The node with its references handled, None when that passes the node cap. With a `floor_cap` the walk is
        abandoned once its partial tree surely holds more tokens than that."""
        is_name_map, is_opaque = self.find_context(pointer)
        if is_opaque:
            return _Expansion(node, False, 0)
        expander = _Expander(self.document, self.name_maps, self.unit_pointers, depth_limit, floor_cap)
        try:
            return _Expansion(
                expander.expand(node, pointer, is_name_map=is_name_map), expander.has_omitted, expander.reach
            )
        except _OverCap:
            return None
        except _Hopeless:
            return _Expansion(None, expander.has_omitted, expander.reach, is_hopeless=True)

    def find_context(self, pointer: str) -> tuple[bool, bool]:
        """Whether the node at the pointer is a name map, whose keys are names and not keywords, and whether it lies in an
        x- value, which is data: how the walk of its parent reads it. A unit is read as a unit root always."""
        node, is_name_map, is_opaque = self.document, False, False
        if pointer in self.unit_pointers:
            return False, False
        for token in pointer.split("/")[1:]:
            key = unescape(token)
            if isinstance(node, list):
                node, is_name_map = node[int(key)], False
                continue
            is_opaque = is_opaque or (key.startswith("x-") and not is_name_map)
            is_name_map = key in self.name_maps and not is_name_map
            node = node[key]
        return is_name_map, is_opaque

    def is_over_cap(self, header: str, tree: JsonValue, cap: int = CAP) -> bool:
        """Whether the tree cannot fit the cap, judged from its minified text, which is much cheaper to write. A text
        longer than PREFIX characters is judged by its first PREFIX characters, cut after a comma: they alone hold
        more tokens than the cap allows, with room over for the cut."""
        text = f"{header}\n{write(tree, 'minified')}"
        limit = cap / UNQUOTED_RATIO
        if len(text) > PREFIX and count_tokens(text[: text.rfind(",", 0, PREFIX) + 1]) > limit + PREFIX_MARGIN:
            return True
        return count_tokens(text) > limit

    def render(self, pointer: str, header: str, tree: JsonValue, is_pruned: bool = False) -> Result:
        """Every text the renderer returns, and what the cap is judged on: a set's references are written with their
        document here and nowhere else, so that a render's tokens are those of the text a call gets."""
        tree = name_references(self.name, tree)
        text = f"{header}\n{write(tree)}"
        return Result(
            pointer, text, count_tokens(text), tree, is_pruned, tuple(dict.fromkeys(_find_closed_references(tree)))
        )

    def budget(
        self,
        pointer: str,
        header: str,
        node: JsonValue,
        max_depth: int | None,
        is_from_zero: bool,
        reach: int | None = None,
        cap: int = CAP,
    ) -> Result:
        """The deepest pass within the cap: the shallowest pass, then expanded one hop deeper per pass until nothing
        is cut or a pass passes the node cap. The shallowest pass is the node as written, or with `is_from_zero` the
        expansion at depth limit 0, where every reference that would be followed is an `$omitted` stub. A pass is not
        always larger than the one before (a reference cut at one depth is met again, shallower, in a later place), so
        every pass is judged and the last one that fits is kept. With no pass that fits, the shallowest is pruned.

        `reach` is the unlimited walk's, when it is known: a pass at that depth or deeper is the unlimited walk, which
        the caller found over the cap, so the passes end before it and no pass needs `has_omitted` to know where to
        stop. A pass that surely holds more than the cap is abandoned, and the next depth is tried.

        A `cap` under CAP is a share of a list: its caller has checked that the shallowest pass fits, because the pruned
        tree is written for the CAP alone."""
        shallowest, has_omitted = node, True
        if is_from_zero:
            start = self.expand_tree(node, pointer, 0)
            if start is not None:
                shallowest, has_omitted = start.tree, start.has_omitted
        kept = self.render(pointer, header, shallowest)
        if kept.tokens > cap:
            return self.prune(pointer, header, shallowest)
        depth = 1
        while has_omitted and (max_depth is None or depth <= max_depth) and (reach is None or depth < reach):
            expansion = self.expand_tree(node, pointer, depth, cap)
            if expansion is not None and expansion.is_hopeless and reach is None and not expansion.has_omitted:
                # Whether this pass leaves anything omitted is not known from a part of it.
                expansion = self.expand_tree(node, pointer, depth)
            if expansion is None:
                break
            if not expansion.is_hopeless:
                if not self.is_over_cap(header, expansion.tree, cap):
                    candidate = self.render(pointer, header, expansion.tree)
                    if candidate.tokens <= cap:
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
        source = walk_breadth_first(node)

        def load(count: int) -> int:
            while len(nodes) < count and (following := next(source, None)):
                nodes.append(following)
            return len(nodes)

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
            return self.render(pointer, header, tree).tokens <= CAP

        fitting = find_fitting(load, lambda count: fits(build_tree(count)))
        tree = build_tree(fitting) if fitting else None
        if load(fitting + 1) > fitting and isinstance(following := nodes[fitting][2], str):
            cut = self.cut(following, lambda text: fits(build_tree(fitting + 1, text)))
            if cut is not None:
                tree = build_tree(fitting + 1, cut)
        if tree is None:  # not even the root's shell fits beside the header
            tree = build_tree(1)
            cut = self.cut(header, lambda text: self.render(pointer, text, tree).tokens <= CAP, is_forced=True)
            assert cut is not None, "a cut header and the root's shell fit the cap"
            header = cut
        return self.render(pointer, header, tree, is_pruned=True)

    @staticmethod
    def cut(text: str, fits: Callable[[str], bool], is_forced: bool = False) -> str | None:
        """The start of a string that is over the cap by itself, ending in a marker that gives the tokens cut, as
        long as still fits; None when the string is not over the cap (unless `is_forced`: a header that is under it
        but leaves no room for the tree) or not even the marker fits."""
        encoding = load_encoding()
        tokens = encoding.encode_ordinary(text)
        if len(tokens) <= CAP and not is_forced:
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
