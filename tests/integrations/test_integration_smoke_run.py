"""The integration smoke run, scripts/smoke_integrations.py, run as a command line runs it: its two controls.

The script's usage text says it "refuses one that does not end in `:free`, so a smoke run never spends credit", and that
the key "is read from `OPENROUTER_API_KEY`, sent to OpenRouter only, and withheld from the MCP server's environment".

The doubles stand at the two external boundaries: LangChain's `init_chat_model`, which hands every model string one
scripted model and keeps the strings it was asked for, and the `mcp` client's StdioServerParameters, which builds the
real parameters, keeps the environment they give the server and stops the run there. No server child starts (a child
gets no fake embedder, see mcp_fixtures.py), and no run writes the transcript over the committed record. A parameter set
given no environment is kept as an empty one: the SDK then starts the server with its default environment, a fixed
list of variables that never holds the key.
"""

import importlib.util
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import langchain.chat_models
import mcp
import mcp.client.stdio
import pytest
from langchain_core.messages import AIMessage
from langchain_fixtures import PETS, ScriptedChatModel

# tests/codegen is on the path only when that directory was collected first, so the shared module is loaded by file.
_SPEC = importlib.util.spec_from_file_location(
    "codegen_metaschema_homes", Path(__file__).parent.parent / "codegen" / "metaschema_homes.py"
)
_METASCHEMA_HOMES = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_METASCHEMA_HOMES)
make_home = _METASCHEMA_HOMES.make_home

SCRIPT = Path(__file__).parents[2] / "scripts" / "smoke_integrations.py"
# The model of the script's usage text.
FREE_MODEL = "z-ai/glm-5.3:free"
KEY_VARIABLE = "OPENROUTER_API_KEY"
KEY = "sk-or-v1-smoke-stub"
# Each question takes one reply that makes no tool call; the usage text does not say how many questions there are.
REPLIES = 64


class ServerStartStopped(BaseException):
    """Raised by the stand-in for StdioServerParameters once it has kept the server's environment. A BaseException, so
    no `except Exception` of the script can swallow it."""


@pytest.fixture
def run_smoke(tmp_path, monkeypatch, capsys, no_hosted_endpoint):
    """Run the script with the model id given and a document of a few lines, for a user whose metaschema directory is
    full and whose environment holds the key. Returns the scripted model, the model strings asked for, the environment
    of each server start and the code of each exit."""
    home = tmp_path / "home"
    make_home(home)
    document = tmp_path / "pets.json"
    document.write_text(json.dumps(PETS), encoding="utf-8")
    scripted = ScriptedChatModel(replies=[AIMessage("Done.")] * REPLIES)
    asked = []
    started = []
    real_parameters = mcp.StdioServerParameters

    def resolve_model(model=None, *, model_provider=None, **options):
        asked.append(model if model_provider is None else f"{model_provider}:{model}")
        return scripted

    def start_server(*arguments, **fields):
        parameters = real_parameters(*arguments, **fields)
        started.append(dict(parameters.env or {}))
        raise ServerStartStopped

    def run(model_id):
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setenv(KEY_VARIABLE, KEY)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(langchain.chat_models, "init_chat_model", resolve_model)
        monkeypatch.setattr(mcp, "StdioServerParameters", start_server)
        monkeypatch.setattr(mcp.client.stdio, "StdioServerParameters", start_server)
        monkeypatch.setattr(sys, "argv", [str(SCRIPT), model_id, str(document)])
        exit_codes = []
        try:
            try:
                runpy.run_path(str(SCRIPT), run_name="__main__")
            except SystemExit as exited:
                exit_codes.append(exited.code)
        except* ServerStartStopped:
            pass
        capsys.readouterr()
        return SimpleNamespace(model=scripted, asked=asked, started=started, exit_codes=exit_codes)

    return run


@pytest.mark.parametrize(
    "model_id",
    [
        pytest.param("z-ai/glm-5.3", id="no-variant"),
        pytest.param("z-ai/glm-5.3:nitro", id="another-variant"),
        pytest.param("z-ai/glm-5.3:free-preview", id="free-not-at-the-end"),
        pytest.param("z-ai/glm-5.3-free", id="free-without-the-colon"),
    ],
)
def test_model_id_that_does_not_end_in_free_is_refused_before_the_model_is_asked(run_smoke, model_id):
    # Refused: the command line ends with a failing code, no request reaches the model and no server starts.
    ran = run_smoke(model_id)
    failing = [code not in (0, None) for code in ran.exit_codes]
    assert (failing, ran.model.received, ran.started) == ([True], [], []), ran.asked


def test_model_id_that_ends_in_free_is_reached_as_an_openrouter_model(run_smoke):
    ran = run_smoke(FREE_MODEL)
    assert (set(ran.asked), ran.exit_codes) == ({"openrouter:z-ai/glm-5.3:free"}, [])


def test_mcp_server_is_started_without_the_openrouter_key_in_its_environment(run_smoke):
    # The run reaches the server start once; the environment it gives the server holds neither the variable nor the key.
    ran = run_smoke(FREE_MODEL)
    named = [KEY_VARIABLE in environment for environment in ran.started]
    carried = [KEY in environment.values() for environment in ran.started]
    assert (named, carried) == ([False], [False]), ran.exit_codes
