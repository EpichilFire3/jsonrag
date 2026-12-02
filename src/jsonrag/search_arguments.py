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
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)

Scalar = StrictBool | StrictInt | StrictFloat | StrictStr
Bound = StrictInt | StrictFloat | StrictStr
Scope = Literal["keys", "values", "both"]
Sort = Literal["relevance", "document", "name"]
SORTS: tuple[Sort, ...] = ("relevance", "document", "name")


class SearchRefused(ValueError):
    """The search names something it cannot honour; the message names the argument and what search options allow."""


class _Argument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Range(_Argument):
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


class Filter(_Argument):
    """One condition. A key alone, or with `exists`, meets every node with that key (an object or array too); a value
    operator tests the values of the key; a datatype, with or without a key, tests the node's datatype in either
    vocabulary."""

    key: str | None = Field(default=None, description="A key of search options.")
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


class SearchArguments(_Argument):
    """What search takes, each argument optional, though a search needs a keyword, a JSONPath or a filter."""

    keyword: str | None = Field(default=None, description="Words matched in identifier-split keys or values.")
    scope: Scope = "both"
    jsonpath: str | None = Field(default=None, description="An RFC 9535 JSONPath over the document.")
    filters: list[Filter] = []
    within: str | None = Field(default=None, description="An RFC 6901 pointer the search is restricted to.")
    sort: Sort | None = Field(default=None, description="Relevance with a keyword, else document order.")
    limit: Annotated[int, Field(ge=1)] = 10

    @model_validator(mode="after")
    def _check_search(self) -> Self:
        if self.keyword is None and self.jsonpath is None and not self.filters:
            raise ValueError("a search needs a keyword, a jsonpath or a filter")
        if self.sort == "relevance" and self.keyword is None:
            raise ValueError("sort relevance needs a keyword")
        return self


SEARCH_SCHEMA: dict[str, JsonValue] = SearchArguments.model_json_schema(by_alias=True)
_VALIDATOR = Draft202012Validator(SEARCH_SCHEMA)


def _name(location: tuple[str | int, ...]) -> str:
    return "".join(f"[{part}]" if isinstance(part, int) else f".{part}" for part in location).lstrip(".") or "arguments"


def parse_arguments(raw: Mapping[str, JsonValue]) -> SearchArguments:
    """The typed arguments of a dictionary. The JSON Schema is checked first, so the error names the failing path as a
    caller of the tool sees it; the model then checks what a schema cannot say."""
    if (error := best_match(_VALIDATOR.iter_errors(dict(raw)))) is not None:
        raise SearchRefused(f"{_name(tuple(error.absolute_path))}: {error.message}")
    try:
        return SearchArguments.model_validate(raw)
    except ValidationError as failure:
        first = failure.errors()[0]
        raise SearchRefused(f"{_name(tuple(first['loc']))}: {first['msg']}") from failure


def read_arguments(
    keyword: str | None,
    scope: str,
    jsonpath: str | None,
    filters: Sequence[Mapping[str, JsonValue]],
    within: str | None,
    sort: str | None,
    limit: int,
) -> SearchArguments:
    """The keyword arguments of a call as the typed arguments, by the path a dictionary takes."""
    given = {"keyword": keyword, "scope": scope, "jsonpath": jsonpath, "within": within, "sort": sort, "limit": limit}
    return parse_arguments(
        {**{name: value for name, value in given.items() if value is not None}, "filters": list(filters)}
    )
