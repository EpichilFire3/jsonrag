"""The tools an agent has through the middleware: which the model is offered, how many calls a turn answers, and where
they run.
"""

import json
import threading

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_fixtures import PETS, ScriptedChatModel
from langchain_middleware_fixtures import (
    CrowdedRetriever,
    ReefRetriever,
    build_agent,
    list_offered_names,
    log_dive,
    map_tool_answers,
    request_calls,
    run_async,
    run_both_ways,
    run_sync,
)

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.tools import ToolAnswer

LIMIT_SENTENCE = "No more tool calls will be answered. Reply with your answer now."


@pytest.mark.parametrize(
    ("run", "options", "names"),
    [
        pytest.param(run_sync, {}, ["find_unit", "log_dive"], id="default-is-hybrid-with-the-measured-set"),
        pytest.param(run_async, {}, ["find_unit", "log_dive"], id="default-async"),
        pytest.param(run_sync, {"schema": True}, ["aggregate", "find_unit", "log_dive"], id="schema-set-on"),
        pytest.param(run_sync, {"preset": "implicit"}, ["log_dive"], id="implicit"),
    ],
)
def test_model_is_offered_the_tools_of_the_preset_beside_the_callers(run, options, names):
    model = ScriptedChatModel(replies=[AIMessage("At the edge.")])
    run(build_agent(model, ReefRetriever(), tools=[log_dive], **options), [("user", "Walls?")])
    assert list_offered_names(model) == [names]


def test_model_is_offered_the_measured_tools_of_a_built_retriever():
    model = ScriptedChatModel(replies=[AIMessage("GET /pets")])
    run_sync(build_agent(model, OpenAPI30Retriever(json.dumps(PETS))), [("user", "adoption desk")])
    # The preset's seven: the measured four, and search, aggregate and list_values.
    preset = ["aggregate", "expand_ref", "find_operations", "get_operation", "list_values", "search", "search_text"]
    assert list_offered_names(model) == [preset]


@run_both_ways
def test_fifteen_calls_of_a_turn_are_answered_by_default(run):
    retriever = ReefRetriever()
    replies = [
        request_calls(*[(str(number), "find_unit") for number in range(1, 15)]),
        request_calls(("15", "find_unit"), ("16", "find_unit"), ("17", "find_unit")),
        AIMessage("At the edge."),
    ]
    state = run(build_agent(ScriptedChatModel(replies=replies), retriever), [("user", "Walls?")])
    answered = {str(number): "Coral garden" for number in range(1, 16)}
    assert map_tool_answers(state) == {**answered, "16": LIMIT_SENTENCE, "17": LIMIT_SENTENCE}
    assert len(retriever.called) == 15


@pytest.mark.parametrize(
    ("options", "requests", "answers"),
    [
        pytest.param({"tool_call_limit": 0}, [[("1", "find_unit")]], {"1": LIMIT_SENTENCE}, id="zero-is-a-limit"),
        pytest.param(
            {"tool_call_limit": 2},
            [[("1", "log_dive"), ("2", "find_unit"), ("3", "log_dive"), ("4", "find_unit"), ("5", "find_unit")]],
            {"1": "Logged 1", "2": "Coral garden", "3": "Logged 3", "4": "Coral garden", "5": LIMIT_SENTENCE},
            id="callers-tools-in-the-same-reply-are-not-counted",
        ),
        pytest.param(
            {"tool_call_limit": 1},
            [[("1", "log_dive")], [("2", "find_unit")], [("3", "find_unit")]],
            {"1": "Logged 1", "2": "Coral garden", "3": LIMIT_SENTENCE},
            id="callers-tools-in-earlier-replies-are-not-counted",
        ),
        pytest.param(
            {"tool_call_limit": 2, "schema": True},
            [[("1", "find_unit"), ("2", "aggregate"), ("3", "find_unit")]],
            {"1": "Coral garden", "2": "lagoon: 3", "3": LIMIT_SENTENCE},
            id="every-tool-of-the-retriever-counts-towards-one-limit",
        ),
        pytest.param(
            {"tool_call_limit": 1},
            [[("1", "find_unit"), ("2", "find_unit")], [("3", "find_unit"), ("4", "log_dive")]],
            {"1": "Coral garden", "2": LIMIT_SENTENCE, "3": LIMIT_SENTENCE, "4": "Logged 4"},
            id="model-asks-again-after-the-limit",
        ),
    ],
)
def test_calls_past_the_limit_given_get_the_limit_sentence(options, requests, answers):
    replies = [*[request_calls(*calls) for calls in requests], AIMessage("At the edge.")]
    agent = build_agent(ScriptedChatModel(replies=replies), ReefRetriever(), tools=[log_dive], **options)
    state = run_sync(agent, [("user", "Walls?")])
    assert (map_tool_answers(state), state["messages"][-1].content) == (answers, "At the edge.")


def test_error_answer_of_the_retriever_counts_towards_the_limit():
    retriever = ReefRetriever(answers={"find_unit": ToolAnswer("No reef is named Atlantis", True)})
    replies = [request_calls(("1", "find_unit")), request_calls(("2", "find_unit")), AIMessage("There is none.")]
    agent = build_agent(ScriptedChatModel(replies=replies), retriever, tool_call_limit=1)
    state = run_sync(agent, [("user", "Where is Atlantis?")])
    assert map_tool_answers(state) == {"1": "No reef is named Atlantis", "2": LIMIT_SENTENCE}


@pytest.mark.parametrize(
    ("run", "first_calls", "offered"),
    [
        pytest.param(
            run_sync,
            [("1", "find_unit")],
            [["find_unit", "log_dive"], ["find_unit", "log_dive"], ["find_unit", "log_dive"]],
            id="at-the-limit",
        ),
        pytest.param(
            run_sync,
            [("1", "find_unit"), ("2", "find_unit")],
            [["find_unit", "log_dive"], ["log_dive"], ["log_dive"]],
            id="past-the-limit",
        ),
        pytest.param(
            run_async,
            [("1", "find_unit"), ("2", "find_unit")],
            [["find_unit", "log_dive"], ["log_dive"], ["log_dive"]],
            id="past-the-limit-async",
        ),
    ],
)
def test_retrievers_tools_are_offered_until_a_call_got_the_limit_sentence(run, first_calls, offered):
    replies = [request_calls(*first_calls), request_calls(("3", "log_dive")), AIMessage("At the edge.")]
    model = ScriptedChatModel(replies=replies)
    run(build_agent(model, ReefRetriever(), tools=[log_dive], tool_call_limit=1), [("user", "Walls?")])
    assert list_offered_names(model) == offered


@pytest.fixture
def turn_after_the_limit():
    """The model and the state of a turn that follows one whose calls passed a limit of 1."""
    chat = [
        HumanMessage("Walls?"),
        request_calls(("1", "find_unit"), ("2", "find_unit")),
        ToolMessage("Coral garden", tool_call_id="1", name="find_unit"),
        ToolMessage(LIMIT_SENTENCE, tool_call_id="2", name="find_unit"),
        AIMessage("At the edge."),
        HumanMessage("And the gardens?"),
    ]
    model = ScriptedChatModel(replies=[request_calls(("3", "find_unit")), AIMessage("In the lagoon.")])
    return model, run_sync(build_agent(model, ReefRetriever(), tool_call_limit=1), chat)


def test_next_turn_is_offered_the_retrievers_tools_again(turn_after_the_limit):
    model, _ = turn_after_the_limit
    assert list_offered_names(model)[0] == ["find_unit"]


def test_next_turn_counts_its_calls_from_zero(turn_after_the_limit):
    _, state = turn_after_the_limit
    assert map_tool_answers(state)["3"] == "Coral garden"


def test_limit_holds_in_a_turn_whose_message_has_no_text():
    replies = [request_calls(("1", "find_unit"), ("2", "find_unit")), AIMessage("The wall.")]
    model = ScriptedChatModel(replies=replies)
    image = HumanMessage([{"type": "image", "url": "https://reefs.example/wall.png"}])
    state = run_sync(build_agent(model, ReefRetriever(), tool_call_limit=1), [image])
    assert (list_offered_names(model), map_tool_answers(state)) == (
        [["find_unit"], []],
        {"1": "Coral garden", "2": LIMIT_SENTENCE},
    )


@run_both_ways
def test_run_goes_on_after_a_tool_name_no_tool_has(run):
    model = ScriptedChatModel(replies=[request_calls(("1", "find_wreck")), AIMessage("At the edge.")])
    state = run(build_agent(model, ReefRetriever()), [("user", "Walls?")])
    assert [(message.type, getattr(message, "status", None)) for message in state["messages"][-2:]] == [
        ("tool", "error"),
        ("ai", None),
    ]


@run_both_ways
def test_parallel_calls_of_a_turn_do_not_overlap_in_the_retriever(run):
    retriever = CrowdedRetriever()
    replies = [request_calls(("1", "find_unit"), ("2", "find_unit"), ("3", "find_unit")), AIMessage("At the edge.")]
    run(build_agent(ScriptedChatModel(replies=replies), retriever), [("user", "Walls?")])
    assert (len(retriever.called), retriever.overlapped.is_set()) == (3, False)


def test_async_run_calls_the_retriever_in_a_worker_thread():
    # asyncio.run has its event loop in this thread.
    retriever = ReefRetriever()
    replies = [request_calls(("1", "find_unit")), AIMessage("At the edge.")]
    run_async(build_agent(ScriptedChatModel(replies=replies), retriever), [("user", "Walls?")])
    assert [thread is threading.current_thread() for thread in retriever.threads] == [False, False]
