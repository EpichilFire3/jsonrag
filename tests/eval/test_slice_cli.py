"""The slice's commands (jsonrag_eval.slice_run.main) run with --stub and --scratch: the dry run and the Stripe bonus.

Spec items (final-comparison): the ticket's criterion 9 (the Stripe bonus with a stub client stores 20 rows that carry
both grades, apart from the main slice) and criterion 10 (the dry run with a stub client covers every shipped format, arm
and model, and writes the held-out run's projected spend beside the cap); Behaviour 10 (the bonus pastes Stripe's API
description into DeepSeek V4.1 Flash for 20 held-out questions, reported apart), 20 (the dry run covers the shipped
formats only); Addendum 1 Behaviour 1 (each command on fixture documents with a stub client, no paid call, no network).

The question records and choices are written by the test as the JSON of a QuestionRecords and a Choices (ledger ruling
R12), over small hand-written documents under the test's temporary directory. No key is read, no network is reached,
nothing is written under results/: OUTPUT, the cache and the cost log are all inside tmp_path.
"""

import json

import pytest
from sweep_fixtures import CERTS, CERTS_DOCUMENT, FIRST_PIPELINE, PATIENT, PATIENT_GOLD, question, write_documents

from jsonrag_eval.question_gold import FieldGold, Place
from jsonrag_eval.question_sets import SHIPPED, QuestionRecords
from jsonrag_eval.slice_arms import ARMS
from jsonrag_eval.slice_run import (
    ANSWERING,
    BONUS_DOCUMENT,
    DEEPSEEK,
    FORMATS,
    WHOLE_DOCUMENT,
    bonus_quota,
    main,
    missing,
    read_stored,
)
from jsonrag_eval.sweep_choice import Choice, Choices, Setting

SLICE_SHIPPED = tuple(fmt for fmt in FORMATS if fmt in SHIPPED)
# Stripe's description is an OpenAPI document of the large kind (ledger ruling R13).
STRIPE_FORMAT = next(fmt for fmt in FORMATS if fmt.startswith("openapi") and fmt != "openapi-small")


def generic_document(fmt):
    return {"kind": "Fixture", "metadata": {"name": f"widget-{fmt}"}}


def tuning_question(fmt):
    """One tuning question of a shipped format over a fixture document of that format."""
    if fmt == "openapi-small":
        document, gold = CERTS, field_gold(CERTS)
    elif fmt == "fhir":
        document, gold = PATIENT, PATIENT_GOLD
    elif fmt.startswith("openapi"):
        document = f"{fmt}/fixture.json"
        gold = field_gold(document)
    else:
        document = f"{fmt}/fixture.json"
        gold = FieldGold(places=(Place(document=document, pointer="/metadata/name"),), answer=f"widget-{fmt}")
    return question(f"tune-{fmt}", fmt=fmt, kind="deep_fact", document=document, gold=gold, split="tuning")


def field_gold(document):
    pointer = "/paths/~1certificates~1{name}~1rotation/post/operationId"
    return FieldGold(places=(Place(document=document, pointer=pointer),), answer="rotateCertificate")


def write_inputs(directory, questions, extra):
    """The records, the documents root (fixture documents plus `extra`) and the choices; their paths."""
    root = write_documents(directory / "corpus")
    for name, document in extra.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document), encoding="utf-8")
    records = directory / "records.json"
    records.write_text(QuestionRecords(seed=7, questions=tuple(questions), dropped=()).model_dump_json(), "utf-8")
    choices = directory / "choices.json"
    chosen = tuple(
        Choice(format=fmt, setting=Setting(pipeline=FIRST_PIPELINE, k=10), basis="tuned", every_field=1.0, wins=None)
        for fmt in FORMATS
    )
    choices.write_text(Choices(choices=chosen).model_dump_json(), "utf-8")
    return records, root, choices


def run_command(directory, command, questions, extra, *options):
    """main(command, ...) with --stub and --scratch and any further options; the OUTPUT directory."""
    records, root, choices = write_inputs(directory, questions, extra)
    output = directory / "output"
    output.mkdir()
    cache = directory / "cache-slice"
    cache.mkdir()
    main(
        [
            command,
            str(records),
            str(root),
            str(choices),
            str(output),
            "--cache",
            str(cache),
            "--cost-log",
            str(directory / "costs.tsv"),
            "--judge-provider",
            "StubJudge",
            "--scratch",
            "--stub",
            *options,
        ]
    )
    return output


def rows_files(output):
    return sorted(output.rglob("rows.jsonl"))


@pytest.fixture
def dry_run(tmp_path, no_hosted_endpoint):
    extra = {
        f"{fmt}/fixture.json": CERTS_DOCUMENT if fmt.startswith("openapi") else generic_document(fmt)
        for fmt in SLICE_SHIPPED
        if fmt not in ("openapi-small", "fhir")
    }
    output = run_command(tmp_path, "dry-run", [tuning_question(fmt) for fmt in SLICE_SHIPPED], extra)
    files = rows_files(output)
    assert [path.parent.name for path in files] == ["dry-run"]
    return files[0]


def test_dry_run_covers_every_shipped_format_arm_and_model(dry_run):
    rows = read_stored(dry_run)
    assert SLICE_SHIPPED != ()
    assert missing(rows, SLICE_SHIPPED, ARMS, ANSWERING) == []


def test_dry_run_given_formats_answers_only_their_questions(tmp_path, no_hosted_endpoint):
    extra = {
        f"{fmt}/fixture.json": CERTS_DOCUMENT if fmt.startswith("openapi") else generic_document(fmt)
        for fmt in SLICE_SHIPPED
        if fmt not in ("openapi-small", "fhir")
    }
    kept = tuple(fmt for fmt in SLICE_SHIPPED if fmt != "fhir")
    questions = [tuning_question(fmt) for fmt in SLICE_SHIPPED]
    assert "fhir" in {q.format for q in questions}
    output = run_command(tmp_path, "dry-run", questions, extra, "--formats", *kept)
    (rows_file,) = rows_files(output)
    rows = read_stored(rows_file)
    assert {row.format for row in rows} == set(kept)
    assert missing(rows, kept, ARMS, ANSWERING) == []


def test_dry_run_writes_the_projected_spend_beside_the_cap(dry_run):
    projection = json.loads((dry_run.parent / "projection.json").read_text(encoding="utf-8"))
    assert projection["cap_usd"] == 8.0
    assert isinstance(projection["projected_total_usd"], float)
    assert projection["is_within_cap"] in (True, False)


def bonus_questions():
    """As many held-out questions over the Stripe document as each kind of the bonus quota asks, 20 in all."""
    quota = bonus_quota(STRIPE_FORMAT)
    gold = field_gold(BONUS_DOCUMENT)
    return [
        question(
            f"stripe-{kind}-{index}", fmt=STRIPE_FORMAT, kind=kind, document=BONUS_DOCUMENT, gold=gold, split="held_out"
        )
        for kind, count in quota.items()
        for index in range(count)
    ]


@pytest.fixture
def bonus_output(tmp_path, no_hosted_endpoint):
    questions = bonus_questions()
    assert len(questions) == 20
    main_slice = question("q-main", kind="deep_fact", gold=field_gold(CERTS), split="held_out")
    return run_command(tmp_path, "bonus", [*questions, main_slice], {BONUS_DOCUMENT: CERTS_DOCUMENT})


def bonus_rows(output):
    files = rows_files(output)
    assert [path.parent.name for path in files] == ["bonus"]
    return read_stored(files[0])


def test_bonus_stores_twenty_rows(bonus_output):
    assert len(bonus_rows(bonus_output)) == 20


def test_every_bonus_row_carries_both_grades(bonus_output):
    rows = bonus_rows(bonus_output)
    assert rows != []
    assert [(row.script_grade is None, row.judge_grade is None) for row in rows] == [(False, False)] * len(rows)


def test_bonus_rows_are_stored_apart_from_the_main_slice(bonus_output):
    files = rows_files(bonus_output)
    assert [path.parent.name for path in files] == ["bonus"]
    assert [row.question for row in read_stored(files[0]) if row.question == "q-main"] == []


def test_bonus_pastes_the_whole_document_into_deepseek(bonus_output):
    rows = bonus_rows(bonus_output)
    assert rows != []
    assert {(row.model, row.arm in WHOLE_DOCUMENT) for row in rows} == {(DEEPSEEK, True)}
