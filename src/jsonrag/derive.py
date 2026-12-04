"""Derive a mapping from a metaschema and sample documents, by fixed rules: no network, no model, the same bytes for the
same input.

python -m jsonrag.derive <metaschema> <mapping file> <sample>...    write the mapping, never over a file
    --primary-type <name or path>      the candidates are printed either way; name them to override the rule

The samples decide the unit types, names, views and card (`derive_units`); the metaschema alone decides the closed
filters, the name maps and what recognises a document. The command writes no link, no inheritance and no version check.
The adapter guide, docs/ADAPTERS.md, is what the output is judged against.
"""

import argparse
import json
import re
import statistics
import sys
from bisect import bisect_left
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

from pydantic import JsonValue, ValidationError

from jsonrag.adapter import Adapter
from jsonrag.codegen import describe_errors
from jsonrag.derive_units import (
    DeriveError,
    Member,
    Repetition,
    Sample,
    UnitKind,
    child_path,
    read_prose,
    read_units,
)
from jsonrag.document import parse
from jsonrag.loader import LoadError
from jsonrag.mapping import (
    JSONPATH,
    CountField,
    DisplayNamePart,
    DocumentCard,
    FilterArgument,
    JsonPart,
    LinePart,
    Mapping,
    MeasuredTools,
    Recognition,
    TallyField,
    TrimStep,
    UnitType,
    ValuesField,
    ValuesPart,
    View,
    ViewPart,
)
from jsonrag.metaschema import MetaschemaError, check_local_metaschema, load_metaschema
from jsonrag.places import read_constants, read_keywords, read_shapes
from jsonrag.pointers import escape, unescape
from jsonrag.tokens import count_tokens
from jsonrag.unit_graph import write_line
from jsonrag.validation import DocumentRefused, validate

SHORT_VIEW_TOKENS = (
    64  # the cap of a short view, which keeps the build affordable for thousands of near-identical units
)
PROSE_UNIT_WORDS = 20  # the median words of prose from which a unit gets three views
CONSTANT_SHARE = 0.9  # a place that holds one value in this share of the units is left out of a short view
MAX_TALLY_VALUES = 20
STUB_WORDS = 20
MAX_PROSE_KEYS = 6

# What a sample is parsed and validated under: a mapping with no component schemas and one unit, the document.
_BARE = Adapter(
    Mapping.model_validate(
        {
            "unit_types": {"document": {"path": "$", "display_name": [{"kind": "token", "token": -1}]}},
            "primary_unit_type": "document",
            "views": {"name": [{"kind": "display_name"}]},
            "document_card": {"fields": [{"kind": "count", "label": "Documents", "unit_type": "document"}]},
            "render_header": [{"kind": "display_name"}],
            "stub_line": [{"kind": "display_name"}],
            "name_map_keys": [],
            "filter_keys": [],
            "text_keys": [],
            "tools": {"find": "find", "get": "get", "filters": {}},
        }
    )
)


def _read_sample(path: Path, metaschema: dict[str, JsonValue]) -> Sample:
    name = str(path)
    try:
        documents = parse(path, _BARE.mapping)
    except (LoadError, OSError) as error:
        raise DeriveError(f"sample {name} cannot be read: {error}") from error
    if len(documents) > 1:
        raise DeriveError(f"sample {name} is a stream of {len(documents)} documents; a stream is not a sample")
    (parsed,) = documents
    try:
        validate(parsed, metaschema, _BARE, strict=False)
    except DocumentRefused as error:
        raise DeriveError(f"sample {name} does not validate against the metaschema after coercion: {error}") from error
    shapes, placed = read_shapes(metaschema, parsed.value)
    return Sample(name, parsed.value, shapes, placed)


class Unit(NamedTuple):
    """A unit of a primary type in the samples, with its display name as the mapping will write it."""

    kind: UnitKind
    member: Member
    name: str


class ClosedPlace(NamedTuple):
    """A closed place a unit of a primary type can name: the keys down to it and the path to it from the unit."""

    unit_type: str
    keys: tuple[str, ...]
    path: str


def _units(kinds: Sequence[UnitKind], samples: Sequence[Sample]) -> list[Unit]:
    """Every unit of the primary types in the samples."""
    return [
        Unit(
            kind,
            member,
            write_line(
                kind.display_name,
                display_name="",
                pointer=member.pointer,
                node=member.node,
                document=samples[member.sample].document,
            ),
        )
        for kind in kinds
        if kind.is_primary
        for member in kind.members
    ]


def _write_short_view(units: list[Unit], samples: Sequence[Sample]) -> tuple[DisplayNamePart | ValuesPart, ...]:
    """The name, then keys with their values, without keys that hold one value in at least 90% of the units, as many
    as fit the cap. Every part is cut to the most tokens it has in a sampled unit, and those, with the line breaks
    between them, add up to at most the cap: a unit the samples did not hold cannot pass it."""
    values: dict[str, list[JsonValue]] = {}
    for unit in units:
        for key, value in unit.member.node.items():
            if isinstance(value, str | int | float | bool):
                values.setdefault(key, []).append(value)
    constant = {
        key
        for key, found in values.items()
        if Counter(map(json.dumps, found)).most_common(1)[0][1] >= CONSTANT_SHARE * len(units)
    }
    order = sorted(
        (key for key in values if key not in constant),
        key=lambda key: (-len({json.dumps(v) for v in values[key]}), key),
    )
    used = min(max((count_tokens(unit.name) for unit in units), default=1), SHORT_VIEW_TOKENS)
    parts: list[DisplayNamePart | ValuesPart] = [DisplayNamePart(kind="display_name", tokens=max(1, used))]
    for key in order:
        if used + 2 > SHORT_VIEW_TOKENS:
            break
        part = ValuesPart(kind="values", path=child_path(key), prefix=f"{key}: ")
        widest = max(
            count_tokens(
                write_line(
                    [part],
                    display_name="",
                    pointer=unit.member.pointer,
                    node=unit.member.node,
                    document=samples[unit.member.sample].document,
                )
            )
            for unit in units
        )
        if used + 1 + widest <= SHORT_VIEW_TOKENS:
            parts.append(part.model_copy(update={"tokens": max(1, widest)}))
            used += 1 + widest
    return tuple(parts)


def _write_views(units: list[Unit], samples: Sequence[Sample], prose_keys: frozenset[str]) -> dict[str, View]:
    """One view per name, ranked by the unit's prose when the units have enough of it: the name; the name and the
    prose; the unit as minified JSON. Otherwise one short view. A mapping holds one set of views for every primary
    type, so the median is over the units of all of them."""
    words = [
        samples[unit.member.sample].read_prose(unit.member.pointer, samples[unit.member.sample].prose_words)
        for unit in units
    ]
    if not units or statistics.median(words) < PROSE_UNIT_WORDS:
        return {"short": _write_short_view(units, samples)}
    held: Counter[str] = Counter()
    for unit in units:
        held.update(_count_prose_keys(unit.member.node, prose_keys))
    keys = [key for key, _ in sorted(held.items(), key=lambda item: (-item[1], item[0]))[:MAX_PROSE_KEYS]]
    name: ViewPart = DisplayNamePart(kind="display_name")
    return {
        "name": (name,),
        "name_and_prose": (
            name,
            *(ValuesPart(kind="values", path="$.." + child_path(key)[1:].removeprefix(".")) for key in keys),
        ),
        "unit": (JsonPart(kind="json"),),
    }


def _count_prose_keys(node: JsonValue, prose_keys: frozenset[str]) -> Counter[str]:
    found: Counter[str] = Counter()
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, str) and key in prose_keys:
                found[key] += len(value.split())
            else:
                found.update(_count_prose_keys(value, prose_keys))
    elif isinstance(node, list):
        for value in node:
            found.update(_count_prose_keys(value, prose_keys))
    return found


def _read_closed(kinds: Sequence[UnitKind], samples: Sequence[Sample], closed: frozenset[str]) -> list[ClosedPlace]:
    """The closed places each primary type's units can name, by the place's address: the closed keys of the forms its
    units have, and the closed places the sampled units hold below them, each as the path from the unit."""
    held = [
        sorted(
            (pointer, address)
            for pointer, placed in sample.placed.items()
            for address in placed.addresses
            if address in closed
        )
        for sample in samples
    ]
    found: list[ClosedPlace] = []
    for kind in (kind for kind in kinds if kind.is_primary):
        places: dict[tuple[str, ...], str] = {}
        for form in {member.shape.form for member in kind.members}:
            for address in closed:
                key = address.removeprefix(f"{form}.")
                if address.startswith(f"{form}.") and "." not in key:
                    places.setdefault((key,), child_path(key))
        for member in kind.members:
            below = held[member.sample]
            shapes = samples[member.sample].shapes
            for pointer, _ in below[
                bisect_left(below, (f"{member.pointer}/",)) : bisect_left(below, (f"{member.pointer}0",))
            ]:
                steps = pointer[len(member.pointer) :].split("/")[1:]
                inner = (f"{member.pointer}/{'/'.join(steps[:depth])}" for depth in range(1, len(steps)))
                # A member of a name map is named by data, so no filter can name the places below it.
                if any((shape := shapes.get(prefix)) and shape.place.endswith("{}") for prefix in inner):
                    continue
                tokens = [unescape(token) for token in steps]
                keys = tuple(token for token in tokens if not token.isdigit())
                path = "$" + "".join("[*]" if token.isdigit() else child_path(token)[1:] for token in tokens)
                places.setdefault(keys, path)
        found += [
            ClosedPlace(kind.name, keys, path)
            for keys, path in sorted(places.items())
            if all(re.fullmatch(r"[A-Za-z0-9_-]+", key) for key in keys)
        ]
    return found


def _write_card(kinds: Sequence[UnitKind], samples: Sequence[Sample], closed: Sequence[ClosedPlace]) -> DocumentCard:
    """The strings at most one object deep outside any unit, the number of units of each primary type and a tally of
    each closed filter of a primary type with at most 20 values."""
    inside = {(member.sample, member.pointer) for kind in kinds for member in kind.members}
    seen: dict[str, tuple[tuple[str, ...], list[JsonValue]]] = {}
    for index, sample in enumerate(samples):
        document = sample.document
        for key, value in document.items() if isinstance(document, dict) else ():
            if not isinstance(value, dict):
                seen.setdefault(key, ((key,), []))[1].append(value)
            elif (index, f"/{escape(key)}") not in inside:
                for inner, text in value.items():
                    if (index, f"/{escape(key)}/{escape(inner)}") not in inside:
                        seen.setdefault(f"{key}.{inner}", ((key, inner), []))[1].append(text)
    paths = {label: keys for label, (keys, found) in seen.items() if all(isinstance(each, str) for each in found)}
    fields: list[ValuesField | CountField | TallyField] = [
        ValuesField(kind="values", label=label, path=child_path(*keys)) for label, keys in paths.items()
    ]
    primary = [kind for kind in kinds if kind.is_primary]
    fields += [CountField(kind="count", label=f"{kind.name} count", unit_type=kind.name) for kind in primary]
    tallies: list[TallyField] = []
    for kind in primary:
        for place in (place for place in closed if place.unit_type == kind.name):
            found = [value for member in kind.members for value in JSONPATH.findall(place.path, member.node)]
            if found and len({json.dumps(value) for value in found}) <= MAX_TALLY_VALUES:
                label = ".".join(place.keys)
                tallies.append(
                    TallyField(
                        kind="tally",
                        label=label if len(primary) == 1 else f"{kind.name} {label}",
                        unit_type=kind.name,
                        path=place.path,
                    )
                )
    return DocumentCard(
        fields=(*fields, *tallies),
        trim=tuple(TrimStep(label=field.label, keep=0, by="item") for field in reversed(tallies)),
    )


def _write_tools(primary: Sequence[UnitKind], closed: Sequence[ClosedPlace]) -> MeasuredTools:
    """`find_<type>` and `get_<type>` for one primary type; `find_unit` and `get_unit` with a type argument for several.
    A closed place of a primary type is its filter argument, named by its last key, by the type too when several
    types have that key (or the key is `query`, the find tool's own argument), and by the keys down to it when one
    type has it twice."""
    several = len(primary) > 1
    names: dict[ClosedPlace, str] = {}
    left = list(closed)
    for level in range(3):
        wanted = {
            place: [place.keys[-1], f"{place.unit_type}_{place.keys[-1]}", f"{place.unit_type}_{'_'.join(place.keys)}"][
                level
            ][:64]
            for place in left
            if level > 0 or not (place.keys[-1] == "query" or several and place.keys[-1] == "type")
        }
        counts = Counter([*names.values(), *wanted.values()])
        names |= {place: name for place, name in wanted.items() if counts[name] == 1}
        left = [place for place in left if place not in names]
    if left:
        raise DeriveError(
            f"the closed places {', '.join('.'.join(place.keys) for place in left)} of the {left[0].unit_type} units "
            "cannot each have a filter argument name of their own: write the tools by hand, following the adapter "
            "guide, docs/ADAPTERS.md"
        )
    arguments = {
        name: FilterArgument(
            description=f"Only {place.unit_type} units whose {'.'.join(place.keys)} is this value.",
            unit_type=place.unit_type if several else None,
            value=ValuesPart(kind="values", path=place.path),
        )
        for place, name in names.items()
    }
    find, get = (f"{verb}_{primary[0].name}" if not several else f"{verb}_unit" for verb in ("find", "get"))
    return MeasuredTools(find=find[:64], get=get[:64], filters=arguments)


def _read_recognition(metaschema: dict[str, JsonValue], samples: Sequence[Sample]) -> Recognition | None:
    """A root key the metaschema constrains to a constant, else to an enum, in every sample."""
    roots = [sample.document for sample in samples if isinstance(sample.document, dict)]
    if len(roots) != len(samples):
        return None
    found = [{constant.key: constant for constant in read_constants(metaschema, root)} for root in roots]
    shared = [constant for key, constant in found[0].items() if all(key in each for each in found)]
    shared.sort(key=lambda constant: not constant.is_const)
    if not shared:
        return None
    values = "|".join(re.escape(value) for value in shared[0].values)
    return Recognition(path=child_path(shared[0].key), pattern=values)


def derive_mapping(metaschema_name: str, sample_paths: Sequence[Path], primary_types: Sequence[str] = ()) -> Mapping:
    """The mapping the rules give these samples under this metaschema. Raises DeriveError, naming the cause."""
    return _derive(metaschema_name, sample_paths, primary_types)[0]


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


def _derive(
    metaschema_name: str, sample_paths: Sequence[Path], primary_types: Sequence[str]
) -> tuple[Mapping, list[Repetition]]:
    directory = Path.cwd()
    try:
        metaschema = load_metaschema(metaschema_name, directory)
        check_local_metaschema(metaschema_name, metaschema, directory)
    except MetaschemaError as error:
        raise DeriveError(f"metaschema {error}") from error
    samples = [_read_sample(path, metaschema) for path in sample_paths]
    prose_keys = read_prose(samples)
    kinds, repetitions = read_units(samples, primary_types)
    keywords = read_keywords(metaschema)
    closed = _read_closed(kinds, samples, frozenset(keywords.closed))
    units = _units(kinds, samples)
    primary = [kind for kind in kinds if kind.is_primary]
    stub: list[LinePart] = [DisplayNamePart(kind="display_name")]
    views = _write_views(units, samples, prose_keys)
    if "name_and_prose" in views:
        stub += [
            part.model_copy(update={"words": STUB_WORDS})
            for part in views["name_and_prose"][1:2]
            if isinstance(part, ValuesPart)
        ]
    else:
        stub = [part for part in views["short"] if not isinstance(part, JsonPart)]
    return Mapping(
        unit_types={kind.name: UnitType(path=kind.path, display_name=kind.display_name) for kind in kinds},
        primary_unit_type=primary[0].name,
        further_primary_unit_types=tuple(kind.name for kind in primary[1:]),
        views=views,
        document_card=_write_card(kinds, samples, closed),
        render_header=(DisplayNamePart(kind="display_name"),),
        stub_line=tuple(stub),
        name_map_keys=keywords.name_maps,
        filter_keys=keywords.filters,
        text_keys=tuple(sorted(prose_keys)),
        recognition=_read_recognition(metaschema, samples),
        tools=_write_tools(primary, closed),
    ), repetitions


def write_mapping(
    metaschema_name: str, sample_paths: Sequence[Path], output: Path, primary_types: Sequence[str] = ()
) -> Path:
    """Write the derived mapping to a path that holds no file, and print the candidates for the primary unit type. The
    candidates change nothing in the file. Raises DeriveError, writing nothing."""
    if output.exists():
        raise DeriveError(f"{output} already holds a file; the command never overwrites one, so it is left unchanged")
    mapping, repetitions = _derive(metaschema_name, sample_paths, primary_types)
    text = json.dumps(
        mapping.model_dump(mode="json", exclude_defaults=True) | {"schema_version": mapping.schema_version},
        indent=2,
        ensure_ascii=False,
    )
    try:
        with output.open("x", encoding="utf-8") as file:
            file.write(text + "\n")
    except FileExistsError as error:
        raise DeriveError(f"{output} already holds a file; the command never overwrites one") from error
    except OSError as error:
        raise DeriveError(f"{output}: {error.strerror}") from error
    print(describe_candidates(repetitions))
    return output


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag.derive", description="Derive a mapping from samples.")
    parser.add_argument("metaschema", help="the $id of a bundled metaschema, or a local JSON Schema file")
    parser.add_argument("mapping", type=Path, help="the mapping file to write; it must not exist")
    parser.add_argument("samples", type=Path, nargs="+", help="sample documents of the metaschema")
    parser.add_argument(
        "--primary-type",
        action="append",
        default=[],
        metavar="NAME_OR_PATH",
        help="a candidate's name or the JSONPath of its units; given several times, they are the primary types in order",
    )
    arguments = parser.parse_args()
    try:
        write_mapping(arguments.metaschema, arguments.samples, arguments.mapping, arguments.primary_type)
    except DeriveError as error:
        sys.exit(f"derive stopped, nothing written: {error}")
    except ValidationError as error:
        sys.exit(
            f"derive built a mapping that is not valid, which is a defect of derive; nothing written: {describe_errors(error)}"
        )


if __name__ == "__main__":
    main()
