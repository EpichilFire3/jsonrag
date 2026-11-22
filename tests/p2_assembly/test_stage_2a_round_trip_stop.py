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
steps the stage's limits hold, so a test can see whether W-BIG work began. Each run is made once for the module. The
corpus and the runs are built by the shared hand_stage_2a machinery of tests/p2_assembly/conftest.py; the limits document
is given to it as its text, which the machinery writes as it is.
"""

import pytest

GURU_LIMITS = "guru-limits.json"
GURU_PETS = "guru-pets.json"
BIG_LIMITS = "big-limits.json"
BIG_PETS = "big-pets.json"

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


@pytest.fixture(scope="module")
def hand_corpus(tmp_path_factory, hand_stage_2a):
    """The hand-written corpus root: W-GURU and W-BIG, each with a limits and a pets document."""
    return hand_stage_2a.build_corpus(
        tmp_path_factory.mktemp("hand-corpus"),
        [
            (GURU_LIMITS, LIMITS_DOCUMENT_TEXT, "GET", "/overflow", "read the overflowing limit"),
            (GURU_PETS, PETS_DOCUMENT, "GET", "/pets", "list the pets"),
        ],
        [
            (BIG_LIMITS, LIMITS_DOCUMENT_TEXT, "GET", "/overflow", "read the overflowing limit"),
            (BIG_PETS, PETS_DOCUMENT, "GET", "/pets", "list the pets"),
        ],
    )


@pytest.fixture(scope="module")
def guru_stop_run(hand_stage_2a, hand_corpus):
    """The W-GURU limits document, with the clean W-BIG pets document after it."""
    return hand_stage_2a.run(hand_corpus, [BIG_PETS, GURU_LIMITS])


@pytest.fixture(scope="module")
def big_stop_run(hand_stage_2a, hand_corpus):
    """The clean W-GURU pets document, then the W-BIG limits document."""
    return hand_stage_2a.run(hand_corpus, [GURU_PETS, BIG_LIMITS])


def test_w_guru_round_trip_failure_stop_names_the_operation_a_policy_and_unquoted(guru_stop_run):
    result, _ = guru_stop_run
    [operation] = {row.operation for row in result.operation_rows}
    assert f"{operation} inline-stub unquoted" in result.stop


def test_w_guru_round_trip_failure_stop_keeps_the_operations_rows(guru_stop_run, hand_stage_2a):
    result, _ = guru_stop_run
    assert sorted((row.document, row.policy, row.serialisation) for row in result.operation_rows) == [
        (GURU_LIMITS, policy, serialisation) for policy, serialisation in hand_stage_2a.grid
    ]


def test_w_guru_round_trip_failure_stop_writes_every_stage_2a_table(guru_stop_run, hand_stage_2a):
    result, _ = guru_stop_run
    assert sorted(result.tables) == hand_stage_2a.tables


def test_w_guru_round_trip_failure_stop_measures_no_w_big_operation(guru_stop_run, hand_stage_2a):
    _, steps = guru_stop_run
    assert hand_stage_2a.w_big_steps(steps) == []


def test_w_big_round_trip_failure_stops_the_run_naming_the_operation_and_unquoted(big_stop_run):
    result, _ = big_stop_run
    assert ("overflow" in result.stop, "unquoted" in result.stop) == (True, True)


def test_w_big_round_trip_failure_stop_comes_during_w_big_work(big_stop_run, hand_stage_2a):
    _, steps = big_stop_run
    assert len(hand_stage_2a.w_big_steps(steps)) > 0


def test_w_big_round_trip_failure_stop_keeps_every_w_guru_row(big_stop_run, hand_stage_2a):
    result, _ = big_stop_run
    assert sorted((row.document, row.policy, row.serialisation) for row in result.operation_rows) == [
        (GURU_PETS, policy, serialisation) for policy, serialisation in hand_stage_2a.grid
    ]


def test_w_big_round_trip_failure_stop_writes_every_stage_2a_table(big_stop_run, hand_stage_2a):
    result, _ = big_stop_run
    assert sorted(result.tables) == hand_stage_2a.tables
