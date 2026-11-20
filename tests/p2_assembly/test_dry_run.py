"""The dry run (.spec/p2-assembly-card.md, Failure 36 and 38, Addendum 8 requirements 70 and 72; ticket #65 criteria 1,
2 and 5).

Before the measured run a dry run sends, per model, five tasks: the task and cell whose prompt is largest in that
model's tokens, sent in that cell, and four tasks drawn from the plan with seed 20261109, two request and two factual,
sent in the anchor (inline-stub + minified). A request refused under the routing, or one that does not resolve to the
pinned provider, stops the run. Its projection is, per model, the input tokens of every distinct text the run may send,
counted with that model's own tokenizer, at the pinned endpoint's listed input price, plus the number of those calls at
the larger of phase 0's p95 output tokens and the dry run's largest output, at the listed output price; the three
models' projections are summed with the cost already logged, and the run stops when the sum exceeds USD 3.00.

The plan is the committed plan_2b.json and the inventory is built from it over the built corpus (gate_inputs in
tests/p2_assembly/conftest.py). Token counts come from the harness's model_counter, which counts every text as 50,001
under DeepSeek's tokenizer, 50,002 under Gemma's and 50,003 under gpt-oss-20b's, so no tokenizer is loaded and each
distinct text the projection prices carries that model's count.

OpenRouter is the external boundary: GateStub (tests/p2_assembly/gate_stub.py) stands in for it on 127.0.0.1 and lists
each pinned endpoint at the prices a test sets beside a far dearer decoy; loopback_only refuses any other connection, so
nothing reaches OpenRouter or Groq. Prices are binary-exact where a product is compared: input 2^-36 and output 2^-30
USD per token. The dry run's replies report 16,384 output tokens, above any p95 phase 0 can have recorded under its
max_tokens, so the larger of the two is 16,384 and each call's output costs 2^-16 USD.
"""

import re
from collections import Counter

import pytest
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER

from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.spend import CostLog, SpendCapReached
from p2_assembly.dry_run import name_cell, run_dry_run
from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN, Endpoint, GateError, GateStopped, require_gates
from p2_assembly.plan_2b import Cell

pytestmark = pytest.mark.usefixtures("loopback_only")

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
HARD_CAP = 3.0
ANCHOR = Cell("inline-stub", "minified")
MODEL_TOKENS = {DEEPSEEK: 50_001, GEMMA: 50_002, GPT_OSS: 50_003}

INPUT_PRICE = 2**-36
OUTPUT_PRICE = 2**-30
OVER_CAP_INPUT_PRICE = 0.001  # one prompt of the run alone is far above USD 3.00
LARGEST_OUTPUT = 16384
DATA_POLICY_REFUSAL = (
    '{"error": {"message": "No endpoints found matching your data policy (Paid model training). '
    'Configure: https://openrouter.ai/settings/privacy", "code": 404}}'
)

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


def cost_log_with_spend(path, logged):
    """A cost log at path, capped at USD 3.00, that already holds one paid DeepSeek call of logged dollars. The append
    that brings the logged total to the cap writes its row and then raises SpendCapReached
    (tests/remote/test_spend_control.py), so that stop is the arrangement here, not the behaviour under test."""
    log = CostLog(path, hard_cap=HARD_CAP)
    try:
        log.append(logged, False, model=DEEPSEEK, provider="DeepInfra")
    except SpendCapReached:
        return log
    return log


def gates_directory(tmp_path):
    """The directory the gates record in for one test."""
    return tmp_path / "gates"


def dry_run(tmp_path, stub, gate_inputs, counter, cost_log=None):
    """The dry run bound for the stub over an open workload's client factory and cost_log (an empty one capped at
    USD 3.00 when none is given), recording in gates_directory."""
    log = cost_log if cost_log is not None else CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    endpoint = Endpoint(factory=ClientFactory(OPEN_WORKLOAD, log), api_key=API_KEY, base_url=stub.base_url, backoff=0.0)
    directory = gates_directory(tmp_path)
    directory.mkdir(exist_ok=True)
    return run_dry_run(endpoint, gate_inputs.plan, gate_inputs.inventory, counter, log, directory)


def price_every_model(stub, prompt, completion):
    """List every pinned endpoint at the given input and output prices, in USD per token."""
    stub.prices = {model: (prompt, completion) for model in REPLY_PROVIDER}


def test_dry_run_passes_with_pinned_providers_and_a_projection_under_the_cap(
    tmp_path, gate_stub, gate_inputs, model_counter
):
    record = dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    assert record.passed is True


def test_dry_run_sends_five_tasks_per_model(tmp_path, gate_stub, gate_inputs, model_counter):
    dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    assert Counter(body["model"] for body in gate_stub.chat_requests()) == {DEEPSEEK: 5, GEMMA: 5, GPT_OSS: 5}


def test_dry_run_sends_at_least_four_tasks_per_model_in_the_anchor(tmp_path, gate_stub, gate_inputs, model_counter):
    anchor = name_cell(ANCHOR)
    record = dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    in_anchor = Counter(call.model for call in record.calls if call.cell == anchor)
    assert {model: min(count, 4) for model, count in in_anchor.items()} == {DEEPSEEK: 4, GEMMA: 4, GPT_OSS: 4}


@pytest.mark.parametrize(("model", "provider"), OTHER_PROVIDERS)
def test_dry_run_stops_on_a_reply_from_a_provider_other_than_the_pin(
    model, provider, tmp_path, gate_stub, gate_inputs, model_counter
):
    gate_stub.providers[model] = provider
    with pytest.raises(GateStopped):
        dry_run(tmp_path, gate_stub, gate_inputs, model_counter)


@pytest.mark.parametrize("model", MODELS)
def test_dry_run_stops_on_a_request_refused_under_the_routing(model, tmp_path, gate_stub, gate_inputs, model_counter):
    gate_stub.refused[model] = (404, DATA_POLICY_REFUSAL)
    with pytest.raises(GateStopped):
        dry_run(tmp_path, gate_stub, gate_inputs, model_counter)


def test_dry_run_stops_when_the_projection_exceeds_the_cap(tmp_path, gate_stub, gate_inputs, model_counter):
    price_every_model(gate_stub, OVER_CAP_INPUT_PRICE, 0.0)
    with pytest.raises(GateStopped):
        dry_run(tmp_path, gate_stub, gate_inputs, model_counter)


def test_dry_run_stopped_over_the_cap_leaves_the_measured_run_refused(tmp_path, gate_stub, gate_inputs, model_counter):
    price_every_model(gate_stub, OVER_CAP_INPUT_PRICE, 0.0)
    with pytest.raises(GateStopped):
        dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    with pytest.raises(GateError, match=re.escape(DRY_RUN)):
        require_gates(gates_directory(tmp_path))


def test_dry_run_stops_when_logged_cost_has_reached_the_cap(tmp_path, gate_stub, gate_inputs, model_counter):
    cost_log = cost_log_with_spend(tmp_path / "costs.tsv", 3.0)
    with pytest.raises(GateStopped):
        dry_run(tmp_path, gate_stub, gate_inputs, model_counter, cost_log)


def test_dry_run_projection_adds_the_cost_already_logged(tmp_path, gate_stub, gate_inputs, model_counter):
    cost_log = CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    cost_log.append(2.5, False, model=DEEPSEEK, provider="DeepInfra")
    record = dry_run(tmp_path, gate_stub, gate_inputs, model_counter, cost_log)
    assert (record.logged_usd, record.projected_usd) == pytest.approx((2.5, 2.5))


def test_dry_run_counts_each_distinct_text_with_the_models_own_tokenizer(
    tmp_path, gate_stub, gate_inputs, model_counter
):
    record = dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    assert {projection.model: projection.input_tokens for projection in record.projections} == {
        projection.model: projection.calls * MODEL_TOKENS[projection.model] for projection in record.projections
    }


def test_dry_run_projects_each_of_the_three_models(tmp_path, gate_stub, gate_inputs, model_counter):
    record = dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    assert sorted(projection.model for projection in record.projections) == sorted([DEEPSEEK, GEMMA, GPT_OSS])


def test_dry_run_prices_each_call_at_the_dry_runs_largest_output_above_phase_0s_p95(
    tmp_path, gate_stub, gate_inputs, model_counter
):
    gate_stub.output_tokens = LARGEST_OUTPUT
    price_every_model(gate_stub, INPUT_PRICE, OUTPUT_PRICE)
    record = dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    assert [projection.output_tokens_per_call for projection in record.projections] == [16384, 16384, 16384]


def test_dry_run_prices_output_tokens_at_the_listed_output_price(tmp_path, gate_stub, gate_inputs, model_counter):
    gate_stub.output_tokens = LARGEST_OUTPUT
    price_every_model(gate_stub, INPUT_PRICE, OUTPUT_PRICE)
    record = dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    # Requirement 72: the number of calls at 16,384 output tokens each, at 2^-30 USD per token, is 2^-16 USD a call.
    assert [projection.output_usd for projection in record.projections] == pytest.approx(
        [projection.calls * 2**-16 for projection in record.projections]
    )


def test_dry_run_prices_input_tokens_at_the_listed_input_price(tmp_path, gate_stub, gate_inputs, model_counter):
    gate_stub.output_tokens = LARGEST_OUTPUT
    price_every_model(gate_stub, INPUT_PRICE, OUTPUT_PRICE)
    record = dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    # Requirement 72: the input tokens of every distinct text at 2^-36 USD per token.
    assert [projection.input_usd for projection in record.projections] == pytest.approx(
        [projection.input_tokens * 2**-36 for projection in record.projections]
    )


def test_dry_run_projection_is_the_models_sum_with_the_logged_cost(tmp_path, gate_stub, gate_inputs, model_counter):
    cost_log = CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    cost_log.append(0.5, False, model=DEEPSEEK, provider="DeepInfra")
    gate_stub.output_tokens = LARGEST_OUTPUT
    price_every_model(gate_stub, INPUT_PRICE, OUTPUT_PRICE)
    record = dry_run(tmp_path, gate_stub, gate_inputs, model_counter, cost_log)
    models = sum(projection.input_usd + projection.output_usd for projection in record.projections)
    assert record.projected_usd == pytest.approx(0.5 + models)


def test_passed_dry_run_is_recorded_for_the_measured_run(tmp_path, gate_stub, gate_inputs, model_counter):
    dry_run(tmp_path, gate_stub, gate_inputs, model_counter)
    with pytest.raises(GateError) as refused:
        require_gates(gates_directory(tmp_path))
    message = str(refused.value)
    assert (DRY_RUN in message, BRIDGE_CHECK in message) == (False, True)
