"""The arguments of direct search: one typed form for the keyword arguments of `Retriever.search` and for the
dictionary a tool call carries, and the JSON Schema the dictionary is checked against.

The schema is exported from the model, so the two cannot drift. A call that cannot be honoured raises SearchRefused,
which names the argument.
"""

from collections.abc import Mapping, Sequence
from typing import Annotated, Literal, Self

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from pydantic import (
    Field,
    JsonValue,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)

from jsonrag.contracts import Frozen
from jsonrag.moments import UNITS, Unit

Scalar = StrictBool | StrictInt | StrictFloat | StrictStr
Bound = StrictInt | StrictFloat | StrictStr
Scope = Literal["keys", "values", "both"]
Sort = Literal["relevance", "document", "name"]
SORTS: tuple[Sort, ...] = ("relevance", "document", "name")


class SearchRefused(ValueError):
    """The search names something it cannot honour; the message names the argument and what search options allow."""


class Range(Frozen):
    min: Bound | None = Field(default=None, description="Inclusive lower bound.")
    max: Bound | None = Field(default=None, description="Inclusive upper bound.")

    @model_validator(mode="after")
    def _check_bounds(self) -> Self:
        bounds = [bound for bound in (self.min, self.max) if bound is not None]
        if not bounds:
            raise ValueError("a range needs at least one bound")
        if len({isinstance(bound, str) for bound in bounds}) > 1:
            raise ValueError("two bounds must be two numbers or two strings")
        return self


class Filter(Frozen):
    """One condition. A range over a datetime place takes ISO 8601 bounds. A key alone, or with `exists`, meets every node with that key (an object or array too); a value
    operator tests the values of the key; a datatype, with or without a key, tests the node's datatype in either
    vocabulary."""

    key: str | None = Field(
        default=None,
        description="A key of search options, a place of one written <owner>.<key>, or a long name of a place.",
    )
    equals: Scalar | None = None
    in_: list[Scalar] | None = Field(default=None, alias="in", min_length=1)
    range: Range | None = None
    prefix: StrictStr | None = None
    exists: Literal[True] | None = None
    datatype: str | None = Field(default=None, description="A datatype of search options.")

    @model_validator(mode="after")
    def _check_shape(self) -> Self:
        operators = [
            name
            for name in ("equals", "in_", "range", "prefix", "exists", "datatype")
            if getattr(self, name) is not None
        ]
        if self.key is None and self.datatype is None:
            raise ValueError("a filter needs a key or a datatype")
        if len(operators) > 1:
            raise ValueError("a filter takes one of equals, in, range, prefix, exists or datatype")
        return self


class Selection(Frozen):
    """The arguments that select units, which search and aggregate share."""

    keyword: str | None = Field(default=None, description="Words matched in identifier-split keys or values.")
    scope: Scope = "both"
    jsonpath: str | None = Field(default=None, description="An RFC 9535 JSONPath over the document.")
    filters: list[Filter] = Field(default=[])
    links_to: str | None = Field(
        default=None,
        description="An RFC 6901 pointer: only the units that link to the unit it is in or names. Links are declared by the mapping.",
    )
    linked_from: str | None = Field(
        default=None, description="An RFC 6901 pointer: only the units that the unit it is in or names links to."
    )
    within: str | None = Field(default=None, description="An RFC 6901 pointer the search is restricted to.")


class SearchArguments(Selection):
    """What search takes, each argument optional, though a search needs a keyword, a JSONPath, a filter or a link."""

    sort: Sort | None = Field(default=None, description="Relevance with a keyword, else document order.")
    limit: Annotated[int, Field(ge=1)] = 10

    @model_validator(mode="after")
    def _check_search(self) -> Self:
        if (
            self.keyword is None
            and self.jsonpath is None
            and not self.filters
            and self.links_to is None
            and self.linked_from is None
        ):
            raise ValueError("a search needs a keyword, a jsonpath, a filter or a link")
        if self.sort == "relevance" and self.keyword is None:
            raise ValueError("sort relevance needs a keyword")
        return self


class AggregateArguments(Selection):
    """What aggregate takes: the arguments that select units, then what to read of them. With none of keyword, JSONPath,
    filters or links, the units are every one of the primary types, inside `within` when it is given."""

    value: str | None = Field(
        default=None,
        description="A key of search options, a place of one written <owner>.<key>, or a long name: the values to summarise.",
    )
    group: str | None = Field(
        default=None,
        description="A key of search options, a place of one written <owner>.<key>, or a long name: the values to group the units by.",
    )
    group_by: Unit | None = Field(
        default=None,
        description=f"With a group that is a datetime place: group by the date as written, by {', '.join(UNITS)}.",
    )
    percentiles: list[Annotated[StrictInt | StrictFloat, Field(ge=0, le=100)]] = Field(
        default=[], description="Nearest-rank percentiles of the values, from 0 (the minimum) to 100 (the maximum)."
    )

    @model_validator(mode="after")
    def _check_percentiles(self) -> Self:
        if self.percentiles and self.value is None:
            raise ValueError("percentiles need a value")
        if self.group_by and self.group is None:
            raise ValueError("group_by needs a group")
        return self


SEARCH_SCHEMA: dict[str, JsonValue] = SearchArguments.model_json_schema(by_alias=True)
AGGREGATE_SCHEMA: dict[str, JsonValue] = AggregateArguments.model_json_schema(by_alias=True)
_VALIDATOR = Draft202012Validator(SEARCH_SCHEMA)
_AGGREGATE_VALIDATOR = Draft202012Validator(AGGREGATE_SCHEMA)


def _name(location: tuple[str | int, ...]) -> str:
    return "".join(f"[{part}]" if isinstance(part, int) else f".{part}" for part in location).lstrip(".") or "arguments"


def _parse[Arguments: Selection](
    raw: Mapping[str, JsonValue], validator: Draft202012Validator, model: type[Arguments]
) -> Arguments:
    if (error := best_match(validator.iter_errors(dict(raw)))) is not None:
        raise SearchRefused(f"{_name(tuple(error.absolute_path))}: {error.message}")
    try:
        return model.model_validate(raw)
    except ValidationError as failure:
        first = failure.errors()[0]
        raise SearchRefused(f"{_name(tuple(first['loc']))}: {first['msg']}") from failure


def parse_arguments(raw: Mapping[str, JsonValue]) -> SearchArguments:
    """The typed arguments of a dictionary. The JSON Schema is checked first, so the error names the failing path as a
    caller of the tool sees it; the model then checks what a schema cannot say."""
    return _parse(raw, _VALIDATOR, SearchArguments)


def parse_aggregate_arguments(raw: Mapping[str, JsonValue]) -> AggregateArguments:
    """The typed arguments of an aggregate call, checked as `parse_arguments` checks a search's."""
    return _parse(raw, _AGGREGATE_VALIDATOR, AggregateArguments)


def read_arguments(
    keyword: str | None,
    scope: str,
    jsonpath: str | None,
    filters: Sequence[Mapping[str, JsonValue]],
    links_to: str | None,
    linked_from: str | None,
    within: str | None,
    sort: str | None,
    limit: int,
) -> SearchArguments:
    """The keyword arguments of a call as the typed arguments, by the path a dictionary takes."""
    given = {
        "keyword": keyword,
        "scope": scope,
        "jsonpath": jsonpath,
        "links_to": links_to,
        "linked_from": linked_from,
        "within": within,
        "sort": sort,
        "limit": limit,
    }
    return parse_arguments(
        {**{name: value for name, value in given.items() if value is not None}, "filters": list(filters)}
    )


def read_aggregate_arguments(
    keyword: str | None,
    scope: str,
    jsonpath: str | None,
    filters: Sequence[Mapping[str, JsonValue]],
    links_to: str | None,
    linked_from: str | None,
    within: str | None,
    value: str | None,
    group: str | None,
    percentiles: Sequence[int | float],
    group_by: str | None = None,
) -> AggregateArguments:
    """The keyword arguments of an aggregate call as the typed arguments."""
    given = {
        "keyword": keyword,
        "scope": scope,
        "jsonpath": jsonpath,
        "links_to": links_to,
        "linked_from": linked_from,
        "within": within,
        "value": value,
        "group": group,
        "group_by": group_by,
    }
    return parse_aggregate_arguments(
        {
            **{name: item for name, item in given.items() if item is not None},
            "filters": list(filters),
            "percentiles": list(percentiles),
        }
    )
