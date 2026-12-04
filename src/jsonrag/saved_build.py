"""A saved build: one zip, stored without compression, of plain parts, from which a retriever is loaded without building.

A part is JSON, UTF-8 text, a NumPy `.npy` file or SQLite bytes, never a pickle, so reading a file runs no code of its
own. The names inside the zip are fixed here (docs/ARCHITECTURE.md lists them too):

    manifest.json            what the file was made from and the sha256 of every other part
    card.txt                 the retriever's document card
    diagnostics.json         the skipped documents, and each document's diagnostics in build order
    views.json               the view texts of every primary unit, one list per unit, in the order of the set
    vectors.npy              their normalised vectors, one row per view text in that order
    documents/<n>/document.json   the coerced document, n the position of the document in the set
    documents/<n>/graph.json      its unit graph, links included
    documents/<n>/renders.json    the default renders the build filled and their walks
    documents/<n>/meta.json       its own card and the declared filter values
    documents/<n>/leaves.sqlite   its leaf table, the database image

A query's shares, expansions and stubs are not saved. The lexical index over the view texts is not either: it is
computed from them at load, as is the list of primary units from the unit graph.
"""

import hashlib
import io
import json
import os
import re
import tempfile
import zipfile
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, fields
from importlib.metadata import version
from pathlib import Path
from typing import cast

import numpy as np
from pydantic import JsonValue, TypeAdapter

from jsonrag.contracts import Diagnostic, Frozen, UnitGraph
from jsonrag.document import SourceFloat, SourceInt, parse_json
from jsonrag.document_set import Part
from jsonrag.failures import Fix
from jsonrag.leaf_table import LeafTable
from jsonrag.mapping import Mapping
from jsonrag.protocols import Embedder, Vectors
from jsonrag.render import PrimaryRenders, Renderer, Result
from jsonrag.validation import CoercionDiagnostic, SkippedDocument

FORMAT_VERSION = 1
MANIFEST = "manifest.json"
CARD = "card.txt"
DIAGNOSTICS = "diagnostics.json"
VIEWS = "views.json"
VECTORS = "vectors.npy"
RENDERS = TypeAdapter(PrimaryRenders)
EPOCH = (1980, 1, 1, 0, 0, 0)  # the zip's earliest date: the same build always writes the same bytes


class SavedBuildRefused(ValueError):
    """A file `load` will not read: one made by other code or for another class or embedder, or a damaged one. The
    message names what differs, or the part."""


class Identity(Frozen):
    model: str
    revision: str


class Record(Frozen):
    """A document's name and the sha256 of its source's bytes, or a part's name and the sha256 of its bytes."""

    name: str
    sha256: str


class BuildArguments(Frozen):
    """The arguments that shaped the build."""

    strict: bool
    fixes: tuple[Fix, ...]
    max_bytes: int
    max_depth: int
    max_aliases: int
    max_units: int


class Manifest(Frozen):
    format_version: int
    jsonrag_version: str
    mapping_sha256: str
    metaschema_sha256: str
    embedder: Identity
    is_set: bool
    documents: tuple[Record, ...]
    parts: tuple[Record, ...]
    build: BuildArguments


class _Diagnostics(Frozen):
    skipped: tuple[SkippedDocument, ...]
    documents: tuple[tuple[CoercionDiagnostic | Diagnostic, ...], ...]


class _Meta(Frozen):
    card: str
    declared: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class SavedBuild:
    """What a retriever holds that a saved build carries, in the form the retriever has it."""

    parts: Sequence[Part]
    is_set: bool
    skipped: tuple[SkippedDocument, ...]
    card: str
    views: Sequence[Sequence[str]]
    vectors: Vectors
    arguments: BuildArguments


def _hash_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


_INTEGER_TEXT = re.compile(r"-?(0|[1-9][0-9]*)")
_FLOAT_TEXT = re.compile(r"-?(0|[1-9][0-9]*)(\.[0-9]+([eE][+-]?[0-9]+)?|[eE][+-]?[0-9]+)|NaN|-?Infinity")


class _Piece(str):
    """Text `_write_json` writes as it is."""


def _number(value: SourceInt | SourceFloat) -> str:
    """The number as the author wrote it when that is JSON of the same kind (5.0 stays 5.0, 1e3 stays 1e3, an integer
    past 2**53 stays exact), else as Python writes it: a YAML `0x1F` or `1_000` is no JSON."""
    if isinstance(value, SourceInt):
        return value.text if _INTEGER_TEXT.fullmatch(value.text) else json.dumps(int(value))
    return value.text if _FLOAT_TEXT.fullmatch(value.text) else json.dumps(float(value))


def _write_json(value: object) -> bytes:
    """`json.dumps` with ASCII only, a lone surrogate in a document being a legal JSON string that cannot be encoded as
    UTF-8, and with the text of every `SourceInt` and `SourceFloat`, which `json.dumps` writes as Python's repr of the
    number. It walks with its own stack: a render that inlines $refs can nest past the recursion limit."""
    written: list[str] = []
    stack: list[object] = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, _Piece):
            written.append(item)
        elif isinstance(item, SourceInt | SourceFloat):
            written.append(_number(item))
        elif isinstance(item, dict):
            pieces: list[object] = [_Piece("{")]
            for index, (key, member) in enumerate(item.items()):
                pieces += [_Piece(f"{',' if index else ''}{json.dumps(key)}:"), member]
            stack += reversed([*pieces, _Piece("}")])
        elif isinstance(item, list | tuple):
            pieces = [_Piece("[")]
            for index, member in enumerate(item):
                pieces += [_Piece(","), member] if index else [member]
            stack += reversed([*pieces, _Piece("]")])
        else:
            written.append(json.dumps(item))
    return "".join(written).encode()


def _renders_json(renders: PrimaryRenders) -> dict[str, object]:
    """The renders as dicts: `dataclasses.asdict` deep-copies every value, and a SourceInt cannot be copied."""
    return {
        "listed": {pointer: _result_json(result) for pointer, result in renders.listed.items()},
        "default": {pointer: _result_json(result) for pointer, result in renders.default.items()},
        "walks": renders.walks,
    }


def _result_json(result: Result) -> dict[str, object]:
    return {field.name: getattr(result, field.name) for field in fields(result)}


def _write_parts(saved: SavedBuild) -> dict[str, bytes]:
    buffer = io.BytesIO()
    np.save(buffer, np.asarray(saved.vectors), allow_pickle=False)
    diagnostics = _Diagnostics(skipped=saved.skipped, documents=tuple(tuple(part.diagnostics) for part in saved.parts))
    parts = {
        CARD: saved.card.encode("utf-8", "surrogatepass"),
        DIAGNOSTICS: _write_json(diagnostics.model_dump()),
        VIEWS: _write_json(saved.views),
        VECTORS: buffer.getvalue(),
    }
    for number, part in enumerate(saved.parts):
        meta = _Meta(card=part.card, declared=tuple(part.declared))
        parts |= {
            f"documents/{number}/document.json": _write_json(part.document),
            f"documents/{number}/graph.json": _write_json(part.graph.model_dump()),
            f"documents/{number}/renders.json": _write_json(_renders_json(part.renderer.dump_primary())),
            f"documents/{number}/meta.json": _write_json(meta.model_dump()),
            f"documents/{number}/leaves.sqlite": part.table.to_bytes(),
        }
    return parts


def write_build(path: Path, saved: SavedBuild, mapping: Mapping, metaschema: object, embedder: Embedder) -> None:
    """Writes the file beside `path` under a temporary name and renames it, so a stopped write leaves nothing at `path`.
    Raises FileExistsError, and leaves the file there as it is, when `path` exists. Raises SavedBuildRefused, before
    anything is written, for an embedder that declares no model or no revision: `load` compares them, so a file
    without them would load beside any other embedder that declares none."""
    if missing := [what for what in ("model", "revision") if not getattr(embedder, what)]:
        raise SavedBuildRefused(f"the embedder declares no {' and no '.join(missing)}: a saved build records them")
    if path.exists():
        raise FileExistsError(f"{path} exists: a save never replaces a file")
    parts = _write_parts(saved)
    manifest = Manifest(
        format_version=FORMAT_VERSION,
        jsonrag_version=version("jsonrag"),
        mapping_sha256=_hash_json(mapping.model_dump(mode="json")),
        metaschema_sha256=_hash_json(metaschema),
        embedder=Identity(model=embedder.model, revision=embedder.revision),
        is_set=saved.is_set,
        documents=tuple(Record(name=part.name, sha256=part.graph.sha256) for part in saved.parts),
        parts=tuple(Record(name=name, sha256=hashlib.sha256(data).hexdigest()) for name, data in parts.items()),
        build=saved.arguments,
    )
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as file, zipfile.ZipFile(file, "w", zipfile.ZIP_STORED) as archive:
            for name, data in {MANIFEST: _write_json(manifest.model_dump()), **parts}.items():
                archive.writestr(zipfile.ZipInfo(name, EPOCH), data)
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _is_stale_version(saved: str, current: str) -> bool:
    """Below 1.0 any change of version is one; from 1.0 on, a change of the major version is."""
    if current.split(".")[0] == "0":
        return saved != current
    return saved.split(".")[0] != current.split(".")[0]


def _read_manifest(archive: zipfile.ZipFile) -> Manifest:
    try:
        raw = json.loads(archive.read(MANIFEST))
    except KeyError as error:
        raise SavedBuildRefused(f"{MANIFEST} is missing: this is not a saved build") from error
    except (zipfile.BadZipFile, OSError, zlib.error, ValueError) as error:
        raise SavedBuildRefused(f"{MANIFEST} cannot be read: {error}") from error
    found = raw.get("format_version") if isinstance(raw, dict) else None
    if found != FORMAT_VERSION:
        raise SavedBuildRefused(f"format version: the file is {found!r}, this code reads {FORMAT_VERSION}")
    try:
        return Manifest.model_validate(raw)
    except ValueError as error:
        raise SavedBuildRefused(f"{MANIFEST} cannot be read: {error}") from error


def _refuse_if_stale(manifest: Manifest, mapping: Mapping, metaschema: object, embedder: Embedder) -> None:
    """Every difference at once, so that one refusal names all of them."""
    current = version("jsonrag")
    found = {
        "jsonrag version": (manifest.jsonrag_version, current),
        "mapping hash": (manifest.mapping_sha256, _hash_json(mapping.model_dump(mode="json"))),
        "metaschema hash": (manifest.metaschema_sha256, _hash_json(metaschema)),
        "embedder model": (manifest.embedder.model, embedder.model),
        "embedder revision": (manifest.embedder.revision, embedder.revision),
    }
    differences = [
        f"{what}: the file has {saved}, this side has {now}"
        for what, (saved, now) in found.items()
        if (_is_stale_version(saved, now) if what == "jsonrag version" else saved != now)
    ]
    if differences:
        raise SavedBuildRefused("a stale saved build, refused: " + "; ".join(differences))


def _read_part(archive: zipfile.ZipFile, part: Record) -> bytes:
    try:
        info = archive.getinfo(part.name)
        if info.compress_type != zipfile.ZIP_STORED:
            raise SavedBuildRefused(f"part {part.name} is stored with compression, which a saved build never is")
        data = archive.read(info)
    except KeyError as error:
        raise SavedBuildRefused(f"part {part.name} is missing") from error
    except (zipfile.BadZipFile, OSError, zlib.error, NotImplementedError, RuntimeError) as error:
        raise SavedBuildRefused(f"part {part.name} cannot be read: {error}") from error
    if (found := hashlib.sha256(data).hexdigest()) != part.sha256:
        raise SavedBuildRefused(f"part {part.name} differs from the manifest: its sha256 is {found}, not {part.sha256}")
    return data


def _parse[T](blobs: dict[str, bytes], name: str, parse: Callable[[bytes], T]) -> T:
    if name not in blobs:
        raise SavedBuildRefused(f"part {name} is missing: the manifest does not list it")
    try:
        return parse(blobs[name])
    # Any kind: an empty vectors.npy raises EOFError, a damaged database sqlite3.DatabaseError, and none names the part.
    except Exception as error:
        raise SavedBuildRefused(f"part {name} cannot be read: {error}") from error


def _read_vectors(data: bytes) -> Vectors:
    return np.load(io.BytesIO(data), allow_pickle=False)


# Python's json reads the parts that can hold a render or an `original`, then pydantic checks what it parsed: save writes
# with json, and pydantic's own parser stops at 200 nested containers, which a render that inlines $refs can pass.
def _read_diagnostics(data: bytes) -> _Diagnostics:
    return _Diagnostics.model_validate(json.loads(data))


def _read_document(data: bytes) -> JsonValue:
    return cast(JsonValue, parse_json(data))


def _restore_renders(renderer: Renderer, data: bytes) -> None:
    renderer.restore_primary(RENDERS.validate_python(parse_json(data)))


def read_build(path: Path, mapping: Mapping, metaschema: object, embedder: Embedder) -> SavedBuild:
    """The saved build at `path`, its parts read into the retriever's structures and nothing built. Raises
    SavedBuildRefused, naming what differs or the part, for a file whose format version, `jsonrag` version, mapping,
    metaschema or embedder is not the loading side's, and for a missing, unreadable or altered part."""
    try:
        archive = zipfile.ZipFile(path)
    # NotImplementedError: an entry whose needed zip version this reader does not know, found while the directory is read.
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
        raise SavedBuildRefused(f"{path} is not a zip: this is not a saved build") from error
    with archive:
        manifest = _read_manifest(archive)
        _refuse_if_stale(manifest, mapping, metaschema, embedder)
        blobs = {part.name: _read_part(archive, part) for part in manifest.parts}
    diagnostics = _parse(blobs, DIAGNOSTICS, _read_diagnostics)
    views = _parse(blobs, VIEWS, TypeAdapter(list[tuple[str, ...]]).validate_json)
    vectors = _parse(blobs, VECTORS, _read_vectors)
    if len(vectors) != sum(map(len, views)):
        raise SavedBuildRefused(f"part {VECTORS} holds {len(vectors)} vectors for {sum(map(len, views))} view texts")
    if len(diagnostics.documents) != len(manifest.documents):
        raise SavedBuildRefused(f"part {DIAGNOSTICS} holds {len(diagnostics.documents)} documents' diagnostics")
    parts = []
    for number, record in enumerate(manifest.documents):
        prefix = f"documents/{number}/"
        document = _parse(blobs, f"{prefix}document.json", _read_document)
        graph = _parse(blobs, f"{prefix}graph.json", UnitGraph.model_validate_json)
        graph.attach(document, graph.sha256)
        meta = _parse(blobs, f"{prefix}meta.json", _Meta.model_validate_json)
        renderer = Renderer(document, graph, mapping, record.name if manifest.is_set else "")
        _parse(blobs, f"{prefix}renders.json", lambda data, renderer=renderer: _restore_renders(renderer, data))
        table = _parse(blobs, f"{prefix}leaves.sqlite", LeafTable.from_bytes)
        parts.append(
            Part(
                record.name,
                document,
                graph,
                list(diagnostics.documents[number]),
                renderer,
                renderer.list_primary(),
                list(meta.declared),
                table,
                meta.card,
            )
        )
    card = _parse(blobs, CARD, lambda data: data.decode("utf-8", "surrogatepass"))
    return SavedBuild(parts, manifest.is_set, diagnostics.skipped, card, views, vectors, manifest.build)
