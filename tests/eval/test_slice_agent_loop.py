"""The agents' loop and the jq agent's tools (jsonrag_eval.slice_agent): the 15-call limit and the last turn without
tools, the window check before a call, the 4,000-token cut of a jq agent output, and the pretty-printed read-only copy.

Spec items (final-comparison): Behaviour 7 (the jq agent works over a pretty-printed copy with three read-only tools: jq,
grep and a line range), 8 (at most 15 tool calls per question; each jq agent output cut at 4,000 tokens, the cut marked);
Failure 32 (a next call that would overflow the window stops the agent); Addendum 1 clarification 9 (after its 15 calls
an agent gets one last turn without tools; no reply then is an unreadable reply) and 11 (a prompt plus 4,096 tokens of
reply room must fit the window; a call that still overflows records "does not fit the window").

Token counts rest on o200k_base: "a" and each " a" after it are one token apiece, so "a" followed by 3,999 " a" is 4,000
tokens. The model is the experiment's ScriptedModel; the toolbox is the jq agent over a small fixture document, or a
one-tool toolbox (the Toolbox protocol) whose answers are large enough to grow the conversation past a small window.
"""

import json
import stat

import pytest
from sweep_fixtures import CERTS_DOCUMENT

from jsonrag.tools import ToolAnswer
from jsonrag_eval.clients import ChatMessage, ToolSpec
from jsonrag_eval.slice_agent import JqAgent, converse, cut_output
from jsonrag_eval.slice_stub import ScriptedModel
from jsonrag_eval.spend import CostLog

FINAL = "The operation is rotateCertificate."
AT_THE_CUT = "a" + " a" * 3999
PAST_THE_CUT = " xqz"
MESSAGES = (
    ChatMessage(role="system", content="Answer from the document.", tool_calls=None, tool_call_id=None),
    ChatMessage(role="user", content="Which operation rotates a certificate?", tool_calls=None, tool_call_id=None),
)


@pytest.fixture
def log(tmp_path, no_hosted_endpoint):
    return CostLog(tmp_path / "costs.tsv", hard_cap=8.0)


@pytest.fixture
def jq_agent(tmp_path):
    directory = tmp_path / "jq"
    directory.mkdir()
    return JqAgent(CERTS_DOCUMENT, directory)


@pytest.mark.parametrize(
    ("asked", "calls", "reply"),
    [
        # Fewer than the limit: every call answered, then the final reply.
        pytest.param(14, 14, FINAL, id="under-the-limit"),
        # At the limit: 15 calls answered, and the last turn without tools gives the final reply.
        pytest.param(15, 15, FINAL, id="at-the-limit"),
        # One over: the 16th request comes on the last turn, is refused, and no reply comes.
        pytest.param(16, 15, None, id="one-over"),
        # A model that never stops asking: the same as one over.
        pytest.param(None, 15, None, id="forever"),
    ],
)
def test_tool_call_limit_boundary(log, jq_agent, asked, calls, reply):
    model = ScriptedModel("stub/answerer", "StubAnswers", log, FINAL, cost=0.0, tool_calls=asked)
    exchange = converse(model, list(MESSAGES), jq_agent)
    assert (len(exchange.calls), exchange.reply) == (calls, reply)


def test_first_call_over_the_window_does_not_fit(log):
    model = ScriptedModel("stub/answerer", "StubAnswers", log, FINAL, cost=0.0, tool_calls=0)
    # A window of 4,096 tokens leaves no room for any prompt beside the 4,096 tokens of reply room.
    exchange = converse(model, list(MESSAGES), None, window=4096)
    assert (exchange.outcome, exchange.llm_calls) == ("does not fit the window", 0)


def test_output_at_four_thousand_tokens_is_not_cut():
    assert cut_output(AT_THE_CUT) == AT_THE_CUT


def test_output_over_four_thousand_tokens_loses_what_follows_the_cut():
    assert "xqz" not in cut_output(AT_THE_CUT + PAST_THE_CUT)


def test_output_over_four_thousand_tokens_is_marked():
    # A silent cut would leave exactly the first 4,000 tokens.
    assert cut_output(AT_THE_CUT + PAST_THE_CUT) != AT_THE_CUT


def copies_in(directory):
    return [path for path in directory.rglob("*") if path.is_file()]


def test_jq_agent_writes_a_pretty_printed_copy_of_a_minified_document(tmp_path):
    directory = tmp_path / "jq"
    directory.mkdir()
    assert copies_in(directory) == []
    JqAgent(CERTS_DOCUMENT, directory)
    texts = [path.read_text(encoding="utf-8") for path in copies_in(directory)]
    assert [(json.loads(text), len(text.splitlines()) > 1) for text in texts] == [(CERTS_DOCUMENT, True)]


def test_jq_agent_copy_is_read_only(tmp_path):
    directory = tmp_path / "jq"
    directory.mkdir()
    JqAgent(CERTS_DOCUMENT, directory)
    writable = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH
    assert [path.stat().st_mode & writable for path in copies_in(directory)] == [0]


def test_jq_agent_offers_three_tools(jq_agent):
    assert len(jq_agent.specs) == 3


class LargeAnswers:
    """A toolbox of one tool whose every answer is the same text: what makes the conversation grow past a window."""

    specs = (
        ToolSpec(name="lookup", description="Look the question up.", parameters={"type": "object", "properties": {}}),
    )

    def __init__(self, text):
        self.text = text

    def call(self, name, arguments):
        return ToolAnswer(text=self.text, is_error=False)


def test_next_call_over_the_window_after_a_tool_call_runs_out_of_window(log):
    # The opening prompt (tens of tokens) plus 4,096 tokens of reply room fits a 5,096-token window; once a 3,000-token
    # tool answer joins the conversation, the next call would not.
    model = ScriptedModel("stub/answerer", "StubAnswers", log, FINAL, cost=0.0, tool_calls=None)
    exchange = converse(model, list(MESSAGES), LargeAnswers("a" + " a" * 2999), window=4096 + 1000)
    # The arrangement: the first call fitted and its one tool call was answered.
    assert (exchange.llm_calls, len(exchange.calls)) == (1, 1)
    assert (exchange.outcome, exchange.reply) == ("ran out of window", None)


def minified(document):
    text = json.dumps(document, separators=(",", ":"))
    assert len(text.splitlines()) == 1
    return json.loads(text)


def test_jq_agent_grep_over_a_minified_document_returns_the_matching_line_only(tmp_path):
    directory = tmp_path / "jq"
    directory.mkdir()
    agent = JqAgent(minified(CERTS_DOCUMENT), directory)
    answer = agent.call("grep", json.dumps({"pattern": "rotateCertificate"}))
    # Over a one-line file grep would hand back the whole document, listCertificates included.
    assert (answer.is_error, "rotateCertificate" in answer.text, "listCertificates" in answer.text) == (
        False,
        True,
        False,
    )


def test_jq_agent_tools_take_no_path(jq_agent):
    assert {spec.name: set(spec.parameters["properties"]) for spec in jq_agent.specs} == {
        "jq": {"expression"},
        "grep": {"pattern"},
        "read_lines": {"start", "end"},
    }


def test_no_jq_agent_tool_changes_the_copy(tmp_path):
    directory = tmp_path / "jq"
    directory.mkdir()
    agent = JqAgent(CERTS_DOCUMENT, directory)
    copies = copies_in(directory)
    assert len(copies) == 1
    before = (copies[0].read_bytes(), copies[0].stat().st_mode)
    agent.call("jq", json.dumps({"expression": '.info.title = "changed"'}))
    agent.call("grep", json.dumps({"pattern": "Certificate"}))
    agent.call("read_lines", json.dumps({"start": 1, "end": 3}))
    title = agent.call("jq", json.dumps({"expression": ".info.title"}))
    assert (copies_in(directory), copies[0].read_bytes(), copies[0].stat().st_mode) == (copies, *before)
    assert ("Certificate authority" in title.text, "changed" in title.text) == (True, False)
