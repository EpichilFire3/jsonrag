"""Stage 2a's list cost step over a hand-written corpus (.spec/p2-assembly-card.md, Behaviour 10; Addendum 4, requirements
56 and 57, as amended by Addendum 5, requirement 63; ticket #63 criterion 1).

List cost runs on P1's W-GURU decision queries, which are asked of documents over 10 operations, ranking each in its
own document. The hand wide document, guru-wide.json, is such a document: 12 operations, GET /clean0 to /clean11, each
the pets document's clean operation, and 10 queries, each naming one of the first ten as gold. The corpus is written under
a temporary root by the shared stage 2a machinery (hand_stage_2a); the stage counts tokens under the real model
tokenizers, so these tests need the network or a populated Hugging Face cache. The list cost's embedder is the shared
hash embedder and its embedding cache a temporary directory, so no model is loaded and no vector reaches the user's
cache; what is ranked does not matter here, only what the stage times, reports and tabulates.

Requirement 56: the estimator's units for list cost are queries, sampled per document, 10% rounded up and at least 1
(requirement 63): 1 of the wide document's 10 decision queries. Had it sampled the document's operations, over 10 of them,
it would time at least 2. The index build is a step of its own whose unit is the document: one for the wide document.

A document without decision queries gets no index build and no list cost: the pets document (SMALL_W_GURU) holds none.
Its run's clock never moves and notes every step its limits hold.

Requirement 57: stage 2a runs all of its W-GURU work, list cost on W-GURU's decision queries included, before any W-BIG
work. The run is given the W-BIG pets document first and the wide document second, with no plan, behind the shared
LateAfterWBigClock: it stands at 0 seconds until a W-BIG step is seen, then moves 3,660 seconds at every reading against
a 3,600-second budget, so the run stops within its first W-BIG renders. List cost reports progress per query and
configuration as "2a <workload>/<document> <query id> list cost <configuration id>", and the label "2a
<workload>/<document> list cost index" before a document's index build; it reports "2a <workload>/<document>: list cost
of <n> queries" for each document. A run without a plan prices the five fixed 2b cells and the three candidates, so the
W-GURU rows of the list cost table are 2 configurations by 8 cells by 3 values of k, each over the wide document's 10
lists. Each run and estimate is made once for the module.
"""

import copy

import pytest

from jsonrag_eval.queries import load_queries
from p2_assembly import list_cost
from p2_assembly.ceiling import LIST_COST_STEP, LIST_INDEX_STEP
from p2_assembly.stage_2a import estimate_stage_2a, run_stage_2a
from p2_assembly.stage_limits import StageLimits

WIDE = "guru-wide.json"
SMALL_W_GURU = "guru-pets.json"
W_BIG_DOCUMENT = "big-pets.json"
CONFIGURATIONS = ("operation.terse.long.hybrid.off", "operation.multi-view.none.dense.off")
CELLS = [
    ("inline-stub", "minified"),
    ("pointers", "minified"),
    ("budgeted-1k", "minified"),
    ("inline-stub", "pretty"),
    ("inline-stub", "unquoted"),
    ("inline-stub", "ts-like"),
    ("inline-stub", "yaml"),
    ("inline-stub", "flat-paths"),
]
KS = (5, 10, 20)
RARE_POLL = 3600.0


@pytest.fixture(scope="module")
def hand_corpus(tmp_path_factory, hand_stage_2a, pets_document):
    """The hand corpus: W-GURU holds the pets document and the wide document, 12 operations asked about by 10 queries
    (the pets document's operation, copied under /clean0 to /clean11), and W-BIG holds the pets document."""
    paths = {}
    for number in range(12):
        operation = {**copy.deepcopy(pets_document["paths"]["/pets"]["get"]), "operationId": f"listClean{number}"}
        paths[f"/clean{number}"] = {"get": operation}
    wide = {"openapi": "3.0.3", "info": {"title": "Hand wide", "version": "1.0.0"}, "paths": paths}
    return hand_stage_2a.build_corpus(
        tmp_path_factory.mktemp("list-cost-corpus"),
        [
            (SMALL_W_GURU, pets_document, "GET", "/pets", "list the pets"),
            *((WIDE, wide, "GET", f"/clean{number}", f"read clean report {number}") for number in range(10)),
        ],
        [(W_BIG_DOCUMENT, pets_document, "GET", "/pets", "list the pets")],
    )


@pytest.fixture(scope="module", autouse=True)
def cheap_embedding(tmp_path_factory, make_hash_embedder):
    """List cost embeds with the hash embedder into a temporary cache, for the module."""
    cache = tmp_path_factory.mktemp("list-cost-cache")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(list_cost, "LocalEmbedder", make_hash_embedder)
        patch.setattr(list_cost, "read_embedding_cache", lambda: cache)
        yield


@pytest.fixture(scope="module")
def wide_estimate(hand_corpus):
    """The estimator's record for the wide document."""
    return estimate_stage_2a(documents=[WIDE], report=[].append, root=hand_corpus)


@pytest.fixture(scope="module")
def wide_query_ids(hand_corpus):
    """The ids of every W-GURU query asked of the wide document."""
    return {query.id for query in load_queries("w-guru", root=hand_corpus) if query.doc == WIDE}


@pytest.fixture(scope="module")
def stopped_in_w_big(hand_corpus, late_after_w_big_clock):
    """The run over the W-BIG document and the wide document, stopped within its first W-BIG renders: its result, the
    steps its limits held in the order first seen, and the lines it reported."""
    clock = late_after_w_big_clock(3660.0)
    limits = StageLimits(budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=clock, poll_seconds=RARE_POLL)
    clock.limits = limits
    reported = []
    result = run_stage_2a(documents=[W_BIG_DOCUMENT, WIDE], limits=limits, report=reported.append, root=hand_corpus)
    return result, clock.steps, reported


def test_estimate_of_list_cost_samples_one_of_a_documents_ten_decision_queries(wide_estimate, wide_query_ids):
    assert [(len(units), set(units) <= wide_query_ids) for units in wide_estimate.sample[LIST_COST_STEP].values()] == [
        (1, True)
    ]


def test_estimate_of_the_list_index_build_times_one_unit_for_a_document_with_decision_queries(wide_estimate):
    assert [len(units) for units in wide_estimate.sample[LIST_INDEX_STEP].values()] == [1]


@pytest.fixture(scope="module")
def small_document_steps(hand_corpus, late_after_w_big_clock):
    """The steps the limits held, in the order first seen, in a run over the small W-GURU document alone."""
    clock = late_after_w_big_clock(0.0)
    limits = StageLimits(budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=clock, poll_seconds=RARE_POLL)
    clock.limits = limits
    reported = []
    run_stage_2a(documents=[SMALL_W_GURU], limits=limits, report=reported.append, root=hand_corpus)
    return clock.steps


def test_stage_2a_builds_no_index_for_a_document_without_decision_queries(small_document_steps):
    assert [step for step in small_document_steps if " list cost" in step] == []


def test_stage_2a_runs_list_cost_on_w_guru_before_any_w_big_work(stopped_in_w_big):
    _, steps, _ = stopped_in_w_big
    list_cost = [
        index for index, step in enumerate(steps) if step.startswith(f"2a w-guru/{WIDE} ") and " list cost" in step
    ]
    first_w_big = next(index for index, step in enumerate(steps) if step.startswith("2a w-big/"))
    assert (len(list_cost) > 0, max(list_cost) < first_w_big) == (True, True)


def test_stop_during_w_big_leaves_every_w_guru_list_cost_row_in_the_tables(stopped_in_w_big, read_table):
    # Requirement 57's Given, for list cost: every W-GURU row, each over the wide document's 10 decision queries.
    result, _, _ = stopped_in_w_big
    _, records = read_table(result.tables["stage_2a_list_cost"])
    assert sorted(
        (record["configuration"], record["policy"], record["serialisation"], int(record["k"]), float(record["lists"]))
        for record in records
        if record["workload"] == "w-guru"
    ) == sorted(
        (configuration, policy, serialisation, k, 10.0)
        for configuration in CONFIGURATIONS
        for policy, serialisation in CELLS
        for k in KS
    )


def test_stage_2a_reports_list_cost_over_the_documents_decision_queries(stopped_in_w_big):
    _, _, reported = stopped_in_w_big
    assert [line for line in reported if " list cost of " in line] == [f"2a w-guru/{WIDE}: list cost of 10 queries"]
