"""Derive a mapping from a metaschema and sample documents, by fixed rules: no network, no model, the same bytes for the
same input.

python -m jsonrag.derive <metaschema> <mapping file> <sample>...    write the mapping, never over a file

The samples decide the unit types, names, views and card (`derive_units`); the metaschema alone decides the closed
filters, the name maps and what recognises a document. The command writes no link, no inheritance and no version check.
The adapter guide, docs/ADAPTERS.md, is what the output is judged against.
"""

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from pydantic import JsonValue, ValidationError

from jsonrag.adapter import Adapter
from jsonrag.derive_units import (
    DeriveError,
    Member,
    Sample,
    UnitKind,
    child_path,
    descend_path,
    read_prose,
    read_units,
)
from jsonrag.document import parse
from jsonrag.loader import CapError, LoadError
from jsonrag.mapping import (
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
from jsonrag.pointers import escape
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
UNITS_TIMED = 400  # the units of each type a short view is cut against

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
    except (LoadError, CapError, OSError) as error:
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


def _is_scalar(value: JsonValue) -> bool:
    return isinstance(value, str | int | float | bool)


def _units(kinds: Sequence[UnitKind], samples: Sequence[Sample]) -> list[tuple[UnitKind, Member, str]]:
    """Every unit of the primary types in the samples, with its display name as the mapping will write it."""
    return [
        (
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


def _write_short_view(
    units: list[tuple[UnitKind, Member, str]], samples: Sequence[Sample]
) -> tuple[DisplayNamePart | ValuesPart, ...]:
    """The name, then keys with their values, without keys that hold one value in at least 90% of the units, as many as
    keep every sampled unit within the cap."""
    values: dict[str, list[JsonValue]] = {}
    for _, member, _ in units:
        for key, value in member.node.items():
            if _is_scalar(value):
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
    timed = [
        (member, name)
        for kind in dict.fromkeys(kind for kind, _, _ in units)
        for member, name in [(m, n) for k, m, n in units if k is kind][:UNITS_TIMED]
    ]
    lines = [[name] for _, name in timed]
    parts: list[DisplayNamePart | ValuesPart] = [DisplayNamePart(kind="display_name")]
    for key in order:
        part = ValuesPart(kind="values", path=child_path(key), prefix=f"{key}: ")
        added = [
            line + [text]
            if (
                text := write_line(
                    [part],
                    display_name="",
                    pointer=member.pointer,
                    node=member.node,
                    document=samples[member.sample].document,
                )
            )
            else line
            for (member, _), line in zip(timed, lines, strict=True)
        ]
        if max(count_tokens("\n".join(line)) for line in added) <= SHORT_VIEW_TOKENS:
            parts.append(part)
            lines = added
    return tuple(parts)


def _write_views(
    units: list[tuple[UnitKind, Member, str]], samples: Sequence[Sample], prose_keys: frozenset[str]
) -> dict[str, View]:
    """One view per name, ranked by the unit's prose when the units have enough of it: the name; the name and the
    prose; the unit as minified JSON. Otherwise one short view. A mapping holds one set of views for every primary
    type, so the median is over the units of all of them."""
    words = [
        samples[member.sample].read_prose(member.pointer, samples[member.sample].prose_words) for _, member, _ in units
    ]
    if not units or statistics.median(words) < PROSE_UNIT_WORDS:
        return {"short": _write_short_view(units, samples)}
    held: Counter[str] = Counter()
    for _, member, _ in units:
        held.update(_count_prose_keys(member.node, prose_keys))
    keys = [key for key, _ in sorted(held.items(), key=lambda item: (-item[1], item[0]))[:MAX_PROSE_KEYS]]
    name: ViewPart = DisplayNamePart(kind="display_name")
    return {
        "name": (name,),
        "name_and_prose": (name, *(ValuesPart(kind="values", path=descend_path(key)) for key in keys)),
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


def _write_card(
    kinds: Sequence[UnitKind],
    samples: Sequence[Sample],
    filters: frozenset[str],
    units: list[tuple[UnitKind, Member, str]],
) -> DocumentCard:
    """The strings at most one object deep outside any unit, the number of units of each primary type and a tally of
    each closed filter with at most 20 values."""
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
        found: dict[str, set[str]] = {}
        for owner, member, _ in units:
            if owner is kind:
                for key, value in member.node.items():
                    if key in filters and isinstance(value, str):
                        found.setdefault(key, set()).add(value)
        tallies += [
            TallyField(
                kind="tally",
                label=key if len(primary) == 1 else f"{kind.name} {key}",
                unit_type=kind.name,
                path=child_path(key),
            )
            for key in sorted(found)
            if len(found[key]) <= MAX_TALLY_VALUES
        ]
    return DocumentCard(
        fields=(*fields, *tallies),
        trim=tuple(TrimStep(label=field.label, keep=0, by="item") for field in reversed(tallies)),
    )


def _write_tools(primary: Sequence[UnitKind], filters: frozenset[str]) -> MeasuredTools:
    """`find_<type>` and `get_<type>` for one primary type; `find_unit` and `get_unit` with a type argument for several.
    A closed key of a primary type is its filter argument, named by the type too when several types have it."""
    keys = {
        kind.name: sorted(
            {
                key
                for member in kind.members
                for key, value in member.node.items()
                if key in filters and _is_scalar(value) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key)
            }
        )
        for kind in primary
    }
    taken = Counter(key for found in keys.values() for key in found)
    arguments: dict[str, FilterArgument] = {}
    for kind in primary:
        for key in keys[kind.name]:
            name = key if taken[key] == 1 and not (key == "type" and len(primary) > 1) else f"{kind.name}_{key}"
            arguments[name[:64]] = FilterArgument(
                description=f"Only {kind.name} units whose {key} is this value.",
                unit_type=kind.name if len(primary) > 1 else None,
                value=ValuesPart(kind="values", path=child_path(key)),
            )
    find, get = (f"{verb}_{primary[0].name}" if len(primary) == 1 else f"{verb}_unit" for verb in ("find", "get"))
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


def derive_mapping(metaschema_name: str, sample_paths: Sequence[Path], directory: Path | None = None) -> Mapping:
    """The mapping the rules give these samples under this metaschema. Raises DeriveError, naming the cause."""
    directory = directory or Path.cwd()
    try:
        metaschema = load_metaschema(metaschema_name, directory)
        check_local_metaschema(metaschema_name, metaschema, directory)
    except MetaschemaError as error:
        raise DeriveError(f"metaschema {error}") from error
    samples = [_read_sample(path, metaschema) for path in sample_paths]
    prose_keys = read_prose(samples)
    kinds = read_units(samples)
    keywords = read_keywords(metaschema)
    filters = frozenset(keywords.filters)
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
        document_card=_write_card(kinds, samples, filters, units),
        render_header=(DisplayNamePart(kind="display_name"),),
        stub_line=tuple(stub),
        name_map_keys=keywords.name_maps,
        filter_keys=keywords.filters,
        text_keys=tuple(sorted(prose_keys)),
        recognition=_read_recognition(metaschema, samples),
        tools=_write_tools(primary, filters),
    )


def write_mapping(metaschema_name: str, sample_paths: Sequence[Path], output: Path) -> Path:
    """Write the derived mapping to a path that holds no file. Raises DeriveError, writing nothing."""
    if output.exists():
        raise DeriveError(f"{output} already holds a file; the command never overwrites one, so it is left unchanged")
    mapping = derive_mapping(metaschema_name, sample_paths)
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
    return output


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag.derive", description="Derive a mapping from samples.")
    parser.add_argument("metaschema", help="the $id of a bundled metaschema, or a local JSON Schema file")
    parser.add_argument("mapping", type=Path, help="the mapping file to write; it must not exist")
    parser.add_argument("samples", type=Path, nargs="+", help="sample documents of the metaschema")
    arguments = parser.parse_args()
    try:
        write_mapping(arguments.metaschema, arguments.samples, arguments.mapping)
    except (DeriveError, ValidationError) as error:
        sys.exit(f"derive stopped, nothing written: {error}")


if __name__ == "__main__":
    main()
