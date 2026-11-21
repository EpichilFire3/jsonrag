"""Stage 2a stops the run on a pretty, minified or unquoted round-trip failure (.spec/p2-assembly-card.md, Failure 32;
Addendum 6: "a pretty, minified or unquoted round-trip failure under any policy stage 2a renders still stops the run";
requirement 66; ticket #75 criterion 6).

The failure means a harness bug, so the stage stops when it measures the failing operation, in W-GURU or in W-BIG. Its
result's stop names "<operation id> <policy> <serialisation>" for the failing renders, and the tables and rows measured
so far are kept. A W-GURU stop comes before any W-BIG operation is measured.

The corpus here is hand-written under a temporary root, each workload holding only the files its queries need to load
(queries.jsonl, query_meta.jsonl, gold_equiv.jsonl, and sample.json for W-GURU), each query naming one gold operation of
its document. Two documents per workload: a pets document whose one operation renders cleanly, and a limits document
whose one operation, GET /overflow (operationId "overflow"), holds a JSON number that overflows to infinity, 1e400. The
unquoted serialisation of such a value does not round-trip under any policy, so measuring that operation is a real
requirement 32 failure, with no double. No document name holds the word "overflow". The run counts tokens under the real
model tokenizers, so it needs the network or a populated Hugging Face cache. The runs' clock never moves; it notes the
steps the stage's limits hold, so a test can see whether W-BIG work began. Each run is made once for the module.
"""

import json

import pytest

from p2_assembly.stage_2a import run_stage_2a
from p2_assembly.stage_limits import StageLimits

GURU_LIMITS = "guru-limits.json"
GURU_PETS = "guru-pets.json"
BIG_LIMITS = "big-limits.json"
BIG_PETS = "big-pets.json"
ROW_POLICIES = ["budgeted-1k", "inline-stub", "pointers"]
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
GRID = [(policy, serialisation) for policy in ROW_POLICIES for serialisation in SIX]
TABLES = [
    "stage_2a_cells",
    "stage_2a_document_p95",
    "stage_2a_excluded",
    "stage_2a_fields",
    "stage_2a_list_cost",
    "stage_2a_reachability",
    "stage_2a_shares",
    "stage_2a_status",
]
RARE_POLL = 3600.0

PETS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand pets", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "get": {
                "operationId": "listPets",
                "summary": "List pets",
                "responses": {
                    "200": {
                        "description": "The pets",
                        "content": {"application/json": {"schema": {"type": "array", "items": {"type": "string"}}}},
                    }
                },
            }
        }
    },
}
LIMITS_DOCUMENT_TEXT = (
    '{"openapi": "3.0.3", "info": {"title": "Hand limits", "version": "1.0.0"}, "paths": {"/overflow": {"get": '
    '{"operationId": "overflow", "summary": "Read a limit past any float", "parameters": [{"name": "limit", '
    '"in": "query", "schema": {"type": "number", "maximum": 1e400}}], "responses": {"200": {"description": '
    '"The limit"}}}}}}\n'
)


def write_rows(path, rows):
    """One JSON Lines corpus file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def write_workload(root, workload, prefix, limits_name, pets_name):
    """A workload of the two documents, with one query per document naming its one operation as gold."""
    directory = root / workload
    directory.mkdir(parents=True, exist_ok=True)
    (directory / limits_name).write_text(LIMITS_DOCUMENT_TEXT, encoding="utf-8")
    (directory / pets_name).write_text(json.dumps(PETS_DOCUMENT) + "\n", encoding="utf-8")
    queries = [
        (f"{prefix}-0001", limits_name, "read the overflowing limit", ["GET", "/overflow"]),
        (f"{prefix}-0002", pets_name, "list the pets", ["GET", "/pets"]),
    ]
    write_rows(
        directory / "queries.jsonl",
        [
            {
                "id": query_id,
                "workload": workload,
                "doc": document,
                "style": "llm",
                "query": text,
                "gold_ops": [gold],
                "gold_pointer": None,
            }
            for query_id, document, text, gold in queries
        ],
    )
    write_rows(
        directory / "query_meta.jsonl",
        [{"id": query_id, "kind": "llm", "persona": "developer", "author": None} for query_id, *_ in queries],
    )
    write_rows(directory / "gold_equiv.jsonl", [{"id": query_id, "equiv": [[]]} for query_id, *_ in queries])


@pytest.fixture(scope="module")
def hand_corpus(tmp_path_factory):
    """The hand-written corpus root: W-GURU and W-BIG, each with a limits and a pets document."""
    root = tmp_path_factory.mktemp("hand-corpus")
    write_workload(root, "w-guru", "guru", GURU_LIMITS, GURU_PETS)
    write_workload(root, "w-big", "big", BIG_LIMITS, BIG_PETS)
    sample = {
        "docs": [{"doc": GURU_LIMITS, "quartile": 1}, {"doc": GURU_PETS, "quartile": 1}],
        "expansion_2026_11_11": {"docs": []},
    }
    (root / "w-guru" / "sample.json").write_text(json.dumps(sample), encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def run_hand_documents(hand_corpus, late_after_w_big_clock):
    """Run stage 2a over the hand documents given, with no plan and a clock that never moves; the result and the steps
    its limits held, in the order first seen."""

    def run(documents):
        clock = late_after_w_big_clock(0.0)
        limits = StageLimits(budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=clock, poll_seconds=RARE_POLL)
        clock.limits = limits
        reported = []
        result = run_stage_2a(documents=documents, limits=limits, report=reported.append, root=hand_corpus)
        return result, clock.steps

    return run


@pytest.fixture(scope="module")
def guru_stop_run(run_hand_documents):
    """The W-GURU limits document, with the clean W-BIG pets document after it."""
    return run_hand_documents([BIG_PETS, GURU_LIMITS])


@pytest.fixture(scope="module")
def big_stop_run(run_hand_documents):
    """The clean W-GURU pets document, then the W-BIG limits document."""
    return run_hand_documents([GURU_PETS, BIG_LIMITS])


def w_big_steps(steps):
    """The steps of W-BIG work among those held."""
    return [step for step in steps if step.startswith("2a w-big/")]


def test_w_guru_round_trip_failure_stop_names_the_operation_a_policy_and_unquoted(guru_stop_run):
    result, _ = guru_stop_run
    [operation] = {row.operation for row in result.operation_rows}
    assert f"{operation} inline-stub unquoted" in result.stop


def test_w_guru_round_trip_failure_stop_keeps_the_operations_rows(guru_stop_run):
    result, _ = guru_stop_run
    assert sorted((row.document, row.policy, row.serialisation) for row in result.operation_rows) == [
        (GURU_LIMITS, policy, serialisation) for policy, serialisation in GRID
    ]


def test_w_guru_round_trip_failure_stop_writes_every_stage_2a_table(guru_stop_run):
    result, _ = guru_stop_run
    assert sorted(result.tables) == TABLES


def test_w_guru_round_trip_failure_stop_measures_no_w_big_operation(guru_stop_run):
    _, steps = guru_stop_run
    assert w_big_steps(steps) == []


def test_w_big_round_trip_failure_stops_the_run_naming_the_operation_and_unquoted(big_stop_run):
    result, _ = big_stop_run
    assert ("overflow" in result.stop, "unquoted" in result.stop) == (True, True)


def test_w_big_round_trip_failure_stop_comes_during_w_big_work(big_stop_run):
    _, steps = big_stop_run
    assert len(w_big_steps(steps)) > 0


def test_w_big_round_trip_failure_stop_keeps_every_w_guru_row(big_stop_run):
    result, _ = big_stop_run
    assert sorted((row.document, row.policy, row.serialisation) for row in result.operation_rows) == [
        (GURU_PETS, policy, serialisation) for policy, serialisation in GRID
    ]


def test_w_big_round_trip_failure_stop_writes_every_stage_2a_table(big_stop_run):
    result, _ = big_stop_run
    assert sorted(result.tables) == TABLES
