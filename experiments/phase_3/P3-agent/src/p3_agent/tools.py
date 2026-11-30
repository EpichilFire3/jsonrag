"""The agent's tools (P3-agent spec, requirement 9 and failure 56) over one specification's operations: ranked by the
retrieval core and by bm25-ident, both P1's, and rendered by P2, all read-only, so what a tool returns is what P1 and
P2 measured. Every refusal is an error message naming the problem, handed back to the model as the tool's answer."""

from collections.abc import Callable, Sequence
from functools import cached_property
from typing import NamedTuple
from urllib.parse import unquote

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from jsonrag.contracts import UnitGraph, UnitRecord
from jsonrag_eval.clients import ToolSpec
from jsonrag_eval.pinned import ToolCall
from p1_retrieval.chunkers import count_o200k_tokens
from p1_retrieval.indexes import Embeddings
from p2_assembly.operation import LINE, _Passes, render_operation
from p2_assembly.serialisations import Serialisation, write
from p3_agent.lists import PER_RESULT, SERIALISATION, format_stub, render_default
from p3_agent.stage_3a import CORE, Retrieval

LINES = 10
NO_OPERATIONS = "No operations found."


class ToolAnswer(NamedTuple):
    text: str
    is_error: bool


class ToolError(Exception):
    """A tool call the index cannot answer: an unknown operation id or a pointer that does not resolve."""


class OperationIndex:
    """One specification as the tools read it. An operation's id is its JSON Pointer in the document, unique where an
    operationId may be missing or repeated, and the form expand_ref takes. Vectors come through the embedding cache,
    so a resumed task ranks as it did."""

    def __init__(self, graph: UnitGraph, vectors: Embeddings, serialisation: Serialisation = "unquoted") -> None:
        self.graph = graph
        self.serialisation = serialisation
        self._retrieval = Retrieval(CORE, vectors.embedder, vectors.cache, lambda _: graph)
        self._scope = self._retrieval.scope_of((graph.document,))
        units = {unit.id: unit for unit in graph.units}
        self._operations = [units[segment.units[0]] for segment in self._scope.segments]
        self._pointers = [unit.id.partition("#")[2] for unit in self._operations]
        self._by_pointer = dict(zip(self._pointers, self._operations, strict=True))

    def _is_admitted(self, unit: UnitRecord, method: str | None, tag: str | None) -> bool:
        if method and unit.display_name.partition(" ")[0].casefold() != method.casefold():
            return False
        if not tag:
            return True
        node = self.graph.resolve(unit.id.partition("#")[2])
        tags = node.get("tags") if isinstance(node, dict) else None
        return isinstance(tags, list) and any(isinstance(t, str) and t.casefold() == tag.casefold() for t in tags)

    def find(self, query: str, method: str | None, tag: str | None) -> list[str]:
        """Up to 10 operations ranked by the retrieval core, among those with the method and the tag when given."""
        candidates = [i for i, unit in enumerate(self._operations) if self._is_admitted(unit, method, tag)]
        ranked = self._retrieval.rank_text(self._scope, "dense", query, LINES, candidates) if candidates else []
        return [
            f"{self._pointers[hit.position]} {format_stub(self.graph, self._operations[hit.position].id)}"
            for hit in ranked
        ]

    def search(self, query: str) -> list[str]:
        """Up to 10 operations ranked by bm25-ident over the same operation texts. bm25 ranks every candidate, one
        that matches nothing last at score 0, and a lexical search does not list those."""
        ranked = self._retrieval.rank_text(self._scope, "bm25-ident", query, LINES, range(len(self._operations)))
        return [
            f"{self._pointers[hit.position]} {format_stub(self.graph, self._operations[hit.position].id)}"
            for hit in ranked
            if hit.score > 0
        ]

    def render(self, operation_id: str, is_pointers: bool = False) -> str:
        """The operation's default render: P2's budgeted-4k, whose deepest pass under 4k is the inline-stub render
        whenever that fits and which is the operation unexpanded when even that is over. With is_pointers, the
        pointers render. An operation with no text or over the line is its stub."""
        text, _ = self._render(operation_id, is_pointers)
        return text

    def is_flagged(self, operation_id: str, is_pointers: bool = False) -> bool:
        """Whether render() sends the operation unexpanded because it is over the per-result budget before any
        expansion (requirement 4): the one the row records as flagged."""
        return self._render(operation_id, is_pointers)[1]

    def _render(self, operation_id: str, is_pointers: bool) -> tuple[str, bool]:
        unit = self._by_pointer.get(operation_id.removeprefix("#"))
        if unit is None:
            raise ToolError(f"there is no operation with id {operation_id}")
        if is_pointers or self.serialisation != SERIALISATION:
            render = render_operation(self.graph, unit.id, "pointers" if is_pointers else "budgeted-4k")
            written = render[self.serialisation]
        else:
            written = render_default(self.graph, unit.id)
        if written.tokens is None or written.is_over_the_line:
            return format_stub(self.graph, unit.id), False
        return written.text, written.is_over_budget

    @cached_property
    def _components(self) -> frozenset[str]:
        """The pointers the document's references point at, which is what a $ref or an $omitted marker names."""
        found: set[str] = set()
        pending = [self.graph.resolve("")]
        while pending:
            node = pending.pop()
            if isinstance(node, dict):
                ref = node.get("$ref")
                if isinstance(ref, str) and ref.startswith("#"):
                    found.add(unquote(ref[1:]))
                pending.extend(node.values())
            elif isinstance(node, list):
                pending.extend(node)
        return frozenset(found)

    def expand(self, pointer: str) -> str:
        """One component as P2 expands an operation: the deepest pass under 4k, or the component unexpanded when even
        that is over; only its pointer when it is over the line. Only what a reference points at is answered: any other
        pointer would hand back the whole specification or an operation's own render. P2 renders operations only, so
        its passes and writer are used directly."""
        at = pointer.removeprefix("#")
        if at not in self._components:
            raise ToolError(f"the pointer {pointer} is not a component an operation refers to")
        try:
            node = self.graph.resolve(at)
        except LookupError as missing:
            raise ToolError(f"the pointer {pointer} does not resolve") from missing
        passes = iter(_Passes(self.graph, node))
        kept = f"#{at}\n{write(next(passes).tree, self.serialisation)}"
        tokens = count_o200k_tokens(kept)
        if tokens > LINE:
            return f"#{at}"
        if tokens <= PER_RESULT:
            for expansion in passes:
                text = f"#{at}\n{write(expansion.tree, self.serialisation)}"
                if count_o200k_tokens(text) <= PER_RESULT:
                    kept = text
        return kept

    @cached_property
    def whole_text(self) -> str:
        """The whole specification in the index's serialisation, references left as written. Kept, since every
        whole-spec task on the specification sends or measures it."""
        return write(self.graph.resolve(""), self.serialisation)

    @cached_property
    def whole_tokens(self) -> int:
        return count_o200k_tokens(self.whole_text)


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


def _run(arguments: _Arguments, index: OperationIndex, build_list: Callable[[str], str], is_pointers: bool) -> str:
    match arguments:
        case FindArguments(query=query, method=method, tag=tag):
            return "\n".join(index.find(query, method, tag)) or NO_OPERATIONS
        case GetArguments(id=operation_id):
            return index.render(operation_id, is_pointers)
        case ExpandArguments(pointer=pointer):
            return index.expand(pointer)
        case SearchArguments(query=query):
            return "\n".join(index.search(query)) or NO_OPERATIONS
        case RetrieveArguments(query=query):
            return build_list(query)
    raise AssertionError(f"no tool runs {arguments!r}")


def answer_call(
    call: ToolCall,
    tools: Sequence[str],
    index: OperationIndex,
    build_list: Callable[[str], str],
    *,
    is_pointers: bool = False,
) -> ToolAnswer:
    """The text that goes back to the model for one call, and whether it is an error. A call to a tool the cell lacks
    is an error like any other. build_list is the budgeted list implicit injects, which retriever-tool returns."""
    if call.name not in tools:
        return ToolAnswer(f"Error: there is no tool named {call.name}.", True)
    arguments_model, _ = TOOLS[call.name]
    try:
        arguments = arguments_model.model_validate_json(call.arguments)
    except ValidationError as invalid:
        problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in invalid.errors())
        return ToolAnswer(f"Error: the arguments of {call.name} are not valid: {problems}", True)
    try:
        return ToolAnswer(_run(arguments, index, build_list, is_pointers), False)
    except ToolError as missing:
        return ToolAnswer(f"Error: {missing}", True)
