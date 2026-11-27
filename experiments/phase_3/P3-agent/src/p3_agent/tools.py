"""The agent's tools (P3-agent spec, requirement 9 and failure 56) over a backend that holds the index and the renders.
Every refusal is an error message naming the problem, handed back to the model as the tool's answer."""

from collections.abc import Sequence
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from jsonrag.contracts import Frozen
from jsonrag_eval.clients import ToolSpec
from jsonrag_eval.pinned import ToolCall

LINES = 10


class ToolError(Exception):
    """A tool call the backend cannot answer: an unknown operation id or a pointer that does not resolve."""


class OperationLine(Frozen):
    id: str
    method: str
    path: str
    summary: str


class ToolBackend(Protocol):
    """What the tools need of one specification's index. Each method raises ToolError for what it cannot find."""

    def find(self, query: str, method: str | None, tag: str | None) -> Sequence[OperationLine]:
        """Operations ranked by the retrieval core, narrowed by the optional method and tag."""
        ...

    def search(self, query: str) -> Sequence[OperationLine]:
        """Operations ranked by bm25-ident over their text."""
        ...

    def render(self, operation_id: str) -> str:
        """The operation's default render under the per-result budget."""
        ...

    def render_pointers(self, operation_id: str) -> str:
        """The operation's pointers render, which opens nothing."""
        ...

    def expand(self, pointer: str) -> str:
        """One component rendered under the per-result budget."""
        ...

    def retrieve(self, query: str) -> str:
        """The budgeted list that implicit injects, for a free-text query."""
        ...


class _Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FindArguments(_Arguments):
    query: str = Field(description="What the operation does, in words.")
    method: str | None = Field(default=None, description="Only operations with this HTTP method.")
    tag: str | None = Field(default=None, description="Only operations with this tag.")


class GetArguments(_Arguments):
    id: str = Field(description="An operation id from a list of operations.")


class ExpandArguments(_Arguments):
    pointer: str = Field(description="A JSON pointer to a component, as written in a reference.")


class SearchArguments(_Arguments):
    query: str = Field(description="Words to search for.")


class RetrieveArguments(_Arguments):
    query: str = Field(description="What the operation does, in words.")


TOOLS: dict[str, tuple[type[_Arguments], str]] = {
    "find_operations": (FindArguments, "Find the operations that match a description, best first."),
    "get_operation": (GetArguments, "Read one operation."),
    "expand_ref": (ExpandArguments, "Read one component that an operation refers to."),
    "search_text": (SearchArguments, "Find the operations whose text contains the given words."),
    "retrieve": (RetrieveArguments, "Find the operations that match a description, with their text."),
}


def describe_tool(name: str) -> ToolSpec:
    arguments, description = TOOLS[name]
    schema = arguments.model_json_schema()
    schema.pop("title")
    for field in schema["properties"].values():
        field.pop("title")
    return ToolSpec(name=name, description=description, parameters=schema)


def _format(lines: Sequence[OperationLine]) -> str:
    if not lines:
        return "No operations found."
    return "\n".join(f"{line.id} {line.method} {line.path} {line.summary}" for line in lines[:LINES])


def _run(arguments: _Arguments, backend: ToolBackend, is_pointers: bool) -> str:
    match arguments:
        case FindArguments(query=query, method=method, tag=tag):
            return _format(backend.find(query, method, tag))
        case GetArguments(id=operation_id):
            return backend.render_pointers(operation_id) if is_pointers else backend.render(operation_id)
        case ExpandArguments(pointer=pointer):
            return backend.expand(pointer)
        case SearchArguments(query=query):
            return _format(backend.search(query))
        case RetrieveArguments(query=query):
            return backend.retrieve(query)
    raise AssertionError(f"no tool runs {arguments!r}")


def answer_call(
    call: ToolCall, tools: Sequence[str], backend: ToolBackend, *, is_pointers: bool = False
) -> tuple[str, bool]:
    """The text that goes back to the model for one call, and whether it is an error. A call to a tool the cell lacks
    is an error like any other."""
    if call.name not in tools:
        return f"Error: there is no tool named {call.name}.", True
    arguments_model, _ = TOOLS[call.name]
    try:
        arguments = arguments_model.model_validate_json(call.arguments)
    except ValidationError as invalid:
        problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in invalid.errors())
        return f"Error: the arguments of {call.name} are not valid: {problems}", True
    try:
        return _run(arguments, backend, is_pointers), False
    except ToolError as missing:
        return f"Error: {missing}", True
