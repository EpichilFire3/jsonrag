"""The unit rule of the derive command: which objects of the samples are units, of what type, and the path that selects
each type. The metaschema decides the places and forms (`places`), the
samples decide which are units.

The four numbers of the rule (the 90% band, the 10% floor, the sibling band and the split halves) are tuned on the
seven formats of the transfer report and on no other.
"""

import re
import statistics
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

from pydantic import JsonValue

from jsonrag.mapping import JSONPATH, NamePart, PointerPart, TokenPart, ValuesPart
from jsonrag.places import Placed, Shape
from jsonrag.pointers import escape, resolve, unescape
from jsonrag.serialise import write

BAND = 0.9  # a list or map member within this share of the best score may be picked instead of it
LOW = 0.1  # a sample is left unexplained below this share of its bytes; a score below it ends the search
SIBLING_BAND = (
    0.97  # a type that sibling keys declare wins from this share of the best score: its holder adds only keys
)
SPLIT = 0.5  # the share of a form's nodes that must hold another form's for it to split off
PROSE_WORDS = 4  # the median words a string place needs to be prose
DISPLAY_PRESENCE = 0.9  # the share of units a declared string must be in to name them


class DeriveError(ValueError):
    """The derive command stops and writes nothing; the message names the cause."""


@dataclass(eq=False)
class Sample:
    """A coerced sample document with what the metaschema makes of each node."""

    name: str
    document: JsonValue
    shapes: dict[str, Shape]
    placed: dict[str, Placed]
    size: int = 0
    # The sorted pointers of the strings that are prose, with the running totals of their characters and words.
    prose_pointers: list[str] = field(default_factory=list)
    prose_chars: list[int] = field(default_factory=lambda: [0])
    prose_words: list[int] = field(default_factory=lambda: [0])

    def read_prose(self, pointer: str, counts: list[int]) -> int:
        """What the node at the pointer holds of prose: the strings below it."""
        return (
            counts[bisect_left(self.prose_pointers, pointer + "0")]
            - counts[bisect_left(self.prose_pointers, pointer + "/")]
        )


class Member(NamedTuple):
    sample: int
    pointer: str
    node: dict[str, JsonValue]
    shape: Shape


@dataclass(eq=False)
class UnitKind:
    """One unit type the rule found: its name, its path, how its units are named and the units it was read from."""

    name: str
    path: str
    display_name: tuple[NamePart, ...]
    is_primary: bool
    members: list[Member]
    told_apart_by: str = ""  # the constant key that told its definition from the others', when it was split off by one


def _walk_strings(node: JsonValue, pointer: str = "", key: str = "") -> Iterator[tuple[str, str, str]]:
    """The strings under a node with their pointers and the nearest object key."""
    if isinstance(node, str):
        yield pointer, key, node
    elif isinstance(node, dict):
        for name, value in node.items():
            yield from _walk_strings(value, f"{pointer}/{escape(name)}", name)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk_strings(value, f"{pointer}/{index}", key)


def read_prose(samples: Sequence[Sample]) -> frozenset[str]:
    """The keys whose strings are prose: a place whose sampled values have a median of at least four words, read by
    the key of its strings. Fills each sample's prose totals."""
    leaves = [list(_walk_strings(sample.document)) for sample in samples]
    words: dict[str, list[int]] = defaultdict(list)
    keys: dict[str, set[str]] = defaultdict(set)
    places = [
        [
            (placed.addresses[0] if (placed := sample.placed.get(pointer)) and placed.addresses else f"*.{key}")
            for pointer, key, _ in found
        ]
        for sample, found in zip(samples, leaves, strict=True)
    ]
    for found, named in zip(leaves, places, strict=True):
        for (_, key, text), place in zip(found, named, strict=True):
            words[place].append(len(text.split()))
            keys[place].add(key)
    prose = {place for place, counts in words.items() if statistics.median(counts) >= PROSE_WORDS}
    for sample, found, named in zip(samples, leaves, places, strict=True):
        kept = sorted(
            (pointer, len(text), len(text.split()))
            for (pointer, _, text), place in zip(found, named, strict=True)
            if place in prose
        )
        sample.prose_pointers = [pointer for pointer, _, _ in kept]
        sample.prose_chars = [0]
        sample.prose_words = [0]
        for _, chars, count in kept:
            sample.prose_chars.append(sample.prose_chars[-1] + chars)
            sample.prose_words.append(sample.prose_words[-1] + count)
        sample.size = len(write(sample.document, "minified"))
    return frozenset(key for place in prose for key in keys[place])


def _ancestors(pointer: str) -> Iterator[str]:
    while "/" in pointer:
        pointer = pointer.rsplit("/", 1)[0]
        yield pointer


class Stats(NamedTuple):
    units: int
    size: float  # the share of the sample's bytes
    prose: float  # the share of its prose


NO_STATS = Stats(0, 0.0, 0.0)


@dataclass(eq=False)
class _Type:
    key: str  # the form the type is rooted at; only a tie-break when types are sorted, the name comes from elsewhere
    members: list[Member]
    by_sample: dict[int, list[Member]] = field(default_factory=lambda: defaultdict(list))
    is_split: bool = False
    # Per sample, over the units of the type; nested units of the type count once in the shares.
    stats: dict[int, Stats] = field(default_factory=dict)
    # Set on a type that a constant split off its list: the name of its definition, the path that selects only it
    # and the constant's key.
    name: str = ""
    path: str = ""
    told_apart_by: str = ""

    def is_sibling(self) -> bool:
        return sum(bool(member.shape.siblings) for member in self.members) * 2 > len(self.members)

    def is_map(self) -> bool:
        return sum(member.shape.place.endswith("{}") for member in self.members) * 2 > len(self.members)


def _collect(samples: Sequence[Sample]) -> list[_Type]:
    """Every object that is a member of a list or a name map, or that sibling keys declare alike, grouped by form. The
    forms of one place are one type, except a form that holds another form of its place, which is a type of its own."""
    groups: dict[str, list[Member]] = defaultdict(list)
    for index, sample in enumerate(samples):
        for pointer, shape in sample.shapes.items():
            node = resolve(sample.document, pointer) if shape.place and shape.form else None
            if isinstance(node, dict) and not isinstance(node.get("$ref"), str):
                groups[shape.form].append(Member(index, pointer, node, shape))
    places: dict[str, set[str]] = defaultdict(set)
    for form, members in groups.items():
        for member in members:
            places[member.shape.place].add(form)
    split: set[str] = set()
    for forms in places.values():
        for form in forms if len(forms) > 1 else ():
            above: dict[int, set[str]] = defaultdict(set)
            for other in forms - {form}:
                for member in groups[other]:
                    above[member.sample].update(_ancestors(member.pointer))
            mine = groups[form]
            if sum(member.pointer in above[member.sample] for member in mine) >= SPLIT * len(mine):
                split.add(form)
    root: dict[str, str] = {form: form for form in groups}

    def find(form: str) -> str:
        while root[form] != form:
            form = root[form]
        return form

    for forms in places.values():
        joined = sorted(form for form in forms if form not in split)
        for form in joined[1:]:
            root[find(form)] = find(joined[0])
    types: dict[str, _Type] = {}
    for form, members in groups.items():
        key = form if form in split else find(form)
        types.setdefault(key, _Type(key, [], is_split=form in split)).members += members
    for each in types.values():
        for member in each.members:
            each.by_sample[member.sample].append(member)
    return list(types.values())


def _measure(each: _Type, samples: Sequence[Sample]) -> None:
    for index, members in each.by_sample.items():
        sample = samples[index]
        pointers = {member.pointer for member in members}
        tops = [member for member in members if not any(above in pointers for above in _ancestors(member.pointer))]
        size = sum(len(write(member.node, "minified")) for member in tops)
        prose = sum(sample.read_prose(member.pointer, sample.prose_chars) for member in tops)
        total = max(1, sample.read_prose("", sample.prose_chars))
        each.stats[index] = Stats(len(members), size / max(1, sample.size), prose / total)


def _score(each: _Type, indices: Sequence[int]) -> float:
    return sum((stats.size + stats.prose) / 2 for index in indices if (stats := each.stats.get(index))) / len(indices)


class Candidate(NamedTuple):
    """A candidate for a primary unit type as the command prints it: over the samples of one repetition of the rule."""

    name: str
    score: float
    share: float  # of the best candidate's score
    units: int
    is_picked: bool


class Repetition(NamedTuple):
    """One repetition of the rule: the samples it looked at and its candidates, best score first."""

    samples: tuple[str, ...]
    candidates: tuple[Candidate, ...]


def describe_candidates(repetitions: Sequence[Repetition]) -> str:
    """The candidates of each repetition of the rule as the command prints them, best score first."""
    blocks = []
    for repetition in repetitions:
        width = max(len(candidate.name) for candidate in repetition.candidates)
        rows = [
            f"  {candidate.name:<{width}}  score {candidate.score:.4f}  share of the best {candidate.share:.1%}  "
            f"units {candidate.units}  {'picked' if candidate.is_picked else 'not picked'}"
            for candidate in repetition.candidates
        ]
        blocks.append("\n".join([f"Primary unit type candidates over {', '.join(repetition.samples)}:", *rows]))
    return "\n\n".join(blocks)


MOST_LISTED = 10  # the candidates a repetition lists, besides every picked one


def _is_candidate(each: _Type, left: Sequence[int]) -> bool:
    return not each.is_split and any(each.stats.get(index, NO_STATS).units >= 2 for index in left)


def _list_candidates(
    candidates: list[_Type], picked: Sequence[_Type], left: Sequence[int], samples: Sequence[Sample]
) -> Repetition:
    scores = {id(each): _score(each, left) for each in candidates}
    best = max(scores.values())
    ranked = sorted(candidates, key=lambda each: (-scores[id(each)], each.key))
    listed = [each for position, each in enumerate(ranked) if position < MOST_LISTED or each in picked]
    return Repetition(
        tuple(samples[index].name for index in left),
        tuple(
            Candidate(
                read_candidate_name(each),
                scores[id(each)],
                scores[id(each)] / best if best else 0.0,
                sum(each.stats.get(index, NO_STATS).units for index in left),
                each in picked,
            )
            for each in listed
        ),
    )


def _pick(types: list[_Type], samples: Sequence[Sample]) -> tuple[list[_Type], list[Repetition]]:
    """The primary types: the best score, or among those within BAND of it the most numerous list
    or map member, unless the best is one that sibling keys declare; then the samples they leave unexplained again.
    With the candidates of each repetition."""
    picked: list[_Type] = []
    repetitions: list[Repetition] = []
    left = list(range(len(samples)))
    while left:
        candidates = [each for each in types if each not in picked and _is_candidate(each, left)]
        if not candidates:
            break
        scores = {id(each): _score(each, left) for each in candidates}
        best = max(scores.values())
        if best < LOW:
            if not picked:
                repetitions.append(_list_candidates(candidates, picked, left, samples))
            break
        siblings = [each for each in candidates if each.is_sibling() and scores[id(each)] >= SIBLING_BAND * best]
        band = [each for each in candidates if scores[id(each)] >= BAND * best and not each.is_sibling()]
        chosen = (
            max(siblings, key=lambda each: scores[id(each)])
            if siblings
            else max(band, key=lambda each: sum(each.stats.get(index, NO_STATS).units for index in left))
        )
        repetitions.append(_list_candidates(candidates, [chosen], left, samples))
        picked.append(chosen)
        left = [index for index in left if sum(each.stats.get(index, NO_STATS).size for each in picked) < LOW]
    return picked, repetitions


def read_candidate_name(each: _Type) -> str:
    """The name the type has alone: the definition its units share, else the key that holds them."""
    if each.name:
        return each.name
    shared = set.intersection(*(set(member.shape.definitions) for member in each.members))
    base = next((name for name in each.members[0].shape.definitions if name in shared), "")
    return _snake(base or _holder(each.members[0])) or "unit"


def _resolve_named(names: Sequence[str], candidates: list[_Type], samples: Sequence[Sample]) -> list[_Type]:
    """The candidates the caller named, each by its name or by the path that selects its units. Raises DeriveError,
    listing the candidates with their paths, for a name that is no candidate or is two, and for one candidate named
    twice."""
    paths: dict[int, str] = {}

    def read_path(each: _Type) -> str:
        if id(each) not in paths:
            try:
                paths[id(each)] = write_path(read_candidate_name(each), each, samples)
            except DeriveError as error:
                paths[id(each)] = f"no path: {error}"
        return paths[id(each)]

    def refuse(name: str, reason: str, shown: list[_Type]) -> DeriveError:
        listing = "".join(f"\n  {read_candidate_name(each)}  {read_path(each)}" for each in shown)
        return DeriveError(f"the primary unit type {name!r} {reason}; the candidates, with their paths, are:{listing}")

    chosen: list[_Type] = []
    for name in names:
        found = [each for each in candidates if read_candidate_name(each) == name]
        if len(found) != 1:
            found = found or [each for each in candidates if read_path(each) == name]
        if not found:
            raise refuse(name, "is not a candidate", candidates)
        if len(found) > 1:
            raise refuse(name, "names more than one candidate: give the path of one", found)
        if found[0] in chosen:
            raise refuse(name, "names a candidate that is already named", candidates)
        chosen.append(found[0])
    return chosen


def _snake(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z]+", "_", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text)).strip("_").lower()


def _holder(member: Member) -> str:
    """The key of the list or name map that holds the unit, or of the object whose sibling keys do."""
    tokens = [unescape(token) for token in member.pointer.split("/")[1:-1]]
    return next((token for token in reversed(tokens) if not token.isdigit()), "")


def _name_types(kinds: list[_Type]) -> dict[int, str]:
    """A name for each type: the definition its units share, else the key that holds them; two types of one name
    each get the key that holds them in front."""
    names: dict[int, str] = {}
    for each in kinds:
        names[id(each)] = read_candidate_name(each)
    counts = Counter(names.values())
    for each in kinds:
        if counts[names[id(each)]] > 1:
            names[id(each)] = _snake(f"{_holder(each.members[0])}_{names[id(each)]}") or names[id(each)]
    taken: Counter[str] = Counter()
    for each in kinds:
        taken[names[id(each)]] += 1
        if taken[names[id(each)]] > 1:
            names[id(each)] += f"_{taken[names[id(each)]]}"
    return names


def child_path(*keys: str) -> str:
    return "$" + "".join(
        f".{key}" if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) else _quote(key).join(("[", "]")) for key in keys
    )


def _quote(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _read_display(each: _Type, samples: Sequence[Sample]) -> tuple[NamePart, ...]:
    """The unit's key when it sits in a name map, else the declared string present in at least 90% of the units whose
    values are the most distinct, else its pointer."""
    if each.is_map():
        return (TokenPart(kind="token", token=-1),)
    values: dict[str, list[str]] = defaultdict(list)
    for member in each.members:
        for key, value in member.node.items():
            placed = samples[member.sample].placed.get(f"{member.pointer}/{escape(key)}")
            if isinstance(value, str) and placed and placed.addresses:
                values[key].append(value)
    enough = {key: found for key, found in values.items() if len(found) >= DISPLAY_PRESENCE * len(each.members)}
    best = max(enough, key=lambda key: (len(set(enough[key])), key), default=None)
    if best is not None and len(set(enough[best])) > 1:
        return (ValuesPart(kind="values", path=child_path(best)),)
    return (PointerPart(kind="pointer"),)


def _select(path: str, document: JsonValue) -> set[str]:
    return {"".join(f"/{escape(str(part))}" for part in match.location) for match in JSONPATH.finditer(path, document)}


# A path segment: a key, any member (None) or one of the sibling keys that declare a unit alike.
Segment = str | None | tuple[str, ...]


def _template(sample: Sample, member: Member, siblings: tuple[str, ...]) -> tuple[Segment, ...]:
    """The segments of a path to the unit: a list item or a name map member is any, the sibling keys that declare the
    unit alike are one of them, any other key is itself."""
    tokens = member.pointer.split("/")[1:]
    segments: list[Segment] = []
    for depth, token in enumerate(tokens, start=1):
        shape = sample.shapes.get("/" + "/".join(tokens[:depth]))
        if depth == len(tokens) and siblings:
            segments.append(siblings)
        elif shape and shape.place and not shape.siblings:
            segments.append(None)
        else:
            segments.append(unescape(token))
    return tuple(segments)


def _render(segments: Sequence[Segment]) -> str:
    return "".join(
        "[*]"
        if each is None
        else "[" + ",".join(map(_quote, each)) + "]"
        if isinstance(each, tuple)
        else child_path(each)[1:]
        for each in segments
    )


def _descend(templates: set[tuple[Segment, ...]]) -> str | None:
    """A path through any depth to the units of templates that differ: their common end, else the keys that hold them."""
    suffix: list[Segment] = []
    for segments in zip(*(reversed(template) for template in templates), strict=False):
        if len(set(segments)) > 1:
            break
        suffix.append(segments[0])
    if any(each is not None for each in suffix):
        return "$.." + _render(reversed(suffix)).removeprefix(".")
    holders = {template[-2] for template in templates if len(template) > 1}
    if suffix == [None] and all(isinstance(each, str) for each in holders):
        return (
            "$.."
            + (
                _render([*holders]).removeprefix(".")
                if len(holders) == 1
                else _render([tuple(sorted(map(str, holders)))])
            )
            + "[*]"
        )
    return None


def write_path(name: str, each: _Type, samples: Sequence[Sample]) -> str:
    """The path that selects the units of the type in every sample, and nothing else (a node that is a reference
    aside). Raises DeriveError naming the sample and the type when none does."""
    siblings = next((member.shape.siblings for member in each.members if member.shape.siblings), ())
    templates = {_template(samples[member.sample], member, siblings) for member in each.members}
    wanted = {index: {member.pointer for member in members} for index, members in each.by_sample.items()}

    def read_extra(path: str) -> list[tuple[int, str]]:
        extra = []
        for index, sample in enumerate(samples):
            for pointer in sorted(_select(path, sample.document) - wanted.get(index, set())):
                node = resolve(sample.document, pointer)
                if not (isinstance(node, dict) and isinstance(node.get("$ref"), str)):
                    extra.append((index, pointer))
        return extra

    def has_missing(path: str) -> bool:
        return any(
            not wanted.get(index, set()) <= _select(path, sample.document) for index, sample in enumerate(samples)
        )

    path = "$" + _render(next(iter(templates))) if len(templates) == 1 else _descend(templates)
    if path is None:
        raise DeriveError(
            f"no path selects the {name} units in every sample: the keys that hold them have nothing in common, "
            f"starting in {samples[each.members[0].sample].name}"
        )
    extra = read_extra(path)
    if extra and path.endswith("[*]"):
        shared = set.intersection(*(set(member.node) for member in each.members))
        excluded: set[str] = set()
        for index, pointer in extra:
            node = resolve(samples[index].document, pointer)
            excluded |= set(node) if isinstance(node, dict) else set()
        for key in (key for key in each.members[0].node if key in shared and key not in excluded):
            filtered = path.removesuffix("[*]") + f"[?@{child_path(key)[1:]}]"
            if not has_missing(filtered) and not read_extra(filtered):
                return filtered
    if extra or has_missing(path):
        index, pointer = extra[0] if extra else (min(wanted), "")
        raise DeriveError(
            f"the path {path} of the {name} units would select other nodes than theirs in {samples[index].name}"
            + (f", such as {pointer}" if pointer else "")
        )
    return path


def _read_definitions(roots: list[Member], key: str) -> dict[str, set[str]]:
    """For each value of the constant key, the definitions that constrain a root to it."""
    definitions: dict[str, set[str]] = defaultdict(set)
    for member in roots:
        for tell in member.shape.tells:
            if tell.key == key:
                definitions[tell.value].add(tell.definition)
    return definitions


def _name_part(value: str, definitions: set[str]) -> str:
    """The name of the type of a constant's value: its definition, or the value itself when forms of several
    definitions share it, as dbt's singular and generic tests share `test`, since no path tells them apart."""
    return _snake(next(iter(definitions)) if len(definitions) == 1 else value)


def _is_told_by_definitions(key: str, roots: list[Member]) -> bool:
    """Whether the constant under the key has several values and each belongs to a named definition (a definition
    name, else a title), with names of its own: a constant that only tells the branches of one definition apart leaves
    its items one type."""
    definitions = _read_definitions(roots, key)
    names = [_name_part(value, found) for value, found in definitions.items()]
    return (
        len(definitions) > 1
        and all(found and "" not in found for found in definitions.values())
        and len(set(names)) == len(names)
    )


def _read_parts(each: _Type, via: str | None, samples: Sequence[Sample]) -> list[_Type]:
    """The types a constant splits the members of a type into, rooted at the members or, with `via`, at the object
    under that key of each: one for each value of a constant key that every root holds, empty when no key tells them
    apart or no path selects exactly the parts."""
    roots: list[Member] = []
    for member in each.members:
        node = member.node if via is None else member.node.get(via)
        pointer = member.pointer if via is None else f"{member.pointer}/{escape(via)}"
        shape = samples[member.sample].shapes.get(pointer)
        if not isinstance(node, dict) or shape is None:
            return []
        roots.append(Member(member.sample, pointer, node, shape))
    held = [{tell.key: tell for tell in member.shape.tells} for member in roots]
    shared = set.intersection(*(set(tells) for tells in held))
    key = next((key for key in sorted(shared) if _is_told_by_definitions(key, roots)), None)
    if key is None:
        return []
    try:
        base = write_path(read_candidate_name(each), each, samples)
    except DeriveError:
        return []
    if not base.endswith("[*]"):
        return []
    holder = "" if via is None else child_path(via)[1:]
    definitions = _read_definitions(roots, key)
    parts: list[_Type] = []
    for value in dict.fromkeys(tells[key].value for tells in held):
        members = [member for member, tells in zip(roots, held, strict=True) if tells[key].value == value]
        path = f"{base.removesuffix('[*]')}[?@{holder}{child_path(key)[1:]}=={_quote(value)}]{holder if via else ''}"
        part = _Type(
            f"{each.key}={value}", members, name=_name_part(value, definitions[value]), path=path, told_apart_by=key
        )
        for member in members:
            part.by_sample[member.sample].append(member)
        if any(
            _select(path, sample.document) != {member.pointer for member in part.by_sample.get(index, ())}
            for index, sample in enumerate(samples)
        ):
            return []
        parts.append(part)
    return parts


def _split(each: _Type, samples: Sequence[Sample]) -> list[_Type]:
    """The types of a list or name map whose members are, or hold under one property, nodes of different named
    definitions told apart by a constant: one for each definition, rooted at those nodes. A type whose members share
    one definition, or are told apart by nothing, is returned alone."""
    for via in (None, *sorted(each.members[0].node)):
        if parts := _read_parts(each, via, samples):
            return parts
    return [each]


def read_units(samples: Sequence[Sample], named: Sequence[str] = ()) -> tuple[list[UnitKind], list[Repetition]]:
    """The unit types of the samples, primary first, with the candidates of each repetition of the rule. The primary
    types are the `named` candidates, in order, when any are named, and the rule picks none; the one list is then over
    all samples. Raises DeriveError when no candidate occurs twice in a sample, or a name is not one candidate's."""
    types = _collect(samples)
    for each in types:
        _measure(each, samples)
    if not any(stats.units >= 2 for each in types for stats in each.stats.values()):
        raise DeriveError(
            "no candidate unit type occurs twice within any one sample, so no rule can pick the units: write the "
            "mapping by hand, following the adapter guide, docs/ADAPTERS.md"
        )
    if named:
        candidates = [each for each in types if _is_candidate(each, range(len(samples)))]
        primary = _resolve_named(named, candidates, samples)
        repetitions = [_list_candidates(candidates, primary, range(len(samples)), samples)]
    else:
        primary, repetitions = _pick(types, samples)
    if not primary:
        raise DeriveError(
            f"no candidate unit type holds {LOW:.0%} of the bytes and prose of a sample: name the primary unit type "
            f"with --primary-type, or write the mapping by hand, following the adapter guide, docs/ADAPTERS.md\n"
            + describe_candidates(repetitions)
        )
    kinds = list(primary)
    enclosing = {
        index: {
            above
            for each in primary
            for member in each.by_sample.get(index, ())
            for above in _ancestors(member.pointer)
        }
        for index in range(len(samples))
    }
    for each in sorted(types, key=lambda each: (-len(each.members), each.key)):
        if each in primary or not each.members:
            continue
        holds = [member for member in each.members if member.pointer in enclosing[member.sample]]
        if each.is_split or holds and _tells_apart(each, samples):
            kinds.append(each)
    parts = [(whole in primary, each) for whole in kinds for each in _split(whole, samples)]
    names = _name_types([each for _, each in parts])
    try:
        units = [
            UnitKind(
                names[id(each)],
                each.path or write_path(names[id(each)], each, samples),
                _read_display(each, samples),
                is_primary,
                each.members,
                each.told_apart_by,
            )
            for is_primary, each in parts
        ]
    except DeriveError as error:  # the author needs the list to name a type whose path is right
        raise DeriveError(f"{error}\n{describe_candidates(repetitions)}") from error
    return units, repetitions


def _tells_apart(each: _Type, samples: Sequence[Sample]) -> bool:
    """Whether a map key or a declared string differs between at least half of the type's sampled nodes."""
    if each.is_map():
        return True
    display = _read_display(each, samples)
    if not isinstance(display[0], ValuesPart):
        return False
    distinct = {found for member in each.members for found in JSONPATH.findall(display[0].path, member.node)}
    return len(distinct) * 2 >= len(each.members)
