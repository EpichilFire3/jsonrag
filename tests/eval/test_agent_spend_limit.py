"""The spend-capped agent run: the questions in order, every reply's cost added to the spend, no question started once
the spend has reached the limit, and a score over the questions answered (generalization spec, Behaviour 32; ticket
criterion 5: "the run stops at USD 2 of spend").

The model is the external boundary (the AgentModel protocol): a stub that answers every call at once, with no tool call,
at the cost it was built with. The toolbox is the product's own retriever over a small OpenAPI document, built with the
hash embedder the root conftest puts in place of the default. Every question's text is its id, so a row names its
question either way. Whether the question whose reply reaches the limit is scored is not asserted: the run's two
descriptions of it disagree (ledger ruling).
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag_eval.agent_run import Question, run_agent
from jsonrag_eval.pinned import Completion, Usage

DEEPSEEK = "deepseek/deepseek-v4.1-flash"
SENT_AT = "2026-12-04T09:00:00+00:00"
LIMIT = 2.0
SEED = 20261204

SHELTER = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter API", "version": "1.0.0"},
    "paths": {
        "/kennels": {
            "get": {
                "operationId": "listKennels",
                "summary": "List every kennel",
                "responses": {"200": {"description": "The kennels"}},
            }
        },
        "/dogs/{dogId}": {
            "get": {
                "operationId": "getDog",
                "summary": "Fetch one dog",
                "parameters": [{"name": "dogId", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "The dog"}},
            }
        },
    },
}

SAMPLE = tuple(Question(id=f"q{number}", template="T01", text=f"q{number}") for number in range(1, 6))


class PricedModel:
    """An AgentModel answering every call at once, with no tool call, at the cost given."""

    def __init__(self, cost):
        self.cost = cost

    def call(self, messages, tag="", tools=()):
        return Completion(
            content="The answer is 42",
            model=DEEPSEEK,
            provider="DeepInfra",
            usage=Usage(prompt_tokens=12, output_tokens=3, reasoning_tokens=None, cost=self.cost),
            tool_calls=(),
            finish_reason="stop",
            sent_at=SENT_AT,
            duration_seconds=0.5,
            attempts=1,
            from_cache=False,
        )


@pytest.fixture
def run(no_hosted_endpoint):
    """Run the sample with a model priced at `cost` per reply; the questions whose ids are in `right` grade right."""
    retriever = OpenAPI30Retriever(json.dumps(SHELTER))

    def start(cost, right=frozenset(), limit=LIMIT):
        return run_agent(
            PricedModel(cost),
            lambda question: retriever,
            SAMPLE,
            lambda question, reply: question.id in right,
            seed=SEED,
            limit=limit,
        )

    return start


@pytest.mark.parametrize(
    ("cost", "spent"),
    [
        # 1.0 then 2.0: the limit is reached by the second reply, and no third question starts.
        pytest.param(1.0, 2.0, id="reached-exactly"),
        # 0.75, 1.5, then 2.25: the third reply overshoots the limit by its own cost.
        pytest.param(0.75, 2.25, id="crossed-by-a-reply"),
        # Five replies at 0.25 never reach 2.0.
        pytest.param(0.25, 1.25, id="never-reached"),
    ],
)
def test_spend_stops_at_the_limit(run, cost, spent):
    assert run(cost).spent == pytest.approx(spent)


def test_zero_limit_starts_no_question(run):
    report = run(1.0, limit=0.0)
    assert (report.spent, report.rows) == (pytest.approx(0.0), ())


def test_run_that_reaches_the_limit_with_questions_left_is_stopped(run):
    assert run(1.0).is_stopped is True


def test_run_under_the_limit_is_not_stopped(run):
    assert run(0.25).is_stopped is False


def test_score_is_over_the_questions_answered_not_the_sample(run):
    # Only q1 and q2 can be answered before the limit, and both are right: 1.0, where over the sample it is 0.4.
    assert run(1.0, right={"q1", "q2"}).score == pytest.approx(1.0)


def test_score_of_a_finished_run_is_the_share_right(run):
    assert run(0.25, right={"q1", "q2", "q3"}).score == pytest.approx(0.6)


def test_run_under_the_limit_answers_every_question_in_order(run):
    assert [row.question for row in run(0.25).rows] == ["q1", "q2", "q3", "q4", "q5"]


def test_report_records_the_order_of_the_sample(run):
    assert run(0.25).order == ("q1", "q2", "q3", "q4", "q5")
