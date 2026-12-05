"""The check of the tool schemas on a tool-calling API, through the evaluation package's client factory.

The API is the provider stub of tests/conftest.py. One request of the check reaches it as a local model; a run of the
whole script reaches it through a stand-in for `urllib.request.urlopen`, which forwards every chat completion request
there and serves a document of a few lines at the address of Stripe's description. No test shows what Groq's free tier
and Google's API, through OpenRouter's free Gemma variant, answer: that takes a run of the script with real keys.
"""

import importlib.machinery
import importlib.util
import itertools
import json
import runpy
import sys
import time
import urllib.request
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from langchain_fixtures import AGGREGATE, FIND_UNIT, PETS, StandInRetriever

from jsonrag.remote import ProviderPreferences
from jsonrag.tools import ToolSpec
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.spend import CostLog, SpendCapReached

# tests/codegen is on the path only when that directory was collected first, so the shared module is loaded by file.
_SPEC = importlib.util.spec_from_file_location(
    "codegen_metaschema_homes", Path(__file__).parent.parent / "codegen" / "metaschema_homes.py"
)
_METASCHEMA_HOMES = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_METASCHEMA_HOMES)
StandInInternet = _METASCHEMA_HOMES.StandInInternet

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_tool_schemas.py"
STRIPE_DESCRIPTION = (
    "https://raw.githubusercontent.com/stripe/openapi/6360907ca278d6aecff118df90167e94aaba1437/openapi/spec3.json"
)
GROQ_MODEL = "openai/gpt-oss-20b"
OPENROUTER_MODEL = "google/gemma-4-31b-it:free"
GOOGLE_AI_STUDIO = "google-ai-studio"
GEMINI_PACKAGE_MODULE = "langchain_google_genai"
GEMINI_PACKAGE_INSTALL = "uv run --with langchain-google-genai"
KEY_VARIABLES = ("GROQ_API_KEY", "OPENROUTER_API_KEY")


@pytest.fixture
def try_both_sets(tmp_path, import_file, llm_arguments, refuse_off_loopback):
    """Send both tool sets of the stand-in retriever to the stub in one request, and return what the check says of it."""
    factory = ClientFactory("w-guru", CostLog(tmp_path / "costs.tsv", hard_cap=10.0))
    client = factory.llm(**llm_arguments, provider="local", routing=ProviderPreferences())
    check = import_file(SCRIPT)

    def send():
        specs = StandInRetriever().tool_specs()
        return check.try_tools(client, [*specs.measured, *specs.schema])

    return send


def test_both_sets_reach_the_api_with_each_schema_as_the_retriever_gave_it(provider_stub, try_both_sets):
    provider_stub.answer_completion("Hello.", cost=0.0)
    try_both_sets()
    (request,) = provider_stub.read_chat_requests()
    functions = [tool["function"] for tool in request["tools"]]
    sent = [(function["name"], function["description"], function["parameters"]) for function in functions]
    assert sorted(sent, key=lambda row: row[0]) == [
        ("aggregate", AGGREGATE.description, AGGREGATE.parameters),
        ("find_unit", FIND_UNIT.description, FIND_UNIT.parameters),
    ]


def test_rejection_is_told_in_the_words_of_the_provider(provider_stub, try_both_sets):
    words = "The keyword additionalProperties is not supported in find_unit."
    refusal = {"error": {"message": words, "type": "invalid_request_error", "code": 400}}
    provider_stub.answer("chat/completions", 400, json.dumps(refusal))
    told = try_both_sets()
    assert ("rejected" in told, "no answer" in told, words in told) == (True, False, True), told


@pytest.mark.parametrize(
    ("status", "words"),
    [
        # The stub refuses every attempt, so the call ends with its attempts used up.
        pytest.param(429, "Rate limit reached for requests per minute.", id="rate-limit-on-every-attempt"),
        pytest.param(400, "Failed to call a function. Please adjust your prompt.", id="badly-written-tool-call"),
    ],
)
def test_failure_that_judges_no_schema_is_no_answer_in_the_words_of_the_provider(
    monkeypatch, provider_stub, llm_arguments, try_both_sets, status, words
):
    monkeypatch.setattr(time, "sleep", lambda seconds: None)  # the waits between attempts are not observed here
    refusal = {"error": {"message": words, "code": status}}
    provider_stub.refuse_model(llm_arguments["model"], status, json.dumps(refusal))
    told = try_both_sets()
    assert ("no answer" in told, "rejected" in told, words in told) == (True, False, True), told


@pytest.fixture
def run_check(tmp_path, monkeypatch, capsys, provider_stub, refuse_off_loopback):
    """Run the script with a key in each variable given and in no other. Returns what it printed, with the line it
    exited with, the addresses it asked for, and its events in order: "call" for each chat completion request and the
    seconds of each wait it asked time.sleep for. No wait is spent."""
    open_address = urllib.request.urlopen
    internet = StandInInternet({STRIPE_DESCRIPTION: json.dumps(PETS).encode()})
    events = []

    def answer(request, *arguments, **options):
        address = request if isinstance(request, str) else request.full_url
        if not address.endswith("/chat/completions"):
            return internet(request, *arguments, **options)
        internet.requested.append(address)
        events.append("call")
        forwarded = urllib.request.Request(
            f"{provider_stub.base_url}/chat/completions", data=request.data, headers=dict(request.header_items())
        )
        return open_address(forwarded, *arguments, **options)

    def run(*variables):
        for variable in KEY_VARIABLES:
            monkeypatch.delenv(variable, raising=False)
        for variable in variables:
            monkeypatch.setenv(variable, "stub-key")
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(urllib.request, "urlopen", answer)
        monkeypatch.setattr(time, "sleep", events.append)
        monkeypatch.setattr(sys, "argv", [str(SCRIPT)])
        last_line = ""
        try:
            runpy.run_path(str(SCRIPT), run_name="__main__")
        except SystemExit as ended:
            # The interpreter prints a text given to sys.exit.
            last_line = ended.code if isinstance(ended.code, str) else ""
        captured = capsys.readouterr()
        return SimpleNamespace(
            printed=captured.out + captured.err + last_line, requested=internet.requested, events=events
        )

    return run


def test_script_without_a_key_ends_with_one_line_naming_both_variables_before_any_download(run_check):
    ran = run_check()
    named = [variable for variable in KEY_VARIABLES if variable in ran.printed]
    assert (len(ran.printed.splitlines()), named, ran.requested) == (1, ["GROQ_API_KEY", "OPENROUTER_API_KEY"], [])


@pytest.mark.parametrize(
    ("variable", "model", "other"),
    [
        pytest.param("GROQ_API_KEY", GROQ_MODEL, "openrouter", id="groq-alone"),
        pytest.param("OPENROUTER_API_KEY", OPENROUTER_MODEL, "groq", id="openrouter-alone"),
    ],
)
def test_script_with_one_key_checks_that_api_and_names_the_other_as_skipped(
    provider_stub, run_check, variable, model, other
):
    provider_stub.answer_model(model, provider="stub")
    ran = run_check(variable)
    told = [line for line in ran.printed.lower().splitlines() if "skipped" in line]
    skipped = [api for api in ("groq", "openrouter") if any(api in line for line in told)]
    checked = {request["model"] for request in provider_stub.read_chat_requests()}
    assert (skipped, checked) == ([other], {model}), ran.printed


def test_openrouter_reply_priced_above_0_stops_the_check_with_the_meter_error(provider_stub, run_check, capsys):
    provider_stub.answer_model(OPENROUTER_MODEL, provider="stub", cost=0.000001)
    with pytest.raises(SpendCapReached):
        run_check("OPENROUTER_API_KEY")
    printed = capsys.readouterr()
    lines = (printed.out + printed.err).lower().splitlines()
    labelled = [line for line in lines if "rejected" in line or "no answer" in line]
    assert labelled == [], lines


def test_openrouter_reply_priced_at_0_completes_the_check(provider_stub, run_check):
    provider_stub.answer_model(OPENROUTER_MODEL, provider="stub", cost=0.0)
    ran = run_check("OPENROUTER_API_KEY")
    checked = [request["model"] for request in provider_stub.read_chat_requests()]
    assert ("accepted" in ran.printed, len(checked) > 1, set(checked)) == (True, True, {OPENROUTER_MODEL}), ran.printed


def test_script_waits_between_its_calls_to_the_openrouter_route(provider_stub, run_check):
    provider_stub.answer_model(OPENROUTER_MODEL, provider="stub", cost=0.0)
    ran = run_check("OPENROUTER_API_KEY")
    calls = [index for index, event in enumerate(ran.events) if event == "call"]
    between = [ran.events[start + 1 : end] for start, end in itertools.pairwise(calls)]
    waited = [any(seconds > 0 for seconds in gap) for gap in between]
    assert (len(calls) > 1, waited) == (True, [True] * (len(calls) - 1)), ran.events


def test_every_request_on_the_openrouter_route_is_pinned_to_google_ai_studio_with_fallbacks_off(
    provider_stub, run_check
):
    provider_stub.answer_model(OPENROUTER_MODEL, provider="stub", cost=0.0)
    run_check("OPENROUTER_API_KEY")
    routings = [
        request.get("provider") or {}
        for request in provider_stub.read_chat_requests()
        if request["model"] == OPENROUTER_MODEL
    ]
    pinned = [(routing.get("order"), routing.get("allow_fallbacks")) for routing in routings]
    assert (len(routings) > 0, pinned) == (True, [([GOOGLE_AI_STUDIO], False)] * len(routings)), routings


def test_openrouter_rate_limit_on_every_attempt_is_no_answer_and_never_rejected(provider_stub, run_check):
    # The stub refuses every attempt, so each call ends with its attempts used up; run_check spends no wait.
    words = "Rate limit exceeded: free-models-per-min."
    provider_stub.refuse_model(OPENROUTER_MODEL, 429, json.dumps({"error": {"message": words, "code": 429}}))
    ran = run_check("OPENROUTER_API_KEY")
    printed = ran.printed.lower()
    assert ("no answer" in printed, "rejected" in printed, words.lower() in printed) == (True, False, True), ran.printed


def test_without_the_gemini_package_one_line_says_its_part_is_skipped_and_the_api_checks_still_run(
    monkeypatch, provider_stub, run_check
):
    find_spec = importlib.util.find_spec

    def find_without_the_package(name, *arguments, **options):
        if name.split(".")[0] == GEMINI_PACKAGE_MODULE:
            return None
        return find_spec(name, *arguments, **options)

    monkeypatch.setattr(importlib.util, "find_spec", find_without_the_package)
    monkeypatch.setitem(sys.modules, GEMINI_PACKAGE_MODULE, None)
    provider_stub.answer_model(GROQ_MODEL, provider="stub", cost=0.0)
    provider_stub.answer_model(OPENROUTER_MODEL, provider="stub", cost=0.0)
    ran = run_check(*KEY_VARIABLES)
    told = [line.lower() for line in ran.printed.splitlines() if "langchain" in line.lower()]
    said = [("skipped" in line, GEMINI_PACKAGE_INSTALL in line) for line in told]
    checked = {request["model"] for request in provider_stub.read_chat_requests()}
    elsewhere = [
        address
        for address in ran.requested
        if address != STRIPE_DESCRIPTION and not address.endswith("/chat/completions")
    ]
    expected = ([(True, True)], {GROQ_MODEL, OPENROUTER_MODEL}, True, [])
    assert (said, checked, "accepted" in ran.printed, elsewhere) == expected, ran.printed


class StandInSchema:
    """The part of google.genai's `types.Schema` the check may read: its fields as a dict."""

    def __init__(self, fields):
        self.fields = fields

    def model_dump(self, *arguments, **options):
        return json.loads(json.dumps(self.fields))


def install_gemini_conversion(monkeypatch, name, description, converted):
    """Put a stand-in of langchain-google-genai's conversion in place, as an installed package would be found and
    imported. Whatever it is given, it returns one Tool whose one function declaration carries `converted`."""

    def convert_to_genai_function_declarations(tools):
        declaration = SimpleNamespace(name=name, description=description, parameters=StandInSchema(converted))
        return [SimpleNamespace(function_declarations=[declaration])]

    package = ModuleType(GEMINI_PACKAGE_MODULE)
    package.__spec__ = importlib.machinery.ModuleSpec(GEMINI_PACKAGE_MODULE, None, is_package=True)
    package.__path__ = []
    utilities_name = f"{GEMINI_PACKAGE_MODULE}._function_utils"
    utilities = ModuleType(utilities_name)
    utilities.__spec__ = importlib.machinery.ModuleSpec(utilities_name, None)
    utilities.convert_to_genai_function_declarations = convert_to_genai_function_declarations
    package._function_utils = utilities
    monkeypatch.setitem(sys.modules, GEMINI_PACKAGE_MODULE, package)
    monkeypatch.setitem(sys.modules, utilities_name, utilities)


def test_a_key_the_gemini_conversion_drops_is_printed_by_its_path_beside_the_tool(
    monkeypatch, capsys, import_file, refuse_off_loopback
):
    nested = {"type": "object", "properties": {"zone": {"type": "string"}}}
    parameters = {
        "type": "object",
        "properties": {"filter": {**nested, "additionalProperties": False}},
        "required": ["filter"],
    }
    converted = {"type": "object", "properties": {"filter": nested}, "required": ["filter"]}
    spec = ToolSpec(name="find_reefs", description="Find the reefs.", parameters=parameters)
    install_gemini_conversion(monkeypatch, spec.name, spec.description, converted)
    check = import_file(SCRIPT)
    check.print_conversions([spec])
    printed = capsys.readouterr()
    lines = (printed.out + printed.err).splitlines()
    # The path may be folded to Google's spelling, so a line is compared without case and without underscores.
    folded = [line.lower().replace("_", "") for line in lines]
    dropped = [line for line in folded if "filter" in line and "additionalproperties" in line]
    unchanged = [line for line in folded if "zone" in line]
    named = any("findreefs" in line for line in folded)
    assert (len(dropped) > 0, named, unchanged) == (True, True, []), lines
