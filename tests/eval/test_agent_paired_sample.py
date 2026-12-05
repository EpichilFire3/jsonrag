"""The pilot's cost per question and the paired sample it allows: the pilot measures the mean cost of the questions that
reached the model, and the paired sample is the number of questions each of two runs asks so that both runs together are
expected to cost under USD 2.00.

The model is the external boundary (the AgentModel protocol): a stub that answers every call at once, with no tool call,
at the next cost of the list it was built with, so every question that reaches the model costs exactly one reply. The
toolbox is the product's own retriever over a small OpenAPI document, built with the hash embedder the root conftest puts
in place of the default; a question whose document cannot be built is refused by raising Unbuildable from the toolbox
opener, and a refused question costs nothing. The expected sizes are worked by hand from USD 2.00 shared by two runs.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag_eval.agent_run import Question, Unbuildable, run_agent
from jsonrag_eval.fhir_agent import cost_per_question, paired_size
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
    },
}

SAMPLE = tuple(Question(id=f"q{number}", template="T01", text=f"q{number}") for number in range(1, 5))


class ListPricedModel:
    """An AgentModel answering every call at once, with no tool call, each reply at the next cost of the list."""

    def __init__(self, costs):
        self.costs = list(costs)

    def call(self, messages, tag="", tools=()):
        return Completion(
            content="The answer is 42",
            model=DEEPSEEK,
            provider="DeepInfra",
            usage=Usage(prompt_tokens=12, output_tokens=3, reasoning_tokens=None, cost=self.costs.pop(0)),
            tool_calls=(),
            finish_reason="stop",
            sent_at=SENT_AT,
            duration_seconds=0.5,
            attempts=1,
            from_cache=False,
        )


@pytest.fixture
def pilot(no_hosted_endpoint):
    """Run the sample with replies priced from `costs` in order; the questions whose ids are in `refused` cannot be
    built and never reach the model."""
    retriever = OpenAPI30Retriever(json.dumps(SHELTER))

    def start(costs, refused=frozenset()):
        def open_toolbox(question):
            if question.id in refused:
                raise Unbuildable(f"no product over the document of {question.id}")
            return retriever

        return run_agent(
            ListPricedModel(costs),
            open_toolbox,
            SAMPLE,
            lambda question, reply: False,
            seed=SEED,
            limit=LIMIT,
        )

    return start


def test_cost_per_question_is_the_mean_of_the_questions_that_reached_the_model(pilot):
    # Four replies at 0.01, 0.02, 0.03, 0.06: the mean is 0.03 (the sum is 0.12, the first 0.01).
    report = pilot([0.01, 0.02, 0.03, 0.06])
    assert cost_per_question(report) == pytest.approx(0.03)


def test_cost_per_question_leaves_out_refused_questions(pilot):
    # q2 and q4 are refused; q1 and q3 cost 0.01 and 0.03. Over the two that reached the model the mean is 0.02;
    # over all four questions it would be 0.01.
    report = pilot([0.01, 0.03], refused={"q2", "q4"})
    assert cost_per_question(report) == pytest.approx(0.02)


def test_cost_per_question_is_none_when_no_question_reached_the_model(pilot):
    report = pilot([], refused={"q1", "q2", "q3", "q4"})
    assert cost_per_question(report) is None


@pytest.mark.parametrize(
    ("cost", "size"),
    [
        # 2.00 / (2 x 0.007) = 142.86: 142 questions a run cost 1.988 together; 143 would cost 2.002.
        pytest.param(0.007, 142, id="rounded-down-not-to-nearest"),
        # 2.00 / (2 x 0.0099) = 101.01: 101 a run cost 1.9998 together; 102 would cost 2.0196.
        pytest.param(0.0099, 101, id="just-below-one-cent"),
        # 2.00 / (2 x 0.0101) = 99.01: 99 a run cost 1.9998 together; 100 would cost 2.02.
        pytest.param(0.0101, 99, id="just-above-one-cent"),
        # 2.00 / (2 x 0.3) = 3.33: 3 a run cost 1.80 together; 4 would cost 2.40.
        pytest.param(0.3, 3, id="few-questions"),
        # 2.00 / (2 x 0.6) = 1.67: 1 a run costs 1.20 together; 2 would cost 2.40.
        pytest.param(0.6, 1, id="one-question"),
    ],
)
def test_paired_size_is_the_most_questions_two_runs_ask_under_two_dollars(cost, size):
    assert paired_size(cost) == size
