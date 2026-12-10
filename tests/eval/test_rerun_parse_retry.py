"""A tool-call parse refusal in run 1 (jsonrag_eval.slice_run.Slice over jsonrag_eval.rerun_columns.Columns, and
jsonrag_eval.rerun_run.carried_rows).

Spec items (final-comparison-rerun): Behaviour 22 (when the provider of gpt-oss-20b refuses a reply because it could not
parse a tool call, the turn is sent once more before the row is recorded as no reply, in every column) and 19 (a reused
run 0 row that ended as no reply because the provider could not parse a tool call is run again, so it is not carried).

The refusal is the pinned client's own error (jsonrag_eval.pinned.ToolCallRejected), raised by a model that stands where
any model of the loop stands (jsonrag_eval.agent_run.AgentModel): it refuses a set number of turns, then hands each turn
to the experiment's ScriptedModel. No key is read and no network is reached; the columns are built over the small fixture
documents of sweep_fixtures with the hash embedder.
"""

import json

import pytest
from slice_fixtures import ANSWERER_PROVIDER, CAP, CHOICES, FREE, cost_log, held_out_question, judge_client
from sweep_fixtures import build_sweeper

from jsonrag_eval.pinned import Pin, ToolCallRejected
from jsonrag_eval.rerun_columns import Columns
from jsonrag_eval.rerun_product import SHIPPED_SETTING
from jsonrag_eval.rerun_run import carried_rows
from jsonrag_eval.rerun_sweep import ProductChoice, ProductChoices
from jsonrag_eval.slice_reply import ANSWER_KEY
from jsonrag_eval.slice_run import GPT_OSS, Client, Guard, Slice, read_stored
from jsonrag_eval.slice_stub import ScriptedModel

PRODUCT = ProductChoices(
    choices=(ProductChoice(format="openapi-small", setting=SHIPPED_SETTING, basis="tuned", every_field=1.0, wins=None),)
)
QUESTION = held_out_question("q-held")
# The question's gold is the rotation call's operation id: a reply naming it is graded right.
RIGHT_REPLY = json.dumps({ANSWER_KEY: "rotateCertificate"})
ALWAYS = 1_000


class RefusesFirst:
    """An AgentModel whose first `refusals` turns the provider refuses as an unparsable tool call; later turns go to
    the scripted model."""

    def __init__(self, scripted, refusals):
        self.scripted = scripted
        self.refusals = refusals
        self.refused = 0

    def call(self, messages, tag="", tools=()):
        if self.refused < self.refusals:
            self.refused += 1
            cause = ValueError("Parsing failed: the tool call does not parse")
            raise ToolCallRejected(GPT_OSS, ANSWERER_PROVIDER, cause)
        return self.scripted.call(messages, tag, tools)


def refusing_client(log, refusals):
    """gpt-oss-20b on its pin, its first `refusals` turns refused, then replying RIGHT_REPLY with no tool call."""
    scripted = ScriptedModel(GPT_OSS, ANSWERER_PROVIDER, log, RIGHT_REPLY)
    pin = Pin(provider=ANSWERER_PROVIDER, quantization=None, reasoning={})
    return Client(GPT_OSS, RefusesFirst(scripted, refusals), pin, FREE)


@pytest.fixture
def columns(tmp_path, hash_embedder, no_hosted_endpoint):
    sweeper = build_sweeper(tmp_path, hash_embedder)
    scratch = tmp_path / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    return Columns(sweeper, CHOICES, PRODUCT, tmp_path / "corpus", scratch)


def answer(directory, columns, column, refusals):
    """The one question answered by gpt-oss-20b in one column; the rows stored."""
    log = cost_log(directory)
    output = directory / "run"
    output.mkdir()
    clients = {GPT_OSS: refusing_client(log, refusals)}
    Slice(columns, clients, judge_client(log), Guard(log, CAP), output).run([QUESTION], (column,), (GPT_OSS,))
    return read_stored(output / "rows.jsonl")


# The turn sent once more (Behaviour 22): a column with no tools and the column with tools.


@pytest.mark.parametrize("column", ["standard-default", "jsonrag-tuned-tools"])
def test_turn_refused_once_is_sent_again_and_its_reply_is_graded(tmp_path, columns, column):
    rows = answer(tmp_path, columns, column, refusals=1)
    assert [row.script_grade for row in rows] == ["right"]


@pytest.mark.parametrize("column", ["standard-default", "jsonrag-tuned-tools"])
def test_turn_refused_twice_records_no_reply(tmp_path, columns, column):
    # A third send would get RIGHT_REPLY: a reply on the row means the turn was sent more than once more.
    rows = answer(tmp_path, columns, column, refusals=2)
    assert [row.reply for row in rows] == [None]


# A run 0 row that ended on the refusal is answered again, not carried (Behaviour 19).


def test_jq_agent_row_that_ended_on_a_parse_refusal_is_not_carried(tmp_path, columns):
    refused = answer(tmp_path, columns, "jq-agent", refusals=ALWAYS)
    assert [(row.arm, row.reply) for row in refused] == [("jq-agent", None)]
    assert carried_rows(refused, [QUESTION], set()) == []
