"""The LangChain integration: the tools of a built retriever and a LangChain retriever over it.

It reaches a retriever only through `retrieve`, `tool_specs`, `call_tool` and `card`, and names no tool, argument or unit
type: the retriever's own specs decide what the model is offered. Install it with the extra `jsonrag[langchain]`.
"""

from collections.abc import Mapping, Sequence
from typing import Protocol

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.tools import StructuredTool, ToolException
from pydantic import JsonValue, SkipValidation

from jsonrag.context import Context
from jsonrag.tools import ToolAnswer, ToolSpecs


class BuiltRetriever(Protocol):
    """What the integration asks of a retriever."""

    @property
    def card(self) -> str: ...

    def retrieve(self, query: str, budget: int | None = None, *, types: Sequence[str] | None = None) -> Context: ...

    def tool_specs(self, *, measured: bool = True, schema: bool = True) -> ToolSpecs: ...

    def call_tool(
        self, name: str, arguments: str | Mapping[str, JsonValue], *, measured: bool = True, schema: bool = True
    ) -> ToolAnswer: ...


def retriever_tools(retriever: BuiltRetriever, *, schema: bool = False) -> list[StructuredTool]:
    """One tool for each spec of the measured set, and of the schema set too when `schema` is on. Each carries its
    spec's name, description and JSON Schema as given. LangChain does not validate a call's arguments (a dict schema is
    never checked), so they reach `call_tool` as the model sent them and the retriever words every refusal. An error
    answer is raised as a handled `ToolException`, which LangChain turns into a tool message with status error."""
    specs = retriever.tool_specs(measured=True, schema=schema)

    def make(name: str, description: str, parameters: dict[str, JsonValue]) -> StructuredTool:
        def call(**arguments: JsonValue) -> str:
            answer = retriever.call_tool(name, arguments, measured=True, schema=schema)
            if answer.is_error:
                raise ToolException(answer.text)
            return answer.text

        return StructuredTool(
            name=name, description=description, args_schema=parameters, func=call, handle_tool_error=True
        )

    return [make(spec.name, spec.description, spec.parameters) for spec in (*specs.measured, *specs.schema)]


class DocumentRetriever(BaseRetriever):
    """A LangChain retriever over a built retriever: a query returns one Document per result of its Context, in rank
    order, with the result's text and its pointers, display name, score, token count and stub and pruned flags as
    metadata. The document card is not a Document; it is `card`. It always retrieves, with `budget` when one is given."""

    retriever: SkipValidation[BuiltRetriever]
    budget: int | None = None

    def __init__(self, retriever: BuiltRetriever, budget: int | None = None) -> None:
        super().__init__(retriever=retriever, budget=budget)

    @property
    def card(self) -> str:
        return self.retriever.card

    def _get_relevant_documents(self, query: str) -> list[Document]:
        return [
            Document(
                page_content=match.text,
                metadata={
                    "pointers": list(match.pointers),
                    "display_name": match.display_name,
                    "score": match.score,
                    "tokens": match.tokens,
                    "is_stub": match.is_stub,
                    "is_pruned": match.is_pruned,
                },
            )
            for match in self.retriever.retrieve(query, self.budget).results
        ]
