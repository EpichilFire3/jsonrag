"""The frozen 2b plan, over a hand-written corpus (.spec/p2-assembly-card.md, Behaviour 11, 12 and 16, Failure 32, Addendum 5
requirement 60; ticket #62 criteria 1 and 4).

Before any LLM call the 2b plan is frozen: the task list and the cell list. Stage 2b runs the anchor, inline-stub +
minified, with pointers + minified, budgeted-1k + minified, inline-stub + pretty, inline-stub + unquoted, and inline-stub
+ the sixth serialisation, the cheapest of ts-like, yaml and flat-paths by p95 o200k_base tokens among those that pass
round-trip; with no such candidate there are five cells and four Holm contrasts. The card's control cell, deref-control +
pretty, is measured in 2a only.

freeze_plan renders every 2b task operation once per policy, here the one operation of the pets document of the shared
hand corpus (tests/p2_assembly/conftest.py: hand_plan, one request task and three factual tasks on GET /pets). Which
candidate is cheapest-passing is decided by decide_cells (tests/p2_assembly/test_plan_2b_cell_decision.py); here the plan's
shape is checked. The task lists the plan is frozen from are read by load_tasks, from the JSON the task generators write.
One test freezes a second time with every network connection refused, which is how "before any LLM call" is observed,
since the network is the only way to reach a model. What the real corpus freezes to, and the committed plan_2b.json beside
its task records, are data the recorded run holds, not code this file checks.

Addendum 6 requirement 65: before any LLM call the plan names the sixth cell from its own renders of the 2b task
operations under inline-stub, and checks round-trip for every serialisation 2b sends under the policy of each 2b cell
it is sent in (pretty, minified and unquoted under inline-stub, minified under pointers and under budgeted-1k) and for
the candidates under inline-stub. A plan is frozen only when pretty, minified and unquoted round-trip; a candidate
that fails is not eligible for the sixth cell, and the plan keeps its p95 tokens and its round-trip result.
"""

import hashlib
import json
from dataclasses import asdict

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.operation import render_operation
from p2_assembly.plan_2b import CHECKED_CELLS, Cell, freeze_plan, load_tasks, report

CANDIDATES = ("ts-like", "yaml", "flat-paths")
REQUIRED = ("pretty", "minified", "unquoted")
FIVE_CELLS = [
    Cell("inline-stub", "minified"),
    Cell("pointers", "minified"),
    Cell("budgeted-1k", "minified"),
    Cell("inline-stub", "pretty"),
    Cell("inline-stub", "unquoted"),
]
# Requirement 65: every serialisation 2b sends, under the policy of each 2b cell it is sent in, and each candidate
# under inline-stub, since the sixth is not known until the candidates are checked.
CELLS_CHECKED_FOR_ROUND_TRIP = [
    *FIVE_CELLS,
    Cell("inline-stub", "ts-like"),
    Cell("inline-stub", "yaml"),
    Cell("inline-stub", "flat-paths"),
]


@pytest.fixture(scope="module")
def frozen_plan(hand_plan):
    return hand_plan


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


def test_frozen_plan_keeps_the_task_lists_it_was_given(hand_plan, pets_corpus):
    """Freezing two of the three request tasks, reversed, and two of the three factual tasks, reversed, leaves each list
    as given: none re-ordered, filled up or filtered, and a render hash for exactly the tasks given."""
    requests = [hand_plan.request_tasks[2], hand_plan.request_tasks[0]]
    factuals = [hand_plan.factual_tasks[2], hand_plan.factual_tasks[1]]
    plan = freeze_plan(pets_corpus, requests, factuals)
    assert (plan.request_tasks, plan.factual_tasks, sorted(plan.render_hashes)) == (
        requests,
        factuals,
        sorted(derive_task_id(task) for task in (*requests, *factuals)),
    )


def test_frozen_plan_report_names_the_three_candidates(frozen_plan):
    reported = report(frozen_plan)
    assert [candidate for candidate in CANDIDATES if candidate not in reported] == []


def test_checked_cells_hold_every_2b_cell_and_each_candidate_under_inline_stub():
    assert [cell for cell in CELLS_CHECKED_FOR_ROUND_TRIP if cell not in CHECKED_CELLS] == []


def test_frozen_plan_records_a_round_trip_result_for_every_serialisation_2b_sends_and_every_candidate(frozen_plan):
    assert sorted({*REQUIRED, *CANDIDATES} - set(frozen_plan.round_trip)) == []


def test_frozen_plan_records_pretty_minified_and_unquoted_as_round_tripping(frozen_plan):
    assert {serialisation: frozen_plan.round_trip.get(serialisation) for serialisation in REQUIRED} == {
        "pretty": True,
        "minified": True,
        "unquoted": True,
    }


def test_frozen_plan_sixth_round_tripped(frozen_plan):
    assert [
        sixth for sixth in [frozen_plan.sixth] if sixth is not None and frozen_plan.round_trip.get(sixth) is not True
    ] == []


def test_frozen_plan_no_round_tripping_candidate_is_cheaper_than_the_sixth(frozen_plan):
    # With no sixth, any candidate that round-tripped is a violation; with one, any that round-tripped and is cheaper.
    sixth, p95 = frozen_plan.sixth, frozen_plan.p95_tokens
    assert [
        (candidate, p95[candidate])
        for candidate in CANDIDATES
        if frozen_plan.round_trip.get(candidate) is True and (sixth is None or p95[candidate] < p95[sixth])
    ] == []


def test_frozen_plan_holds_the_render_hash_of_every_task_in_every_cell(frozen_plan, pets_corpus, build_loaded):
    workload = pets_corpus / "w-guru"
    graph = build_loaded(workload, "guru-pets.json", OpenApiAdapter(root=workload)).graph
    renders = {
        policy: render_operation(graph, frozen_plan.request_tasks[0].operation, policy)
        for policy in dict.fromkeys(cell.policy for cell in frozen_plan.cells)
    }
    hashes = {
        cell.label: hashlib.sha256(renders[cell.policy][cell.serialisation].text.encode()).hexdigest()
        for cell in frozen_plan.cells
    }
    assert frozen_plan.render_hashes["guru-0001"] == hashes


def test_load_tasks_reads_the_tasks_the_generators_wrote(tmp_path, hand_plan):
    requests, factuals = tmp_path / "request_tasks.json", tmp_path / "factual_tasks.json"
    requests.write_text(json.dumps({"tasks": [asdict(task) for task in hand_plan.request_tasks]}), encoding="utf-8")
    factuals.write_text(json.dumps({"tasks": [asdict(task) for task in hand_plan.factual_tasks]}), encoding="utf-8")
    assert load_tasks(requests, factuals) == (hand_plan.request_tasks, hand_plan.factual_tasks)


def test_freezing_with_every_network_connection_refused_gives_the_same_cells(
    frozen_plan, pets_corpus, no_hosted_endpoint
):
    # frozen_plan has frozen once before the guard is on, so o200k_base's encoding is already loaded; this freeze
    # opens no connection off the machine, so it calls no model.
    again = freeze_plan(pets_corpus, frozen_plan.request_tasks, frozen_plan.factual_tasks)
    assert (again.cells, again.sixth, again.holm_contrasts) == (
        frozen_plan.cells,
        frozen_plan.sixth,
        frozen_plan.holm_contrasts,
    )
