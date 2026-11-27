"""What the P3 run tests share (.epf3/spec/p3-agent-card.md, Behaviour 23, 27 and 34 to 39, Failure 46 and 47,
Addendum 4; Technical constraints: "the agent loop with a scripted fake model", "Tests use fixtures and a scripted fake
model only").

A run is built from fixture task sets and Pieces whose model is the one external boundary the surface declares
(p3_agent.agent_task.AgentModel, built by Pieces.connect). RunModel stands in for the pinned agent client: a request
it has answered before, same body and same tag, is answered from the run's response cache and paid nothing; every
other reply returns a plan at once, so each task is one model call, and is logged through a real ModelMeter over the
run's cost log with the model and its pinned provider, the stop deferred to the next call's check (ledger ruling 4).
A tariff decides each sent call's cost and may move the clock or raise the pinned pause.

Every other piece notes what happened in an Observed record, with the number of paid calls the run's cost log held at
that moment, so a test reads the order of the stages off it. The balance is OpenRouter's as a run sees it: the
starting credit less what the run's cost log holds.

The clock reads what was last set and starts at 2100-01-01, so the 10 minutes after the last paid call that
settlement waits for have passed; the run's wait moves it on at once, and waits past 4 hours in all fail the test
rather than hold it (ledger ruling 8). Workload names are the eval package's (ledger ruling 1).
"""

import csv
from types import SimpleNamespace

from agent_fixtures import COMPONENT_WORD, PLAN, SENT_AT, prompt_text

from jsonrag.preflight import PreflightStep
from jsonrag_eval.clients import ListedPrices
from jsonrag_eval.pinned import Completion, RunPaused, Usage
from jsonrag_eval.spend import ModelMeter
from p3_agent.run import (
    COSTS,
    ROWS,
    STATE,
    AgentTask,
    ConvergeChoice,
    P3Run,
    Pieces,
    RunRow,
    RunState,
    ScreenChoice,
    StageResult,
    TaskInputs,
    TaskSets,
)

DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GPT_OSS = "openai/gpt-oss-20b"
GEMMA = "google/gemma-4-31b-it"
PINNED = {DEEPSEEK: "DeepInfra", GPT_OSS: "Groq", GEMMA: "Novita"}
SCREENED = (DEEPSEEK, GPT_OSS)
CONVERGED = (DEEPSEEK, GPT_OSS, GEMMA)
SEVEN_CELLS = ("implicit", "explicit", "card+tools", "hybrid", "retriever-tool", "whole-spec", "explicit-pointers")

GURU = "w-guru"
BIG = "w-big"
SEED = 20261127

LEAD = "implicit"
RUNNER_UP = "hybrid"
NO_RUNNER_UP = ScreenChoice(lead=LEAD, runner_up=None)
WITH_RUNNER_UP = ScreenChoice(lead=LEAD, runner_up=RUNNER_UP)
DEFAULT_ONLY = ConvergeChoice(default="anchor", small_models=None)
WITH_SMALL_MODELS = ConvergeChoice(default="anchor", small_models="minified")

# Every reply reports 600 prompt and 100 output tokens; Gemma, which the screen does not run, is listed at USD 1e-05
# a token each way, so a task priced at its listed prices costs 600 x 1e-05 + 100 x 1e-05 = USD 0.007.
PROMPT_TOKENS = 600
OUTPUT_TOKENS = 100
LISTED = ListedPrices(prompt=1e-05, completion=1e-05)
TASK_COST = 0.007
OVER_CAP_TASK_COST = 0.05
WHOLE_SPEC_COST = 1.0
SMALL_COST = 1 / 1_048_576
CALL_SECONDS = 0.25

START_BALANCE = 100.0
START_TIME = 4_102_444_800.0
WAIT_BUDGET_SECONDS = 4 * 3600.0
CACHE_URL = "https://openrouter.ai/api/v1/chat/completions"
STAGES_DIR = "stages"


def build_tasks(prefix, per_workload):
    """per_workload w-guru and per_workload w-big tasks, taking turns, in the order a seed would leave them."""
    tasks = []
    for number in range(per_workload):
        tasks.append(AgentTask(id=f"{prefix}-guru-{number:03d}", workload=GURU, style="llm-style", operations=2))
        tasks.append(AgentTask(id=f"{prefix}-big-{number:03d}", workload=BIG, style="human-persona", operations=3))
    return tuple(tasks)


def build_task_sets(screen_per_workload=6, converge_per_workload=50):
    """The frozen sets: 12 screen tasks, so the first slice of 5 + 5 leaves 2, and 100 converge tasks by default."""
    return TaskSets(
        seed=SEED,
        screen=build_tasks("screen", screen_per_workload),
        converge=build_tasks("converge", converge_per_workload),
    )


class RunClock:
    """A clock that reads what was last set; `wait_out`, the run's way to wait, moves it on at once, and fails the
    test once the waits pass WAIT_BUDGET_SECONDS."""

    def __init__(self):
        self.now = START_TIME
        self.waited = 0.0

    def __call__(self):
        return self.now

    def wait_out(self, seconds):
        self.waited += seconds
        if self.waited > WAIT_BUDGET_SECONDS:
            raise AssertionError(f"the run waited {self.waited} seconds, past the {WAIT_BUDGET_SECONDS} budget")
        self.now += seconds


def flat(cost):
    """A tariff charging every sent call cost."""

    def charge(number, model, prompt):
        return cost

    return charge


def whole_spec_dear():
    """A tariff charging a whole-spec call USD 1.0 and every other call 2^-20; whole-spec alone sends the
    specification, so its prompt alone holds the Kennel component's word."""

    def charge(number, model, prompt):
        return WHOLE_SPEC_COST if COMPONENT_WORD in prompt else SMALL_COST

    return charge


def moving_clock(clock, seconds, from_call, cost=TASK_COST):
    """A tariff that moves the clock on by seconds inside every sent call from call number from_call on."""

    def charge(number, model, prompt):
        if number >= from_call:
            clock.now += seconds
        return cost

    return charge


def provider_down_at(call_number, cost=TASK_COST):
    """A tariff whose call number call_number finds the pinned provider down: the pinned pause, nothing paid."""

    def charge(number, model, prompt):
        if number == call_number:
            raise RunPaused(model, PINNED[model], ConnectionError("the pinned provider refused the connection"))
        return cost

    return charge


class SentCalls:
    """The count of calls sent across a run's models."""

    def __init__(self):
        self.count = 0


class RunModel:
    """The pinned agent client as the run's pieces build it, answering every sent call with a plan."""

    def __init__(self, model, cost_log, cache, charge, sent):
        self.model = model
        self.meter = ModelMeter(
            cost_log, price_per_token=None, is_paid=True, model=model, provider=PINNED[model], is_stop_deferred=True
        )
        self.cache = cache
        self.charge = charge
        self.sent = sent

    def call(self, messages, tag="", tools=()):
        body = {
            "model": self.model,
            "messages": [message.to_wire() for message in messages],
            "tools": [tool.to_wire() for tool in tools],
        }
        cached = self.cache.get(CACHE_URL, body, tag)
        if cached is not None:
            return cached
        self.meter.check()
        self.sent.count += 1
        cost = self.charge(self.sent.count, self.model, prompt_text(messages))
        reply = Completion(
            content=PLAN,
            model=self.model,
            provider=PINNED[self.model],
            usage=Usage(prompt_tokens=PROMPT_TOKENS, output_tokens=OUTPUT_TOKENS, reasoning_tokens=None, cost=cost),
            tool_calls=(),
            finish_reason="stop",
            sent_at=SENT_AT,
            duration_seconds=CALL_SECONDS,
            attempts=1,
            from_cache=False,
        )
        self.cache.put(CACHE_URL, body, reply, tag)
        self.meter.record(cost, PROMPT_TOKENS + OUTPUT_TOKENS, model=self.model, provider=PINNED[self.model])
        return reply


def read_cost_rows(directory):
    """The rows of the run's cost log, in the order appended; none before the log exists."""
    path = directory / COSTS
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as log:
        return list(csv.DictReader(log, delimiter="\t"))


def read_rows(directory):
    """The run's appended rows, in the order appended."""
    lines = (directory / ROWS).read_text(encoding="utf-8").splitlines()
    return [RunRow.model_validate_json(line) for line in lines if line.strip()]


def read_state(directory):
    """The run's saved state."""
    return RunState.model_validate_json((directory / STATE).read_text(encoding="utf-8"))


def stage_file_name(stage):
    """The name of a stage's results file in the run directory's stages directory: the stage's name, spaces as
    underscores, with .json (Bundle, round 2)."""
    return stage.replace(" ", "_") + ".json"


def stage_files(directory):
    """The names of the stage results files the run directory holds now."""
    stages = directory / STAGES_DIR
    if not stages.is_dir():
        return frozenset()
    return frozenset(path.name for path in stages.iterdir())


def read_stage_result(directory, stage):
    """The results file the stage wrote when it ended."""
    path = directory / STAGES_DIR / stage_file_name(stage)
    return StageResult.model_validate_json(path.read_text(encoding="utf-8"))


def new_observed():
    """What the pieces note: `events` as (what, paid calls logged so far), `stage_files` as (what, the stage results
    files there at that moment), the row counts the two decisions received, and the balances the state held when the
    verdict writer ran."""
    return SimpleNamespace(events=[], stage_files=[], screen_rows=[], converge_rows=[], verdict_balances=[])


def build_pieces(
    directory,
    index,
    observed,
    *,
    charge,
    screen_choice=NO_RUNNER_UP,
    converge_choice=DEFAULT_ONLY,
    check_drift=lambda: None,
):
    """The pieces of a run in directory: one fixture index for every task and serialisation, a card and list naming
    the serialisation, so the minified arm's requests differ from the anchor's, and RunModel for every model."""
    sent = SentCalls()

    def note(what):
        observed.events.append((what, len(read_cost_rows(directory))))
        observed.stage_files.append((what, stage_files(directory)))

    def offline_check(progress):
        note("preflight")

    def verify_corpus():
        note("corpus")
        return []

    def read_balance():
        return START_BALANCE - sum(float(row["cost_usd"]) for row in read_cost_rows(directory))

    def run_drift_check():
        note("drift")
        check_drift()

    def run_stage_3a(path):
        note("stage 3a")

    def connect(model, cost_log, cache):
        return RunModel(model, cost_log, cache, charge, sent)

    def prepare(task, serialisation):
        def build_list(query):
            return f"LIST-{serialisation} for {query}"

        return TaskInputs(
            query=f"Open the kennel task {task} asks for",
            index=index,
            card=f"CARD-{serialisation} kennel registry, 3 operations",
            build_list=build_list,
        )

    def decide_screen(rows):
        note("screen decision")
        observed.screen_rows.append(len(rows))
        return screen_choice

    def decide_converge(rows):
        note("converge decision")
        observed.converge_rows.append(len(rows))
        return converge_choice

    def write_verdict(path):
        note("verdict")
        state = read_state(directory)
        observed.verdict_balances.append((state.balance_before, state.balance_after))

    return Pieces(
        preflight=[PreflightStep(name="offline check", work=offline_check)],
        verify_corpus=verify_corpus,
        read_balance=read_balance,
        check_drift=run_drift_check,
        run_stage_3a=run_stage_3a,
        connect=connect,
        prepare=prepare,
        prices={model: LISTED for model in CONVERGED},
        decide_screen=decide_screen,
        decide_converge=decide_converge,
        write_verdict=write_verdict,
    )


def build_run(directory, pieces, clock, task_sets, **cap):
    """A P3Run in directory over pieces, its clock and sleep the test's; the default cap unless `cap` is given."""
    reports = []
    return P3Run(directory, task_sets, pieces, clock=clock, sleep=clock.wait_out, report=reports.append, **cap)
