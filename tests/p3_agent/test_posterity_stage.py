"""The posterity stage after converge (.epf3/spec/p3-agent-card.md, Addendum 1 requirements 62, 63 and 65, Addendum 4
requirement 73; ticket #107 criteria 1 and 2).

Requirement 62: after converge's decision the default configuration chosen by converge runs, in its own serialisation,
with a 16k rank-greedy list, on 50 W-BIG converge tasks drawn by the recorded seed, on DeepSeek only. Requirement 63: it
runs only when the default builds a list (implicit, hybrid or retriever-tool); for explicit or card+tools it is recorded
as not applicable. Requirement 65: when its projection is over the remaining cap it is skipped, never paused, and the run
finishes without it.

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
"""

import copy
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest
from agent_fixtures import COMPONENT_WORD
from p3_run_fixtures import (
    BIG,
    DEEPSEEK,
    MISSED_PLAN,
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
    new_observed,
    read_cost_rows,
    read_rows,
)

from jsonrag.openapi import OpenApiAdapter
from p3_agent.agent_task import SizeClassList
from p3_agent.stage_3a import Choice
from p3_agent.verdict import read_posterity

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


def run_with_lead(directory, index, harness, rule, cap):
    """A fixture run in directory under cap whose model answers by rule, at USD 0.007 a call."""
    task_sets = build_task_sets()
    sent = SentCalls()
    charge = flat(TASK_COST)
    pieces = build_pieces(directory, index, harness, task_sets, new_observed(), charge=charge)

    def connect(model, cost_log, cache):
        return ToolAwareModel(model, cost_log, cache, charge, rule, sent)

    run = build_run(directory, replace(pieces, connect=connect), RunClock(), task_sets, cap=cap)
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
