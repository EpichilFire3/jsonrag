"""The middleware that makes an agent of a built retriever: the messages the model receives, the retrieval gate, and the
reply it reads (MVP spec, Behaviour 1 to 6, 8, 9 and 13, Failure 38, 39, 40, 42 and 49, Addendum 1 requirements 56 and 59).

The tools and their limit are in test_langchain_middleware_tools.py.
"""

import json
import logging
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_fixtures import PETS, ScriptedChatModel
from langchain_middleware_fixtures import (
    CrowdedRetriever,
    ReefRetriever,
    build_agent,
    list_offered_names,
    request_calls,
    run_async,
    run_both_ways,
    run_sync,
)
from langgraph.checkpoint.memory import InMemorySaver

from jsonrag.integrations.langchain import RetrieverMiddleware
from jsonrag.openapi_retrievers import OpenAPI30Retriever

IMAGE = {"type": "image", "url": "https://reefs.example/wall.png"}
FILE = {"type": "file", "url": "https://reefs.example/survey.pdf", "mime_type": "application/pdf"}


@run_both_ways
def test_first_model_call_gets_the_prompt_with_the_hint_and_the_message_with_its_context(run):
    model = ScriptedChatModel(replies=[AIMessage("At the edge.")])
    run(build_agent(model, ReefRetriever(), system_prompt="Be brief."), [("user", "Where are the walls?")])
    assert [(message.type, message.text) for message in model.received[0]] == [
        (
            "system",
            "Be brief. A summary of the document and the parts most likely to matter for the task are given with the "
            "task. You have tools to look up other parts.",
        ),
        (
            "human",
            "Reef atlas: 2 documents, 3 reefs\n\nReefs for: Where are the walls?\n\nTask: Where are the walls?",
        ),
    ]


def test_built_retriever_gives_its_context_to_the_model():
    pets = OpenAPI30Retriever(json.dumps(PETS))
    model = ScriptedChatModel(replies=[AIMessage("GET /pets")])
    run_sync(build_agent(model, pets), [("user", "adoption desk")])
    assert model.received[0][-1].text == pets.retrieve("adoption desk").text + "\n\nTask: adoption desk"


@pytest.mark.parametrize(
    ("preset", "system_prompt", "expected"),
    [
        pytest.param(
            "hybrid",
            None,
            "A summary of the document and the parts most likely to matter for the task are given with the task. "
            "You have tools to look up other parts.",
            id="hybrid-without-a-prompt",
        ),
        pytest.param(
            "implicit",
            None,
            "A summary of the document and the parts most likely to matter for the task are given with the task.",
            id="implicit-without-a-prompt",
        ),
        pytest.param(
            "implicit",
            "Be brief.",
            "Be brief. A summary of the document and the parts most likely to matter for the task are given with the "
            "task.",
            id="implicit-with-a-prompt",
        ),
        pytest.param(
            "implicit",
            SystemMessage([{"type": "text", "text": "Be brief."}]),
            "Be brief. A summary of the document and the parts most likely to matter for the task are given with the "
            "task.",
            id="prompt-of-blocks",
        ),
    ],
)
def test_hint_follows_the_preset_and_the_callers_prompt(preset, system_prompt, expected):
    model = ScriptedChatModel(replies=[AIMessage("At the edge.")])
    run_sync(build_agent(model, ReefRetriever(), system_prompt=system_prompt, preset=preset), [("user", "Walls?")])
    assert [message.text for message in model.received[0]] == [
        expected,
        "Reef atlas: 2 documents, 3 reefs\n\nReefs for: Walls?\n\nTask: Walls?",
    ]


def test_only_the_latest_message_of_a_chat_carries_a_context():
    model = ScriptedChatModel(replies=[AIMessage("In the lagoon.")])
    chat = [("user", "Where are the walls?"), ("assistant", "At the edge."), ("user", "And the gardens?")]
    run_sync(build_agent(model, ReefRetriever()), chat)
    assert [(message.type, message.text) for message in model.received[0][1:]] == [
        ("human", "Where are the walls?"),
        ("ai", "At the edge."),
        ("human", "Reef atlas: 2 documents, 3 reefs\n\nReefs for: And the gardens?\n\nTask: And the gardens?"),
    ]


def test_stored_conversation_holds_the_bare_messages_alone():
    model = ScriptedChatModel(replies=[AIMessage("At the edge."), AIMessage("In the lagoon.")])
    agent = build_agent(model, ReefRetriever(), checkpointer=InMemorySaver())
    thread = {"configurable": {"thread_id": "reefs"}}
    run_sync(agent, [("user", "Where are the walls?")], thread)
    run_sync(agent, [("user", "And the gardens?")], thread)
    stored = agent.get_state(thread).values
    assert {key: [message.content for message in value] for key, value in stored.items()} == {
        "messages": ["Where are the walls?", "At the edge.", "And the gardens?", "In the lagoon."]
    }


def test_message_of_blocks_is_searched_by_its_text_blocks_joined_by_a_newline():
    retriever = ReefRetriever()
    message = HumanMessage([{"type": "text", "text": "Which reef"}, IMAGE, {"type": "text", "text": "is this?"}, FILE])
    run_sync(build_agent(ScriptedChatModel(replies=[AIMessage("The wall.")]), retriever), [message])
    assert retriever.asked == [("Which reef\nis this?", None, {})]


def test_message_of_blocks_is_sent_with_the_context_first_then_its_other_blocks():
    model = ScriptedChatModel(replies=[AIMessage("The wall.")])
    message = HumanMessage([{"type": "text", "text": "Which reef"}, IMAGE, {"type": "text", "text": "is this?"}, FILE])
    run_sync(build_agent(model, ReefRetriever()), [message])
    first, *others = model.received[0][-1].content
    assert (first["type"], first["text"], others) == (
        "text",
        "Reef atlas: 2 documents, 3 reefs\n\nReefs for: Which reef\nis this?\n\nTask: Which reef\nis this?",
        [IMAGE, FILE],
    )


def test_bare_string_among_the_blocks_is_not_dropped():
    model = ScriptedChatModel(replies=[AIMessage("The wall.")])
    run_sync(build_agent(model, ReefRetriever()), [HumanMessage(["Which reef", {"type": "text", "text": "is this?"}])])
    sent = model.received[0][-1].text
    assert ("Which reef" in sent, "is this?" in sent) == (True, True)


def test_overridden_reading_of_the_query_is_what_is_searched():
    class FollowUpMiddleware(RetrieverMiddleware):
        def read_query(self, message):
            return f"gardens, after: {message.text}"

    model = ScriptedChatModel(replies=[AIMessage("In the lagoon.")])
    run_sync(build_agent(model, ReefRetriever(), middleware_class=FollowUpMiddleware), [("user", "And those?")])
    assert model.received[0][-1].text == (
        "Reef atlas: 2 documents, 3 reefs\n\nReefs for: gardens, after: And those?\n\nTask: And those?"
    )


@pytest.mark.parametrize(
    ("options", "asked"),
    [
        pytest.param({}, ("Walls?", None, {}), id="neither"),
        pytest.param({"budget": 500}, ("Walls?", 500, {}), id="budget"),
        pytest.param({"budget": 0}, ("Walls?", 0, {}), id="zero-is-a-budget"),
        pytest.param({"types": ["reef", "zone"]}, ("Walls?", None, {"types": ["reef", "zone"]}), id="types"),
    ],
)
def test_turn_of_several_model_calls_retrieves_once_with_what_was_given(options, asked):
    retriever = ReefRetriever()
    replies = [request_calls(("1", "find_unit")), request_calls(("2", "find_unit")), AIMessage("At the edge.")]
    run_sync(build_agent(ScriptedChatModel(replies=replies), retriever, **options), [("user", "Walls?")])
    assert retriever.asked == [asked]


def test_turn_of_several_model_calls_asks_the_gate_once_with_the_messages():
    asked = []

    def gate(messages):
        asked.append([message.text for message in messages])
        return True

    replies = [request_calls(("1", "find_unit")), request_calls(("2", "find_unit")), AIMessage("At the edge.")]
    run_sync(build_agent(ScriptedChatModel(replies=replies), ReefRetriever(), gate=gate), [("user", "Walls?")])
    assert asked == [["Walls?"]]


def test_every_model_call_of_a_turn_gets_the_same_prompt_and_context():
    replies = [request_calls(("1", "find_unit")), request_calls(("2", "find_unit")), AIMessage("At the edge.")]
    model = ScriptedChatModel(replies=replies)
    run_sync(build_agent(model, ReefRetriever(), system_prompt="Be brief."), [("user", "Walls?")])
    prompt = (
        "Be brief. A summary of the document and the parts most likely to matter for the task are given with the task. "
        "You have tools to look up other parts."
    )
    task = "Reef atlas: 2 documents, 3 reefs\n\nReefs for: Walls?\n\nTask: Walls?"
    assert [[message.text for message in received[:2]] for received in model.received] == [[prompt, task]] * 3


def test_same_words_in_a_later_turn_are_asked_of_the_gate_again():
    model = ScriptedChatModel(replies=[AIMessage("At the edge."), AIMessage("That is all.")])
    agent = build_agent(model, ReefRetriever(), gate=lambda messages: len(messages) == 1)
    state = run_sync(agent, [("user", "Tell me more")])
    run_sync(agent, [*state["messages"], ("user", "Tell me more")])
    assert model.received[1][-1].text == "Reef atlas: 2 documents, 3 reefs\n\nTask: Tell me more"


def test_message_id_used_again_with_other_words_gets_its_own_context():
    # An edited message keeps its id, and two conversations may number their messages alike.
    model = ScriptedChatModel(replies=[AIMessage("At the edge."), AIMessage("In the lagoon.")])
    agent = build_agent(model, ReefRetriever())
    run_sync(agent, [HumanMessage("Walls?", id="1")])
    run_sync(agent, [HumanMessage("Gardens?", id="1")])
    assert model.received[1][-1].text == "Reef atlas: 2 documents, 3 reefs\n\nReefs for: Gardens?\n\nTask: Gardens?"


def test_gate_that_answers_no_puts_the_document_card_in_the_contexts_place():
    retriever = ReefRetriever()
    model = ScriptedChatModel(replies=[AIMessage("You are welcome.")])
    run_sync(build_agent(model, retriever, gate=lambda messages: False), [("user", "Thanks!")])
    assert (model.received[0][-1].text, retriever.asked) == (
        "Reef atlas: 2 documents, 3 reefs\n\nTask: Thanks!",
        [],
    )


def test_gate_that_answers_no_leaves_the_tools():
    model = ScriptedChatModel(replies=[AIMessage("You are welcome.")])
    run_sync(build_agent(model, ReefRetriever(), gate=lambda messages: False), [("user", "Thanks!")])
    assert list_offered_names(model) == [["find_unit"]]


def test_gate_that_raises_counts_as_yes():
    def gate(messages):
        raise RuntimeError("the gate's model is down")

    model = ScriptedChatModel(replies=[AIMessage("At the edge.")])
    run_sync(build_agent(model, ReefRetriever(), gate=gate), [("user", "Walls?")])
    assert model.received[0][-1].text == "Reef atlas: 2 documents, 3 reefs\n\nReefs for: Walls?\n\nTask: Walls?"


def test_request_without_a_human_message_is_passed_on_unchanged():
    model = ScriptedChatModel(replies=[AIMessage("Ask me about reefs.")])
    run_sync(build_agent(model, ReefRetriever(), system_prompt="Be brief."), [("assistant", "Welcome.")])
    assert [(message.type, message.content) for message in model.received[0]] == [
        ("system", "Be brief."),
        ("ai", "Welcome."),
    ]


WITHOUT_TEXT = pytest.mark.parametrize(
    "content",
    [
        pytest.param("", id="empty"),
        pytest.param(" \n\t", id="whitespace"),
        pytest.param([IMAGE], id="image-alone"),
        pytest.param([{"type": "text", "text": "  "}, FILE], id="file-with-a-blank-text-block"),
    ],
)


@WITHOUT_TEXT
def test_latest_message_without_text_is_passed_on_unchanged(content):
    model = ScriptedChatModel(replies=[AIMessage("What should I do with it?")])
    chat = [("user", "Walls?"), ("assistant", "At the edge."), HumanMessage(content)]
    run_sync(build_agent(model, ReefRetriever(), system_prompt="Be brief."), chat)
    assert [(message.type, message.content) for message in model.received[0]] == [
        ("system", "Be brief."),
        ("human", "Walls?"),
        ("ai", "At the edge."),
        ("human", content),
    ]


@WITHOUT_TEXT
def test_latest_message_without_text_is_neither_gated_nor_retrieved_for(content):
    asked = []

    def gate(messages):
        asked.append(messages)
        return True

    retriever = ReefRetriever()
    model = ScriptedChatModel(replies=[AIMessage("What should I do with it?")])
    run_sync(build_agent(model, retriever, gate=gate), [("user", "Walls?"), HumanMessage(content)])
    assert (asked, retriever.asked) == ([], [])


@run_both_ways
def test_error_of_retrieve_reaches_the_caller_unchanged(run):
    error = LookupError("the reef index is gone")

    class BrokenRetriever(ReefRetriever):
        def retrieve(self, query, budget=None, **given):
            raise error

    agent = build_agent(ScriptedChatModel(replies=[AIMessage("At the edge.")]), BrokenRetriever())
    with pytest.raises(LookupError, match=r"^the reef index is gone$") as caught:
        run(agent, [("user", "Walls?")])
    assert caught.value is error


def test_implicit_preset_with_the_schema_set_is_refused():
    with pytest.raises(ValueError, match=r"(?i)implicit|schema"):
        RetrieverMiddleware(ReefRetriever(), preset="implicit", schema=True)


def test_agents_on_one_retriever_do_not_overlap_in_it():
    # Each agent has a middleware of its own, and both retrieve and call a tool.
    retriever = CrowdedRetriever()
    agents = [
        build_agent(
            ScriptedChatModel(replies=[request_calls(("1", "find_unit")), AIMessage("At the edge.")]), retriever
        )
        for _ in range(2)
    ]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda agent: run_sync(agent, [("user", "Walls?")]), agents))
    assert (len(retriever.threads), retriever.overlapped.is_set()) == (4, False)


@pytest.mark.parametrize(
    ("run", "reply", "value", "label"),
    [
        pytest.param(run_sync, '{"requests": [4]}', {"requests": [4]}, "as sent", id="as-sent"),
        pytest.param(run_sync, '{"requests": [4]', {"requests": [4]}, "closed", id="missing-bracket"),
        pytest.param(run_async, '{"requests": [4]', {"requests": [4]}, "closed", id="missing-bracket-async"),
        pytest.param(run_sync, "I need the reef's number first.", None, "prose only", id="prose"),
        pytest.param(run_sync, '{"requests": [{"reef": "4" "zone"}]}', None, "unparseable", id="unparseable"),
    ],
)
def test_final_reply_is_read_into_the_state(run, reply, value, label):
    model = ScriptedChatModel(replies=[AIMessage(reply)])
    state = run(build_agent(model, ReefRetriever(), reply_key="requests"), [("user", "Walls?")])
    assert (state["jsonrag_reply"], state["jsonrag_reading"], len(model.received)) == (value, label, 1)


def test_reply_key_is_the_key_the_parser_looks_for():
    model = ScriptedChatModel(replies=[AIMessage('{"note": "a draft"} and then {"steps": [1]}')])
    state = run_sync(build_agent(model, ReefRetriever(), reply_key="steps"), [("user", "Walls?")])
    assert (state["jsonrag_reply"], state["jsonrag_reading"]) == ({"steps": [1]}, "extracted")


def test_final_reply_of_blocks_is_read_by_its_text():
    blocks = [{"type": "reasoning", "reasoning": "Reef 4."}, {"type": "text", "text": '{"requests": [4]}'}]
    model = ScriptedChatModel(replies=[AIMessage(blocks)])
    state = run_sync(build_agent(model, ReefRetriever(), reply_key="requests"), [("user", "Walls?")])
    assert (state["jsonrag_reply"], state["jsonrag_reading"]) == ({"requests": [4]}, "as sent")


def test_empty_final_reply_gives_no_object():
    # The spec names the labels of a reply without an object, and not which of them an empty text gets.
    model = ScriptedChatModel(replies=[AIMessage("")])
    state = run_sync(build_agent(model, ReefRetriever(), reply_key="requests"), [("user", "Walls?")])
    assert (state["jsonrag_reply"], state["jsonrag_reading"] in {"no reply", "prose only", "unparseable"}) == (
        None,
        True,
    )


def test_final_reply_that_is_an_array_gives_no_object():
    model = ScriptedChatModel(replies=[AIMessage("[1, 2]")])
    state = run_sync(build_agent(model, ReefRetriever(), reply_key="requests"), [("user", "Walls?")])
    assert state["jsonrag_reply"] is None


def test_final_reply_python_cannot_parse_does_not_end_the_run_with_an_error():
    # Python refuses the integer for its digits, and not as a JSON syntax error.
    reply = '{"requests": 1' + "0" * 5_000 + "}"
    model = ScriptedChatModel(replies=[AIMessage(reply)])
    state = run_sync(build_agent(model, ReefRetriever(), reply_key="requests"), [("user", "Walls?")])
    assert (state["messages"][-1].content, "jsonrag_reading" in state) == (reply, True)


def test_turn_without_an_object_clears_the_object_of_the_turn_before():
    model = ScriptedChatModel(replies=[AIMessage('{"requests": [4]}'), AIMessage("You are welcome.")])
    agent = build_agent(model, ReefRetriever(), reply_key="requests", checkpointer=InMemorySaver())
    thread = {"configurable": {"thread_id": "reefs"}}
    run_sync(agent, [("user", "Walls?")], thread)
    state = run_sync(agent, [("user", "Thanks!")], thread)
    assert (state["jsonrag_reply"], state["jsonrag_reading"]) == (None, "prose only")


def test_without_a_reply_key_the_state_is_the_messages_alone():
    model = ScriptedChatModel(replies=[AIMessage('{"requests": [4]}')])
    state = run_sync(build_agent(model, ReefRetriever()), [("user", "Walls?")])
    assert set(state) == {"messages"}


@pytest.fixture
def log_turn(caplog):
    """The messages the package logs at DEBUG in one turn under a gate that gives the answer."""

    def log(answer):
        agent = build_agent(
            ScriptedChatModel(replies=[AIMessage("At the edge.")]), ReefRetriever(), gate=lambda messages: answer
        )
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            run_sync(agent, [("user", "Walls?")])
        records = [record for record in caplog.records if record.name.split(".")[0] == "jsonrag"]
        return "\n".join(record.getMessage() for record in records if record.levelno == logging.DEBUG)

    return log


def test_token_count_of_the_context_is_logged_at_debug(log_turn):
    logged = log_turn(True)
    assert re.search(r"\b731\b", logged), logged


@pytest.mark.parametrize(
    ("answer", "words"),
    [pytest.param(True, r"(?i)\b(yes|true)\b", id="yes"), pytest.param(False, r"(?i)\b(no|false)\b", id="no")],
)
def test_answer_of_the_gate_is_logged_at_debug(log_turn, answer, words):
    logged = log_turn(answer)
    assert re.search(words, logged), logged


def test_package_reads_nothing_from_the_environment(monkeypatch):
    read = type(os.environ).__getitem__
    readers = []

    def note_reader(environment, key):
        frame = sys._getframe(1)
        while frame.f_globals.get("__name__") in {"os", "collections.abc", "_collections_abc"}:
            frame = frame.f_back
        readers.append((frame.f_globals.get("__name__", "").split(".")[0], key))
        return read(environment, key)

    monkeypatch.setattr(type(os.environ), "__getitem__", note_reader)
    model = ScriptedChatModel(replies=[request_calls(("1", "find_unit")), AIMessage('{"requests": [4]}')])
    run_sync(build_agent(model, ReefRetriever(), reply_key="requests"), [("user", "Walls?")])
    assert [key for package, key in readers if package == "jsonrag"] == []
