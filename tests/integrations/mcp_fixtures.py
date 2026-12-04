"""Shared by the MCP server's tests: the SDK's own client, in this process or over stdio, and the server run as a module
(MVP spec, Behaviour 23 to 25).

A child process does not get the fake default embedder of tests/conftest.py, so it is given a caller's class that brings
its own: DeskRetriever, in a module written beside the document. Its name is the `module:Class` form of the spec.
"""

import asyncio
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import tiktoken
from mcp import Client, StdioServerParameters

TESTS = Path(__file__).parent.parent
RETRIEVER_TESTS = TESTS / "retriever"
MODULE = "jsonrag.integrations.mcp"
SECONDS = 120


def load_shared(directory, name):
    """A shared module of another test directory, which is on the path only when that directory was collected first."""
    spec = importlib.util.spec_from_file_location(f"{directory}_{name}", TESTS / directory / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


saved_builds = load_shared("retriever", "saved_build_fixtures")
metaschema_homes = load_shared("codegen", "metaschema_homes")

DESK_CLASS = "desk_retrievers:DeskRetriever"
DESK_MODULE = '''"""A caller's class: OpenAPI 3.0 with an embedder that needs no model."""

from pathlib import Path

from saved_build_fixtures import NamedEmbedder

from jsonrag import OpenAPI30Retriever

OWN = {"embedder": NamedEmbedder(), "cache_directory": Path(__file__).parent / "vectors"}


class DeskRetriever(OpenAPI30Retriever):
    def __init__(self, document, **options):
        super().__init__(document, **{**options, **OWN})

    @classmethod
    def load(cls, path, **options):
        return super().load(path, **{**options, **OWN})
'''


def write_desk_module(directory):
    path = directory / "desk_retrievers.py"
    path.write_text(DESK_MODULE, encoding="utf-8")
    return path


def build_environment(home=None):
    """This process's environment, with the shared modules DeskRetriever imports on the path, and the home given."""
    paths = [str(RETRIEVER_TESTS), *filter(None, [os.environ.get("PYTHONPATH")])]
    changes = {"PYTHONPATH": os.pathsep.join(paths)}
    if home is not None:
        changes["HOME"] = str(home)
    return {**os.environ, **changes}


def run_server(*arguments, cwd, home=None):
    """Run the module with no client: its standard input is at its end, so a server that starts also ends."""
    return subprocess.run(
        [sys.executable, "-m", MODULE, *[str(argument) for argument in arguments]],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
        cwd=cwd,
        env=build_environment(home),
        timeout=SECONDS,
    )


def describe_server(*arguments, cwd):
    """The module as a client's configuration names it: the client starts it and talks to it over stdio."""
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", MODULE, *[str(argument) for argument in arguments]],
        env=build_environment(),
        cwd=str(cwd),
    )


def talk(server, conversation):
    """What the conversation, an async function of a connected client, returns."""

    async def connect():
        async with Client(server, read_timeout_seconds=SECONDS) as client:
            return await conversation(client)

    return asyncio.run(connect())


def list_tools(server):
    return talk(server, lambda client: client.list_tools()).tools


def call(server, name, arguments):
    return talk(server, lambda client: client.call_tool(name, arguments))


def read_answer(result):
    """The one text of a call's answer and its error flag."""
    (block,) = result.content
    return block.text, result.is_error


def count(text):
    return len(tiktoken.get_encoding("o200k_base").encode_ordinary(text))
