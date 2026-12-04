"""The two demo scripts, run as a command line runs them (MVP spec, Behaviour 15, Addendum 1 requirement 54).

The doubles stand at the two third-party boundaries: GitHub's raw files at `urllib.request.urlopen`, which serve a document
of a few lines for any file of the demo's repository at a commit, and LangChain's `init_chat_model`, which knows one model
string. The usage text is in test_demo_usage_text.py, the middleware itself in test_langchain_middleware.py.
"""

import io
import json
import re
import runpy
import sys
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple
from urllib.response import addinfourl

import langchain.chat_models
import pytest
from langchain_core.messages import AIMessage
from langchain_fixtures import PETS, ScriptedChatModel
from langchain_middleware_fixtures import list_offered_names

from jsonrag.known_retrievers import CycloneDX15Retriever
from jsonrag.metaschema_files import FILES, metaschema_directory
from jsonrag.openapi_retrievers import OpenAPI30Retriever

SCRIPTS = Path(__file__).parents[2] / "scripts"
MODEL = "reefs:scripted-1"

SBOM = {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "version": 1,
    "components": [{"type": "library", "name": "zlib", "version": "1.3.1"}],
}

# The plan prompt of the P3 agent experiment (experiments/phase_3/P3-agent/src/p3_agent/cells.py), written out.
P3_PLAN_PROMPT = (
    "You turn a task about an API into the HTTP requests that carry it out. When you are done, reply with only a JSON "
    'object of the form {"requests": [{"method": ..., "path": ..., "params": {"path_params": {...}, "query": {...}, '
    '"headers": {...}, "cookies": {...}}, "body": {...}}, ...]}, one request for each operation the task needs, with '
    "every parameter and body field the task gives a value for."
)

# Neither demo needs this metaschema, so a run without it succeeds and a download would ask for it.
(UNNEEDED,) = [entry for entry in FILES if entry.id == "http://swagger.io/v2/schema.json"]


class Demo(NamedTuple):
    script: str
    address: str
    document: dict


STRIPE_PLAN = Demo(
    "demo_stripe_plan.py", r"https://raw\.githubusercontent\.com/stripe/openapi/[0-9a-f]{40}/\S+", PETS
)
SBOM_QUESTION = Demo(
    "demo_sbom_question.py", r"https://raw\.githubusercontent\.com/CycloneDX/bom-examples/[0-9a-f]{40}/\S+", SBOM
)
BOTH_DEMOS = pytest.mark.parametrize(
    "demo", [pytest.param(STRIPE_PLAN, id="stripe-plan"), pytest.param(SBOM_QUESTION, id="sbom-question")]
)


class PinnedFiles:
    """Stands in for urlopen: every address that matches the pattern whole serves the document and no other answers. Every
    address asked for is kept."""

    def __init__(self, pattern, document):
        self.pattern = pattern
        self.content = json.dumps(document).encode()
        self.requested = []

    def __call__(self, request, *arguments, **options):
        address = request if isinstance(request, str) else request.full_url
        self.requested.append(address)
        if not re.fullmatch(self.pattern, address):
            raise urllib.error.URLError(f"nothing is served at {address}")
        headers = Message()
        headers["Content-Length"] = str(len(self.content))
        return addinfourl(io.BytesIO(self.content), headers, address, 200)


@pytest.fixture
def home_metaschemas(tmp_path, monkeypatch):
    """The metaschema directory of a user of the test's own, which lacks the one file neither demo needs."""
    filled = metaschema_directory()
    home = tmp_path / "home"
    directory = home / filled.relative_to(Path.home())
    directory.mkdir(parents=True)
    for path in filled.iterdir():
        if path.name != UNNEEDED.name:
            (directory / path.name).symlink_to(path)
    monkeypatch.setenv("HOME", str(home))
    return directory


@pytest.fixture
def run_demo(tmp_path, monkeypatch, capsys, home_metaschemas, no_hosted_endpoint):
    """Run a demo's script with the model string and the flags given, the model giving the reply. Returns what it printed,
    the model and the addresses it asked for."""

    def run(demo, reply, *flags):
        files = PinnedFiles(demo.address, demo.document)
        scripted = ScriptedChatModel(replies=[AIMessage(reply)])

        def resolve_model(model=None, *, model_provider=None, **options):
            named = model if model_provider is None else f"{model_provider}:{model}"
            if named != MODEL:
                raise ValueError(f"Unable to infer model provider for {named!r}")
            return scripted

        path = str(SCRIPTS / demo.script)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(urllib.request, "urlopen", files)
        monkeypatch.setattr(langchain.chat_models, "init_chat_model", resolve_model)
        monkeypatch.setattr(sys, "argv", [path, MODEL, *flags])
        runpy.run_path(path, run_name="__main__")
        return SimpleNamespace(output=capsys.readouterr().out, model=scripted, requested=files.requested)

    return run


@BOTH_DEMOS
def test_demo_fetches_its_document_from_a_pinned_commit_and_nothing_else(run_demo, demo):
    ran = run_demo(demo, "Done.")
    assert {bool(re.fullmatch(demo.address, address)) for address in ran.requested} == {True}, ran.requested


@BOTH_DEMOS
def test_demo_does_not_download_the_metaschemas(run_demo, home_metaschemas, demo):
    ran = run_demo(demo, "Done.")
    assert (UNNEEDED.url in ran.requested, (home_metaschemas / UNNEEDED.name).exists()) == (False, False)


@pytest.mark.parametrize(
    ("demo", "retriever_class", "held"),
    [
        pytest.param(STRIPE_PLAN, OpenAPI30Retriever, "adoption desk", id="stripe-plan"),
        pytest.param(SBOM_QUESTION, CycloneDX15Retriever, "zlib", id="sbom-question"),
    ],
)
def test_demo_gives_the_named_model_the_hint_the_context_and_the_tools(run_demo, demo, retriever_class, held):
    # The same three reach the model in both demos: "Nothing in the integration differs between the two scripts."
    ran = run_demo(demo, "Done.")
    (received,) = ran.model.received
    system, human = received
    context, task = human.text.rsplit("\n\nTask: ", 1)
    own = retriever_class(json.dumps(demo.document)).tool_specs(schema=False).measured
    assert (
        system.text.endswith("You have tools to look up other parts."),
        held in context,
        task.strip() != "",
        list_offered_names(ran.model),
    ) == (True, True, True, [sorted(spec.name for spec in own)])


def test_stripe_demo_runs_its_task_with_the_plan_prompt_of_p3(run_demo):
    ran = run_demo(STRIPE_PLAN, "Done.")
    system = ran.model.received[0][0]
    assert (system.type, system.text[: len(P3_PLAN_PROMPT)]) == ("system", P3_PLAN_PROMPT)


@pytest.mark.parametrize(
    ("reply", "label"),
    [
        pytest.param('{"requests": [{"method": "POST", "path": "/v1/charges"}]}', "as sent", id="as-sent"),
        # The end of the request is missing too, so the reply printed as it came is not the plan.
        pytest.param('{"requests": [{"method": "POST", "path": "/v1/charges"', "closed", id="closers-missing"),
        # Only a parser that looks for the key `requests` passes over the first object.
        pytest.param(
            '{"note": "a draft"} and then {"requests": [{"method": "POST", "path": "/v1/charges"}]}',
            "extracted",
            id="object-before-the-plan",
        ),
    ],
)
def test_stripe_demo_prints_the_plan_with_the_label_of_its_reading(run_demo, reply, label):
    # The spec gives no layout of the plan, so white space is left out.
    ran = run_demo(STRIPE_PLAN, reply)
    plan = '{"method":"POST","path":"/v1/charges"}'
    assert (plan in "".join(ran.output.split()), label in ran.output) == (True, True), ran.output


def test_stripe_demo_prints_the_label_of_a_reply_without_a_plan(run_demo):
    ran = run_demo(STRIPE_PLAN, "I need the customer's currency first.")
    assert "prose only" in ran.output


@pytest.mark.parametrize(
    ("flags", "offered"),
    [
        pytest.param([], ["expand_ref", "find_operations", "get_operation", "search_text"], id="measured-set-alone"),
        pytest.param(
            ["--schema"],
            [
                "aggregate",
                "expand",
                "expand_ref",
                "find_operations",
                "get",
                "get_operation",
                "list_values",
                "search",
                "search_options",
                "search_text",
            ],
            id="both-sets",
        ),
    ],
)
def test_stripe_demo_offers_the_model_the_schema_set_when_it_is_on(run_demo, flags, offered):
    ran = run_demo(STRIPE_PLAN, "Done.", *flags)
    assert list_offered_names(ran.model) == [offered]


def test_sbom_demo_prints_the_answer_and_no_reading_of_it(run_demo):
    ran = run_demo(SBOM_QUESTION, "It lists zlib 1.3.1, a compression library.")
    assert ("It lists zlib 1.3.1, a compression library." in ran.output, "prose only" in ran.output) == (True, False)


def test_sbom_demo_asks_its_question_without_a_plan_prompt(run_demo):
    # `requests` is the key of P3's plan, which its prompt names.
    ran = run_demo(SBOM_QUESTION, "Done.")
    assert [message.type for message in ran.model.received[0] if "requests" in message.text] == []
