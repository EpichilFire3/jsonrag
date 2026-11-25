"""The dry run (.spec/p2-assembly-card.md, Failure 36 and 38, Addendum 8 requirements 70 and 72; ticket #65 criteria 1,
2 and 5).

Before the measured run a dry run sends, per model, five tasks: the task and cell whose prompt is largest in that
model's tokens, sent in that cell, and four tasks drawn from the plan with seed 20261109, two request and two factual,
sent in the anchor, none of them the task already chosen, so five distinct texts (requirement 72). A request refused under
the routing, or one that does not resolve to the pinned provider, stops the run. Its projection is, per model, the input
tokens of every distinct text the run may send, counted with that model's own tokenizer, at the pinned endpoint's listed
input price, plus the number of those calls at phase 0's p95 output tokens for that model, at the listed output price (Addendum
13 requirement 93: the dry run's own replies no longer set it); the three models' projections are summed with the cost
already logged, and the run stops when the sum exceeds the cap (USD 4.00 since Addendum 13 requirement 92).

On a stop the dry run records that it did not pass and raises the GateStopped itself, the client's failure kept as its
cause (requirements 36 and 38: the run stops). A pinned provider that never answers pauses the run: RunPaused leaves the
dry run with no record written (requirements 39 and 45). Each call keeps the usage its reply reported, in the dry run's
own cache too, so a rerun answered from that cache projects as the first run did. The record carries the factual prompt's hash.

The plan is the hand plan of tests/p2_assembly/conftest.py (hand_plan: three request and three factual tasks on the
pets document, so the draw of two of each kind has tasks to draw) and the inventory is built from it over the hand corpus
(hand_inventory), with phase 0's harness over that corpus. Token counts come from the harness's model_counter, which counts every text as 50,001
under DeepSeek's tokenizer, 50,002 under Gemma's and 50,003 under gpt-oss-20b's, so no tokenizer is loaded and each
distinct text the projection prices carries that model's count.

OpenRouter is the external boundary: the provider stub in tests/conftest.py stands in for it on 127.0.0.1
(openrouter_stub) and lists each pinned endpoint at the prices a test sets beside a far dearer decoy;
refuse_off_loopback refuses any other connection, so nothing reaches OpenRouter or Groq. Prices are
binary-exact where a product is compared: input 2^-36 and output 2^-30 USD per token. Where a test says so, the dry
run's replies report 16,384 output tokens, above any p95 phase 0 can have recorded under its max_tokens; each call's
output is still priced at phase 0's p95 for its model.
"""

import json
import re
from collections import Counter
from types import SimpleNamespace

import pytest
from gate_stub import (
    DEEPSEEK,
    GEMMA,
    GPT_OSS,
    REPLY_PROVIDER,
    answer_every_pinned_model,
    list_pinned_endpoints,
)

from jsonrag_eval.pinned import RunPaused
from jsonrag_eval.spend import CostLog, SpendCapReached
from p2_assembly.dry_run import DryRunRecord, run_dry_run
from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN, GateError, GateStopped, read_gate_record, require_gates
from p2_assembly.phase_0 import read_output_p95
from p2_assembly.plan_2b import ANCHOR
from p2_assembly.prompts import hash_factual_prompt

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

HARD_CAP = 3.0
MODEL_TOKENS = {DEEPSEEK: 50_001, GEMMA: 50_002, GPT_OSS: 50_003}

INPUT_PRICE = 2**-36
OUTPUT_PRICE = 2**-30
OVER_CAP_INPUT_PRICE = 0.001  # one prompt of the run alone is far above USD 3.00
LARGEST_OUTPUT = 16384
SMALL_OUTPUT = 3
REPLY_COST = 2**-20
DATA_POLICY_REFUSAL = (
    '{"error": {"message": "No endpoints found matching your data policy (Paid model training). '
    'Configure: https://openrouter.ai/settings/privacy", "code": 404}}'
)
TRANSIENT_BODY = '{"error": {"message": "Provider returned error", "code": 503}}'

OTHER_PROVIDERS = [
    pytest.param(DEEPSEEK, "Together", id="deepseek-answered-by-together"),
    pytest.param(GEMMA, "Together", id="gemma-answered-by-together"),
    pytest.param(GPT_OSS, "Cerebras", id="gpt-oss-answered-by-cerebras"),
]

MODELS = [
    pytest.param(DEEPSEEK, id="deepseek-v4.1-flash"),
    pytest.param(GEMMA, id="gemma-4-31b"),
    pytest.param(GPT_OSS, id="gpt-oss-20b"),
]


@pytest.fixture(scope="module")
def gate_inputs(hand_plan, hand_inventory):
    """The plan and the inventory the dry run prices: the hand ones."""
    return SimpleNamespace(plan=hand_plan, inventory=hand_inventory)


@pytest.fixture
def run_gate_dry_run(tmp_path, openrouter_stub, make_gate_endpoint, gate_inputs, model_counter):
    """Run the dry run bound for the stub over the cost log given (a new one at the test's cost log path, capped at
    USD 3.00, when none is), recording in the test's gate directory. Each call builds its endpoint anew, as a second
    process would."""

    def run(cost_log=None):
        log = cost_log if cost_log is not None else CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
        directory = tmp_path / "gates"
        directory.mkdir(exist_ok=True)
        endpoint = make_gate_endpoint(openrouter_stub, log)
        return run_dry_run(endpoint, gate_inputs.plan, gate_inputs.inventory, model_counter, log, directory)

    return run


def test_dry_run_passes_with_pinned_providers_and_a_projection_under_the_cap(run_gate_dry_run):
    record = run_gate_dry_run()
    assert record.has_passed is True


def test_dry_run_sends_five_tasks_per_model(openrouter_stub, run_gate_dry_run):
    run_gate_dry_run()
    sent = Counter(body["model"] for body in openrouter_stub.read_chat_requests())
    assert sent == {DEEPSEEK: 5, GEMMA: 5, GPT_OSS: 5}


def test_dry_run_sends_five_distinct_texts_per_model(openrouter_stub, run_gate_dry_run):
    run_gate_dry_run()
    texts = Counter(
        (body["model"], json.dumps(body["messages"], sort_keys=True)) for body in openrouter_stub.read_chat_requests()
    )
    assert Counter(model for model, _ in texts) == {DEEPSEEK: 5, GEMMA: 5, GPT_OSS: 5}


def test_dry_run_sends_five_different_tasks_per_model(run_gate_dry_run):
    record = run_gate_dry_run()
    tasks = {(call.model, call.task) for call in record.calls}
    assert Counter(model for model, _ in tasks) == {DEEPSEEK: 5, GEMMA: 5, GPT_OSS: 5}


def test_dry_run_sends_at_least_four_tasks_per_model_in_the_anchor(run_gate_dry_run):
    record = run_gate_dry_run()
    in_anchor = Counter(call.model for call in record.calls if call.cell == ANCHOR.label)
    assert {model: min(count, 4) for model, count in in_anchor.items()} == {DEEPSEEK: 4, GEMMA: 4, GPT_OSS: 4}


def test_dry_run_draws_two_request_and_two_factual_tasks_per_model(gate_inputs, run_gate_dry_run):
    kinds = {
        **{derive_task_id(task): "request" for task in gate_inputs.plan.request_tasks},
        **{derive_task_id(task): "factual" for task in gate_inputs.plan.factual_tasks},
    }
    record = run_gate_dry_run()
    counts = Counter((call.model, kinds.get(call.task, "neither")) for call in record.calls)
    per_model = {
        model: sorted(count for (called, _), count in counts.items() if called == model) for model in REPLY_PROVIDER
    }
    # The largest prompt's task is one more of either kind beside the two of each drawn.
    assert per_model == {DEEPSEEK: [2, 3], GEMMA: [2, 3], GPT_OSS: [2, 3]}


@pytest.mark.parametrize(("model", "provider"), OTHER_PROVIDERS)
def test_dry_run_stops_on_a_reply_from_a_provider_other_than_the_pin(
    model, provider, openrouter_stub, run_gate_dry_run
):
    openrouter_stub.answer_model(model, provider=provider)
    with pytest.raises(GateStopped):
        run_gate_dry_run()


@pytest.mark.parametrize("model", MODELS)
def test_dry_run_stops_on_a_request_refused_under_the_routing(model, openrouter_stub, run_gate_dry_run):
    openrouter_stub.refuse_model(model, 404, DATA_POLICY_REFUSAL)
    with pytest.raises(GateStopped):
        run_gate_dry_run()


def test_dry_run_stop_on_a_refusal_keeps_the_provider_error_as_its_cause(openrouter_stub, run_gate_dry_run):
    openrouter_stub.refuse_model(GEMMA, 404, DATA_POLICY_REFUSAL)
    with pytest.raises(GateStopped) as stopped:
        run_gate_dry_run()
    assert type(stopped.value.__cause__).__name__ == "ProviderError"


def test_stopped_dry_run_records_that_it_did_not_pass(tmp_path, openrouter_stub, run_gate_dry_run, list_record_files):
    openrouter_stub.refuse_model(GEMMA, 404, DATA_POLICY_REFUSAL)
    with pytest.raises(GateStopped):
        run_gate_dry_run()
    records = [read_gate_record(DryRunRecord, path) for path in list_record_files(tmp_path / "gates")]
    assert [record.has_passed for record in records] == [False]


@pytest.mark.parametrize("model", MODELS)
def test_dry_run_pauses_the_run_when_a_pinned_provider_never_answers(model, openrouter_stub, run_gate_dry_run):
    openrouter_stub.refuse_model(model, 503, TRANSIENT_BODY)
    with pytest.raises(RunPaused):
        run_gate_dry_run()


def test_paused_dry_run_writes_no_record(tmp_path, openrouter_stub, run_gate_dry_run, list_record_files):
    openrouter_stub.refuse_model(DEEPSEEK, 503, TRANSIENT_BODY)
    with pytest.raises(RunPaused):
        run_gate_dry_run()
    assert list_record_files(tmp_path / "gates") == []


def test_dry_run_stops_when_the_projection_exceeds_the_cap(openrouter_stub, run_gate_dry_run):
    list_pinned_endpoints(openrouter_stub, OVER_CAP_INPUT_PRICE, 0.0)
    with pytest.raises(GateStopped):
        run_gate_dry_run()


def test_dry_run_stopped_over_the_cap_leaves_the_measured_run_refused(tmp_path, openrouter_stub, run_gate_dry_run):
    list_pinned_endpoints(openrouter_stub, OVER_CAP_INPUT_PRICE, 0.0)
    with pytest.raises(GateStopped):
        run_gate_dry_run()
    with pytest.raises(GateError, match=re.escape(DRY_RUN)):
        require_gates(tmp_path / "gates")


def test_dry_run_stops_when_logged_cost_has_reached_the_cap(tmp_path, run_gate_dry_run, build_spent_cost_log):
    cost_log = build_spent_cost_log(tmp_path / "costs.tsv", 3.0)
    with pytest.raises(GateStopped):
        run_gate_dry_run(cost_log)


def test_dry_run_stop_at_the_cap_keeps_spend_cap_reached_as_its_cause(tmp_path, run_gate_dry_run, build_spent_cost_log):
    cost_log = build_spent_cost_log(tmp_path / "costs.tsv", 3.0)
    with pytest.raises(GateStopped) as stopped:
        run_gate_dry_run(cost_log)
    assert isinstance(stopped.value.__cause__, SpendCapReached)


def test_dry_run_projection_adds_the_cost_already_logged(tmp_path, run_gate_dry_run):
    cost_log = CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    cost_log.append(2.5, False, model=DEEPSEEK, provider="DeepInfra")
    record = run_gate_dry_run(cost_log)
    assert (record.logged_usd, record.projected_usd) == pytest.approx((2.5, 2.5))


def test_dry_run_counts_each_distinct_text_with_the_models_own_tokenizer(run_gate_dry_run):
    record = run_gate_dry_run()
    assert {projection.model: projection.input_tokens for projection in record.projections} == {
        projection.model: projection.calls * MODEL_TOKENS[projection.model] for projection in record.projections
    }


def test_dry_run_projects_each_of_the_three_models(run_gate_dry_run):
    record = run_gate_dry_run()
    assert sorted(projection.model for projection in record.projections) == sorted([DEEPSEEK, GEMMA, GPT_OSS])


def test_dry_run_prices_each_call_at_phase_0s_p95_not_the_dry_runs_largest_output(openrouter_stub, run_gate_dry_run):
    answer_every_pinned_model(openrouter_stub, output_tokens=LARGEST_OUTPUT)
    list_pinned_endpoints(openrouter_stub, INPUT_PRICE, OUTPUT_PRICE)
    record = run_gate_dry_run()
    p95 = read_output_p95()
    assert {p.model: p.output_tokens_per_call for p in record.projections} == {
        p.model: p95[p.model] for p in record.projections
    }


def test_dry_run_prices_output_tokens_at_the_listed_output_price(openrouter_stub, run_gate_dry_run):
    answer_every_pinned_model(openrouter_stub, output_tokens=LARGEST_OUTPUT)
    list_pinned_endpoints(openrouter_stub, INPUT_PRICE, OUTPUT_PRICE)
    record = run_gate_dry_run()
    # Requirement 93: the number of calls at phase 0's p95 output tokens each, at 2^-30 USD per token.
    p95 = read_output_p95()
    assert [projection.output_usd for projection in record.projections] == pytest.approx(
        [projection.calls * p95[projection.model] * 2**-30 for projection in record.projections]
    )


def test_dry_run_prices_input_tokens_at_the_listed_input_price(openrouter_stub, run_gate_dry_run):
    answer_every_pinned_model(openrouter_stub, output_tokens=LARGEST_OUTPUT)
    list_pinned_endpoints(openrouter_stub, INPUT_PRICE, OUTPUT_PRICE)
    record = run_gate_dry_run()
    # Requirement 72: the input tokens of every distinct text at 2^-36 USD per token.
    assert [projection.input_usd for projection in record.projections] == pytest.approx(
        [projection.input_tokens * 2**-36 for projection in record.projections]
    )


def test_dry_run_projection_is_the_models_sum_with_the_logged_cost(tmp_path, openrouter_stub, run_gate_dry_run):
    cost_log = CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    cost_log.append(0.5, False, model=DEEPSEEK, provider="DeepInfra")
    answer_every_pinned_model(openrouter_stub, output_tokens=LARGEST_OUTPUT)
    list_pinned_endpoints(openrouter_stub, INPUT_PRICE, OUTPUT_PRICE)
    record = run_gate_dry_run(cost_log)
    models = sum(projection.input_usd + projection.output_usd for projection in record.projections)
    assert record.projected_usd == pytest.approx(0.5 + models)


def test_dry_run_calls_record_the_usage_their_replies_reported(openrouter_stub, run_gate_dry_run):
    answer_every_pinned_model(openrouter_stub, output_tokens=LARGEST_OUTPUT, reasoning_tokens=7, cost=REPLY_COST)
    record = run_gate_dry_run()
    usage = {(call.prompt_tokens, call.output_tokens, call.reasoning_tokens, call.cost_usd) for call in record.calls}
    assert usage == {(12, 16384, 7, 2**-20)}


def test_dry_run_rerun_from_its_cache_projects_the_first_runs_cost(openrouter_stub, run_gate_dry_run):
    answer_every_pinned_model(openrouter_stub, output_tokens=LARGEST_OUTPUT)
    list_pinned_endpoints(openrouter_stub, INPUT_PRICE, OUTPUT_PRICE)
    first = run_gate_dry_run()
    answer_every_pinned_model(openrouter_stub, output_tokens=SMALL_OUTPUT)
    rerun = run_gate_dry_run()
    assert rerun.projected_usd == pytest.approx(first.projected_usd)


def test_dry_run_records_the_factual_prompts_hash(run_gate_dry_run):
    record = run_gate_dry_run()
    assert record.prompts == {"factual": hash_factual_prompt()}


def test_passed_dry_run_is_recorded_for_the_measured_run(tmp_path, run_gate_dry_run):
    run_gate_dry_run()
    with pytest.raises(GateError) as refused:
        require_gates(tmp_path / "gates")
    message = str(refused.value)
    assert (DRY_RUN in message, BRIDGE_CHECK in message) == (False, True)


def test_dry_run_stops_when_a_pinned_endpoint_is_not_listed_naming_the_missing_price(openrouter_stub, run_gate_dry_run):
    openrouter_stub.list_endpoints(GEMMA)
    with pytest.raises(GateStopped, match="price is not listed"):
        run_gate_dry_run()
