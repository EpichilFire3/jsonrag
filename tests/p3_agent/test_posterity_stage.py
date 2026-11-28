"""The posterity stage after converge (.epf3/spec/p3-agent-card.md, Addendum 1 requirements 62, 63 and 65, Addendum 4
requirement 73; ticket #107 criteria 1 and 2).

Requirement 62: after converge's decision the default configuration chosen by converge runs, in its own serialisation,
with a 16k rank-greedy list, on 50 W-BIG converge tasks drawn by the recorded seed, on DeepSeek only. Requirement 63: it
runs only when the default builds a list (implicit, hybrid or retriever-tool); for explicit or card+tools it is recorded
as not applicable. Requirement 65: when its projection is over the remaining cap it is skipped, never paused, and the run
finishes without it. The ruling of ticket #107 on requirement 65: at the cap or a stage limit the stage stops, keeps its
rows and is recorded as cut short, which the verdict shows, and the run finishes with converge's choice; its projection
prices the 16k list on every turn it is sent.

Every run is the fixture run of p3_run_fixtures.py (12 screen tasks, 100 converge tasks, one model call a task at USD
0.007) with a reply rule that makes one cell lead alone, every other cell missing every task, so no runner-up is carried
and converge's default is the lead in unquoted (the minified cell succeeds on the same tasks, so it is not clearly
better):

- implicit leads: a call whose prompt holds the list and that offers no tool succeeds (implicit, the one cell that
  injects the list and has no tools; hybrid holds the list and has tools).
- card+tools leads: a prompt holding the card and no list succeeds (card+tools, the one such cell; whole-spec's prompt,
  which holds the Kennel component's word, is left out).

Spend before posterity: 168 screen and 900 converge calls at USD 0.007, USD 7.476. Under a cap of USD 7.50 the first
slice's projection (28 x 0.007 + 600 x 0.007 + 300 Gemma tasks at its listed 700 x 1e-05 = 6.496) fits the 6.52 left and
converge's (6.3) the 6.324 left; after converge USD 0.024 is left, under any projection of 50 posterity tasks priced at
no less than the screen's USD 0.007 a task (0.35). Under a cap of USD 100 posterity fits whatever its list adds.

The slot test builds a run over 104 converge tasks (52 each), so the 50 W-BIG tasks are a draw.

The list test runs the implicit-led run under USD 100 with every task's list built as the recorded run's are, a
size-class list (p3_agent.agent_task.size_class_list) whose class pair is 8k rank-greedy for both classes, the largest
selectable pair (requirement 57). Its specification is a hand document through the real adapter with one ranked result,
GET /LIST-kennels, whose description opens with a marker word and holds 9,000 words of "hello", one o200k_base token
each (tests/p3_agent/test_size_class_cell_lists.py): a render of 9,000 tokens and a little more. Under requirement 61
it does not fit 8k (or 4k), so every list at the chosen pair shows it as a one-line stub, its path and no marker; under
16k equal split it exceeds its 1,600 share (16,000 / 10) and is a stub too; under 16k rank-greedy it fits and is sent
unexpanded, marker and all. Its path holds "LIST-", so the reply rule finds the list in either form and implicit leads.
The 168 screen and 900 converge calls are sent first, the 50 posterity calls after them. Every query ranks that one
result, so each list the test builds renders it once per ranking and answers every later query from that render.

Cut short at the cap: the implicit-led run under USD 30.00 whose posterity calls cost USD 0.50 each. The projection of
50 posterity tasks (8.35, below) fits the 22.524 left after converge; the 46th posterity call brings the log to
7.476 + 46 x 0.5 = 30.476, the first at or over the cap (45 leave it at 29.976), that call returns its reply and the
next one stops: 46 posterity rows kept. Cut short at a stage limit: the implicit-led run under USD 100 whose 11th
posterity call moves the clock on an hour, past the stall time and any wall-clock limit of the stage: the 10 rows before
it are kept, and the stage stops before its 50th.

Priced per turn: a run under USD 19.644 in which hybrid leads alone. On a screen task hybrid, the one cell whose first
prompt holds the list and that offers tools, answers its first turn with one find_operations call and its second, after
the tool's reply, with the plan; on a converge task it answers at once. Every other cell misses every task. The screen
pays 168 + 24 calls (hybrid's 24 rows two turns each) and converge 900, USD 7.644 at 0.007, leaving USD 12.00 after
converge. The 16k list is 16,000 prompt tokens at DeepSeek's listed USD 1e-05 a token, USD 0.16 a turn. A task's turns
are the LLM calls its screen rows recorded (AgentRow.llm_calls), each call charged 0.007. Implicit's screen rows made
one call: 50 x (0.007 + 1 x 0.16) = USD 8.35. Hybrid's made two: 50 x (0.014 + 2 x 0.16) = USD 16.70, over the 12.00
left, so posterity is skipped; priced once a task it would be 50 x (0.014 + 0.16) = 8.70 and would run.

At the tool-call limit: a run under USD 5.00 in which hybrid answers every turn of a screen task with a find_operations
call, so each of its screen tasks runs to the tool-call limit, 16 LLM calls (the agent_task contract); implicit
succeeds. Its first slice pays 120 + 20 x 16 = 440 calls, USD 3.08, and converge alone (900 tasks at no less than
0.007, 6.30) is over the 1.92 left, so the run pauses at the first slice's projection and the screen rows are the first
slice's. Hybrid's posterity projection is 50 x (16 x 0.007 + 16 x 0.16) = USD 133.60.

An outage inside posterity: the implicit-led run under USD 30.00 whose 11th posterity call finds the pinned provider
down (p3_run_fixtures.provider_down_at, nothing paid). The run pauses in the posterity stage on the provider, keeping
the 10 posterity rows before it, and is not cut short; resumed under the cap in force, the response cache answers the
1,078 calls already paid and the stage sends its 40 calls left: 50 posterity rows, 1,118 paid calls, recorded as run.
The resume runs over a copy of the paused directory, so the paused one stays as the pause left it.

Resumed when what is left no longer fits: a second copy of the paused outage run resumed under USD 7.60. The 1,078 calls
paid at 0.007 are USD 7.546, so USD 0.054 is left, under the 40 posterity tasks left at no less than the screen's USD
0.007 a task (0.28), whatever the 16k list adds. The stage already holds 10 rows, so under requirement 65 and the
ruling it is not skipped and does not pause: it stops, keeps its 10 rows, is recorded as cut short, sends no call, and
the run finishes complete with converge's choice.
"""

import copy
import shutil
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest
from agent_fixtures import COMPONENT_WORD, FIND_ARGUMENTS, SENT_AT
from p3_run_fixtures import (
    BIG,
    CACHE_URL,
    CALL_SECONDS,
    DEEPSEEK,
    MISSED_PLAN,
    OUTPUT_TOKENS,
    PINNED,
    PROMPT_TOKENS,
    TASK_COST,
    RunClock,
    RunModel,
    SentCalls,
    always,
    build_harness,
    build_pieces,
    build_run,
    build_task_sets,
    flat,
    moving_clock,
    new_observed,
    provider_down_at,
    read_cost_rows,
    read_rows,
)

from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.pinned import Completion, ToolCall, Usage
from p3_agent.agent_task import SizeClassList
from p3_agent.decision import decide
from p3_agent.run import PAUSE
from p3_agent.stage_3a import Choice
from p3_agent.verdict import Posterity, read_posterity, read_run, render_verdict

pytestmark = pytest.mark.usefixtures("no_hosted_endpoint")

IMPLICIT = "implicit"
CARD_TOOLS = "card+tools"
POSTERITY_TASKS = 50
CONVERGE_BIG_IDS = frozenset(f"converge-big-{number:03d}" for number in range(50))
SCREEN_CALLS = 168
# 168 screen + 900 converge calls: the run before posterity.
CALLS_BEFORE_POSTERITY = 1068
TIGHT_CAP = 7.5
WIDE_CAP = 100.0

CUT_CAP = 30.0
DEAR_POSTERITY_COST = 0.5
# 7.476 + 46 x 0.5 = 30.476, the first posterity call at or over USD 30.00.
ROWS_AT_THE_CAP = 46
# The posterity call that moves the clock on an hour, and the rows before it.
LIMIT_CALL = CALLS_BEFORE_POSTERITY + 11
ROWS_BEFORE_THE_LIMIT = 10
HOUR_SECONDS = 3600.0

HYBRID = "hybrid"
# USD 7.644 before posterity and 12.00 left.
TURNS_CAP = 19.644
# The 16k list: 16,000 prompt tokens at DeepSeek's listed USD 1e-05 a token, on every turn it is sent.
LIST_TURN_COST = 0.16
# The LLM calls of a task at the tool-call limit; the run under USD 5.00 pauses at the first slice's projection.
LIMIT_TURNS = 16
LIMIT_TURNS_CAP = 5.0

# The 11th posterity call finds the pinned provider down; the 10 rows before it are kept.
OUTAGE_CAP = 30.0
OUTAGE_CALL = CALLS_BEFORE_POSTERITY + 11
ROWS_BEFORE_THE_OUTAGE = 10
# 1,068 calls before posterity and 50 posterity calls, none paid twice.
CALLS_WITH_POSTERITY = CALLS_BEFORE_POSTERITY + POSTERITY_TASKS
# The outage run resumed under USD 7.60: 1,078 calls paid at 0.007, USD 7.546, leave USD 0.054, under the 40 posterity
# tasks left at no less than the screen's USD 0.007 a task (0.28).
UNFITTING_CAP = 7.6
UNFITTING_LEFT = 0.054
CALLS_BEFORE_THE_OUTAGE = OUTAGE_CALL - 1

LIST_DOCUMENT_NAME = "kennel-posterity-list.json"
LIST_DOCUMENT_SHA = "8c9d0e1f2a3b4c5d8c9d0e1f2a3b4c5d8c9d0e1f2a3b4c5d8c9d0e1f2a3b4c5d"
LIST_MARKER = "Fernhollow"
LIST_RESULT_WORDS = 9000
LIST_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Posterity List", "version": "1.0.0"},
    "paths": {
        "/LIST-kennels": {
            "get": {
                "operationId": "listPosterityKennels",
                "summary": "List the kennels on record",
                "description": f"{LIST_MARKER} " + " ".join(["hello"] * LIST_RESULT_WORDS),
                "responses": {"200": {"description": "ok"}},
            }
        }
    },
}
# 8k rank-greedy for both size classes: the chosen pair of every list outside the posterity stage.
CHOSEN_PAIRS = (
    Choice(size_class="small", budget=8_000, rule="rank-greedy", is_fallback=False),
    Choice(size_class="large", budget=8_000, rule="rank-greedy", is_fallback=False),
)


class ToolAwareModel(RunModel):
    """RunModel whose reply rule also reads whether the call offers tools: rule(prompt, has_tools) gives the plan."""

    def __init__(self, model, cost_log, cache, charge, rule, sent):
        super().__init__(model, cost_log, cache, charge, always(MISSED_PLAN), sent)
        self.rule = rule

    def call(self, messages, tag="", tools=()):
        has_tools = bool(tuple(tools))
        rule = self.rule
        self.reply = lambda model, prompt: rule(prompt, has_tools)
        return super().call(messages, tag, tools)


TOOL_TURN = None


class TwoTurnModel(RunModel):
    """RunModel whose reply rule, rule(prompt, has_tools, has_tool_reply), gives the plan or TOOL_TURN, a turn of one
    find_operations call; each turn is a call sent, charged and logged as RunModel's are."""

    def __init__(self, model, cost_log, cache, charge, rule, sent):
        super().__init__(model, cost_log, cache, charge, always(MISSED_PLAN), sent)
        self.rule = rule

    def call(self, messages, tag="", tools=()):
        tools = tuple(tools)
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
        prompt = "\n".join(message.content or "" for message in messages)
        cost = self.charge(self.sent.count, self.model, prompt)
        answer = self.rule(prompt, bool(tools), any(message.role == "tool" for message in messages))
        if answer is TOOL_TURN:
            tool_calls = (ToolCall(id=f"call-{self.sent.count}", name="find_operations", arguments=FIND_ARGUMENTS),)
        else:
            tool_calls = ()
        reply = Completion(
            content=answer if answer is not TOOL_TURN else "",
            model=self.model,
            provider=PINNED[self.model],
            usage=Usage(prompt_tokens=PROMPT_TOKENS, output_tokens=OUTPUT_TOKENS, reasoning_tokens=None, cost=cost),
            tool_calls=tool_calls,
            finish_reason="tool_calls" if tool_calls else "stop",
            sent_at=SENT_AT,
            duration_seconds=CALL_SECONDS,
            attempts=1,
            from_cache=False,
        )
        self.cache.put(CACHE_URL, body, reply, tag)
        self.meter.record(cost, PROMPT_TOKENS + OUTPUT_TOKENS, model=self.model, provider=PINNED[self.model])
        return reply


def hybrid_leads_in_two_turns(plan):
    """The list in the first prompt and tools offered: hybrid alone succeeds, on a screen task after one tool turn."""

    def rule(prompt, has_tools, has_tool_reply):
        if "LIST-" not in prompt:
            return MISSED_PLAN
        if has_tool_reply:
            return plan
        if not has_tools:
            return MISSED_PLAN
        return TOOL_TURN if "screen-" in prompt else plan

    return rule


def hybrid_runs_to_the_tool_call_limit(plan):
    """The list in the prompt: with no tool offered implicit succeeds; with tools offered hybrid answers every turn of
    a screen task with a tool call, so each of its screen tasks runs to the tool-call limit."""

    def rule(prompt, has_tools, has_tool_reply):
        if "LIST-" not in prompt:
            return MISSED_PLAN
        if not has_tools:
            return plan
        return TOOL_TURN if "screen-" in prompt else MISSED_PLAN

    return rule


def dear_posterity(cost):
    """A tariff charging TASK_COST for every call before posterity and cost for every posterity call."""

    def charge(number, model, prompt):
        return cost if number > CALLS_BEFORE_POSTERITY else TASK_COST

    return charge


def implicit_leads(plan):
    """The list in the prompt and no tool offered: implicit alone succeeds."""

    def rule(prompt, has_tools):
        return plan if "LIST-" in prompt and not has_tools else MISSED_PLAN

    return rule


def card_tools_leads_alone(plan):
    """The card in the prompt and no list (whole-spec's prompt left out): card+tools alone succeeds."""

    def rule(prompt, has_tools):
        if COMPONENT_WORD in prompt:
            return MISSED_PLAN
        return plan if "CARD-" in prompt and "LIST-" not in prompt else MISSED_PLAN

    return rule


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    """Phase 0's harness over the kennels corpus, and the plan it grades a success."""
    return build_harness(tmp_path_factory.mktemp("posterity-corpus"))


def run_with_lead(directory, index, harness, rule, cap, charge=None, clock=None, client=ToolAwareModel):
    """A fixture run in directory under cap whose client answers by rule, at USD 0.007 a call unless charge is given."""
    task_sets = build_task_sets()
    sent = SentCalls()
    charge = charge if charge is not None else flat(TASK_COST)
    clock = clock if clock is not None else RunClock()
    pieces = build_pieces(directory, index, harness, task_sets, new_observed(), charge=charge)

    def connect(model, cost_log, cache):
        return client(model, cost_log, cache, charge, rule, sent)

    run = build_run(directory, replace(pieces, connect=connect), clock, task_sets, cap=cap)
    outcome = run.run()
    return SimpleNamespace(directory=directory, outcome=outcome, run=run)


@pytest.fixture(scope="module")
def implicit_run(tmp_path_factory, kennels_index, harness):
    """A run under USD 100 whose converge default is implicit, a cell that builds a list."""
    directory = tmp_path_factory.mktemp("posterity-implicit")
    return run_with_lead(directory, kennels_index, harness, implicit_leads(harness.plan), WIDE_CAP)


@pytest.fixture(scope="module")
def card_tools_run(tmp_path_factory, kennels_index, harness):
    """A run under USD 100 whose converge default is card+tools, a cell that builds no list."""
    directory = tmp_path_factory.mktemp("posterity-card-tools")
    return run_with_lead(directory, kennels_index, harness, card_tools_leads_alone(harness.plan), WIDE_CAP)


@pytest.fixture(scope="module")
def tight_run(tmp_path_factory, kennels_index, harness):
    """A run under USD 7.50 whose converge default is implicit and whose remaining cap after converge is USD 0.024."""
    directory = tmp_path_factory.mktemp("posterity-tight")
    return run_with_lead(directory, kennels_index, harness, implicit_leads(harness.plan), TIGHT_CAP)


@pytest.fixture(scope="module")
def cap_cut_run(tmp_path_factory, kennels_index, harness):
    """A run under USD 30.00 whose converge default is implicit and whose posterity calls cost USD 0.50 each."""
    directory = tmp_path_factory.mktemp("posterity-cut-at-the-cap")
    charge = dear_posterity(DEAR_POSTERITY_COST)
    return run_with_lead(directory, kennels_index, harness, implicit_leads(harness.plan), CUT_CAP, charge=charge)


@pytest.fixture(scope="module")
def limit_cut_run(tmp_path_factory, kennels_index, harness):
    """A run under USD 100 whose converge default is implicit and whose 11th posterity call moves the clock an hour."""
    directory = tmp_path_factory.mktemp("posterity-cut-at-a-stage-limit")
    clock = RunClock()
    charge = moving_clock(clock, HOUR_SECONDS, from_call=LIMIT_CALL)
    rule = implicit_leads(harness.plan)
    return run_with_lead(directory, kennels_index, harness, rule, WIDE_CAP, charge=charge, clock=clock)


@pytest.fixture(scope="module")
def two_turn_run(tmp_path_factory, kennels_index, harness):
    """A run under USD 19.644 whose converge default is hybrid, its screen rows two turns a task."""
    directory = tmp_path_factory.mktemp("posterity-two-turns")
    rule = hybrid_leads_in_two_turns(harness.plan)
    return run_with_lead(directory, kennels_index, harness, rule, TURNS_CAP, client=TwoTurnModel)


@pytest.fixture(scope="module")
def limit_turn_run(tmp_path_factory, kennels_index, harness):
    """A run under USD 5.00 whose hybrid screen tasks each run to the tool-call limit, paused at the first slice."""
    directory = tmp_path_factory.mktemp("posterity-tool-call-limit")
    rule = hybrid_runs_to_the_tool_call_limit(harness.plan)
    return run_with_lead(directory, kennels_index, harness, rule, LIMIT_TURNS_CAP, client=TwoTurnModel)


@pytest.fixture(scope="module")
def outage_run(tmp_path_factory, kennels_index, harness):
    """A run under USD 30.00 led by implicit whose 11th posterity call finds the pinned provider down."""
    directory = tmp_path_factory.mktemp("posterity-provider-down")
    charge = provider_down_at(OUTAGE_CALL)
    return run_with_lead(directory, kennels_index, harness, implicit_leads(harness.plan), OUTAGE_CAP, charge=charge)


@pytest.fixture(scope="module")
def resumed_outage_run(tmp_path_factory, kennels_index, harness, outage_run):
    """The outage run resumed under the cap in force, over a copy of its paused directory, the provider back."""
    directory = tmp_path_factory.mktemp("posterity-provider-back") / "run"
    shutil.copytree(outage_run.directory, directory)
    return run_with_lead(directory, kennels_index, harness, implicit_leads(harness.plan), None)


@pytest.fixture(scope="module")
def unfitting_outage_run(tmp_path_factory, kennels_index, harness, outage_run):
    """The outage run resumed under USD 7.60, over a copy of its paused directory: USD 0.054 left, which the 40
    posterity tasks left no longer fit."""
    directory = tmp_path_factory.mktemp("posterity-provider-back-unfitting") / "run"
    shutil.copytree(outage_run.directory, directory)
    return run_with_lead(directory, kennels_index, harness, implicit_leads(harness.plan), UNFITTING_CAP)


class OnceRenderedList(SizeClassList):
    """A SizeClassList that builds its entries and its text once per ranking and answers every query ranked the same
    from them, so the 9,000-token result is not rendered again on each of the run's calls."""

    def __init__(self, graph, choices, rank, serialisation="unquoted"):
        super().__init__(graph, choices, rank, serialisation=serialisation)
        self._once_rank = rank
        self._once_entries = {}
        self._once_texts = {}

    def entries(self, query):
        ranking = tuple(self._once_rank(query))
        if ranking not in self._once_entries:
            self._once_entries[ranking] = super().entries(query)
        return list(self._once_entries[ranking])

    def __call__(self, query):
        ranking = tuple(self._once_rank(query))
        if ranking not in self._once_texts:
            self._once_texts[ranking] = super().__call__(query)
        return self._once_texts[ranking]


def with_size_class_lists(prepare, graph):
    """prepare with every task's list a size-class list over graph at CHOSEN_PAIRS, in the task's serialisation."""
    ranking = [f"{LIST_DOCUMENT_NAME}#/paths/~1LIST-kennels/get"]
    lists = {}

    def rank(query):
        return ranking

    def prepare_with_list(task, serialisation):
        if serialisation not in lists:
            lists[serialisation] = OnceRenderedList(graph, CHOSEN_PAIRS, rank, serialisation=serialisation)
        return prepare(task, serialisation)._replace(build_list=lists[serialisation])

    return prepare_with_list


@pytest.fixture(scope="module")
def size_class_list_prompts(tmp_path_factory, kennels_index, harness):
    """Every prompt sent, in order, by an implicit-led run under USD 100 whose lists are size-class lists."""
    directory = tmp_path_factory.mktemp("posterity-size-class-lists")
    graph = OpenApiAdapter().build(copy.deepcopy(LIST_DOCUMENT), LIST_DOCUMENT_NAME, LIST_DOCUMENT_SHA)
    task_sets = build_task_sets()
    sent = SentCalls()
    prompts = []

    def charge(number, model, prompt):
        prompts.append(prompt)
        return TASK_COST

    pieces = build_pieces(directory, kennels_index, harness, task_sets, new_observed(), charge=charge)
    rule = implicit_leads(harness.plan)

    def connect(model, cost_log, cache):
        return ToolAwareModel(model, cost_log, cache, charge, rule, sent)

    prepare = with_size_class_lists(pieces.prepare, graph)
    run = build_run(directory, replace(pieces, connect=connect, prepare=prepare), RunClock(), task_sets, cap=WIDE_CAP)
    run.run()
    return prompts


def posterity_rows(directory):
    """The run's rows of the posterity stage."""
    return [row for row in read_rows(directory) if row.stage == "posterity"]


@pytest.fixture
def unstarted_run(tmp_path, kennels_index, harness):
    """A run over 12 screen and 104 converge tasks, not started."""
    task_sets = build_task_sets(converge_per_workload=52)
    pieces = build_pieces(tmp_path, kennels_index, harness, task_sets, new_observed(), charge=flat(TASK_COST))
    return build_run(tmp_path, pieces, RunClock(), task_sets)


def test_posterity_slots_run_the_default_on_50_w_big_converge_tasks_on_deepseek_alone(unstarted_run):
    slots = unstarted_run.posterity_slots(IMPLICIT)
    placed = Counter((slot.arm.cell, slot.model, slot.task["workload"]) for slot in slots)
    assert placed == {(IMPLICIT, DEEPSEEK, BIG): POSTERITY_TASKS}


def test_posterity_slots_draw_50_distinct_tasks_from_the_w_big_converge_set(unstarted_run):
    slots = unstarted_run.posterity_slots(IMPLICIT)
    drawn = {slot.task["id"] for slot in slots}
    converge_big = {f"converge-big-{number:03d}" for number in range(52)}
    assert (len(drawn), drawn <= converge_big) == (POSTERITY_TASKS, True)


def test_posterity_slots_belong_to_the_posterity_stage(unstarted_run):
    slots = unstarted_run.posterity_slots(IMPLICIT)
    assert {slot.arm.stage for slot in slots} == {"posterity"}


def test_list_building_default_under_the_cap_runs_50_posterity_rows_on_deepseek(implicit_run):
    rows = posterity_rows(implicit_run.directory)
    placed = Counter((row.agent.cell, row.agent.model, row.workload) for row in rows)
    assert placed == {(IMPLICIT, DEEPSEEK, BIG): POSTERITY_TASKS}


def test_posterity_rows_run_the_default_in_its_own_serialisation(implicit_run):
    rows = posterity_rows(implicit_run.directory)
    assert {row.serialisation for row in rows} == {"unquoted"}


def test_posterity_rows_are_the_w_big_converge_tasks(implicit_run):
    rows = posterity_rows(implicit_run.directory)
    assert {row.agent.task for row in rows} == CONVERGE_BIG_IDS


def test_posterity_rows_are_sent_with_the_16k_rank_greedy_list_not_the_chosen_pair_s(size_class_list_prompts):
    converge = {LIST_MARKER in prompt for prompt in size_class_list_prompts[SCREEN_CALLS:CALLS_BEFORE_POSTERITY]}
    posterity = [LIST_MARKER in prompt for prompt in size_class_list_prompts[CALLS_BEFORE_POSTERITY:]]
    assert (converge, posterity) == ({False}, [True] * POSTERITY_TASKS)


def test_posterity_stage_pays_one_call_per_posterity_task(implicit_run):
    assert len(read_cost_rows(implicit_run.directory)) == CALLS_BEFORE_POSTERITY + POSTERITY_TASKS


def test_run_with_a_posterity_stage_ends_complete(implicit_run):
    assert implicit_run.outcome.state == "complete"


def test_posterity_record_names_converge_s_default(implicit_run):
    posterity = read_posterity(implicit_run.directory)
    assert (posterity.label if posterity is not None else None) == IMPLICIT


def test_list_building_default_under_the_cap_records_the_posterity_stage_as_run(implicit_run):
    posterity = read_posterity(implicit_run.directory)
    assert (posterity.state if posterity is not None else None) == "run"


def test_card_tools_default_records_the_posterity_stage_as_not_applicable(card_tools_run):
    posterity = read_posterity(card_tools_run.directory)
    assert (posterity.state if posterity is not None else None) == "not applicable"


def test_posterity_over_the_remaining_cap_is_recorded_as_skipped(tight_run):
    posterity = read_posterity(tight_run.directory)
    assert (posterity.state if posterity is not None else None) == "skipped"


def test_card_tools_default_runs_no_posterity_row(card_tools_run):
    assert posterity_rows(card_tools_run.directory) == []


def test_card_tools_default_run_ends_complete(card_tools_run):
    assert card_tools_run.outcome.state == "complete"


def test_card_tools_default_pays_no_posterity_call(card_tools_run):
    assert len(read_cost_rows(card_tools_run.directory)) == CALLS_BEFORE_POSTERITY


def test_posterity_over_the_remaining_cap_runs_no_posterity_row(tight_run):
    assert posterity_rows(tight_run.directory) == []


def test_posterity_over_the_remaining_cap_never_pauses_the_run(tight_run):
    assert tight_run.outcome.state == "complete"


def test_posterity_over_the_remaining_cap_pays_no_posterity_call(tight_run):
    assert len(read_cost_rows(tight_run.directory)) == CALLS_BEFORE_POSTERITY


def recorded_state(directory):
    """The posterity record's state, None when there is no record."""
    posterity = read_posterity(directory)
    return posterity.state if posterity is not None else None


def converge_default(ended):
    """Converge's default as the decision rules give it over the run's rows and its status; None when they choose
    nothing."""
    decision = decide(read_rows(ended.directory), ended.outcome)
    return decision.converge.default if decision.converge is not None else None


def verdict_text(directory, posterity):
    """The run's verdict over what its directory records, with posterity as the stage's record, in lower case."""
    rows, status, spend, choices = read_run(directory)
    return render_verdict(rows, status, spend, choices, posterity=posterity).lower()


def test_posterity_at_the_cap_is_recorded_as_cut_short(cap_cut_run):
    assert recorded_state(cap_cut_run.directory) == "cut short"


def test_posterity_at_the_cap_keeps_its_rows_so_far(cap_cut_run):
    assert len(posterity_rows(cap_cut_run.directory)) == ROWS_AT_THE_CAP


def test_posterity_at_the_cap_ends_the_run_complete(cap_cut_run):
    assert cap_cut_run.outcome.state == "complete"


def test_posterity_at_the_cap_leaves_no_pause(cap_cut_run):
    assert (cap_cut_run.directory / PAUSE).exists() is False


def test_posterity_at_the_cap_keeps_converge_s_choice(cap_cut_run):
    assert converge_default(cap_cut_run) == IMPLICIT


def test_verdict_shows_the_posterity_stage_cut_short(cap_cut_run):
    directory = cap_cut_run.directory
    shown = "cut short" in verdict_text(directory, read_posterity(directory))
    shown_when_run = "cut short" in verdict_text(directory, Posterity(state="run", label=IMPLICIT, detail=""))
    assert (shown, shown_when_run) == (True, False)


def test_posterity_at_a_stage_limit_is_recorded_as_cut_short(limit_cut_run):
    assert recorded_state(limit_cut_run.directory) == "cut short"


def test_posterity_at_a_stage_limit_keeps_its_rows_so_far(limit_cut_run):
    kept = len(posterity_rows(limit_cut_run.directory))
    assert (kept >= ROWS_BEFORE_THE_LIMIT, kept < POSTERITY_TASKS) == (True, True)


def test_posterity_at_a_stage_limit_ends_the_run_complete(limit_cut_run):
    assert limit_cut_run.outcome.state == "complete"


def test_posterity_at_a_stage_limit_leaves_no_pause(limit_cut_run):
    assert (limit_cut_run.directory / PAUSE).exists() is False


def test_posterity_at_a_stage_limit_keeps_converge_s_choice(limit_cut_run):
    assert converge_default(limit_cut_run) == IMPLICIT


def turns_of(run, cell):
    """The LLM calls the cell's screen rows recorded, on average: the turns a task of the cell sends the list."""
    rows = run.screen_rows([cell])
    return sum(row.llm_calls for row in rows) / len(rows)


def per_turn_projection(turns):
    """50 posterity tasks, each the screen's measured cost (TASK_COST a call) plus the 16k list on every turn."""
    return POSTERITY_TASKS * turns * (TASK_COST + LIST_TURN_COST)


def posterity_cost(run, cell):
    """The projected cost of the posterity stage with cell as its default."""
    return run.project_posterity(run.posterity_slots(cell)).cost


def test_posterity_projection_prices_the_16k_list_on_every_turn_a_task_sends_it(two_turn_run):
    run = two_turn_run.run
    turns = (turns_of(run, IMPLICIT), turns_of(run, HYBRID))
    projected = (posterity_cost(run, IMPLICIT), posterity_cost(run, HYBRID))
    expected = tuple(per_turn_projection(made) for made in turns)
    assert (turns, projected) == ((1, 2), pytest.approx(expected, abs=1e-6))


def test_posterity_projection_prices_a_task_at_the_tool_call_limit_at_16_turns(limit_turn_run):
    run = limit_turn_run.run
    turns = turns_of(run, HYBRID)
    projected = posterity_cost(run, HYBRID)
    assert (turns, projected) == (LIMIT_TURNS, pytest.approx(per_turn_projection(LIMIT_TURNS), abs=1e-6))


def test_posterity_priced_per_turn_over_the_remaining_cap_is_skipped(two_turn_run):
    assert recorded_state(two_turn_run.directory) == "skipped"


def test_provider_outage_inside_posterity_pauses_the_run_in_the_posterity_stage(outage_run):
    outcome = outage_run.outcome
    assert (outcome.state, outcome.stage, outcome.reason) == ("paused", "posterity", "provider")


def test_provider_outage_inside_posterity_records_a_pause(outage_run):
    assert (outage_run.directory / PAUSE).exists() is True


def test_provider_outage_inside_posterity_keeps_the_rows_before_it(outage_run):
    assert len(posterity_rows(outage_run.directory)) == ROWS_BEFORE_THE_OUTAGE


def test_provider_outage_inside_posterity_is_not_recorded_as_cut_short(outage_run):
    assert recorded_state(outage_run.directory) != "cut short"


def test_posterity_paused_on_the_provider_resumed_ends_the_run_complete(resumed_outage_run):
    assert resumed_outage_run.outcome.state == "complete"


def test_posterity_paused_on_the_provider_resumed_runs_all_50_rows(resumed_outage_run):
    rows = posterity_rows(resumed_outage_run.directory)
    assert (len(rows), {row.agent.task for row in rows}) == (POSTERITY_TASKS, CONVERGE_BIG_IDS)


def test_posterity_paused_on_the_provider_resumed_pays_no_call_twice(resumed_outage_run):
    assert len(read_cost_rows(resumed_outage_run.directory)) == CALLS_WITH_POSTERITY


def test_posterity_paused_on_the_provider_resumed_is_recorded_as_run(resumed_outage_run):
    assert recorded_state(resumed_outage_run.directory) == "run"


def test_posterity_resumed_under_a_cap_it_no_longer_fits_projects_over_the_remaining_cap(unfitting_outage_run):
    run = unfitting_outage_run.run
    left = run.remaining_cap
    projected = run.project_posterity(run.slots("posterity")).cost
    assert (left, projected > left) == (pytest.approx(UNFITTING_LEFT, abs=1e-6), True)


def test_posterity_resumed_under_a_cap_it_no_longer_fits_ends_the_run_complete(unfitting_outage_run):
    assert unfitting_outage_run.outcome.state == "complete"


def test_posterity_resumed_under_a_cap_it_no_longer_fits_leaves_no_pause(unfitting_outage_run):
    assert (unfitting_outage_run.directory / PAUSE).exists() is False


def test_posterity_resumed_under_a_cap_it_no_longer_fits_is_recorded_as_cut_short(unfitting_outage_run):
    assert recorded_state(unfitting_outage_run.directory) == "cut short"


def test_posterity_resumed_under_a_cap_it_no_longer_fits_keeps_the_rows_it_holds(unfitting_outage_run):
    assert len(posterity_rows(unfitting_outage_run.directory)) == ROWS_BEFORE_THE_OUTAGE


def test_posterity_resumed_under_a_cap_it_no_longer_fits_pays_no_further_call(unfitting_outage_run):
    assert len(read_cost_rows(unfitting_outage_run.directory)) == CALLS_BEFORE_THE_OUTAGE


def test_posterity_resumed_under_a_cap_it_no_longer_fits_keeps_converge_s_choice(unfitting_outage_run):
    assert converge_default(unfitting_outage_run) == IMPLICIT
