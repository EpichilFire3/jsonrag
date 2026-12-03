"""What a refusal carries: the failures of a document, each with the one fix the product could apply, and the fix a
caller approves.

The kinds of fix are a fixed list written here. A fix never invents a value: it omits one.
"""

from typing import Literal

from pydantic import Field, JsonValue, model_validator

from jsonrag.contracts import Frozen, Pointer

OMIT_KEY: Literal["omit-key"] = "omit-key"
OMIT_ITEM: Literal["omit-item"] = "omit-item"
FixKind = Literal["omit-key", "omit-item"]

MAX_POINTERS = 20


class Fix(Frozen):
    """One value at one place in one named document, to be omitted. It covers every occurrence of that value there."""

    kind: FixKind = Field(description="What the fix omits: a key, or a list item.")
    document: str
    place: str = Field(
        description="Where the metaschema declares the value: `<owner>.<key>`, or `$.<key>` from the root."
    )
    key: str | None = Field(default=None, description="The key omitted, for omit-key.")
    value: JsonValue = Field(description="The value as written.")
    description: str = ""

    @model_validator(mode="before")
    @classmethod
    def _describe(cls, data: object) -> object:
        if not isinstance(data, dict) or data.get("description"):
            return data
        text = f"omit the optional key `{data.get('key')}`" if data.get("kind") == OMIT_KEY else "omit the list item"
        return {**data, "description": text}


class FixRefused(ValueError):
    """A fix that matches nothing, is not of the product's list, names another document or comes with strict=True."""

    def __init__(self, fix: object, reason: str) -> None:
        named = f"{fix.description} ({fix.place} in {fix.document})" if isinstance(fix, Fix) else repr(fix)
        super().__init__(f"the fix {named} {reason}")


class Failure(Frozen):
    """The occurrences of one failure at one place with one value and message, in one document."""

    document: str
    place: str
    count: int = Field(ge=1)
    pointers: tuple[Pointer, ...] = Field(max_length=MAX_POINTERS, description="The first occurrences.")
    value: JsonValue = Field(description="The value as written.")
    keywords: tuple[str, ...] = Field(
        description="The metaschema keywords that fail, such as enum or required: several where the alternatives of a "
        "oneOf or anyOf fail by different keywords."
    )
    allowed: JsonValue = Field(description="What the keyword allows, null when it allows no listable value.")
    message: str
    fix: Fix | None = Field(description="Null when no fix removes this failure and adds none.")
