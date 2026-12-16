"""The mapping, the declarative part of an adapter, and the adapter manifest codegen reads.

Both are JSON files a person writes, and both are data contracts: their JSON Schemas are committed under
schemas/ and exported by scripts/export_schemas.py. Both are at version 0.x, so a change to either may break a
file written for an earlier version; the version of each is its schema_version.
"""

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from keyword import iskeyword
from pathlib import Path
from typing import Annotated, Literal, Self

from jsonpath_rfc9535 import JSONPathEnvironment, JSONPathError, JSONPathNode, JSONPathRecursionError
from pydantic import AfterValidator, ConfigDict, Field, StrictBool, StrictInt, StringConstraints, model_validator
from pydantic.config import JsonDict

from jsonrag.contracts import Contract, Frozen

# The library counts every expression of a path against this limit, three for a comparison with a literal, so 300 takes
# a filter of 99 such conditions. Its default of 30 takes 9. The time of a filter grows with its conditions.
EXPRESSION_LIMIT = 300


class _Environment(JSONPathEnvironment):
    """The library's limit on a descent is an error of its own, and the code that refuses a document nested too deep
    (a path over it, and the walks) catches the RecursionError of Python, which the limit was a kind of."""

    def finditer(self, expr: str, data: object) -> Iterable[JSONPathNode]:
        try:
            yield from super().finditer(expr, data)
        except JSONPathRecursionError as error:
            raise RecursionError(*error.args) from error

    def findall(self, expr: str, data: object) -> list[object]:
        try:
            return super().findall(expr, data)
        except JSONPathRecursionError as error:
            raise RecursionError(*error.args) from error


JSONPATH = _Environment(max_expression_depth=EXPRESSION_LIMIT)


def _check_jsonpath(path: str) -> str:
    try:
        JSONPATH.compile(path)
    except JSONPathError as error:
        raise ValueError(f"{path!r} is not an RFC 9535 JSONPath: {error.args[0]}") from error
    return path


def _check_pattern(pattern: str) -> str:
    try:
        re.compile(pattern)
    except re.error as error:
        raise ValueError(f"{pattern!r} is not a regular expression: {error}") from error
    return pattern


def _check_class_name(name: str) -> str:
    if iskeyword(name):
        raise ValueError(f"{name} is a Python keyword")
    return name


JsonPath = Annotated[str, Field(min_length=1), AfterValidator(_check_jsonpath)]
ToolName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class _Written(Frozen):
    """Written by hand, so its schema lets a field with a default be left out."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=False)


def _require_version(schema: JsonDict) -> None:
    """A file must state its schema_version, which has a default only for values built in Python."""
    required = schema["required"]
    assert isinstance(required, list)
    required.insert(0, "schema_version")


_FILE = ConfigDict(json_schema_serialization_defaults_required=False, json_schema_extra=_require_version)


class DisplayNamePart(_Written):
    kind: Literal["display_name"]
    tokens: StrictInt | None = Field(
        default=None, ge=1, description="Cuts the name to this many o200k_base tokens; null keeps all of it."
    )


class TokenPart(_Written):
    """A key of the unit's own location, such as the path or the method an operation sits under."""

    kind: Literal["token"]
    token: StrictInt = Field(description="Position in the unit's JSON Pointer; negative counts from the end.")
    is_upper: StrictBool = False
    prefix: str = ""


class PointerPart(_Written):
    """The unit's whole JSON Pointer, of any depth."""

    kind: Literal["pointer"]
    prefix: str = ""


class ValuesPart(_Written):
    """Every value a JSONPath selects in the reference-transparent view, joined by a comma and a space."""

    kind: Literal["values"]
    path: JsonPath
    root: Literal["unit", "document"] = Field(default="unit", description="What $ is.")
    prefix: str = ""
    words: StrictInt | None = Field(
        default=None,
        ge=1,
        description="Keeps the first words of the text a path finds; null keeps all of it. Only a line part reads "
        "it; in a tool filter value it has no effect.",
    )
    tokens: StrictInt | None = Field(
        default=None,
        ge=1,
        description="Cuts the part, its prefix included, to this many o200k_base tokens; null keeps all of it. Only a "
        "line part reads it; in a tool filter value it has no effect.",
    )
    hops: Literal[1, 2] = Field(
        default=1,
        description="The references followed before the path runs: one or two. Only a view recipe reads it; in a "
        "display name, a tool filter value, a render header or a stub line it has no effect.",
    )


class JsonPart(_Written):
    """The unit as minified JSON, its inherited context copied in and its references left as written."""

    kind: Literal["json"]
    omit: tuple[JsonPath, ...] = ()
    omit_keys: tuple[str, ...] = Field(default=(), description="Keys left out at any depth.")
    keep_under: tuple[str, ...] = Field(
        default=(), description="Keys whose children are never left out by omit_keys, because they are names."
    )


NamePart = Annotated[TokenPart | PointerPart | ValuesPart, Field(discriminator="kind")]
LinePart = Annotated[DisplayNamePart | TokenPart | PointerPart | ValuesPart, Field(discriminator="kind")]
ViewPart = Annotated[DisplayNamePart | TokenPart | PointerPart | ValuesPart | JsonPart, Field(discriminator="kind")]
# The parts of a line are joined by a space. A part with no value is left out with its prefix.
Name = Annotated[tuple[NamePart, ...], Field(min_length=1)]
Line = Annotated[tuple[LinePart, ...], Field(min_length=1)]
View = Annotated[tuple[ViewPart, ...], Field(min_length=1)]  # one part per line


class UnitType(_Written):
    path: JsonPath | None = Field(
        default=None,
        description="Selects the units of this type in the document as written. Null for the type of the fields of "
        "a component schema (component_schemas.field_units), which the field rule selects and names.",
    )
    display_name: Name | None = None

    @model_validator(mode="after")
    def _check_selector(self) -> Self:
        if (self.path is None) != (self.display_name is None):
            raise ValueError("a unit type states a path and a display_name together, or neither")
        return self


class InheritedContext(_Written):
    """What a unit takes from an enclosing unit. In `merge` mode, the items of a list that the ancestor declares,
    copied ahead of the unit's own. In `nearest` mode, the value of `key`, which a unit with no value of its own takes
    from its nearest ancestor that has one: an enclosing unit, or an enclosing object that `ancestor_path` selects."""

    unit_type: str
    ancestor: str | None = Field(
        default=None,
        description="The enclosing unit's type. Required in merge mode; in nearest mode, null lets an ancestor of any type give the value.",
    )
    ancestor_path: JsonPath | None = Field(
        default=None,
        description="Nearest mode, instead of `ancestor`: selects the enclosing objects, units or not, that may give the "
        "value. The nearest one that holds `key` gives it.",
    )
    key: str = Field(description="The ancestor's key, which in merge mode is the unit's key as well.")
    identity: tuple[str, ...] = Field(
        default=(),
        description="Merge mode: an ancestor's item is not copied when an own item has the same values at these keys.",
    )
    mode: Literal["merge", "nearest"] = "merge"
    unit_path: tuple[str, ...] = Field(
        default=(),
        description="Nearest mode: the member names from the unit's root to its own value, when that is not `key`.",
    )

    @model_validator(mode="after")
    def _check_mode(self) -> Self:
        rule = f"the rule for {self.unit_type} {self.key}"
        if self.mode == "merge" and (self.ancestor is None or self.unit_path or self.ancestor_path):
            raise ValueError(f"{rule}: merge mode needs an ancestor and takes no unit_path or ancestor_path")
        if self.ancestor_path and self.ancestor is not None:
            raise ValueError(f"{rule}: takes an ancestor or an ancestor_path, not both")
        if self.mode == "nearest" and self.identity:
            raise ValueError(f"{rule}: nearest mode takes no identity")
        return self


class IdProperty(_Written):
    """The unit is named by the values a JSONPath selects in it."""

    kind: Literal["id"]
    path: JsonPath = Field(description="Its $ is the unit.")


class MapKey(_Written):
    """The unit is named by the key it sits under in a name map."""

    kind: Literal["key"]


class ListPosition(_Written):
    """The unit is named by its position in the list it sits in, from 0."""

    kind: Literal["position"]


Naming = Annotated[IdProperty | MapKey | ListPosition, Field(discriminator="kind")]


class UnitName(_Written):
    """The values of a node that each name a unit of one type."""

    values: JsonPath = Field(description="Selects the values in the node that holds the link; its $ is that node.")
    unit_type: str
    by: Naming
    prefix: str = Field(
        default="", description="Cut from the front of a value first; a value without it names no unit."
    )
    scope_depth: StrictInt = Field(
        default=0,
        ge=0,
        description="The unit is looked for only under the first this many tokens of the holder's pointer; 0 is the whole document.",
    )


class Link(_Written):
    """A relation between units that is not a `$ref`. Each value of the target that names a unit is an edge from the
    linking unit, which is looked up in the link's own document."""

    path: JsonPath = Field(description="Selects the nodes that hold the link.")
    source: UnitName | None = Field(
        default=None, description="Names the linking unit by a value of the holder; null is the unit around the holder."
    )
    target: UnitName


class ValuesField(_Written):
    """The values a JSONPath selects in the document."""

    kind: Literal["values"]
    label: str
    path: JsonPath


class ConcatenatedField(_Written):
    """One value: the first match of each path, run together. Empty when the first path has none."""

    kind: Literal["concatenated"]
    label: str
    paths: tuple[JsonPath, ...] = Field(min_length=1)


class EntriesField(_Written):
    """The entries of a name map, each with a detail in parentheses."""

    kind: Literal["entries"]
    label: str
    path: JsonPath
    detail: JsonPath = Field(description="Its $ is the entry.")


class CountField(_Written):
    """The number of units of a type."""

    kind: Literal["count"]
    label: str
    unit_type: str


class TallyField(_Written):
    """The values a JSONPath selects in the units of a type, each with the number of units that have it, most first."""

    kind: Literal["tally"]
    label: str
    unit_type: str
    path: JsonPath


CardField = Annotated[
    ValuesField | ConcatenatedField | EntriesField | CountField | TallyField, Field(discriminator="kind")
]


class TrimStep(_Written):
    label: str = Field(description="Of the field whose items are dropped, last first.")
    keep: StrictInt = Field(ge=0, description="Items never dropped.")
    by: Literal["item", "all"] = Field(description="Drop one item at a time until the card fits, or all at once.")


class DocumentCard(_Written):
    fields: tuple[CardField, ...] = Field(min_length=1)
    trim: tuple[TrimStep, ...] = Field(
        default=(), description="Taken in order while the card is over its token limit; then its text is cut."
    )

    @model_validator(mode="after")
    def _check_trim_labels(self) -> Self:
        unknown = {step.label for step in self.trim} - {field.label for field in self.fields}
        if unknown:
            raise ValueError(f"trim names no field of the card: {', '.join(sorted(unknown))}")
        return self


class ComponentSchemas(_Written):
    paths: tuple[JsonPath, ...] = Field(min_length=1)
    dialect: str | None = Field(
        default=None, description="The $id they are validated against; null when the metaschema checks them itself."
    )
    field_units: str | None = Field(
        default=None,
        description="The unit type, which has no path, of the fields of these schemas: they are for a document whose "
        "component schemas nothing else uses. Null when a schema is reached through the units that use it.",
    )


class DocumentVersion(_Written):
    path: JsonPath = Field(description="Where a document states its version.")
    accepts: Annotated[str, AfterValidator(_check_pattern)] = Field(
        description="A regular expression the whole version matches when the bound metaschema accepts it."
    )


class Recognition(_Written):
    path: JsonPath = Field(description="Where a document states what kind of document it is.")
    pattern: Annotated[str, AfterValidator(_check_pattern)] = Field(
        description="A regular expression the whole value matches in a document of this mapping."
    )


class FilterArgument(_Written):
    description: str
    unit_type: str | None = Field(default=None, description="The primary unit type it filters; null for the first.")
    value: NamePart = Field(description="The value of a unit that the argument is compared with.")


class MeasuredTools(_Written):
    """What the measured tools are called for this metaschema, and the arguments they filter units by."""

    find: ToolName
    get: ToolName
    filters: dict[ToolName, FilterArgument]


class Mapping(Contract):
    """Everything an adapter knows about one metaschema that data can say."""

    model_config = _FILE

    schema_version: str = "0.1.0"
    unit_types: dict[str, UnitType] = Field(min_length=1)
    primary_unit_type: str
    further_primary_unit_types: tuple[str, ...] = Field(
        default=(), description="Primary unit types ranked together with the first, which keeps its place above."
    )
    views: dict[str, View] = Field(
        min_length=1,
        description="The texts a primary unit is ranked by. A field unit has the one view of the field rule instead.",
    )
    inherited_context: tuple[InheritedContext, ...] = ()
    links: tuple[Link, ...] = ()
    document_card: DocumentCard
    render_header: Line
    stub_line: Line
    name_map_keys: tuple[str, ...] = Field(description="Keys whose children are names, not schema keywords.")
    filter_keys: tuple[str, ...] = Field(description="Keys whose values are leaf class F. A boolean is always F.")
    text_keys: tuple[str, ...] = Field(description="Keys whose strings are leaf class T. Any other value is V.")
    datetime_places: tuple[str, ...] = Field(
        default=(),
        description=(
            "Places whose strings are ISO 8601 dates and times, each a place written <owner>.<key> or a long name. "
            "Remove a place that is not one."
        ),
    )
    component_schemas: ComponentSchemas | None = None
    version: DocumentVersion | None = Field(default=None, description="Null when no version is checked.")
    recognition: Recognition | None = Field(
        default=None, description="Null when every document is one of this mapping's; in a set the others are skipped."
    )
    tools: MeasuredTools

    @property
    def primary_unit_types(self) -> tuple[str, ...]:
        return (self.primary_unit_type, *self.further_primary_unit_types)

    @property
    def field_unit_type(self) -> str | None:
        return self.component_schemas.field_units if self.component_schemas else None

    def require_primary(self, asked: Sequence[str]) -> frozenset[str]:
        """The types asked for, when each is a primary unit type. Raises ValueError listing the primary types."""
        listing = f"the primary unit types are {', '.join(self.primary_unit_types)}"
        if not asked:
            raise ValueError(f"no unit type was asked for; {listing}")
        if unknown := [name for name in asked if name not in self.primary_unit_types]:
            raise ValueError(f"{', '.join(map(repr, unknown))} is not a primary unit type; {listing}")
        return frozenset(asked)

    @model_validator(mode="after")
    def _check_unit_types(self) -> Self:
        named = set(self.primary_unit_types)
        if self.field_unit_type:
            named.add(self.field_unit_type)
        for inherited in self.inherited_context:
            named |= {inherited.unit_type, *([inherited.ancestor] if inherited.ancestor else [])}
        for link in self.links:
            named |= {link.target.unit_type, *([link.source.unit_type] if link.source else [])}
        named |= {field.unit_type for field in self.document_card.fields if isinstance(field, CountField | TallyField)}
        if unknown := named - self.unit_types.keys():
            raise ValueError(f"not declared in unit_types: {', '.join(sorted(unknown))}")
        if repeated := [name for name, count in Counter(self.primary_unit_types).items() if count > 1]:
            raise ValueError(f"primary unit types named twice: {', '.join(repeated)}")
        pathless = {name for name, unit_type in self.unit_types.items() if unit_type.path is None}
        if pathless != ({self.field_unit_type} if self.field_unit_type else set()):
            raise ValueError("exactly the unit type component_schemas.field_units has no path, and only that one")
        if unknown := {a.unit_type for a in self.tools.filters.values() if a.unit_type} - set(self.primary_unit_types):
            raise ValueError(f"a filter names a unit type that is not primary: {', '.join(sorted(unknown))}")
        if "query" in self.tools.filters:
            raise ValueError("the filter argument query cannot share its name with the query argument of the find tool")
        if self.further_primary_unit_types and "type" in self.tools.filters:
            raise ValueError(
                "the filter argument type cannot share its name with the type argument of several primary types"
            )
        return self


class ManifestEntry(_Written):
    # Upper case first, so that a class never shadows a module the generated file imports.
    class_name: Annotated[
        str, StringConstraints(pattern=r"^[A-Z][A-Za-z0-9_]*$"), AfterValidator(_check_class_name)
    ] = Field(alias="class")
    metaschema: str = Field(
        min_length=1,
        description="The $id of a known metaschema (docs/ADAPTERS.md lists them), or a JSON file relative to the manifest.",
    )
    mapping: str = Field(min_length=1, description='A mapping file relative to the manifest, or "generate".')
    adapter: Annotated[str, StringConstraints(pattern=r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)*:[A-Za-z_]\w*$")] | None = Field(
        default=None, description="An Adapter subclass, as module:attribute."
    )


class AdapterManifest(Contract):
    """The retriever classes a project needs."""

    model_config = _FILE

    schema_version: str = "0.1.0"
    entries: tuple[ManifestEntry, ...]

    @model_validator(mode="after")
    def _check_class_names(self) -> Self:
        counts = Counter(entry.class_name for entry in self.entries)
        if repeated := [name for name, count in counts.items() if count > 1]:
            raise ValueError(f"more than one entry names the class {', '.join(repeated)}")
        return self


CONTRACTS = (Mapping, AdapterManifest)


def load_mapping(path: Path) -> Mapping:
    return Mapping.model_validate_json(path.read_bytes())
