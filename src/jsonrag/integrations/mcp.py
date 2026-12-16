"""The MCP integration: one retriever served to a client that only calls tools, over stdio.

python -m jsonrag.integrations.mcp <Class> <document or saved build> [--schema-tools] [--budget TOKENS]
    [--ranking {hybrid,dense,lexical}]

It reaches a retriever only through `retrieve`, `tool_specs`, `call_tool` and `card`, and names no tool but `retrieve`,
which is the integration's own. Install it with the extra `jsonrag[mcp]`.
"""

import argparse
import os
import sys
import threading
import zipfile
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from typing import get_args

import anyio
import anyio.to_thread
from mcp import types
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from pydantic import JsonValue

import jsonrag
from jsonrag.matching import Ranking
from jsonrag.retriever import Retriever
from jsonrag.saved_build import MANIFEST
from jsonrag.tools import ToolAnswer

RETRIEVE = "retrieve"
BUNDLED = (
    "CycloneDX15Retriever",
    "FHIRR4Retriever",
    "KubernetesCRDV1Retriever",
    "Postman21Retriever",
    "SARIF210Retriever",
)
FIRST = f"Call `{RETRIEVE}` first, with the question as its query: it returns the parts of the document most likely to matter."
USAGE = (
    "Serves one retriever. <Class> is a bare name, looked up among the classes jsonrag exports and the bundled ones, or "
    "module:Class, which is imported. The second argument is told apart by its content: a zip that holds a manifest is "
    "a saved build and is loaded; anything else is a document and is built. Save first for a large document "
    "(`<Class>(document).save('build.zip')`): a build takes from 15 seconds to many minutes and a client may give up on "
    "a server that takes minutes to start, while a saved build starts in seconds."
)


class ClassNotResolved(LookupError):
    """The class the caller named is not one the server can start with."""


def _require_retriever(name: str, found: object) -> type[Retriever]:
    if not isinstance(found, type) or not issubclass(found, Retriever) or found is Retriever:
        raise ClassNotResolved(f"{name} is not a class generated for a metaschema, a subclass of jsonrag.Retriever")
    return found


def resolve_class(name: str) -> type[Retriever]:
    """The class a bare name or `module:Class` names. Raises ClassNotResolved, naming it and where it was looked for.
    What importing a class raises of its own (a shipped class whose metaschema is not downloaded) is not caught."""
    module, is_qualified, attribute = name.partition(":")
    if is_qualified:
        if not module or module.startswith("."):
            raise ClassNotResolved(
                f"cannot resolve {name!r}: {module!r} is not an absolute module name to import; name it module:Class"
            )
        try:
            imported = import_module(module)
        except ModuleNotFoundError as error:
            if not (error.name and (module == error.name or module.startswith(f"{error.name}."))):
                raise
            raise ClassNotResolved(f"cannot resolve {name!r}: there is no module {module!r} to import") from error
        if not hasattr(imported, attribute):
            raise ClassNotResolved(f"cannot resolve {name!r}: module {module!r} has no name {attribute!r}")
        return _require_retriever(name, getattr(imported, attribute))
    # Only the named class is imported, so the error of another class's metaschema never ends this start.
    if name in jsonrag.__all__:
        return _require_retriever(name, getattr(jsonrag, name))
    if name in BUNDLED:
        return _require_retriever(name, getattr(import_module("jsonrag.known_retrievers"), name))
    raise ClassNotResolved(
        f"cannot resolve {name!r}: looked among the names jsonrag exports (jsonrag.__all__) and the bundled classes "
        f"({', '.join(BUNDLED)}); a class of your own is named module:Class"
    )


def _has_end_record(path: str) -> bool:
    """What zipfile.is_zipfile checked before Python 3.14 made it read the central directory too: the end-of-archive
    record, within the last 64 KiB and 22 bytes (a comment may follow it)."""
    try:
        with open(path, "rb") as file:
            file.seek(0, os.SEEK_END)
            file.seek(max(0, file.tell() - (1 << 16) - 22))
            return b"PK\x05\x06" in file.read()
    except OSError:
        return False


def is_saved_build(path: str) -> bool:
    """By content, never by extension: a zip that holds a manifest."""
    if not _has_end_record(path):
        return False
    try:
        with zipfile.ZipFile(path) as archive:
            return MANIFEST in archive.namelist()
    except (zipfile.BadZipFile, NotImplementedError):
        return True  # a zip whose directory is damaged can only be a saved build gone wrong: the load words the refusal


def start_retriever(cls: type[Retriever], source: str, budget: int | None, ranking: Ranking | None = None) -> Retriever:
    """Load a saved build, or build from a document after one line on stderr. A refusal propagates as it was raised. A
    ranking left out is the saved build's own, and hybrid for a document."""
    if is_saved_build(source):
        return cls.load(source, budget=budget, ranking=ranking)
    print(
        f"building {source} with {cls.__name__}: this takes from 15 seconds to many minutes; "
        "a saved build starts in seconds (save first)",
        file=sys.stderr,
    )
    return cls(Path(source), budget=budget, ranking=ranking or "hybrid")


def build_server(retriever: Retriever, *, schema_tools: bool = False) -> Server:
    """The server of one retriever. Calls are serialised with one lock: the retriever is not stated safe under
    concurrent calls. A handler's exception reaches the client as "Internal server error", so every failure the
    retriever words is answered here as text with the error flag."""
    specs = retriever.tool_specs(measured=True, schema=schema_tools)
    tools = [
        types.Tool(
            name=RETRIEVE,
            description="The parts of the document most likely to matter for a query. Takes the query and nothing else.",
            input_schema={
                "type": "object",
                "properties": {"query": {"type": "string", "description": "What to look for."}},
                "required": ["query"],
                "additionalProperties": False,
            },
        ),
        *(
            types.Tool(name=spec.name, description=spec.description, input_schema=spec.parameters)
            for spec in (*specs.measured, *specs.schema)
        ),
    ]
    lock = threading.Lock()

    def answer_call(name: str, arguments: dict[str, JsonValue]) -> ToolAnswer:
        with lock:
            if name != RETRIEVE:
                return retriever.call_tool(name, arguments, measured=True, schema=schema_tools)
            query = arguments.get("query")
            if set(arguments) != {"query"} or not isinstance(query, str):
                return ToolAnswer(f"`{RETRIEVE}` takes exactly one argument, `query`, a string", is_error=True)
            try:
                return ToolAnswer(retriever.retrieve(query).text, is_error=False)
            except ValueError as error:  # a budget below the card plus the first stub
                return ToolAnswer(str(error), is_error=True)

    async def list_tools(
        ctx: ServerRequestContext, params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=tools)

    async def call_tool(ctx: ServerRequestContext, params: types.CallToolRequestParams) -> types.CallToolResult:
        answer = await anyio.to_thread.run_sync(answer_call, params.name, params.arguments or {})
        return types.CallToolResult(content=[types.TextContent(text=answer.text)], is_error=answer.is_error)

    return Server(
        "jsonrag",
        version=version("jsonrag"),
        instructions=f"{FIRST}\n\n{retriever.card}",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


async def serve(server: Server) -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag.integrations.mcp", description=USAGE)
    parser.add_argument("cls", metavar="Class", help="a bare class name, or module:Class")
    parser.add_argument(
        "source", metavar="document-or-saved-build", help="a saved build to load, else a document to build"
    )
    parser.add_argument("--schema-tools", action="store_true", help="offer the schema set of tools too")
    parser.add_argument("--budget", type=int, help="the token budget of every Context the server returns")
    parser.add_argument(
        "--ranking",
        choices=get_args(Ranking),
        help="how units are ranked, hybrid unless a saved build says otherwise; lexical embeds nothing",
    )
    arguments = parser.parse_args()
    try:
        cls = resolve_class(arguments.cls)
    except ClassNotResolved as error:
        sys.exit(str(error))
    retriever = start_retriever(cls, arguments.source, arguments.budget, arguments.ranking)
    anyio.run(serve, build_server(retriever, schema_tools=arguments.schema_tools))


if __name__ == "__main__":
    main()
