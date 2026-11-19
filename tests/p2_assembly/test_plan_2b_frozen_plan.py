"""The frozen 2b plan over the built corpus, and the committed record of it (.spec/p2-assembly-card.md, Behaviour
11, 12 and 16, Failure 32, Addendum 5 requirement 60; ticket #62 criteria 1 and 4).

Before any LLM call the 2b plan is frozen: the task list and the cell list. The task set is fixed with seed 20261109,
comes from W-GURU only, and its request tasks exclude phase 0's 40 tasks and carry their query ids; no query id is
recorded for a factual task. Stage 2b runs the anchor, inline-stub + minified, with pointers + minified, budgeted-1k +
minified, inline-stub + pretty, inline-stub + unquoted, and inline-stub + the sixth serialisation, the cheapest of
ts-like, yaml and flat-paths by p95 o200k_base tokens among those that pass round-trip; with no such candidate there
are five cells and four Holm contrasts. The card's control cell, deref-control + pretty, is measured in 2a only.

freeze_plan renders every 2b task operation over the built corpus, read-only data read for real, so it runs once for
the module (about a minute) on the committed request_tasks.json and factual_tasks.json, loaded through load_tasks.
One test freezes a second time with every network connection refused, which is how "before any LLM call" is
observed, since the network is the only way to reach a model. Which candidate is cheapest-passing on the real corpus
is decided by decide_cells (tests/p2_assembly/test_plan_2b_cell_decision.py); here the plan's shape is checked, and
the committed experiments/phase_2/P2-assembly/plan_2b.json against it.
"""

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from p2_assembly.plan_2b import Cell, freeze_plan, load_tasks

CHECKOUT = Path(__file__).resolve().parents[2]
RECORD_DIRECTORY = CHECKOUT / "experiments" / "phase_2" / "P2-assembly"
COMMITTED_REQUESTS = RECORD_DIRECTORY / "request_tasks.json"
COMMITTED_FACTUALS = RECORD_DIRECTORY / "factual_tasks.json"
COMMITTED_PLAN = RECORD_DIRECTORY / "plan_2b.json"
PHASE_0_TASK_FILE = CHECKOUT / "experiments" / "phase_0" / "P0-llm-screen" / "harness" / "tasks.json"

CANDIDATES = ("ts-like", "yaml", "flat-paths")
FIVE_CELLS = [
    Cell("inline-stub", "minified"),
    Cell("pointers", "minified"),
    Cell("budgeted-1k", "minified"),
    Cell("inline-stub", "pretty"),
    Cell("inline-stub", "unquoted"),
]
TASK_LISTS = ("request_tasks", "factual_tasks")


def read_json(path):
    """A committed JSON record, parsed."""
    return json.loads(path.read_text(encoding="utf-8"))


def json_rows(rows):
    """Rows as canonical JSON text, sorted, so two task lists compare by value and JSON type, in any order."""
    return sorted(json.dumps(row, sort_keys=True) for row in rows)


@pytest.fixture(scope="module")
def recorded_tasks():
    """The committed request and factual tasks, as load_tasks reads them."""
    return load_tasks(COMMITTED_REQUESTS, COMMITTED_FACTUALS)


@pytest.fixture(scope="module")
def frozen_plan(corpus_root, recorded_tasks):
    """The 2b plan frozen over the built corpus with the committed tasks."""
    requests, factuals = recorded_tasks
    return freeze_plan(corpus_root, requests, factuals)


@pytest.fixture(scope="module")
def committed_plan():
    """The committed plan_2b.json, parsed."""
    return read_json(COMMITTED_PLAN)


def test_frozen_plan_is_fixed_with_seed_20261109(frozen_plan):
    assert frozen_plan.seed == 20261109


def test_frozen_plan_holds_the_five_fixed_cells(frozen_plan):
    assert [cell for cell in FIVE_CELLS if cell not in frozen_plan.cells] == []


def test_frozen_plan_has_no_deref_control_cell(frozen_plan):
    assert [cell for cell in frozen_plan.cells if cell.policy == "deref-control"] == []


def test_frozen_plan_sixth_is_a_candidate_or_none(frozen_plan):
    assert frozen_plan.sixth in (*CANDIDATES, None)


def test_frozen_plan_cells_beyond_the_five_are_inline_stub_with_the_sixth(frozen_plan):
    assert [
        cell for cell in frozen_plan.cells if cell not in FIVE_CELLS and cell != Cell("inline-stub", frozen_plan.sixth)
    ] == []


def test_frozen_plan_holm_family_is_every_cell_but_the_anchor(frozen_plan):
    assert frozen_plan.holm_contrasts == len(frozen_plan.cells) - 1


def test_frozen_plan_reports_p95_tokens_for_the_three_candidates(frozen_plan):
    assert sorted(set(CANDIDATES) - set(frozen_plan.p95_tokens)) == []


def test_frozen_plan_request_tasks_carry_the_recorded_query_ids(frozen_plan):
    recorded = read_json(COMMITTED_REQUESTS)
    assert sorted(task.query_id for task in frozen_plan.request_tasks) == sorted(
        task["query_id"] for task in recorded["tasks"]
    )


def test_frozen_plan_factual_tasks_are_the_recorded_factual_tasks(frozen_plan):
    recorded = read_json(COMMITTED_FACTUALS)
    assert json_rows(asdict(task) for task in frozen_plan.factual_tasks) == json_rows(recorded["tasks"])


def test_frozen_plan_request_tasks_exclude_phase_0_tasks(frozen_plan):
    phase_0 = {task["id"] for task in read_json(PHASE_0_TASK_FILE)["tasks"]}
    assert sorted({task.query_id for task in frozen_plan.request_tasks} & phase_0) == []


def test_frozen_plan_request_task_documents_are_w_guru_specifications(frozen_plan, corpus_root):
    assert [task.doc for task in frozen_plan.request_tasks if not (corpus_root / "w-guru" / task.doc).is_file()] == []


def test_frozen_plan_render_names_the_three_candidates(frozen_plan):
    rendered = frozen_plan.render()
    assert [candidate for candidate in CANDIDATES if candidate not in rendered] == []


def test_freezing_with_every_network_connection_refused_gives_the_same_cells(
    frozen_plan, recorded_tasks, corpus_root, no_hosted_endpoint
):
    # frozen_plan has frozen once before the guard is on, so o200k_base's encoding is already loaded; this freeze
    # opens no connection off the machine, so it calls no model.
    requests, factuals = recorded_tasks
    again = freeze_plan(corpus_root, requests, factuals)
    assert (again.cells, again.sixth, again.holm_contrasts) == (
        frozen_plan.cells,
        frozen_plan.sixth,
        frozen_plan.holm_contrasts,
    )


def test_committed_plan_records_seed_20261109(committed_plan):
    assert committed_plan["seed"] == 20261109


def test_committed_plan_request_tasks_carry_the_recorded_query_ids(committed_plan):
    recorded = read_json(COMMITTED_REQUESTS)
    assert sorted(task["query_id"] for task in committed_plan["request_tasks"]) == sorted(
        task["query_id"] for task in recorded["tasks"]
    )


def test_committed_plan_records_no_query_id_for_a_factual_task(committed_plan):
    keys = {key for row in committed_plan["factual_tasks"] for key in row}
    assert sorted(key for key in keys if "query" in key.lower()) == []


def test_committed_plan_records_every_factual_task(committed_plan):
    recorded = read_json(COMMITTED_FACTUALS)
    assert len(committed_plan["factual_tasks"]) == len(recorded["tasks"])


def test_committed_plan_names_no_deref_control_cell(committed_plan):
    assert [
        key for key, value in committed_plan.items() if key not in TASK_LISTS and "deref-control" in json.dumps(value)
    ] == []


def test_committed_plan_sixth_is_the_frozen_sixth(committed_plan, frozen_plan):
    assert committed_plan["sixth"] == frozen_plan.sixth


def test_committed_plan_holm_contrasts_are_the_frozen_count(committed_plan, frozen_plan):
    assert committed_plan["holm_contrasts"] == frozen_plan.holm_contrasts


def test_committed_plan_p95_tokens_are_the_frozen_p95_tokens(committed_plan, frozen_plan):
    assert committed_plan["p95_tokens"] == pytest.approx(frozen_plan.p95_tokens)
