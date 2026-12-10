"""Run 1's paid command (jsonrag_eval.rerun_run.main, `run ... --stub --scratch`): the two checks that gate it, the
held-out run that follows a passed check 2 with no stop, and the keycloak bonus's record.

Spec items (final-comparison-rerun): Behaviour 26 (check 1 passing starts check 2; check 2 passing starts the held-out run
with no stop for the user; a failing check stops the run before its next paid call and reports the figures that failed
it), Behaviour 20 and Failure 39 (the keycloak bonus runs after the held-out run while the cap leaves money; the report
says how many keycloak questions ran and why it stopped), Failure 32 (every stage resumes from its stored rows). The epic
orchestrator's ruling (ledger "Round 3"): one operator command runs check 1, and when it passes, check 2 (the dry run), and
when that passes, the held-out run; so a `run` over a TUNE directory with no check-1.json tunes into it first.

The command's files are the ones the ledger's "Bundle, round 2" lists: TUNE holds choices.json, product-choices.json and
check-1.json; the run writes under OUTPUT/scratch/ its dry-run/, check-2.json, held-out/ (only after check 2 passed) and
bonus/ (only after the held-out run completed). The check 2 verdict is steered through the dry run's stored rows (a
stage resumes from them, Failure 32): every dry question's rows in all seven columns for both answering models are
written before the run, judged as the test sets, and each fixture checks that the run added none, so the verdict comes
from those rows and not from the stub's replies. The questions are built over small fixture documents under the test's
temporary directory; the models are the command's own scripted stub, so no key is read and no paid call is made.
"""

import json

import pytest
from sweep_fixtures import (
    CERTS_DOCUMENT,
    FIELD_GOLD,
    FIRST_PIPELINE,
    PATIENT,
    PATIENT_GOLD,
    question,
    write_documents,
)

from jsonrag_eval.question_gold import FieldGold, Place
from jsonrag_eval.question_sets import QuestionRecords
from jsonrag_eval.rerun_columns import COLUMNS
from jsonrag_eval.rerun_product import SHIPPED_SETTING
from jsonrag_eval.rerun_run import KEYCLOAK, Bonus, main
from jsonrag_eval.rerun_sweep import Check, ProductChoice, ProductChoices
from jsonrag_eval.slice_run import ANSWERING, FORMATS, read_stored
from jsonrag_eval.slice_run import Row as SliceRow
from jsonrag_eval.sweep_choice import Choice, Choices, Setting

SEED = 7
# Spec Behaviour 25: the dry run's five formats, those with tuning questions.
DRY = ("openapi-small", "openapi-large", "crd", "cyclonedx", "fhir")
CHOSEN = tuple(dict.fromkeys((*FORMATS, *DRY)))
CHECK_TWO_FAILED = "check 2 failed, so no held-out paid call is made: "
CHECK_ONE_FAILED = "check 1 failed, so no paid call is made"
JSONRAG_TUNED = ("jsonrag-tuned", "jsonrag-tuned-tools")
STANDARD_TUNED = "standard-tuned"
KEYCLOAK_COUNT = 2


def generic_document(fmt):
    return {"kind": "Fixture", "metadata": {"name": f"widget-{fmt}"}}


KEYCLOAK_DOCUMENT = {"bomFormat": "CycloneDX", "specVersion": "1.5", "metadata": {"component": {"name": "keycloak"}}}
EXTRA_DOCUMENTS = {
    "openapi-large/fixture.json": CERTS_DOCUMENT,
    "crd/fixture.json": generic_document("crd"),
    "cyclonedx/fixture.json": generic_document("cyclonedx"),
    KEYCLOAK: KEYCLOAK_DOCUMENT,
}


def dry_question(fmt):
    """The one tuning question of a dry format; with one per format, the dry draw takes every one of them."""
    if fmt == "openapi-small":
        return question(f"dry-{fmt}", fmt=fmt, kind="deep_fact", gold=FIELD_GOLD)
    if fmt == "fhir":
        return question(f"dry-{fmt}", fmt=fmt, kind="deep_fact", document=PATIENT, gold=PATIENT_GOLD)
    document = f"{fmt}/fixture.json"
    pointer = "/info/title" if fmt == "openapi-large" else "/metadata/name"
    answer = "Certificate authority" if fmt == "openapi-large" else f"widget-{fmt}"
    gold = FieldGold(places=(Place(document=document, pointer=pointer),), answer=answer)
    return question(f"dry-{fmt}", fmt=fmt, kind="deep_fact", document=document, gold=gold)


DRY_QUESTIONS = [dry_question(fmt) for fmt in DRY]
KEYCLOAK_GOLD = FieldGold(places=(Place(document=KEYCLOAK, pointer="/metadata/component/name"),), answer="keycloak")


def keycloak_question(identifier):
    return question(
        identifier, fmt="cyclonedx", kind="deep_fact", document=KEYCLOAK, gold=KEYCLOAK_GOLD, split="held_out"
    )


# 25 held-out questions, none of a kind past 16, so the sample takes every one and the dry run's 20% of it is 5.
HELD_OUT = [
    *(question(f"held-unit-{index}", split="held_out") for index in range(16)),
    *(question(f"held-fact-{index}", kind="deep_fact", gold=FIELD_GOLD, split="held_out") for index in range(7)),
    *(keycloak_question(f"kc-{index}") for index in range(KEYCLOAK_COUNT)),
]


def stored_rows(questions, split, judge_of):
    """A stored row per question, column and answering model: script grade wrong, judge grade judge_of(column)."""
    return [
        SliceRow(
            question=item.id,
            format=item.format,
            kind=item.kind,
            split=split,
            arm=arm,
            model=model,
            outcome="wrong",
            script_grade="wrong",
            judge_grade=judge_of(arm),
            reply=json.dumps({"answer": "a stored answer"}),
            judge_reply="a stored verdict",
            given_tokens=0,
            prompt_tokens=900,
            output_tokens=100,
        )
        for item in questions
        for arm in COLUMNS
        for model in ANSWERING
    ]


def write_rows(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(row.model_dump_json() + "\n" for row in rows), encoding="utf-8")


def jsonrag_holds(arm):
    """jsonrag tuned and tuned with tools judged right, standard tuned wrong: jsonrag holds on all five formats."""
    return "right" if arm in JSONRAG_TUNED else "wrong"


def standard_holds(arm):
    """standard tuned judged right, both jsonrag tuned columns wrong: jsonrag holds on none of the five formats."""
    return "right" if arm == STANDARD_TUNED else "wrong"


def arrange(directory, *, check_one_passed, dry_judge=None, held_out_stored=False, tuned=True):
    """The command's inputs under directory; the argv of `run` and the OUTPUT/scratch directory it writes into. With
    tuned False, TUNE is an empty directory: no choices and no check-1.json, so the run tunes first."""
    root = write_documents(directory / "corpus")
    for name, document in EXTRA_DOCUMENTS.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document), encoding="utf-8")
    records = directory / "records.json"
    records.write_text(
        QuestionRecords(seed=SEED, questions=(*DRY_QUESTIONS, *HELD_OUT), dropped=()).model_dump_json(), "utf-8"
    )
    choices = Choices(
        choices=tuple(
            Choice(
                format=fmt, setting=Setting(pipeline=FIRST_PIPELINE, k=10), basis="tuned", every_field=1.0, wins=None
            )
            for fmt in CHOSEN
        )
    )
    product = ProductChoices(
        choices=tuple(
            ProductChoice(format=fmt, setting=SHIPPED_SETTING, basis="tuned", every_field=1.0, wins=None)
            for fmt in CHOSEN
        )
    )
    tune = directory / "tune"
    tune.mkdir()
    if tuned:
        (tune / "choices.json").write_text(choices.model_dump_json(), "utf-8")
        (tune / "product-choices.json").write_text(product.model_dump_json(), "utf-8")
        check_one = Check(name="check 1", figures=(), needed=2, passed=check_one_passed)
        (tune / "check-1.json").write_text(check_one.model_dump_json(), "utf-8")
    run_zero_rows = directory / "run-zero-rows.jsonl"
    run_zero_rows.write_text("", encoding="utf-8")
    run_zero_choices = directory / "run-zero-choices.json"
    run_zero_choices.write_text(choices.model_dump_json(), "utf-8")
    output = directory / "output"
    output.mkdir()
    label = output / "scratch"
    if dry_judge is not None:
        write_rows(label / "dry-run" / "rows.jsonl", stored_rows(DRY_QUESTIONS, "tuning", dry_judge))
    if held_out_stored:
        write_rows(label / "held-out" / "rows.jsonl", stored_rows(HELD_OUT, "held_out", lambda arm: "wrong"))
    cache = directory / "cache"
    cache.mkdir()
    argv = [
        "run",
        str(records),
        str(root),
        str(tune),
        str(output),
        "--cache",
        str(cache),
        "--cost-log",
        str(directory / "costs.tsv"),
        "--judge-provider",
        "StubJudge",
        "--run-zero-rows",
        str(run_zero_rows),
        "--run-zero-choices",
        str(run_zero_choices),
        "--scratch",
        "--stub",
    ]
    return argv, label


def run_checked(directory, capsys, dry_judge, *, held_out_stored):
    """The run after a passed check 1, the dry run's rows stored; OUTPUT/scratch and what the command printed. The
    arrangement is checked: the run answered no dry question itself, so check 2 read the stored rows."""
    argv, label = arrange(directory, check_one_passed=True, dry_judge=dry_judge, held_out_stored=held_out_stored)
    main(argv)
    assert len(read_stored(label / "dry-run" / "rows.jsonl")) == len(DRY) * len(COLUMNS) * len(ANSWERING)
    return label, capsys.readouterr().out.splitlines()


@pytest.fixture
def check_two_failed(tmp_path, capsys, no_hosted_endpoint):
    label, lines = run_checked(tmp_path, capsys, standard_holds, held_out_stored=False)
    assert Check.model_validate_json((label / "check-2.json").read_text(encoding="utf-8")).passed is False
    return label, lines


@pytest.fixture
def checks_passed(tmp_path, capsys, no_hosted_endpoint):
    label, lines = run_checked(tmp_path, capsys, jsonrag_holds, held_out_stored=True)
    assert Check.model_validate_json((label / "check-2.json").read_text(encoding="utf-8")).passed is True
    return label, lines


# Check 1 (Behaviour 26).


def test_run_after_a_failed_check_one_exits_before_any_paid_call(tmp_path, no_hosted_endpoint):
    argv, _ = arrange(tmp_path, check_one_passed=False)
    with pytest.raises(SystemExit, match=CHECK_ONE_FAILED):
        main(argv)
    assert sorted(tmp_path.joinpath("output").rglob("rows.jsonl")) == []


# Check 2 (Behaviour 26).


def test_failed_check_two_stops_before_the_held_out_run(check_two_failed):
    label, _ = check_two_failed
    assert not (label / "held-out").exists()


def test_failed_check_two_reports_the_five_figures_that_failed_it(check_two_failed):
    _, lines = check_two_failed
    (reported,) = [line[len(CHECK_TWO_FAILED) :] for line in lines if line.startswith(CHECK_TWO_FAILED)]
    check = Check.model_validate_json(reported)
    assert sorted((figure.format, figure.holds) for figure in check.figures) == sorted((fmt, False) for fmt in DRY)


def test_passed_check_two_starts_the_held_out_run(checks_passed):
    label, _ = checks_passed
    assert (label / "held-out" / "draw.json").is_file()


def test_passed_checks_run_through_to_the_end_without_a_stop(checks_passed):
    _, lines = checks_passed
    assert "complete" in lines


# One command from check 1 to the held-out run (Behaviour 26 and the ruling of the ledger's "Round 3").


def run_untuned(directory, capsys, dry_judge, *, held_out_stored):
    """One `run` over a TUNE directory with no check-1.json yet, the dry run's rows stored. The arrangement is checked:
    TUNE was empty before the run, the run tuned into it, check 1 passed (the fixture documents are small enough that
    every retrieved column holds every gold field at 8,000 tokens, so jsonrag tuned is at least standard tuned on each
    format it builds), and the run answered no dry question itself. OUTPUT/scratch, TUNE and the printed lines."""
    argv, label = arrange(
        directory, check_one_passed=True, dry_judge=dry_judge, held_out_stored=held_out_stored, tuned=False
    )
    tune = directory / "tune"
    assert list(tune.iterdir()) == []
    main(argv)
    check_one = Check.model_validate_json((tune / "check-1.json").read_text(encoding="utf-8"))
    assert (check_one.name, check_one.passed) == ("check 1", True)
    assert len(read_stored(label / "dry-run" / "rows.jsonl")) == len(DRY) * len(COLUMNS) * len(ANSWERING)
    return label, tune, capsys.readouterr().out.splitlines()


@pytest.fixture
def tuned_through(tmp_path, capsys, no_hosted_endpoint):
    label, tune, lines = run_untuned(tmp_path, capsys, jsonrag_holds, held_out_stored=True)
    assert Check.model_validate_json((label / "check-2.json").read_text(encoding="utf-8")).passed is True
    return label, tune, lines


@pytest.fixture
def tuned_check_two_failed(tmp_path, capsys, no_hosted_endpoint):
    label, tune, lines = run_untuned(tmp_path, capsys, standard_holds, held_out_stored=False)
    assert Check.model_validate_json((label / "check-2.json").read_text(encoding="utf-8")).passed is False
    return label, tune, lines


def test_run_without_check_one_tunes_into_tune_first(tuned_through):
    _, tune, _ = tuned_through
    assert ((tune / "choices.json").is_file(), (tune / "product-choices.json").is_file()) == (True, True)


def test_run_whose_tuning_passes_check_one_goes_on_through_check_two_to_the_held_out_run(tuned_through):
    label, _, lines = tuned_through
    assert ((label / "held-out" / "draw.json").is_file(), "complete" in lines) == (True, True)


def test_run_whose_tuning_passes_check_one_but_fails_check_two_stops_before_the_held_out_run(tuned_check_two_failed):
    label, _, lines = tuned_check_two_failed
    assert (
        (label / "held-out").exists(),
        any(line.startswith(CHECK_TWO_FAILED) for line in lines),
    ) == (False, True)


# The keycloak bonus's record (Behaviour 20, Failure 39).


def test_bonus_records_how_many_keycloak_questions_ran_and_why_it_stopped(checks_passed):
    label, _ = checks_passed
    bonus = Bonus.model_validate_json((label / "bonus" / "bonus.json").read_text(encoding="utf-8"))
    assert (bonus.ran, bonus.of, bonus.stopped) == (
        KEYCLOAK_COUNT,
        KEYCLOAK_COUNT,
        "every keycloak question in the sample ran",
    )
