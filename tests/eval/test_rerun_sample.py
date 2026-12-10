"""Run 1's questions (jsonrag_eval.slice_run.draw_sample, jsonrag_eval.rerun_run): the held-out sample, the answer keys
that contradict their wording, the dry run's draw and check 2.

Spec items (final-comparison-rerun): Behaviour 17 (per format and kind, run 0's 8 drawn held-out questions plus never-drawn
ones by a seeded draw up to 16; FHIR only from patients within 7.5 MB; the seed recorded so a rerun draws the same), 18 (a
question whose key contradicts its wording, such as a key at `.../items` when the question names `items.kind`, is fixed
or dropped and logged before any paid call answers it), 25 (the dry run: tuning questions numbering 20% of the main
sample over openapi-small, openapi-large, crd, cyclonedx and FHIR, stratified by kind, seeded; check 2 passes when jsonrag
tuned or tuned with tools has a judge right rate at least standard tuned's on 3 of the 5). The epic orchestrator's ruling
(ledger "Round 3"): "the dry run applies the same FHIR 7.5 MB patient limit as the held-out sample", so the dry draw
takes the documents root and counts the patient documents it left out.

Question records are built here over the small fixture documents of sweep_fixtures; the one FHIR document over the limit
is written by the test. No test reads the corpus, spends or reaches the network.
"""

import json

import pytest
from report_fixtures import MODEL_A, R, W
from sweep_fixtures import CERTS, PATIENT, PATIENT_GOLD, UNIT_GOLD, question, write_documents

from jsonrag_eval.question_gold import FieldGold, Place, UnitGold
from jsonrag_eval.question_sets import QuestionRecords, SplitQuestion, measured_kinds
from jsonrag_eval.rerun_run import check_two, dry_draw, fix_keys, spread
from jsonrag_eval.slice_run import Row as SliceRow
from jsonrag_eval.slice_run import draw, draw_sample, main_quota

SEED = 7
BIG_PATIENT = "fhir/patient-big.json"
# Over 7.5 MB whichever megabyte is meant: 7,500,000 bytes or 7.5 x 1,048,576 = 7,864,320.
BIG_BYTES = 8_000_000


def records(*questions):
    return QuestionRecords(seed=SEED, questions=tuple(questions), dropped=())


def openapi_pool(count, *, split="held_out"):
    """count find-the-unit questions of openapi-small over the W-GURU certificate document."""
    return [question(f"os-{split}-{index}", split=split) for index in range(count)]


def fhir_question(identifier, document, gold: UnitGold | FieldGold = PATIENT_GOLD):
    return question(identifier, fmt="fhir", kind="deep_fact", document=document, gold=gold, split="held_out")


@pytest.fixture
def root(tmp_path):
    """The fixture documents under tmp/corpus, and one FHIR patient document of 8,000,000 bytes."""
    corpus = write_documents(tmp_path / "corpus")
    head = '{"resourceType": "Bundle", "type": "collection", "entry": [], "padding": "'
    tail = '"}'
    (corpus / BIG_PATIENT).write_text(head + "x" * (BIG_BYTES - len(head) - len(tail)) + tail, encoding="utf-8")
    assert (corpus / BIG_PATIENT).stat().st_size == BIG_BYTES
    return corpus


BIG_GOLD = UnitGold(places=(Place(document=BIG_PATIENT, pointer="/entry"),))
FHIR_SMALL = [fhir_question(f"fh-small-{index}", PATIENT) for index in range(6)]
FHIR_BIG = [fhir_question(f"fh-big-{index}", BIG_PATIENT, gold=BIG_GOLD) for index in range(4)]


# The held-out sample (Behaviour 17).


def test_sample_takes_16_questions_of_a_kind_whose_pool_holds_more(root):
    sample = draw_sample(records(*openapi_pool(20)), root, formats=("openapi-small",))
    assert len(sample.ids) == 16


def test_sample_takes_every_question_of_a_kind_whose_pool_holds_fewer_than_16(root):
    sample = draw_sample(records(*openapi_pool(3)), root, formats=("openapi-small",))
    assert sorted(sample.ids) == ["os-held_out-0", "os-held_out-1", "os-held_out-2"]


def test_sample_holds_every_question_run_zero_drew(root):
    pool = records(*openapi_pool(20))
    # Run 0's draw: the main quota's, from the same seed, as run 0 drew it.
    run_zero = draw(pool, "held_out", main_quota, formats=("openapi-small",))
    sample = draw_sample(pool, root, formats=("openapi-small",))
    assert set(run_zero.ids) <= set(sample.ids)


def test_sample_drawn_twice_from_the_recorded_seed_is_the_same(root):
    pool = records(*openapi_pool(20), *FHIR_SMALL)
    assert draw_sample(pool, root, formats=("openapi-small", "fhir")) == draw_sample(
        pool, root, formats=("openapi-small", "fhir")
    )


def test_sample_records_the_question_records_seed(root):
    assert draw_sample(records(*openapi_pool(20)), root, formats=("openapi-small",)).seed == SEED


def test_sample_takes_no_fhir_question_on_a_patient_document_over_the_limit(root):
    sample = draw_sample(records(*FHIR_SMALL, *FHIR_BIG), root, formats=("fhir",))
    assert sorted(sample.ids) == sorted(item.id for item in FHIR_SMALL)


def test_sample_counts_the_fhir_documents_left_out(root):
    assert draw_sample(records(*FHIR_SMALL, *FHIR_BIG), root, formats=("fhir",)).left_out == 1


# Answer keys that contradict their wording (Behaviour 18).


def items_kind_question():
    """A CRD find-the-unit question naming items.kind, its key pointing at the items schema above it."""
    pointer = "/spec/versions/0/schema/openAPIV3Schema/properties/spec/properties/items"
    return SplitQuestion(
        id="crd-items-kind",
        format="crd",
        kind="find_unit",
        text="Which schema declares the field items.kind?",
        document="crd/widgets.json",
        source="subagent",
        gold=UnitGold(places=(Place(document="crd/widgets.json", pointer=pointer),)),
        split="held_out",
    )


def test_question_whose_key_contradicts_its_wording_is_dropped_and_logged():
    kept, fixes = fix_keys([items_kind_question(), question("q-consistent", split="held_out")])
    assert ([item.id for item in kept], [(fix.question, fix.action) for fix in fixes]) == (
        ["q-consistent"],
        [("crd-items-kind", "dropped")],
    )


# The dry run (Behaviour 25).

DRY_FORMATS = ("openapi-small", "openapi-large", "crd", "cyclonedx", "fhir")


def tuning_pool():
    """Three tuning questions in each measured kind of each dry format, and one held-out one per kind that the dry run
    must not take."""
    pool = []
    for fmt in DRY_FORMATS:
        document = PATIENT if fmt == "fhir" else CERTS
        gold = PATIENT_GOLD if fmt == "fhir" else UNIT_GOLD
        for kind in measured_kinds(fmt):
            pool += [
                question(f"{fmt}-{kind}-t{index}", fmt=fmt, kind=kind, document=document, gold=gold)
                for index in range(3)
            ]
            pool.append(
                question(f"{fmt}-{kind}-h0", fmt=fmt, kind=kind, document=document, split="held_out", gold=gold)
            )
    return records(*pool)


def test_dry_run_draws_20_percent_of_the_main_sample_spread_over_the_five_formats(root):
    # 20% of a main sample of 50 is 10 questions, shared over the five formats: 2 for each.
    ids = dry_draw(tuning_pool(), 50, root).ids
    per_format = {fmt: sum(identifier.startswith(f"{fmt}-") for identifier in ids) for fmt in DRY_FORMATS}
    assert (len(ids), per_format) == (10, {fmt: 2 for fmt in DRY_FORMATS})


def test_dry_run_draws_no_held_out_question(root):
    assert {identifier.split("-")[-1][0] for identifier in dry_draw(tuning_pool(), 50, root).ids} == {"t"}


def test_dry_run_draw_records_the_seed_and_draws_the_same_twice(root):
    first = dry_draw(tuning_pool(), 50, root)
    assert (first.seed, first) == (SEED, dry_draw(tuning_pool(), 50, root))


def big_patient_pool():
    """tuning_pool's four formats other than FHIR, and FHIR tuning questions in every measured kind on the patient
    document over the limit only: a dry run that let them in would draw FHIR's share from them."""
    pool = [item for item in tuning_pool().questions if item.format != "fhir"]
    pool += [
        question(f"fhir-{kind}-big{index}", fmt="fhir", kind=kind, document=BIG_PATIENT, gold=BIG_GOLD)
        for kind in measured_kinds("fhir")
        for index in range(3)
    ]
    return records(*pool)


def test_dry_run_draws_no_fhir_question_on_a_patient_document_over_the_limit(root):
    # The ruled limit is the held-out sample's: 7,500,000 bytes, which the 8,000,000-byte patient document passes.
    assert (root / BIG_PATIENT).stat().st_size > 7_500_000
    pool = big_patient_pool()
    assert any(item.document == BIG_PATIENT and item.split == "tuning" for item in pool.questions)
    sample = dry_draw(pool, 50, root)
    assert [identifier for identifier in sample.ids if "-big" in identifier] == []


def test_dry_run_draw_counts_the_fhir_documents_left_out(root):
    assert dry_draw(big_patient_pool(), 50, root).left_out == 1


@pytest.mark.parametrize(
    ("total", "keys", "shares"),
    [
        pytest.param(10, ("a", "b", "c", "d", "e"), [2, 2, 2, 2, 2], id="even"),
        pytest.param(7, ("a", "b", "c"), [2, 2, 3], id="remainder-of-one"),
        pytest.param(0, ("a", "b"), [0, 0], id="nothing-to-share"),
    ],
)
def test_spread_shares_a_total_as_evenly_as_it_goes(total, keys, shares):
    assert sorted(spread(total, keys, "seed").values()) == shares


def test_spread_gives_the_remainder_to_the_same_keys_from_the_same_seed():
    assert spread(7, ("a", "b", "c"), "seed") == spread(7, ("a", "b", "c"), "seed")


# Check 2 (Behaviour 25, 26).


def dry_row(identifier, arm, fmt, judge):
    """A dry-run reply row whose script grade is right and whose judge grade is `judge`: check 2 reads the judge."""
    return SliceRow(
        question=identifier,
        format=fmt,
        kind="find_unit",
        split="tuning",
        arm=arm,
        model=MODEL_A,
        outcome=R,
        script_grade=R,
        judge_grade=judge,
        reply=json.dumps({"answer": identifier}),
        judge_reply=f"the verdict on {identifier}",
        given_tokens=0,
        prompt_tokens=900,
        output_tokens=100,
    )


def format_rows(fmt, tuned, tools, standard):
    """Two questions of fmt under jsonrag tuned, tuned with tools and standard tuned, each judged as given."""
    rows = []
    for arm, judges in (("jsonrag-tuned", tuned), ("jsonrag-tuned-tools", tools), ("standard-tuned", standard)):
        rows += [dry_row(f"{fmt}-t{index}", arm, fmt, judge) for index, judge in enumerate(judges)]
    return rows


def dry_rows(crd_tuned):
    """openapi-small holds (tuned 1.0 against 0.5), openapi-large holds through the tools (0.5 against 0.5), crd holds
    with crd_tuned [R, W] (0.5 against 0.5) and not with [W, W]; cyclonedx (0 against 0.5) and fhir (0.5 against 1.0)
    do not."""
    return [
        *format_rows("openapi-small", [R, R], [W, W], [R, W]),
        *format_rows("openapi-large", [W, W], [R, W], [R, W]),
        *format_rows("crd", crd_tuned, [W, W], [R, W]),
        *format_rows("cyclonedx", [W, W], [W, W], [R, W]),
        *format_rows("fhir", [W, W], [R, W], [R, R]),
    ]


@pytest.mark.parametrize(
    ("crd_tuned", "passed"),
    [
        pytest.param([R, W], True, id="3-of-5"),
        pytest.param([W, W], False, id="2-of-5"),
    ],
)
def test_check_two_passes_when_jsonrag_holds_its_judge_rate_on_3_of_5_formats(crd_tuned, passed):
    check = check_two(dry_rows(crd_tuned))
    assert (check.name, check.needed, check.passed) == ("check 2", 3, passed)


def test_check_two_records_five_figures_from_the_judge_grade():
    figures = sorted(
        (figure.format, figure.jsonrag, figure.standard, figure.holds) for figure in check_two(dry_rows([R, W])).figures
    )
    assert figures == [
        ("crd", pytest.approx(0.5), pytest.approx(0.5), True),
        ("cyclonedx", pytest.approx(0.0), pytest.approx(0.5), False),
        ("fhir", pytest.approx(0.5), pytest.approx(1.0), False),
        ("openapi-large", pytest.approx(0.5), pytest.approx(0.5), True),
        ("openapi-small", pytest.approx(1.0), pytest.approx(0.5), True),
    ]
