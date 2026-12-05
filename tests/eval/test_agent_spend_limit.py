"""The spend-capped agent run: the questions in order, every reply's cost added to the spend, no question started once
the spend has reached the limit, and a score over the questions answered. The limit here is USD 2.

The model is the external boundary (the AgentModel protocol): a stub that answers every call at once, with no tool call,
at the cost it was built with. The toolbox is the product's own retriever over a small OpenAPI document, built with the
hash embedder the root conftest puts in place of the default. Every question's text is its id, so a row names its
question either way. No test asserts whether the question whose reply reaches the limit is itself scored.

The FHIR agent run's spend contracts are tested here too. The pilot's cost per question is the mean cost of the questions
that reached the model: a question whose document cannot be built is refused by raising Unbuildable from the toolbox
opener, and costs nothing. The paired sample is the number of questions each of two runs asks so that both together are
expected to cost under USD 2.00; the sizes are worked by hand from USD 2.00 shared by two runs. When a run stops at its
limit before the end of the sample, the comparison of two runs is made on the questions both answered and states how
many those are; how a score is written is not fixed by the spec, so no comparison test reads a score's digits.
"""

import json
import re

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag_eval.agent_run import AgentReport, AnswerRow, Question, Unbuildable, run_agent
from jsonrag_eval.fhir_agent import compare_runs, cost_per_question, paired_size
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


class ListPricedModel(PricedModel):
    """A PricedModel whose replies are priced at each cost of the list in turn."""

    def __init__(self, costs):
        self.costs = list(costs)

    @property
    def cost(self):
        return self.costs.pop(0)


@pytest.fixture
def run(no_hosted_endpoint):
    """Run the sample with a model priced at `cost` per reply, or at each cost of a list in turn; the questions whose ids
    are in `right` grade right, and those in `refused` cannot be built and never reach the model."""
    retriever = OpenAPI30Retriever(json.dumps(SHELTER))

    def start(cost, right=frozenset(), limit=LIMIT, refused=frozenset()):
        def open_toolbox(question):
            if question.id in refused:
                raise Unbuildable(f"no product over the document of {question.id}")
            return retriever

        return run_agent(
            ListPricedModel(cost) if isinstance(cost, list) else PricedModel(cost),
            open_toolbox,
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


def test_cost_per_question_is_the_mean_of_the_questions_that_reached_the_model(run):
    # Five replies at 0.01, 0.02, 0.03, 0.04, 0.10: the mean is 0.04 (the sum is 0.20, the first 0.01, the last 0.10).
    report = run([0.01, 0.02, 0.03, 0.04, 0.10])
    assert cost_per_question(report) == pytest.approx(0.04)


def test_cost_per_question_leaves_out_refused_questions(run):
    # q2 and q4 are refused; q1, q3 and q5 cost 0.01, 0.02 and 0.06. Over the three that reached the model the mean is
    # 0.03; over all five questions it would be 0.018.
    report = run([0.01, 0.02, 0.06], refused={"q2", "q4"})
    assert cost_per_question(report) == pytest.approx(0.03)


def test_cost_per_question_is_none_when_no_question_reached_the_model(run):
    report = run([], refused={"q1", "q2", "q3", "q4", "q5"})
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


def build_report(answered, right=frozenset(), is_stopped=False):
    """A run of the sample, as the run writes it, that answered the first `answered` questions, those in `right` right,
    at 0.01 each."""
    order = tuple(question.id for question in SAMPLE)
    rows = tuple(
        AnswerRow(
            question=identifier,
            template="T01",
            answer="stub",
            is_right=identifier in right,
            cost=0.01,
            tool_calls=1,
        )
        for identifier in order[:answered]
    )
    return AgentReport(seed=SEED, limit=LIMIT, spent=0.01 * answered, order=order, rows=rows, is_stopped=is_stopped)


def states_whole_number(text, number):
    """Whether the number stands in the text as a whole number: not a digit of a longer number or of a decimal."""
    return re.search(rf"(?<![\d.]){number}(?!\d|\.\d)", text) is not None


@pytest.mark.parametrize(
    ("baseline", "after"),
    [
        pytest.param(build_report(5), build_report(3, is_stopped=True), id="after-run-stopped-early"),
        pytest.param(build_report(3, is_stopped=True), build_report(5), id="baseline-stopped-early"),
    ],
)
def test_comparison_states_the_number_of_questions_both_runs_answered(baseline, after):
    assert states_whole_number(compare_runs(baseline, after), 3) is True


def test_comparison_of_two_finished_runs_states_every_question():
    assert states_whole_number(compare_runs(build_report(5), build_report(5)), 5) is True


def test_comparison_ignores_verdicts_on_questions_only_one_run_answered():
    # The after run stopped after q3. The two baselines differ only on q4 and q5, which the after run never answered.
    after = build_report(3, right={"q1", "q2"}, is_stopped=True)
    right_past_the_stop = build_report(5, right={"q1", "q4", "q5"})
    wrong_past_the_stop = build_report(5, right={"q1"})
    assert compare_runs(right_past_the_stop, after) == compare_runs(wrong_past_the_stop, after)


def test_comparison_changes_with_a_verdict_on_a_question_both_answered():
    # The two baselines differ only on q2, which both runs answered: 1 of 3 right against 2 of 3.
    after = build_report(3, right={"q1", "q2"}, is_stopped=True)
    one_right = build_report(5, right={"q1"})
    two_right = build_report(5, right={"q1", "q2"})
    assert compare_runs(one_right, after) != compare_runs(two_right, after)
