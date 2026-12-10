"""Run 1's seven columns and the rows the paid run keeps (jsonrag_eval.rerun_columns.Columns through
jsonrag_eval.slice_run.Slice, jsonrag_eval.rerun_run, jsonrag_eval.slice_reply.script_grade).

Spec items (final-comparison-rerun): Behaviour 12 (seven columns), 15 (the tools column opens with the retrieved Context
and the seven tools, its frame saying the given parts may be incomplete), 19 (run 0's jq agent and whole-document rows,
and standard tuned rows of a format whose choice did not change, are reused and graded again), 20 and Failure 39 (the
bonus runs until its next call would pass the cap), 21 (an object answer graded by its identifying fields, a parameter by
its name and location), Failure 30 (a document the product refuses to build counts as wrong for every jsonrag column, as
its own segment).

Every model is the experiment's ScriptedModel behind a pinned Client (slice_fixtures); every column is built over the
small fixture documents of sweep_fixtures with the hash embedder, behind the network guard. The column names are the ones
rerun_columns' docstring lists.
"""

import json

import pytest
from report_fixtures import MODEL_A, slice_row
from slice_fixtures import (
    ANSWERER,
    ANSWERER_PROVIDER,
    CAP,
    CHOICES,
    DEAR,
    UNREADABLE,
    build_arms,
    cost_log,
    held_out_question,
    judge_client,
    pinned_client,
)
from sweep_fixtures import CERTS, FIRST_PIPELINE, SECOND_PIPELINE, build_sweeper, key

from jsonrag_eval.question_gold import FieldGold, Place
from jsonrag_eval.rerun_columns import COLUMNS, Columns
from jsonrag_eval.rerun_product import SHIPPED_SETTING
from jsonrag_eval.rerun_run import BonusGuard, carried_rows, unchanged_formats
from jsonrag_eval.rerun_sweep import ProductChoice, ProductChoices
from jsonrag_eval.slice_reply import ANSWER_KEY, same, script_grade
from jsonrag_eval.slice_run import WHOLE_DOCUMENT, Guard, Slice, read_stored
from jsonrag_eval.slice_run import Row as SliceRow
from jsonrag_eval.sweep_choice import Choice, Choices, Setting
from jsonrag_eval.sweep_rungs import RungUnavailable

SEVEN = (
    "standard-default",
    "standard-tuned",
    "jsonrag-default",
    "jsonrag-tuned",
    "jsonrag-tuned-tools",
    "jq-agent",
    "whole-document",
)
JSONRAG = ("jsonrag-default", "jsonrag-tuned", "jsonrag-tuned-tools")
PRODUCT = ProductChoices(
    choices=(ProductChoice(format="openapi-small", setting=SHIPPED_SETTING, basis="tuned", every_field=1.0, wins=None),)
)
SECOND_MODEL = "stub/second-answerer"
SECOND_PROVIDER = "StubSecondAnswers"
QUESTION = held_out_question("q-held")


def refuse_to_build(name, document):
    """A class_for whose build failed for the scope: the product refuses the document."""
    raise RungUnavailable("the product refused to build the document")


def build_columns(directory, embedder, class_for=None):
    sweeper = build_sweeper(directory, embedder, class_for=class_for)
    scratch = directory / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    return Columns(sweeper, CHOICES, PRODUCT, directory / "corpus", scratch)


@pytest.fixture
def columns(tmp_path, hash_embedder, no_hosted_endpoint):
    return build_columns(tmp_path, hash_embedder)


@pytest.fixture
def output(tmp_path):
    directory = tmp_path / "run"
    directory.mkdir()
    return directory


# The columns (Behaviour 12, 15).


def test_run_one_has_the_seven_columns():
    assert set(COLUMNS) == set(SEVEN)


def test_tools_column_offers_the_seven_tools(columns):
    assert len(columns.setup(QUESTION, "jsonrag-tuned-tools").toolbox.specs) == 7


def test_tools_column_frame_says_the_given_parts_may_be_incomplete(columns):
    messages = columns.setup(QUESTION, "jsonrag-tuned-tools").messages
    assert "incomplete" in "\n".join(message.content for message in messages if message.role == "system").lower()


def test_tools_column_opens_with_the_retrieved_context(columns):
    # The certificate document's card names no unit; a Context that retrieved the rotation call holds its id.
    messages = columns.setup(QUESTION, "jsonrag-tuned-tools").messages
    assert "rotateCertificate" in "\n".join(message.content for message in messages)


def test_held_out_question_has_a_row_in_each_column_for_both_models(tmp_path, columns, output):
    log = cost_log(tmp_path)
    clients = {
        ANSWERER: pinned_client(ANSWERER, ANSWERER_PROVIDER, log, UNREADABLE),
        SECOND_MODEL: pinned_client(SECOND_MODEL, SECOND_PROVIDER, log, UNREADABLE),
    }
    result = Slice(columns, clients, judge_client(log), Guard(log, CAP), output).run(
        [QUESTION], COLUMNS, (ANSWERER, SECOND_MODEL)
    )
    assert result.status == "complete"
    pairs = {(row.arm, row.model) for row in read_stored(output / "rows.jsonl")}
    assert pairs == {(arm, model) for arm in SEVEN for model in (ANSWERER, SECOND_MODEL)}


# A document the product refuses to build (Failure 30).


def test_refused_build_records_not_built_in_every_jsonrag_column_and_no_other(tmp_path, hash_embedder, output, no_hosted_endpoint):
    columns = build_columns(tmp_path, hash_embedder, class_for=refuse_to_build)
    log = cost_log(tmp_path)
    clients = {ANSWERER: pinned_client(ANSWERER, ANSWERER_PROVIDER, log, UNREADABLE)}
    Slice(columns, clients, judge_client(log), Guard(log, CAP), output).run([QUESTION], COLUMNS, (ANSWERER,))
    rows = read_stored(output / "rows.jsonl")
    assert len(rows) == 7
    assert {row.arm for row in rows if row.outcome == "not built"} == set(JSONRAG)


# Run 0's rows carried over (Behaviour 19).

RIGHT_REPLY = json.dumps({ANSWER_KEY: "rotateCertificate"})


def run_zero_row(identifier, arm, *, fmt="openapi-small", reply=None, script="wrong"):
    """A run 0 reply row, stored with the script grade given."""
    stored = slice_row(identifier, arm, MODEL_A, script, fmt=fmt)
    return SliceRow(
        **{
            name: getattr(stored, name)
            for name in (
                "question",
                "format",
                "kind",
                "split",
                "arm",
                "model",
                "judge_grade",
                "judge_reply",
                "given_tokens",
                "prompt_tokens",
                "output_tokens",
            )
        },
        outcome=script,
        script_grade=script,
        reply=reply or stored.reply,
    )


def test_run_zero_jq_agent_and_whole_document_rows_of_sample_questions_are_carried():
    run_zero = [
        run_zero_row("q-held", "jq-agent"),
        run_zero_row("q-held", "whole-document"),
        run_zero_row("q-held", "jsonrag-tools"),
        run_zero_row("q-not-sampled", "jq-agent"),
    ]
    carried = carried_rows(run_zero, [QUESTION], set())
    assert sorted((row.question, row.arm) for row in carried) == [("q-held", "jq-agent"), ("q-held", "whole-document")]


def test_run_zero_standard_tuned_rows_are_carried_only_for_a_format_whose_choice_did_not_change():
    questions = [held_out_question("q-same"), held_out_question("q-changed", fmt="crd")]
    run_zero = [run_zero_row("q-same", "standard"), run_zero_row("q-changed", "standard", fmt="crd")]
    assert [row.question for row in carried_rows(run_zero, questions, {"openapi-small"})] == ["q-same"]


def test_carried_row_is_graded_again_by_the_script_grade():
    # Stored as wrong; its answer field is the gold, so the script grade calls it right.
    run_zero = [run_zero_row("q-held", "jq-agent", reply=RIGHT_REPLY, script="wrong")]
    assert [row.script_grade for row in carried_rows(run_zero, [QUESTION], set())] == ["right"]


def standard_choice(fmt, pipeline):
    return Choice(format=fmt, setting=Setting(pipeline=pipeline, k=10), basis="tuned", every_field=0.5, wins=None)


def test_unchanged_formats_are_those_whose_standard_tuned_choice_is_the_same():
    run_zero = Choices(choices=(standard_choice("crd", FIRST_PIPELINE), standard_choice("openapi-small", FIRST_PIPELINE)))
    run_one = Choices(choices=(standard_choice("crd", FIRST_PIPELINE), standard_choice("openapi-small", SECOND_PIPELINE)))
    assert key(FIRST_PIPELINE) != key(SECOND_PIPELINE)
    assert unchanged_formats(run_zero, run_one) == {"crd"}


# The script grade of an object answer (Behaviour 21).

PARAMETER = {"name": "limit", "in": "query", "required": False, "schema": {"type": "integer"}}
PARAMETER_GOLD = FieldGold(
    places=(Place(document=CERTS, pointer="/paths/~1certificates/get/parameters/0"),), answer=PARAMETER
)


def test_reply_naming_the_parameters_name_and_location_is_graded_right():
    reply = json.dumps({ANSWER_KEY: {"name": "limit", "in": "query"}})
    assert script_grade(PARAMETER_GOLD, reply) == "right"


@pytest.mark.parametrize(
    ("given", "is_same"),
    [
        pytest.param({"name": "limit", "in": "query"}, True, id="name-and-location"),
        pytest.param({"name": "limit", "in": "header"}, False, id="another-location"),
        pytest.param({"name": "offset", "in": "query"}, False, id="another-name"),
    ],
)
def test_parameter_is_the_same_by_its_name_and_location(given, is_same):
    assert same(PARAMETER, given) is is_same


# The bonus's guard (Behaviour 20, Failure 39).


@pytest.fixture
def arms(tmp_path, hash_embedder, no_hosted_endpoint):
    return build_arms(tmp_path, hash_embedder)


def bonus_run(directory, arms, output, guard, *, prices=None):
    log = cost_log(directory)
    options = {} if prices is None else {"prices": prices}
    client = pinned_client(ANSWERER, ANSWERER_PROVIDER, log, UNREADABLE, **options)
    return Slice(arms, {ANSWERER: client}, judge_client(log), guard(log), output).run(
        [QUESTION], WHOLE_DOCUMENT, (ANSWERER,)
    )


def test_bonus_is_not_stopped_by_a_projection_of_the_questions_left(tmp_path, arms, output):
    # A projected USD 9.00 for the one row to come is over the USD 8.00 left; Guard pauses there
    # (test_slice_spend_pauses.py::test_projection_over_the_remaining_cap_pauses_before_any_row), the bonus does not.
    result = bonus_run(tmp_path, arms, output, lambda log: BonusGuard(log, CAP, initial_row_cost=9.0))
    assert (result.status, result.rows) == ("complete", 1)


def test_bonus_pauses_before_a_call_that_could_pass_the_cap(tmp_path, arms, output):
    cost_log(tmp_path).append(7.5, False, ANSWERER, ANSWERER_PROVIDER)
    result = bonus_run(tmp_path, arms, output, lambda log: BonusGuard(log, CAP), prices=DEAR)
    assert (result.status, result.rows) == ("paused", 0)
