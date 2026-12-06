"""The end-to-end slice's rows (jsonrag_eval.slice_run.Slice.run): one row per question, arm and answering model, each
with its script grade, its judge grade and reply, token counts and outcome; the whole-document window rule; the agents'
15-call limit; the 8,000-token context budget.

Spec items (final-comparison): Behaviour 5 (every retrieved-context arm hands over 8,000 tokens; the whole-document arm
hands over the whole document), 6 (five arms), 8 (15 tool calls per agent question), 9 (the whole document only when it
fits 131,072 tokens, else its per-question cost from its size with no call), 24 (both models answer under every arm), 26
(two grades, stored apart); Failure 33 (an oversized document records "does not fit the window", not "wrong"), 34 (an
unreadable reply is script-graded "wrong" and still judged); Data flow, end-to-end slice 1 to 5; Addendum 1 Behaviour 1
(stub clients, fixture documents, no network) and clarification 9 (a last turn that asks for tools again is an
unreadable reply, graded per Failure 34) and 10 (a judge reply with no verdict is "unreadable").

Every model is a ScriptedModel behind a pinned Client (slice_fixtures); the judge replies in prose with no verdict
field. Rows are read back from rows.jsonl under the test's temporary directory. Every test runs behind the network guard.
"""

import hashlib
from itertools import product

import pytest
from slice_fixtures import (
    ANSWERER,
    ANSWERER_PROVIDER,
    CAP,
    JUDGE_REPLY,
    UNREADABLE,
    agent_arms,
    build_arms,
    cost_log,
    held_out_question,
    judge_client,
    pinned_client,
)

from jsonrag_eval.question_gold import FieldGold, Place
from jsonrag_eval.slice_arms import ARMS
from jsonrag_eval.slice_run import ANSWERING, WHOLE_DOCUMENT, Guard, Slice, read_stored, stub_clients

# A document whose content alone is over 131,072 o200k tokens: 10,000 hex digests of 64 characters, each at least 16
# tokens (o200k splits digit runs into groups of at most three and never joins a digit run with a letter run).
ARCHIVE = "w-guru/archive.json"
ARCHIVE_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Archive", "version": "1.0.0"},
    "paths": {},
    "x-digests": [hashlib.sha256(str(number).encode()).hexdigest() for number in range(10_000)],
}
ARCHIVE_GOLD = FieldGold(places=(Place(document=ARCHIVE, pointer="/info/title"),), answer="Archive")

# A document of about 16,000 tokens: 200 operations, each described in 60 one-token words, well over the 8,000-token
# context budget and well inside the 131,072-token window.
REGISTRY = "w-guru/registry.json"
REGISTRY_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Registry", "version": "1.0.0"},
    "paths": {
        f"/items{number}": {
            "get": {
                "operationId": f"getItem{number}",
                "summary": f"fetch item {number}",
                "description": " ".join(["record"] * 60),
                "responses": {"200": {"description": "OK"}},
            }
        }
        for number in range(200)
    },
}
REGISTRY_GOLD = FieldGold(
    places=(Place(document=REGISTRY, pointer="/paths/~1items7/get/operationId"),), answer="getItem7"
)


def answer(directory, arms, questions, arm_names, *, models=(ANSWERER,), tool_calls=0, final=UNREADABLE):
    """Run the slice with one ScriptedModel client per model name, and read back the rows it stored."""
    log = cost_log(directory)
    clients = {
        name: pinned_client(name, ANSWERER_PROVIDER, log, final, tool_calls=tool_calls) for name in models
    }
    output = directory / "slice"
    output.mkdir()
    Slice(arms, clients, judge_client(log), Guard(log, CAP), output).run(questions, arm_names, models)
    return read_stored(output / "rows.jsonl")


@pytest.fixture
def arms(tmp_path, hash_embedder, no_hosted_endpoint):
    return build_arms(tmp_path, hash_embedder)


@pytest.fixture
def answered_rows(tmp_path, arms):
    """One held-out question under every arm and both answering models, every reply unreadable."""
    return answer(tmp_path, arms, [held_out_question("q-rotate")], ARMS, models=ANSWERING)


def test_slice_stores_one_row_per_arm_and_answering_model(answered_rows):
    assert sorted((row.arm, row.model) for row in answered_rows) == sorted(product(ARMS, ANSWERING))


def test_shipped_stub_clients_answer_every_arm_and_model(tmp_path, arms):
    log = cost_log(tmp_path)
    clients, judge = stub_clients(log)
    output = tmp_path / "slice"
    output.mkdir()
    Slice(arms, clients, judge, Guard(log, CAP), output).run([held_out_question("q-rotate")])
    rows = read_stored(output / "rows.jsonl")
    assert sorted((row.arm, row.model) for row in rows) == sorted(product(ARMS, ANSWERING))


def test_every_row_stores_the_script_grade_and_the_judge_grade_apart(answered_rows):
    assert {(row.script_grade, row.judge_grade) for row in answered_rows} == {("wrong", "unreadable")}


def test_every_row_stores_the_judge_reply(answered_rows):
    assert {row.judge_reply for row in answered_rows} == {JUDGE_REPLY}


def test_outcome_of_a_replied_row_is_its_script_grade(answered_rows):
    assert {row.outcome for row in answered_rows} == {"wrong"}


def test_every_answered_row_counts_its_prompt_tokens(answered_rows):
    assert min(row.prompt_tokens for row in answered_rows) > 0


def test_unreadable_reply_is_still_judged(tmp_path, arms):
    rows = answer(tmp_path, arms, [held_out_question("q-rotate")], WHOLE_DOCUMENT)
    assert {(row.script_grade, row.judge_reply) for row in rows} == {("wrong", JUDGE_REPLY)}


@pytest.fixture
def oversized_rows(tmp_path, hash_embedder, no_hosted_endpoint):
    """The whole-document arm over a document larger than the 131,072-token window."""
    arms = build_arms(tmp_path, hash_embedder, {ARCHIVE: ARCHIVE_DOCUMENT})
    probe = held_out_question("q-archive", document=ARCHIVE, gold=ARCHIVE_GOLD)
    return answer(tmp_path, arms, [probe], WHOLE_DOCUMENT)


def test_document_over_the_window_records_does_not_fit_the_window(oversized_rows):
    assert {row.outcome for row in oversized_rows} == {"does not fit the window"}


def test_document_over_the_window_gets_no_script_grade(oversized_rows):
    assert {row.script_grade for row in oversized_rows} == {None}


def test_document_over_the_window_is_costed_with_no_call(oversized_rows):
    assert {(row.llm_calls, row.cost) for row in oversized_rows} == {(0, 0.0)}


def test_document_over_the_window_carries_its_token_cost(oversized_rows):
    assert min(row.given_tokens for row in oversized_rows) > 131_072


@pytest.fixture
def agent_rows(tmp_path, arms):
    """Both agent arms with a model that asks for a tool on every call, its last turn included."""
    probe = held_out_question("q-rotate")
    agents = agent_arms(arms, probe)
    assert len(agents) == 2
    return agents, answer(tmp_path, arms, [probe], agents, tool_calls=None)


def test_agent_arm_stops_after_fifteen_tool_calls(agent_rows):
    agents, rows = agent_rows
    assert sorted((row.arm, len(row.calls)) for row in rows) == sorted((arm, 15) for arm in agents)


def test_agent_arm_out_of_calls_stores_a_graded_row(agent_rows):
    _, rows = agent_rows
    assert {(row.script_grade, row.judge_reply) for row in rows} == {("wrong", JUDGE_REPLY)}


@pytest.fixture
def registry_rows(tmp_path, hash_embedder, no_hosted_endpoint):
    """Every arm over a document larger than the 8,000-token context budget."""
    arms = build_arms(tmp_path, hash_embedder, {REGISTRY: REGISTRY_DOCUMENT})
    probe = held_out_question("q-registry", document=REGISTRY, gold=REGISTRY_GOLD)
    return answer(tmp_path, arms, [probe], ARMS)


def test_retrieved_context_arms_hand_over_at_most_eight_thousand_tokens(registry_rows):
    assert max(row.given_tokens for row in registry_rows if row.arm not in WHOLE_DOCUMENT) <= 8000


def test_whole_document_arm_hands_over_more_than_the_context_budget(registry_rows):
    assert min(row.given_tokens for row in registry_rows if row.arm in WHOLE_DOCUMENT) > 8000
