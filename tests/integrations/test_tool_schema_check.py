"""The check of the tool schemas on a tool-calling API, through the evaluation package's client factory (MVP spec, Behaviour
15, Failure 43; ticket criterion 4).

The API is the provider stub of tests/conftest.py, reached as a local model. What Groq's and Gemini's free tiers answer is
a recorded run on the ticket, not a test.
"""

import json
import time
from pathlib import Path

import pytest
from langchain_fixtures import AGGREGATE, FIND_UNIT, StandInRetriever

from jsonrag.remote import ProviderPreferences
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.spend import CostLog

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_tool_schemas.py"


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
