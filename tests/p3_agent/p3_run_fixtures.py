"""What the P3 run tests share (.epf3/spec/p3-agent-card.md, Behaviour 23, 27 and 34 to 39, Failure 46 and 47,
Addendum 4; Technical constraints: "the agent loop with a scripted fake model", "Tests use fixtures and a scripted fake
model only").

A run is built from fixture task sets (p3_agent.task_sets.TaskSets, sets "screen" and "converge") and
Pieces whose model is the one external boundary the surface declares (p3_agent.agent_task.AgentModel, built
by Pieces.connect). RunModel stands in for the pinned agent client: a request it has answered before, same
body and same tag, is answered from the run's response cache and paid nothing; every other reply returns a
plan at once, so each task is one model call, and is logged through a real ModelMeter over the run's cost log
with the model and its pinned provider, the stop deferred to the next call's check (ledger ruling 4). A
tariff decides each sent call's cost and may move the clock or raise the pinned pause; a reply rule decides
the plan.

Every plan is graded by the real PlanGrader over phase 0's own harness on a corpus holding the kennels
document in W-GURU and in W-BIG. Every task's one gold operation is GET /kennels; the plan that succeeds is
the request phase 0's selftest builds for it (Python's global random seeded first and restored after), and
the empty plan fails. The run's decisions are p3_agent.decision's over these graded rows.

Every other piece notes what happened in an Observed record, with the number of paid calls the run's cost
log held at that moment, and the step results and top-level files the run directory held then. Converge's
first task is noted when the run prepares it. The balance is OpenRouter's as a run sees it: the starting
credit less what the run's cost log holds. The run directory is the one p3_agent.verdict.read_run reads
(ROWS, MANIFEST, COST_LOG) with the run's own PROGRESS; a step's results are found as whatever JSON file
under the directory holds a StepResult for it, the bundle naming the results and not their file (ledger
ruling 15).

The clock reads what was last set and starts at 2100-01-01, so the 10 minutes after the last paid call that
settlement waits for have passed; the run's wait moves it on at once, and waits past 4 hours in all fail the test
rather than hold it (ledger ruling 8). Workload names are the eval package's (ledger ruling 1).
"""

import csv
import json
import random
from types import SimpleNamespace

from agent_fixtures import COMPONENT_WORD, KENNELS, KENNELS_NAME, SENT_AT, prompt_text
from pydantic import ValidationError

from jsonrag.preflight import PreflightStep
from jsonrag_eval.clients import ListedPrices
from jsonrag_eval.pinned import Completion, RunPaused, Usage
from jsonrag_eval.queries import GoldOp, Query
from jsonrag_eval.spend import ModelMeter
from p2_assembly.phase_0 import Phase0Task, load_phase_0
from p3_agent.decision import GradedRow
from p3_agent.plan_grading import PlanGrader, load_harnesses
from p3_agent.run import PROGRESS, P3Run, Pieces, Progress, StepResult, TaskInputs
from p3_agent.task_sets import TaskRow, TaskSets
from p3_agent.verdict import COST_LOG, MANIFEST, ROWS, Manifest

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

# Any two cells, for the slot tests, which name the lead and the runner-up themselves.
LEAD = "implicit"
RUNNER_UP = "hybrid"

# Every reply reports 600 prompt and 100 output tokens; Gemma, which the screen does not run, is listed at USD 1e-05
# a token each way, so a task priced at its listed prices costs 600 x 1e-05 + 100 x 1e-05 = USD 0.007.
PROMPT_TOKENS = 600
OUTPUT_TOKENS = 100
LISTED = ListedPrices(prompt=1e-05, completion=1e-05)
TASK_COST = 0.007
OVER_CAP_TASK_COST = 0.05
# The cap first_start_cap gives a fixture run started with no cap, so a first start's arithmetic does not rest on the
# run's own default (CAP_USD); a test that resumes with no cap given reads the manifest's cap, not this one.
FIXTURE_CAP = 8.0
# 2^-4: the 128th call brings the log to exactly the fixture cap, USD 8.00.
CAP_TASK_COST = 0.0625
CALL_SECONDS = 0.25

START_BALANCE = 100.0
START_TIME = 4_102_444_800.0
WAIT_BUDGET_SECONDS = 4 * 3600.0
CACHE_URL = "https://openrouter.ai/api/v1/chat/completions"

GOLD_METHOD = "GET"
GOLD_PATH = "/kennels"
GOLD_TEXT = "List every kennel"
PARAMETER_GROUPS = ("path_params", "query", "headers", "cookies")
MISSED_PLAN = '{"requests": []}'
# The screen task implicit and hybrid miss on DeepSeek under card_tools_leads.
LOSING_TASK = "screen-guru-000"


def build_tasks(prefix, per_workload):
    """per_workload w-guru and per_workload w-big tasks, taking turns, in the order a seed would leave them."""
    tasks = []
    for number in range(per_workload):
        tasks.append(TaskRow(id=f"{prefix}-guru-{number:03d}", workload=GURU, style="llm", operations=1))
        tasks.append(TaskRow(id=f"{prefix}-big-{number:03d}", workload=BIG, style="human", operations=1))
    return tasks


def build_task_sets(screen_per_workload=6, converge_per_workload=50):
    """The frozen sets: 12 screen tasks, so the first slice of 5 + 5 leaves 2, and 100 converge tasks by default."""
    eligible = screen_per_workload + converge_per_workload
    return TaskSets(
        seed=SEED,
        eligible={GURU: eligible, BIG: eligible},
        sets={
            "screen": build_tasks("screen", screen_per_workload),
            "converge": build_tasks("converge", converge_per_workload),
        },
    )


def query_text(task_id):
    """The query a task sends: it names the task, so a reply rule can tell the tasks apart."""
    return f"Open the kennel task {task_id} asks for"


def build_plan(phase_0):
    """The plan of the one request phase 0's selftest builds for GET /kennels. The selftest draws from Python's global
    random, so it is seeded first and its state restored after."""
    task = Phase0Task(LOSING_TASK, KENNELS_NAME, (GOLD_METHOD, GOLD_PATH), GOLD_TEXT)
    state = random.getstate()
    random.seed(SEED)
    try:
        request = phase_0.build_gold_request(task)
    finally:
        random.setstate(state)
    planned = {
        "method": request["method"],
        "path": request["path"],
        "params": {group: request[group] for group in PARAMETER_GROUPS if group in request},
        "body": request.get("body"),
    }
    return json.dumps({"requests": [planned]})


def build_harness(root):
    """Phase 0's harness over a corpus at root holding the kennels document in W-GURU and in W-BIG, the harness of each
    workload, and the plan that succeeds on every task."""
    for workload in (GURU, BIG):
        (root / workload).mkdir()
        (root / workload / KENNELS_NAME).write_text(json.dumps(KENNELS) + "\n", encoding="utf-8")
    phase_0 = load_phase_0(root)
    return SimpleNamespace(phase_0=phase_0, harnesses=load_harnesses(root), plan=build_plan(phase_0))


def build_query(task):
    """The task's query row: its one gold operation GET /kennels in the kennels document."""
    return Query(
        id=task["id"],
        workload=task["workload"],
        doc=KENNELS_NAME,
        style=task["style"],
        text=query_text(task["id"]),
        gold=(GoldOp(method=GOLD_METHOD, path=GOLD_PATH, files=(KENNELS_NAME,), equivalents=()),),
        gold_pointer=None,
        author="annotator-1",
        scope=(KENNELS_NAME,),
        quartile=1,
    )


def build_grader(harness, task_sets):
    """The plan grader of every task in the sets, over the harness."""
    queries = {task["id"]: build_query(task) for name in ("screen", "converge") for task in task_sets["sets"][name]}
    return PlanGrader(harness.phase_0, queries, harness.harnesses)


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


def always(plan):
    """A reply rule answering every call with plan."""

    def reply(model, prompt):
        return plan

    return reply


def card_tools_leads(plan):
    """A reply rule under which card+tools, the one cell whose prompt holds the card and no list, succeeds on every
    task and so leads; implicit and hybrid, whose prompts hold the card and the list, miss LOSING_TASK on DeepSeek
    alone, one task behind the lead on one model, so the best of them is a runner-up unresolved against the lead;
    explicit, retriever-tool and explicit-pointers, whose prompts hold neither, miss every task. whole-spec, whose
    prompt alone holds the Kennel component's word, succeeds on every task and still cannot lead or be the runner-up
    (spec 24)."""

    def reply(model, prompt):
        if COMPONENT_WORD in prompt:
            return plan
        has_card = "CARD-" in prompt
        has_list = "LIST-" in prompt
        if has_card and not has_list:
            return plan
        if has_card and has_list:
            return MISSED_PLAN if model == DEEPSEEK and LOSING_TASK in prompt else plan
        return MISSED_PLAN

    return reply


class SentCalls:
    """The count of calls sent across a run's models."""

    def __init__(self):
        self.count = 0


class RunModel:
    """The pinned agent client as the run's pieces build it, answering every sent call with the reply rule's plan."""

    def __init__(self, model, cost_log, cache, charge, reply, sent):
        self.model = model
        self.meter = ModelMeter(
            cost_log, price_per_token=None, is_paid=True, model=model, provider=PINNED[model], is_stop_deferred=True
        )
        self.cache = cache
        self.charge = charge
        self.reply = reply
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
        prompt = prompt_text(messages)
        cost = self.charge(self.sent.count, self.model, prompt)
        reply = Completion(
            content=self.reply(self.model, prompt),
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
    path = directory / COST_LOG
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as log:
        return list(csv.DictReader(log, delimiter="\t"))


def read_rows(directory):
    """The run's graded rows, in the order appended; none before the rows file exists."""
    path = directory / ROWS
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [GradedRow.model_validate_json(line) for line in lines if line.strip()]


def read_progress(directory):
    """The steps the run has saved as finished."""
    return Progress.model_validate_json((directory / PROGRESS).read_text(encoding="utf-8"))


def read_manifest(directory):
    """The run's manifest as the verdict reads it."""
    return Manifest.model_validate_json((directory / MANIFEST).read_text(encoding="utf-8"))


def step_results(directory):
    """Every step's results the run directory holds now, by step: each JSON file under it that holds a StepResult, or
    a list of them."""
    found = {}
    for path in sorted(directory.rglob("*.json")):
        try:
            held = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        for item in held if isinstance(held, list) else [held]:
            try:
                result = StepResult.model_validate(item)
            except ValidationError:
                continue
            found[result.step] = result
    return found


def new_observed():
    """What the pieces note: `events` as (what, paid calls logged so far), `on_disk` as what -> the step results and the
    top-level file names there at that moment, and the balances the manifest held when the verdict writer ran."""
    return SimpleNamespace(events=[], on_disk={}, verdict_balances=[])


def build_pieces(directory, index, harness, task_sets, observed, *, charge, reply=None, check_drift=lambda: None):
    """The pieces of a run in directory over task_sets: one fixture index for every task and serialisation, a card and
    list naming the serialisation, so the minified arm's requests differ from the anchor's, RunModel for every model
    answering by reply (the succeeding plan by default), and the plan grader of every task."""
    sent = SentCalls()
    answer = reply if reply is not None else always(harness.plan)

    def note(what):
        observed.events.append((what, len(read_cost_rows(directory))))
        files = frozenset(path.name for path in directory.iterdir())
        observed.on_disk[what] = SimpleNamespace(steps=frozenset(step_results(directory)), files=files)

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
        return RunModel(model, cost_log, cache, charge, answer, sent)

    def prepare(task, serialisation):
        if task.startswith("converge-") and "converge" not in observed.on_disk:
            note("converge")

        def build_list(query):
            return f"LIST-{serialisation} for {query}"

        return TaskInputs(
            query=query_text(task),
            index=index,
            card=f"CARD-{serialisation} kennel registry, 3 operations",
            build_list=build_list,
        )

    def build_manifest():
        return Manifest(
            commit="a" * 40,
            schema_versions={},
            corpus_digest="b" * 64,
            model_revisions={},
            config="",
            cost_usd=0.0,
            credit_before=0.0,
            credit_after=0.0,
            diagnostics={},
            status="partial",
            cap_usd=0.0,
        )

    def write_verdict(path):
        note("verdict")
        manifest = read_manifest(directory)
        observed.verdict_balances.append((manifest.credit_before, manifest.credit_after))

    return Pieces(
        preflight=[PreflightStep(name="offline check", work=offline_check)],
        verify_corpus=verify_corpus,
        read_balance=read_balance,
        check_drift=run_drift_check,
        run_stage_3a=run_stage_3a,
        connect=connect,
        prepare=prepare,
        prices={model: LISTED for model in CONVERGED},
        grader=build_grader(harness, task_sets),
        build_manifest=build_manifest,
        write_verdict=write_verdict,
    )


def first_start_cap(directory, cap):
    """The keyword arguments with the fixture cap added on a first start with no cap given; a resume with none keeps
    the manifest's, as the run's own default does."""
    if "cap" in cap or (directory / MANIFEST).exists():
        return cap
    return {**cap, "cap": FIXTURE_CAP}


def build_run(directory, pieces, clock, task_sets, **cap):
    """A P3Run in directory over pieces, its clock and sleep the test's; the fixture cap unless `cap` is given."""
    reports = []
    cap = first_start_cap(directory, cap)
    return P3Run(directory, task_sets, pieces, clock=clock, sleep=clock.wait_out, report=reports.append, **cap)
