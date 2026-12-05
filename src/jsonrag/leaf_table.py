"""The leaf table: one row per node of the document, in an in-memory SQLite table with a full-text index over the
identifier-split words of its keys and values.

Direct search reads it for keywords, filters and datatypes. The document it is built over is the coerced one, so a key
coercion omitted is in no row; every pointer addresses that document as the retriever holds it.
"""

import json
import logging
import sqlite3
import tempfile
import time
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import cached_property
from pathlib import Path
from typing import NamedTuple, Self

from pydantic import JsonValue

from jsonrag import mapping as jsonrag_mapping
from jsonrag.card import format_text
from jsonrag.contracts import UnitRecord
from jsonrag.mapping import JSONPATH
from jsonrag.matching import split_words
from jsonrag.moments import NOT_A_DATE, Moment, read_moment
from jsonrag.places import Placed
from jsonrag.pointers import escape, resolve
from jsonrag.search_arguments import SORTS, Filter, Range, Scalar, Scope
from jsonrag.unit_graph import write_line

logger = logging.getLogger(__name__)

TOP_VALUES = 20  # what list_values returns
CLOSEST = 5  # what an error lists
LONG_NAMES = 10  # the long names search options list for one short name
CANDIDATES = 5_000  # the most frequent values an error looks for the closest in
# RFC 9535, section 2.7: a member name in a Normalized Path escapes its quote, its backslash and every control
# character, the five with a short form by that form. Copied from the experiment record (p1_retrieval.partitions).
_NAME_ESCAPES = {
    ord("'"): "\\'",
    ord("\\"): "\\\\",
    **{code: f"\\u{code:04x}" for code in range(0x20)},
    0x08: "\\b",
    0x09: "\\t",
    0x0A: "\\n",
    0x0C: "\\f",
    0x0D: "\\r",
}
_SCHEMA = """
CREATE TABLE leaves(id INTEGER PRIMARY KEY, pointer TEXT, path TEXT, key TEXT, value, json_type TEXT, text TEXT,
                    parent TEXT, unit TEXT);
CREATE TABLE declared(id INTEGER, pointer TEXT, key TEXT, value, json_type TEXT, text TEXT, unit TEXT);
CREATE TABLE datatypes(row INTEGER, vocabulary TEXT, datatype TEXT);
CREATE TABLE places(row INTEGER, address TEXT);
CREATE VIRTUAL TABLE terms USING fts5(keys, vals, content='', tokenize='unicode61 remove_diacritics 0');
"""
# Beside `places`, which keeps the short names: the long name of each place a node is at, and the datetime a node at a
# datetime place was read as (start NULL for a text that is no date). An image written without them has none.
_LONG_TABLES = """
CREATE TABLE IF NOT EXISTS names(row INTEGER, address TEXT, name TEXT);
CREATE TABLE IF NOT EXISTS moments(row INTEGER PRIMARY KEY, start INTEGER, finish INTEGER, year INTEGER, month INTEGER,
                                   day INTEGER);
"""
_INDEX_NAMES = ("leaves_key", "declared_key", "datatypes_datatype", "places_address", "names_name")
_INDEXES = """
CREATE INDEX IF NOT EXISTS names_name ON names(name, row);
CREATE INDEX IF NOT EXISTS leaves_key ON leaves(key);
CREATE INDEX IF NOT EXISTS declared_key ON declared(key);
CREATE INDEX IF NOT EXISTS datatypes_datatype ON datatypes(datatype, row);
CREATE INDEX IF NOT EXISTS places_address ON places(address, row);
"""


class Match(NamedTuple):
    """A node a search argument met: its place in document order, its pointer and the unit that encloses it."""

    id: int
    pointer: str
    unit: str
    score: float = 0.0


class Cell(NamedTuple):
    """A scalar of a key: its place in document order, its pointer, the unit it belongs to, its JSON type, its value as
    the table holds it (a boolean as 0 or 1), its text, and the datetime it was read as when it sits at a datetime place
    (a moment with no start when its text is no date)."""

    id: int
    pointer: str
    unit: str
    json_type: str
    value: int | float | str | None
    text: str
    moment: Moment | None = None


@dataclass(frozen=True)
class ListedValues:
    """The most frequent values of a key with their counts, how many distinct values it has, and how many occurrences
    the values not listed account for."""

    values: tuple[tuple[str, int], ...]
    distinct: int
    rest: int


@dataclass(frozen=True)
class LongNames:
    """The long names of a short name with the most values, each with its count, and how many long names are not listed."""

    counts: dict[str, int]
    rest: int


@dataclass(frozen=True)
class SearchOptions:
    """What a document offers direct search. `declared` holds the filter keys the adapter declares with each value and
    its count; `keys` every other key with the number of distinct scalar values it has, the most frequent first;
    `datatypes` the datatypes present in each vocabulary; `places` the places of each key that has more than one,
    each with the number of distinct scalar values it has; `long_names` the long names of each short name whose values
    carry more than one."""

    declared: dict[str, dict[str, int]]
    keys: dict[str, int]
    datatypes: dict[str, tuple[str, ...]]
    sorts: tuple[str, ...] = SORTS
    places: dict[str, dict[str, int]] = field(default_factory=dict)
    long_names: dict[str, LongNames] = field(default_factory=dict)


def list_long_names(counts: Mapping[tuple[str, str], int]) -> dict[str, LongNames]:
    """The most valued long names of each short name that has several, from the count of values of each (short name,
    long name)."""
    by_address: dict[str, dict[str, int]] = {}
    for (address, name), count in counts.items():
        by_address.setdefault(address, {})[name] = count
    listed = {}
    for address, found in sorted(by_address.items()):
        if len(found) > 1:
            ranked = sorted(found.items(), key=lambda item: (-item[1], item[0]))
            listed[address] = LongNames(dict(ranked[:LONG_NAMES]), max(0, len(ranked) - LONG_NAMES))
    return listed


def list_closest(wanted: str, candidates: Iterable[str]) -> list[str]:
    """The five candidates closest to the wanted text, compared without case and by their first 80 characters."""
    by_form: dict[str, str] = {}
    for candidate in candidates:
        by_form.setdefault(candidate[:80].lower(), candidate)
    return [by_form[form] for form in get_close_matches(wanted[:80].lower(), by_form, n=CLOSEST, cutoff=0)]


def read_declared(
    document: JsonValue, mapping: jsonrag_mapping.Mapping, units: Mapping[str, UnitRecord]
) -> list[tuple[str, str, str]]:
    """The (name, value, unit) of each value a filter key the mapping declares reads from a unit of its primary type: a
    token or the whole of the unit's pointer, or the values a JSONPath selects in the unit."""
    found = []
    for pointer, unit in units.items():
        if unit.type not in mapping.primary_unit_types:
            continue
        node = resolve(document, pointer)
        for name, argument in mapping.tools.filters.items():
            if unit.type != (argument.unit_type or mapping.primary_unit_type):
                continue
            part = argument.value
            if part.kind in ("token", "pointer"):
                values = [
                    write_line([part], display_name=unit.display_name, pointer=pointer, node=node, document=document)
                ]
            else:
                values = [
                    format_text(item)
                    for item in JSONPATH.findall(part.path, document if part.root == "document" else node)
                ]
            found += [(name, value, pointer) for value in dict.fromkeys(values) if value]
    return found


class _Read(NamedTuple):
    """What the table keeps of a node: its JSON type, its stored value (None for an object, an array and null), its
    text (None for an object and an array) and the text its words are split from (empty for null too)."""

    json_type: str
    value: int | float | str | None
    text: str | None
    word_source: str


def _read_node(node: JsonValue) -> _Read:
    if isinstance(node, dict | list):
        return _Read("object" if isinstance(node, dict) else "array", None, None, "")
    if node is None:
        return _Read("null", None, "null", "")
    if isinstance(node, bool):
        text = "true" if node else "false"
        return _Read("boolean", int(node), text, text)
    if isinstance(node, int):
        text = str(int(node))
        return _Read("integer", int(node) if -(2**63) <= node < 2**63 else float(node), text, text)
    if isinstance(node, float):
        text = json.dumps(float(node))
        return _Read("number", float(node), text, text)
    return _Read("string", str(node), str(node), str(node))


class _Fill:
    """The walk that writes the rows of one document."""

    def __init__(
        self,
        units: frozenset[str],
        name_maps: frozenset[str],
        placed: Mapping[str, Placed],
        schema_roots: frozenset[str],
        datetime_places: frozenset[str],
    ) -> None:
        self.units = units
        self.name_maps = name_maps
        self.placed = placed
        self.schema_roots = schema_roots
        self.datetime_places = datetime_places
        self.leaves: list[tuple[object, ...]] = []
        self.terms: list[tuple[int, str, str]] = []
        self.datatypes: list[tuple[int, str, str]] = []
        self.places: list[tuple[int, str]] = []
        self.names: list[tuple[int, str, str]] = []
        self.moments: list[tuple[int, int | None, int | None, int | None, int | None, int | None]] = []
        self.unparsed: list[tuple[str, str]] = []
        self.keys: set[str] = set()
        self.rows: dict[str, tuple[int, str]] = {}

    def read_datetime(self, row: int, pointer: str, text: str) -> None:
        moment = read_moment(text)
        self.moments.append((row, *(moment or NOT_A_DATE)))
        if moment is None:
            self.unparsed.append((pointer, text))
        else:
            self.datatypes.append((row, "metaschema", "datetime"))

    def visit(
        self,
        node: JsonValue,
        pointer: str,
        path: str,
        key: str,
        parent: str,
        unit: str,
        *,
        is_named: bool,
        is_name_map: bool,
        is_schema: bool,
    ) -> None:
        """`key` is the node's nearest object key, an array's for its elements; `is_named` is True for a child of a
        name map, whose key is a name and not a keyword; `is_name_map` is True when the node's own keys are names;
        `is_schema` is True inside a component schema."""
        unit = pointer if pointer in self.units else unit
        is_schema = is_schema or pointer in self.schema_roots
        row = len(self.leaves)
        self.rows[pointer] = (row, unit)
        read = _read_node(node)
        self.leaves.append((row, pointer, path, key, read.value, read.json_type, read.text, parent, unit))
        self.terms.append((row, " ".join(split_words(key)), " ".join(split_words(read.word_source))))
        self.keys.add(key)
        if not is_named:
            found = self.placed.get(pointer, Placed((), ()))
            self.datatypes += [(row, "metaschema", datatype) for datatype in found.datatypes]
            self.places += [(row, address) for address in found.addresses]
            self.names += [(row, address, name) for address, name in zip(found.addresses, found.names, strict=True)]
            if isinstance(node, str) and self.datetime_places.intersection((*found.addresses, *found.names)):
                self.read_datetime(row, pointer, node)
        elif is_schema and isinstance(node, dict):
            declared = node.get("type")
            types = [declared] if isinstance(declared, str) else declared if isinstance(declared, list) else []
            self.datatypes += [(row, "payload", t) for t in (*types, node.get("format")) if isinstance(t, str)]
        if isinstance(node, dict):
            for name, item in node.items():
                escaped = name.translate(_NAME_ESCAPES)
                self.visit(
                    item,
                    f"{pointer}/{escape(name)}",
                    f"{path}['{escaped}']",
                    name,
                    pointer,
                    unit,
                    is_named=is_name_map,
                    is_name_map=name in self.name_maps and not is_name_map,
                    is_schema=is_schema,
                )
        elif isinstance(node, list):
            for index, item in enumerate(node):
                self.visit(
                    item,
                    f"{pointer}/{index}",
                    f"{path}[{index}]",
                    key,
                    pointer,
                    unit,
                    is_named=False,
                    is_name_map=False,
                    is_schema=is_schema,
                )


class LeafTable:
    """The rows of one document or JSON value, and what direct search asks of them."""

    def __init__(
        self,
        document: JsonValue,
        *,
        units: frozenset[str] = frozenset(),
        name_maps: frozenset[str] = frozenset(),
        placed: Mapping[str, Placed] | None = None,
        schema_roots: frozenset[str] = frozenset(),
        declared: Sequence[tuple[str, str, str]] = (),
        datetime_places: frozenset[str] = frozenset(),
    ) -> None:
        """`units` are the pointers of the unit roots; every node is enclosed by the nearest one, or by the document's
        root. `declared` holds the (name, value, unit) of each value of a filter key the adapter declares: such a key
        belongs to the unit, so its match is the unit's root. A string at one of the `datetime_places`, by short or long
        name, is read as a date or time; `unparsed` holds the pointer and text of those that are none."""
        started = time.perf_counter()
        fill = _Fill(units, name_maps, placed or {}, schema_roots, datetime_places)
        fill.visit(document, "", "$", "", "", "", is_named=False, is_name_map=False, is_schema=False)
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._db.executescript(_SCHEMA + _LONG_TABLES)
        self._db.executemany("INSERT INTO leaves VALUES (?,?,?,?,?,?,?,?,?)", fill.leaves)
        self._db.executemany("INSERT INTO terms(rowid, keys, vals) VALUES (?,?,?)", fill.terms)
        self._db.executemany("INSERT INTO datatypes VALUES (?,?,?)", fill.datatypes)
        self._db.executemany("INSERT INTO places VALUES (?,?)", fill.places)
        self._db.executemany("INSERT INTO names VALUES (?,?,?)", fill.names)
        self._db.executemany("INSERT INTO moments VALUES (?,?,?,?,?,?)", fill.moments)
        self._db.executemany(
            "INSERT INTO declared VALUES (?,?,?,?,?,?,?)",
            [(fill.rows[unit][0], unit, name, value, "string", value, unit) for name, value, unit in declared],
        )
        self._db.executescript(_INDEXES)
        self.rows = fill.rows
        self.declared_keys = frozenset(name for name, _, _ in declared)
        self.keys = frozenset(fill.keys - {""}) | self.declared_keys
        self.addresses = frozenset(address for _, address in fill.places)
        self.names = frozenset(name for _, _, name in fill.names)
        self.unparsed = tuple(fill.unparsed)
        logger.debug("filled %d leaf table rows in %.2f s", len(fill.leaves), time.perf_counter() - started)

    def to_bytes(self) -> bytes:
        """The SQLite database image, the one thing `from_bytes` needs. It carries no secondary index: on GitHub's and
        Stripe's descriptions the four are 8% of the image, and `from_bytes` rebuilds them in 0.3 s. The image is
        vacuumed after the drop, because dropped pages stay in it as free pages."""
        copy = sqlite3.connect(":memory:")
        copy.deserialize(self._db.serialize())
        for name in _INDEX_NAMES:
            copy.execute(f"DROP INDEX {name}")
        # The header counts the schema changes the image has seen, and a loaded table's rebuilt indexes add to it. The
        # count is reset, so that a retriever that was loaded saves the bytes the built one did.
        copy.execute("PRAGMA schema_version = 0")
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "leaves.sqlite"
            copy.execute("VACUUM INTO ?", (str(target),))
            return target.read_bytes()

    @classmethod
    def from_bytes(cls, data: bytes) -> Self:
        """The table of an image `to_bytes` wrote, or of one an earlier version wrote with its indexes. Nothing is filled:
        the rows, the full-text index and the datatypes are the image's, the secondary indexes are built here when the
        image lacks them, and what the table keeps beside them is read back from it. A schema the image brings is not
        trusted to run SQL of its own."""
        table = cls.__new__(cls)
        table._db = sqlite3.connect(":memory:", check_same_thread=False)
        table._db.deserialize(data)
        table._db.execute("PRAGMA trusted_schema = OFF")
        table._db.executescript(_LONG_TABLES + _INDEXES)
        table.declared_keys = frozenset(key for (key,) in table._query("SELECT DISTINCT key FROM declared"))
        table.keys = (
            frozenset(key for (key,) in table._query("SELECT DISTINCT key FROM leaves") if key) | table.declared_keys
        )
        table.addresses = frozenset(address for (address,) in table._query("SELECT DISTINCT address FROM places"))
        table.names = frozenset(name for (name,) in table._query("SELECT DISTINCT name FROM names"))
        table.unparsed = ()
        return table

    @cached_property
    def rows(self) -> dict[str, tuple[int, str]]:
        """Each node's row and enclosing unit by pointer: read from the table the first time a load's caller needs it."""
        return {pointer: (row, unit) for row, pointer, unit in self._query("SELECT id, pointer, unit FROM leaves")}

    def _query(self, sql: str, params: Sequence[object] = ()) -> list[tuple[object, ...]]:
        return self._db.execute(sql, params).fetchall()

    def _match_name(self, name: str) -> tuple[str, str]:
        """The SQL condition and parameter for the rows of a key, a place or a long name. A name is a key when the
        document has it, so a key written with a dot stays a key, then a place by its short name, which wins over a long
        name of the same text, and a long name otherwise."""
        if name in self.keys:
            return "l.key = ?", name
        if name in self.addresses:
            return "l.id IN (SELECT row FROM places WHERE address = ?)", name
        return "l.id IN (SELECT row FROM names WHERE name = ?)", name

    def find_keyword(self, words: Sequence[str], scope: Scope) -> list[Match]:
        """The rows holding any of the words, with the index's relevance (bm25, higher is better) as the score."""
        columns = {"keys": "keys", "values": "vals", "both": "{keys vals}"}[scope]
        query = f"{columns} : ({' OR '.join(f'"{word}"' for word in words)})"
        weights = (0.0 if scope == "values" else 1.0, 0.0 if scope == "keys" else 1.0)
        return [
            Match(*row)
            for row in self._query(
                "SELECT l.id, l.pointer, l.unit, -bm25(terms, ?, ?) FROM terms JOIN leaves l ON l.id = terms.rowid "
                "WHERE terms MATCH ? ORDER BY l.id",
                (*weights, query),
            )
        ]

    def find_filter(self, condition: Filter) -> list[Match]:
        """The nodes meeting a key or value filter, in document order. A declared key reads its own rows, whose node is
        the unit's root."""
        table = "declared" if condition.key in self.declared_keys else "leaves"
        where, params = self._write_condition(condition)
        if condition.key is not None:
            clause, name = self._match_name(condition.key)
            where.append(clause)
            params.append(name)
        return [
            Match(*row)
            for row in self._query(
                f"SELECT l.id, l.pointer, l.unit FROM {table} l WHERE {' AND '.join(where) or '1'} ORDER BY l.id",
                params,
            )
        ]

    def find_datatypes(self, key: str | None, datatypes: Sequence[str]) -> list[Match]:
        """The nodes that hold every one of the datatypes, in either vocabulary, and have the key when one is given."""
        where, params = [f"d.datatype IN ({','.join('?' * len(datatypes))})"], list(datatypes)
        if key is not None:
            clause, name = self._match_name(key)
            where.append(clause)
            params.append(name)
        return [
            Match(*row)
            for row in self._query(
                "SELECT l.id, l.pointer, l.unit FROM leaves l JOIN datatypes d ON d.row = l.id "
                f"WHERE {' AND '.join(where)} GROUP BY l.id HAVING COUNT(DISTINCT d.datatype) = ? ORDER BY l.id",
                (*params, len(set(datatypes))),
            )
        ]

    def _write_condition(self, condition: Filter) -> tuple[list[str], list[object]]:
        """The SQL conditions a value operator stands for. A string meets a leaf whose text it is, so "true" meets true
        and "12" meets 12; a number or a boolean meets a leaf of its own type."""
        if condition.equals is not None:
            sql, params = self._write_equals(condition.equals)
            return [sql], params
        if condition.in_ is not None:
            parts = [self._write_equals(value) for value in condition.in_]
            return [f"({' OR '.join(sql for sql, _ in parts)})"], [p for _, params in parts for p in params]
        if condition.range is not None:
            return self._write_range(condition.range)
        if condition.prefix is not None:
            return ["l.json_type = 'string' AND substr(l.value, 1, ?) = ?"], [len(condition.prefix), condition.prefix]
        return [], []

    @staticmethod
    def _write_equals(value: Scalar) -> tuple[str, list[object]]:
        if isinstance(value, bool):
            return "(l.json_type = 'boolean' AND l.value = ?)", [int(value)]
        if isinstance(value, int | float):
            return "(l.json_type IN ('integer', 'number') AND l.value = ?)", [value]
        return "l.text = ?", [value]

    @staticmethod
    def _write_range(bounds: Range) -> tuple[list[str], list[object]]:
        """A value read as a date or time meets a range of ISO 8601 bounds when its period overlaps the bounds', ends
        included; every other value is compared as it is."""
        sample = bounds.min if bounds.min is not None else bounds.max
        where = ["l.json_type = 'string'" if isinstance(sample, str) else "l.json_type IN ('integer', 'number')"]
        params: list[object] = []
        for operator, bound in ((">=", bounds.min), ("<=", bounds.max)):
            if bound is not None:
                where.append(f"l.value {operator} ?")
                params.append(bound)
        first = read_moment(bounds.min) if isinstance(bounds.min, str) else None
        last = read_moment(bounds.max) if isinstance(bounds.max, str) else None
        if (
            not isinstance(sample, str)
            or (bounds.min is not None and first is None)
            or (bounds.max is not None and last is None)
        ):
            return where, params
        overlap = ["start IS NOT NULL"]
        if first is not None:
            overlap.append("finish >= ?")
            params.append(first.start)
        if last is not None:
            overlap.append("start <= ?")
            params.append(last.end)
        text = " AND ".join(where)
        return [
            f"(({text} AND l.id NOT IN (SELECT row FROM moments)) OR l.id IN (SELECT row FROM moments WHERE {' AND '.join(overlap)}))"
        ], params

    def read_values(self, key: str) -> list[Cell]:
        """The scalars of the key or the place, in document order: a key whose value is an array has the array's
        elements, and an object or an array itself is no value. A declared key reads its own rows, whose unit is the
        unit's."""
        table = "declared" if key in self.declared_keys else "leaves"
        clause, name = self._match_name(key)
        return [
            Cell(*row[:6], Moment(*row[7:]) if row[6] else None)
            for row in self._query(
                "SELECT l.id, l.pointer, l.unit, l.json_type, l.value, l.text, m.row IS NOT NULL, "
                "m.start, m.finish, m.year, m.month, m.day "
                f"FROM {table} l LEFT JOIN moments m ON m.row = l.id "
                f"WHERE {clause} AND l.json_type NOT IN ('object', 'array') ORDER BY l.id",
                (name,),
            )
        ]

    def is_datetime(self, key: str) -> bool:
        """Whether some value of the key or the place sits at a datetime place."""
        if key in self.declared_keys:
            return False
        clause, name = self._match_name(key)
        return bool(
            self._query(f"SELECT 1 FROM leaves l JOIN moments m ON m.row = l.id WHERE {clause} LIMIT 1", (name,))
        )

    def count_keys(self) -> list[tuple[object, ...]]:
        return self._query(
            "SELECT key, COUNT(DISTINCT text) FROM leaves WHERE key != '' "
            "AND key NOT IN (SELECT DISTINCT key FROM declared) GROUP BY key ORDER BY COUNT(*) DESC, key"
        )

    def count_key_texts(self) -> list[tuple[str, str | None, int]]:
        """Each key with each text it holds (None for an object or an array) and how often, so that tables merge."""
        return [
            (str(key), None if text is None else str(text), int(count))
            for key, text, count in self._query(
                "SELECT key, text, COUNT(*) FROM leaves WHERE key != '' GROUP BY key, text"
            )
        ]

    def occurs(self, key: str, value: Scalar) -> bool:
        where, params = self._write_condition(Filter.model_construct(equals=value))
        table = "declared" if key in self.declared_keys else "leaves"
        clause, name = self._match_name(key)
        return bool(self._query(f"SELECT 1 FROM {table} l WHERE {clause} AND {where[0]} LIMIT 1", (name, *params)))

    def count_values(self, key: str, prefix: str | None = None) -> list[tuple[str, int]]:
        """The values of a key, as text, with their counts, the most frequent first."""
        table = "declared" if key in self.declared_keys else "leaves"
        clause, name = self._match_name(key)
        return [
            (str(text), int(count))
            for text, count in self._query(
                f"SELECT l.text, COUNT(*) FROM {table} l WHERE {clause} AND l.text IS NOT NULL "
                "AND (? IS NULL OR substr(l.text, 1, length(?)) = ?) GROUP BY l.text ORDER BY COUNT(*) DESC, l.text",
                (name, prefix, prefix, prefix),
            )
        ]

    def list_values(self, key: str, prefix: str | None = None) -> ListedValues:
        counts = self.count_values(key, prefix)
        top = counts[:TOP_VALUES]
        return ListedValues(tuple(top), len(counts), sum(count for _, count in counts[TOP_VALUES:]))

    def list_datatypes(self) -> dict[str, tuple[str, ...]]:
        """The datatypes present in each vocabulary, in order."""
        datatypes: dict[str, list[str]] = {"metaschema": [], "payload": []}
        for vocabulary, datatype in self._query("SELECT DISTINCT vocabulary, datatype FROM datatypes ORDER BY 2"):
            datatypes[str(vocabulary)].append(str(datatype))
        return {vocabulary: tuple(found) for vocabulary, found in datatypes.items()}

    def count_place_texts(self) -> list[tuple[str, str, str | None]]:
        """Each key with each place it is at and each text it holds there (None for an object or an array), so that
        tables merge."""
        return [
            (str(key), str(address), None if text is None else str(text))
            for key, address, text in self._query(
                "SELECT DISTINCT l.key, p.address, l.text FROM places p JOIN leaves l ON l.id = p.row WHERE l.key != ''"
            )
        ]

    def count_long_names(self) -> list[tuple[str, str, int]]:
        """Each short name with each long name its values carry and how many values carry it, an object or an array
        being no value."""
        return [
            (str(address), str(name), int(count))
            for address, name, count in self._query(
                "SELECT n.address, n.name, COUNT(*) FROM names n JOIN leaves l ON l.id = n.row "
                "WHERE l.json_type NOT IN ('object', 'array') GROUP BY n.address, n.name"
            )
        ]

    def read_options(self) -> SearchOptions:
        declared = {name: dict(self.count_values(name)) for name in sorted(self.declared_keys)}
        places: dict[str, dict[str, int]] = {}
        for key, address, count in self._query(
            "SELECT l.key, p.address, COUNT(DISTINCT l.text) FROM places p JOIN leaves l ON l.id = p.row "
            "WHERE l.key != '' GROUP BY l.key, p.address ORDER BY l.key, COUNT(DISTINCT l.text) DESC, p.address"
        ):
            places.setdefault(str(key), {})[str(address)] = int(count)
        return SearchOptions(
            declared=declared,
            keys={str(key): int(count) for key, count in self.count_keys()},
            datatypes=self.list_datatypes(),
            places={key: found for key, found in places.items() if len(found) > 1},
            long_names=list_long_names({(address, name): count for address, name, count in self.count_long_names()}),
        )


class TableSet:
    """The vocabulary of the leaf tables of a set of documents taken together, with the methods of one table that
    direct search and the options ask. A key a mapping declares is read from the declared rows of every table that has
    them, and from none of the others."""

    def __init__(self, tables: Sequence[LeafTable]) -> None:
        self.tables = tables
        self.declared_keys = frozenset(key for table in tables for key in table.declared_keys)
        self.addresses = frozenset(address for table in tables for address in table.addresses)
        self.names = frozenset(name for table in tables for name in table.names)
        self._options: SearchOptions | None = None

    def _read(self, key: str) -> list[LeafTable]:
        return [table for table in self.tables if key not in self.declared_keys or key in table.declared_keys]

    def occurs(self, key: str, value: Scalar) -> bool:
        return any(table.occurs(key, value) for table in self._read(key))

    def is_datetime(self, key: str) -> bool:
        return any(table.is_datetime(key) for table in self._read(key))

    def count_values(self, key: str, prefix: str | None = None) -> list[tuple[str, int]]:
        counts: Counter[str] = Counter()
        for table in self._read(key):
            counts.update(dict(table.count_values(key, prefix)))
        return sorted(counts.items(), key=lambda item: (-item[1], item[0]))

    def list_values(self, key: str, prefix: str | None = None) -> ListedValues:
        counts = self.count_values(key, prefix)
        return ListedValues(tuple(counts[:TOP_VALUES]), len(counts), sum(count for _, count in counts[TOP_VALUES:]))

    def read_values(self, key: str) -> list[list[Cell]]:
        """The scalars of the key in each table, in the order of the tables: none for a table a declared key is not
        declared in."""
        read = self._read(key)
        return [table.read_values(key) if table in read else [] for table in self.tables]

    def read_options(self) -> SearchOptions:
        """Read once: the searcher of every document asks for it."""
        if self._options is None:
            self._options = self._count_options()
        return self._options

    def _count_options(self) -> SearchOptions:
        texts: dict[str, set[str]] = {}
        occurrences: Counter[str] = Counter()
        datatypes: dict[str, set[str]] = {"metaschema": set(), "payload": set()}
        placed: dict[str, dict[str, set[str]]] = {}
        long_counts: Counter[tuple[str, str]] = Counter()
        for table in self.tables:
            long_counts.update({(address, name): count for address, name, count in table.count_long_names()})
            for key, text, count in table.count_key_texts():
                if key not in self.declared_keys:
                    texts.setdefault(key, set()).update([] if text is None else [text])
                    occurrences[key] += count
            for key, address, text in table.count_place_texts():
                placed.setdefault(key, {}).setdefault(address, set()).update([] if text is None else [text])
            for vocabulary, found in table.list_datatypes().items():
                datatypes[vocabulary].update(found)
        order = sorted(texts, key=lambda key: (-occurrences[key], key))
        return SearchOptions(
            declared={name: dict(self.count_values(name)) for name in sorted(self.declared_keys)},
            keys={key: len(texts[key]) for key in order},
            datatypes={vocabulary: tuple(sorted(found)) for vocabulary, found in datatypes.items()},
            places={
                key: {
                    address: len(found) for address, found in sorted(held.items(), key=lambda it: (-len(it[1]), it[0]))
                }
                for key, held in sorted(placed.items())
                if len(held) > 1
            },
            long_names=list_long_names(long_counts),
        )
