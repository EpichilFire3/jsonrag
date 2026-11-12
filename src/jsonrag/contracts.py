"""Data contracts: frozen pydantic models, each versioned on its own.

Every serialised object carries the schema_version of its own contract, so a change to one contract
never invalidates another contract's artifacts. The JSON Schema of every contract is committed under
schemas/; scripts/export_schemas.py rewrites it and find_stale_schemas reports drift.

Frozen at 1.0.0 (the three protocols in protocols.py and every data contract): a breaking change to
one (a field removed, renamed, retyped or made required, or a meaning changed) needs a major version
bump of that contract, the schema re-exported, and a note in the commit that makes it. An additive
change with a default is a minor bump. The provisional contracts (provisional.py) carry no version
until the P1 verdict freezes them.
"""
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    PrivateAttr,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from jsonrag import pointers

Pointer = Annotated[str, StringConstraints(pattern=r"^(/([^/~]|~[01])*)*$")]
NodeId = Annotated[str, StringConstraints(pattern=r"^[^#]+#(/([^/~]|~[01])*)*$")]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
# Empty containers are leaves: `security: []` turns authentication off, so dropping it would lose meaning.
Leaf = str | int | float | bool | None | tuple[()] | Annotated[dict[str, str], Field(max_length=0)]
LeafClass = Literal["F", "T", "V", "R"]
CycleFlag = Literal["required_only", "array", "polymorphic"]
InputMode = Literal["document", "query"]


class Frozen(BaseModel):
    # Serialisation writes every field, defaults included, so the exported schema requires them all.
    model_config = ConfigDict(
        frozen=True, extra="forbid", json_schema_serialization_defaults_required=True
    )


class Contract(Frozen):
    """A versioned data contract. Each subclass declares its version as the schema_version default."""

    schema_version: str

    @model_validator(mode="before")
    @classmethod
    def _refuse_other_versions(cls, data: object, info: ValidationInfo) -> object:
        if not isinstance(data, dict):
            return data
        found = data.get("schema_version")
        if found is None and info.mode == "python":
            return data
        expected: str = cls.model_fields["schema_version"].default
        major = expected.split(".")[0]
        if found != expected and (major == "0" or str(found).split(".")[0] != major):
            raise PydanticCustomError(
                "schema_version",
                "{contract} artifact at schema_version {found} refused: this code reads {expected}",
                {"contract": cls.__name__, "found": str(found), "expected": expected},
            )
        return data


class Diagnostic(Contract):
    """A defect found while ingesting a document."""

    schema_version: str = "1.0.0"
    code: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")]
    severity: Literal["error", "warning", "info"]
    document: str
    pointer: Pointer
    message: str


class Edge(Contract):
    """A typed relation leaving a unit: structural, a resolved $ref, or a name-based link."""

    schema_version: str = "1.0.0"
    type: Literal["parent", "child", "ref", "name"]
    source: NodeId
    path: Pointer | None = Field(
        default=None, description="Where the reference sits, relative to the source unit's root."
    )
    reference: str | None = Field(
        default=None, description="The reference as written: a $ref value or a variable name."
    )
    target: NodeId | None = Field(description="Null when the reference is unresolved.")
    cycle: tuple[CycleFlag, ...] | None = Field(
        default=None,
        description="Null when the edge is in no cycle; otherwise how the cycle can terminate.",
    )


class InheritedValue(Frozen):
    """A value that applies to a unit but lies outside its subtree, keyed by its source unit."""

    source: NodeId
    path: Pointer = Field(description="Relative to the source unit's root.")
    leaf_class: LeafClass
    value: Leaf


class Position(Frozen):
    line: int = Field(ge=1)
    column: int = Field(ge=1)


class UnitRecord(Contract):
    """One unit. Its values are keyed by path relative to the unit root; its references are edges."""

    schema_version: str = "1.0.0"
    id: NodeId
    type: str
    display_name: str
    version: str = Field(description="The family version the document declares.")
    parent: NodeId | None
    children: tuple[NodeId, ...] = ()
    filterable: dict[Pointer, Leaf] = {}
    text: dict[Pointer, str] = {}
    other: dict[Pointer, Leaf] = {}
    inherited: tuple[InheritedValue, ...] = ()
    edges: tuple[Edge, ...] = ()
    size: int = Field(ge=0, description="Tokens in o200k_base.")
    position: Position | None = Field(
        description="Of the unit root; null for JSON, whose parser records none."
    )


class _Attached:
    """A unit graph's parsed source and the sha256 it was attached under. Any two compare equal, so the
    source stays out of a graph's equality, which is a comparison of its serialised fields."""

    __slots__ = ("document", "sha256")

    def __init__(self, sha256: str | None = None, document: JsonValue = None) -> None:
        self.sha256 = sha256
        self.document = document

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Attached)


class UnitGraph(Contract):
    """Everything an adapter emits for one document."""

    schema_version: str = "1.0.0"
    document: str
    sha256: Sha256 = Field(description="Of the source document's bytes.")
    units: tuple[UnitRecord, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()
    _source: _Attached = PrivateAttr(default_factory=_Attached)

    def attach(self, document: JsonValue, sha256: str) -> None:
        """Attach the parsed source document. Refused, naming both digests, when its sha256 is not the
        one this graph records: the units would point into a document they were not built from."""
        if sha256 != self.sha256:
            raise ValueError(f"{self.document}: source sha256 {sha256} differs from the graph's {self.sha256}")
        self._source = _Attached(sha256, document)

    def resolve(self, pointer: str) -> JsonValue:
        """The node of the attached source document at an RFC 6901 pointer, such as a unit's subtree."""
        # model_copy carries private attributes, so a copy with another sha256 still holds this source.
        if self._source.sha256 != self.sha256:
            raise ValueError(f"{self.document}: no source attached at sha256 {self.sha256}; reattach it")
        return pointers.resolve(self._source.document, pointer)


class Segment(Contract):
    """What a partition strategy emits: one or more units, or one leaf of a unit."""

    schema_version: str = "1.0.0"
    units: tuple[NodeId, ...] = Field(min_length=1)
    leaf: Pointer | None = Field(None, description="Relative to the root of the segment's one unit.")

    @model_validator(mode="after")
    def _check_leaf_unit(self) -> Self:
        if self.leaf is not None and len(self.units) != 1:
            raise ValueError("a leaf segment holds exactly one unit")
        return self


class Hit(Contract):
    """What the scorer reads. Segments project to hits; baseline chunkers emit them directly."""

    schema_version: str = "1.0.0"
    document: str
    pointers: tuple[Pointer, ...] = Field(description="The minimal set the content covers.")
    text: str

    # Sorted rather than a frozenset: a set of strings serialises in hash-seed order, so two runs
    # would write the same hit differently.
    @field_validator("pointers")
    @classmethod
    def _sort_pointers(cls, pointers: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(sorted(set(pointers)))


class EmbeddingCacheEntry(Contract):
    """One line of a cache manifest: the content address of a vector and its row in a shard."""

    schema_version: str = "1.0.0"
    model: str
    revision: str
    input_mode: InputMode
    sha256: Sha256 = Field(description="Of the exact input text.")
    shard: str
    row: int = Field(ge=0)


CONTRACTS: tuple[type[Contract], ...] = (
    Diagnostic,
    Edge,
    UnitRecord,
    UnitGraph,
    Segment,
    Hit,
    EmbeddingCacheEntry,
)
SCHEMAS = Path(__file__).with_name("schemas")


def _render_schema(contract: type[Contract]) -> str:
    return json.dumps(contract.model_json_schema(mode="serialization"), indent=2) + "\n"


def write_schemas(contracts: Iterable[type[Contract]], directory: Path) -> None:
    directory.mkdir(exist_ok=True)
    for contract in contracts:
        (directory / f"{contract.__name__}.json").write_text(_render_schema(contract))


def find_stale_schemas(contracts: Iterable[type[Contract]], directory: Path) -> list[str]:
    """Names of the contracts whose committed schema is missing or disagrees with the code."""
    stale = []
    for contract in contracts:
        path = directory / f"{contract.__name__}.json"
        if not path.exists() or path.read_text() != _render_schema(contract):
            stale.append(contract.__name__)
    return stale
