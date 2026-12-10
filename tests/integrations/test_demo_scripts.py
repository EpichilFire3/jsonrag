"""The two demo scripts, run as a command line runs them.

The doubles stand at the two third-party boundaries: the internet at `urllib.request.urlopen`, which serves a document
of a few lines at the demo's pinned address and nothing else, and LangChain's `init_chat_model`, which knows one model
string. The usage text is in test_demo_usage_text.py, the middleware itself in test_langchain_middleware.py.
"""

import importlib.util
import json
import runpy
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import langchain.chat_models
import pytest
import tiktoken
from langchain_core.messages import AIMessage
from langchain_fixtures import PETS, ScriptedChatModel
from langchain_middleware_fixtures import list_offered_names

from jsonrag.known_retrievers import CycloneDX15Retriever
from jsonrag.openapi_retrievers import OpenAPI30Retriever

# tests/codegen is on the path only when that directory was collected first, so the shared module is loaded by file.
_SPEC = importlib.util.spec_from_file_location(
    "codegen_metaschema_homes", Path(__file__).parent.parent / "codegen" / "metaschema_homes.py"
)
_METASCHEMA_HOMES = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_METASCHEMA_HOMES)
StandInInternet = _METASCHEMA_HOMES.StandInInternet
find_entry = _METASCHEMA_HOMES.find_entry
make_home = _METASCHEMA_HOMES.make_home

SCRIPTS = Path(__file__).parents[2] / "scripts"
MODEL = "reefs:scripted-1"

SBOM = {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "version": 1,
    "components": [{"type": "library", "name": "zlib", "version": "1.3.1"}],
}

# Twelve operations of a little over 300 tokens each: ten of them, the most a Context holds, are over 2,500 tokens and
# under the 8,000 a retriever allows when it is given no budget.
LONG_PETS = {
    **PETS,
    "paths": {
        f"/pets{number}": {"get": {**PETS["paths"]["/pets"]["get"], "description": " ".join(["hello"] * 300)}}
        for number in range(12)
    },
}

# The plan prompt of the agent experiment, written out.
PLAN_PROMPT = (
    "You turn a task about an API into the HTTP requests that carry it out. When you are done, reply with only a JSON "
    'object of the form {"requests": [{"method": ..., "path": ..., "params": {"path_params": {...}, "query": {...}, '
    '"headers": {...}, "cookies": {...}}, "body": {...}}, ...]}, one request for each operation the task needs, with '
    "every parameter and body field the task gives a value for."
)

# Neither demo needs this metaschema, so a run without it succeeds and a download would ask for it.
SWAGGER_2_METASCHEMA = "http://swagger.io/v2/schema.json"

# The schema tools of the preset, offered beside the measured four without the schema flag.
PRESET_SCHEMA = ["aggregate", "list_values", "search"]


class Demo(NamedTuple):
    script: str
    address: str
    document: dict


STRIPE_PLAN = Demo(
    "demo_stripe_plan.py",
    "https://raw.githubusercontent.com/stripe/openapi/6360907ca278d6aecff118df90167e94aaba1437/openapi/spec3.json",
    PETS,
)
SBOM_QUESTION = Demo(
    "demo_sbom_question.py",
    "https://raw.githubusercontent.com/CycloneDX/bom-examples/7d9172d00c88c05a8f1ccb90589d111870fc9d86/"
    "SBOM/cern-lhc-vdm-editor-e564943/bom.json",
    SBOM,
)
BOTH_DEMOS = pytest.mark.parametrize(
    "demo", [pytest.param(STRIPE_PLAN, id="stripe-plan"), pytest.param(SBOM_QUESTION, id="sbom-question")]
)


@pytest.fixture
def run_demo(tmp_path, monkeypatch, capsys, no_hosted_endpoint):
    """Run a demo's script with the model string and the flags given, the model giving the reply, for a user whose
    metaschema directory lacks the one file neither demo needs. Returns what it printed, the model, the addresses it
    asked for and that directory."""
    home = tmp_path / "home"
    metaschemas = make_home(home, find_entry(SWAGGER_2_METASCHEMA).name)
    monkeypatch.setenv("HOME", str(home))

    def run(demo, reply, *flags):
        internet = StandInInternet({demo.address: json.dumps(demo.document).encode()})
        scripted = ScriptedChatModel(replies=[AIMessage(reply)])

        def resolve_model(model=None, *, model_provider=None, **options):
            named = model if model_provider is None else f"{model_provider}:{model}"
            if named != MODEL:
                raise ValueError(f"Unable to infer model provider for {named!r}")
            return scripted

        path = str(SCRIPTS / demo.script)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(urllib.request, "urlopen", internet)
        monkeypatch.setattr(langchain.chat_models, "init_chat_model", resolve_model)
        monkeypatch.setattr(sys, "argv", [path, MODEL, *flags])
        runpy.run_path(path, run_name="__main__")
        output = capsys.readouterr().out
        return SimpleNamespace(output=output, model=scripted, requested=internet.requested, metaschemas=metaschemas)

    return run


@BOTH_DEMOS
def test_demo_fetches_its_document_from_a_pinned_commit_and_nothing_else(run_demo, demo):
    ran = run_demo(demo, "Done.")
    assert set(ran.requested) == {demo.address}


@BOTH_DEMOS
def test_demo_does_not_download_the_metaschemas(run_demo, demo):
    unneeded = find_entry(SWAGGER_2_METASCHEMA)
    ran = run_demo(demo, "Done.")
    assert (unneeded.url in ran.requested, (ran.metaschemas / unneeded.name).exists()) == (False, False)


@pytest.mark.parametrize(
    ("demo", "retriever_class", "held"),
    [
        pytest.param(STRIPE_PLAN, OpenAPI30Retriever, "adoption desk", id="stripe-plan"),
        pytest.param(SBOM_QUESTION, CycloneDX15Retriever, "zlib", id="sbom-question"),
    ],
)
def test_demo_gives_the_named_model_the_hint_the_context_and_the_tools(run_demo, demo, retriever_class, held):
    # Both demos use the integration in the same way, so the same three reach the model.
    ran = run_demo(demo, "Done.")
    (received,) = ran.model.received
    system, human = received
    context, task = human.text.rsplit("\n\nTask: ", 1)
    own = retriever_class(json.dumps(demo.document)).tool_specs(schema=False).measured
    # The preset's seven: the mapping's four measured tools, and search, aggregate and list_values.
    preset = sorted([*(spec.name for spec in own), *PRESET_SCHEMA])
    assert (
        system.text.endswith("You have tools to look up other parts."),
        held in context,
        task.strip() != "",
        list_offered_names(ran.model),
    ) == (True, True, True, [preset])


@pytest.mark.parametrize(
    "flags", [pytest.param([], id="measured-set-alone"), pytest.param(["--schema"], id="both-sets")]
)
def test_stripe_demo_sends_a_context_of_at_most_2500_tokens(run_demo, flags):
    # A free tier refuses a request over its tokens a minute. A retriever counts a Context in o200k_base tokens.
    ran = run_demo(STRIPE_PLAN._replace(document=LONG_PETS), "Done.", *flags)
    context, task = ran.model.received[0][-1].text.rsplit("\n\nTask: ", 1)
    without_budget = OpenAPI30Retriever(json.dumps(LONG_PETS)).retrieve(task)
    sent = len(tiktoken.get_encoding("o200k_base").encode_ordinary(context))
    assert without_budget.tokens > 2_500
    assert sent <= 2_500


def test_stripe_demo_runs_its_task_with_the_plan_prompt_of_the_agent_experiment(run_demo):
    ran = run_demo(STRIPE_PLAN, "Done.")
    system = ran.model.received[0][0]
    assert (system.type, system.text[: len(PLAN_PROMPT)]) == ("system", PLAN_PROMPT)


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
    # The plan may be printed in any layout, so white space is left out.
    ran = run_demo(STRIPE_PLAN, reply)
    plan = '{"method":"POST","path":"/v1/charges"}'
    assert (plan in "".join(ran.output.split()), label in ran.output) == (True, True), ran.output


def test_stripe_demo_prints_the_label_of_a_reply_without_a_plan(run_demo):
    ran = run_demo(STRIPE_PLAN, "I need the customer's currency first.")
    assert "prose only" in ran.output


@pytest.mark.parametrize(
    ("flags", "offered"),
    [
        pytest.param(
            [],
            ["aggregate", "expand_ref", "find_operations", "get_operation", "list_values", "search", "search_text"],
            id="measured-set-alone",
        ),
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
    # `requests` is the key of the plan, which the plan prompt names.
    ran = run_demo(SBOM_QUESTION, "Done.")
    assert [message.type for message in ran.model.received[0] if "requests" in message.text] == []
