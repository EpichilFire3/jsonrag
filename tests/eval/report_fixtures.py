"""Fixture rows shared by the final comparison's report tests (tests/eval/test_report_*.py, test_rerun_report*.py).

Every row is written by hand: one question under one arm and one answering model, held out unless a test says
otherwise. A reply row (right or wrong) carries a script grade equal to its outcome and a judge grade, the outcome unless
the test sets another; a row with no reply (ran out of window, does not fit the window, not built) has no grades. So every
figure a test expects is a literal it can derive from the rows by hand. No key, no network, no real corpus, no held-out
record file: the question records are built here, over the small documents of sweep_fixtures.
"""

from sweep_fixtures import CERTS, FIELD_GOLD, FIRST_PIPELINE, PATIENT, PATIENT_GOLD, UNIT_GOLD, question

from jsonrag_eval.question_sets import QuestionRecords
from jsonrag_eval.slice_run import FORMATS
from jsonrag_eval.slice_run import Row as SliceRow
from jsonrag_eval.sweep import Row as SweepRow
from jsonrag_eval.sweep_choice import Choice, Choices, Setting

R = "right"
W = "wrong"
RAN_OUT = "ran out of window"
NO_FIT = "does not fit the window"
NOT_BUILT = "not built"
UNREADABLE = "unreadable"

MODEL_A = "model-a"
MODEL_B = "model-b"

# The format full jsonrag wins on the structure cases, and the one where it only ties the jq agent.
CHARTED = "openapi-small"
TIED = "fhir"

# Spec Behaviour 5: every retrieved-context arm hands over 8,000 tokens, the end-to-end budget.
END_TO_END_BUDGET = 8000


def slice_row(
    question_id,
    arm,
    model,
    outcome,
    *,
    fmt=CHARTED,
    kind="deep_fact",
    judge=None,
    given_tokens=0,
    split="held_out",
):
    """One stored row of the slice. A reply's judge grade is `judge`, or the outcome when none is given."""
    replied = outcome in (R, W)
    return SliceRow(
        question=question_id,
        format=fmt,
        kind=kind,
        split=split,
        arm=arm,
        model=model,
        outcome=outcome,
        script_grade=outcome if replied else None,
        judge_grade=(judge or outcome) if replied else None,
        reply=f"the answer to {question_id}" if replied else None,
        judge_reply=f"the verdict on {question_id}" if replied else None,
        given_tokens=given_tokens,
        prompt_tokens=900,
        output_tokens=100,
    )


def cell(arm, model, outcomes, *, prefix, fmt=CHARTED, kind="deep_fact", judges=None, given_tokens=0):
    """The rows of questions prefix-0, prefix-1, ... under one arm and model, one per outcome."""
    graded = judges or [None] * len(outcomes)
    return [
        slice_row(f"{prefix}-{index}", arm, model, outcome, fmt=fmt, kind=kind, judge=judge, given_tokens=given_tokens)
        for index, (outcome, judge) in enumerate(zip(outcomes, graded, strict=True))
    ]


# Run 1's report (tests/eval/test_rerun_report.py and test_rerun_report_command.py): the three headline columns and the
# formats where jsonrag tuned with tools beats standard tuned (WINS) or only ties it (TIES).
TOOLS = "jsonrag-tuned-tools"
TUNED = "standard-tuned"
DEFAULT = "standard-default"
WINS = ("openapi-small", "crd", "cyclonedx")
TIES = ("openapi-large", "geojson")


def winning_format(fmt):
    """jsonrag tuned with tools 2 of 2 under model-a and 1 of 2 under model-b (0.75); standard tuned 1 of 2 and 0 of 2
    (0.25); standard default none (0.0)."""
    return [
        *cell(TOOLS, MODEL_A, [R, R], prefix=fmt, fmt=fmt),
        *cell(TOOLS, MODEL_B, [R, W], prefix=fmt, fmt=fmt),
        *cell(TUNED, MODEL_A, [R, W], prefix=fmt, fmt=fmt),
        *cell(TUNED, MODEL_B, [W, W], prefix=fmt, fmt=fmt),
        *cell(DEFAULT, MODEL_A, [W, W], prefix=fmt, fmt=fmt),
        *cell(DEFAULT, MODEL_B, [W, W], prefix=fmt, fmt=fmt),
    ]


def tied_format(fmt):
    """jsonrag tuned with tools and standard tuned both 1 of 2 under each model (0.5): a tie, not a beat."""
    return [
        *cell(TOOLS, MODEL_A, [R, W], prefix=fmt, fmt=fmt),
        *cell(TOOLS, MODEL_B, [R, W], prefix=fmt, fmt=fmt),
        *cell(TUNED, MODEL_A, [R, W], prefix=fmt, fmt=fmt),
        *cell(TUNED, MODEL_B, [R, W], prefix=fmt, fmt=fmt),
        *cell(DEFAULT, MODEL_A, [W, W], prefix=fmt, fmt=fmt),
        *cell(DEFAULT, MODEL_B, [W, W], prefix=fmt, fmt=fmt),
    ]


def rows_with_wins(count):
    """count winning formats, the rest of WINS and every format of TIES tied."""
    winners = WINS[:count]
    tied = WINS[count:] + TIES
    return [row for fmt in winners for row in winning_format(fmt)] + [row for fmt in tied for row in tied_format(fmt)]


def charted_and_tied_rows():
    """Two formats under the three headline arms and both models.

    openapi-small, deep-fact questions os-0 and os-1 (structure cases): full jsonrag right 2 of 2 under model-a and 1 of 2
    under model-b, a mean of 0.75, though the judge called every one of its replies wrong; the standard pipeline 1 of 2
    and 0 of 2, a mean of 0.25; the jq agent 1 of 2 under both, 0.5. Its find-unit questions os-unit-0 and os-unit-1 are
    not structure cases: full jsonrag gets none right, the other two arms get all right, so over all rows full jsonrag
    (0.375) would lose to the standard pipeline (0.625).

    fhir, deep-fact questions fh-0 and fh-1: full jsonrag 1 of 2 under both models, 0.5; the standard pipeline 0; the jq
    agent 1 of 2 under both, 0.5, a tie, so full jsonrag does not beat both.
    """
    return [
        *cell("jsonrag-tools", MODEL_A, [R, R], prefix="os", judges=[W, W]),
        *cell("jsonrag-tools", MODEL_B, [R, W], prefix="os", judges=[W, W]),
        *cell("standard", MODEL_A, [R, W], prefix="os"),
        *cell("standard", MODEL_B, [W, W], prefix="os"),
        *cell("jq-agent", MODEL_A, [R, W], prefix="os"),
        *cell("jq-agent", MODEL_B, [R, W], prefix="os"),
        *cell("jsonrag-tools", MODEL_A, [W, W], prefix="os-unit", kind="find_unit"),
        *cell("jsonrag-tools", MODEL_B, [W, W], prefix="os-unit", kind="find_unit"),
        *cell("standard", MODEL_A, [R, R], prefix="os-unit", kind="find_unit"),
        *cell("standard", MODEL_B, [R, R], prefix="os-unit", kind="find_unit"),
        *cell("jq-agent", MODEL_A, [R, R], prefix="os-unit", kind="find_unit"),
        *cell("jq-agent", MODEL_B, [R, R], prefix="os-unit", kind="find_unit"),
        *cell("jsonrag-tools", MODEL_A, [R, W], prefix="fh", fmt=TIED),
        *cell("jsonrag-tools", MODEL_B, [R, W], prefix="fh", fmt=TIED),
        *cell("standard", MODEL_A, [W, W], prefix="fh", fmt=TIED),
        *cell("standard", MODEL_B, [W, W], prefix="fh", fmt=TIED),
        *cell("jq-agent", MODEL_A, [R, W], prefix="fh", fmt=TIED),
        *cell("jq-agent", MODEL_B, [R, W], prefix="fh", fmt=TIED),
    ]


def sweep_row(
    question_id,
    rung,
    ranking,
    every_field,
    *,
    pipeline=None,
    k=None,
    budget=END_TO_END_BUDGET,
    note=None,
    kind="find_unit",
    fraction=None,
):
    """One held-out retrieval row of an openapi-small question, find-unit unless `kind` says otherwise; every_field None
    is a rung not built. The fraction is the every-field score as a float unless `fraction` gives one."""
    if fraction is None and every_field is not None:
        fraction = float(every_field)
    return SweepRow(
        question=question_id,
        format=CHARTED,
        kind=kind,
        split="held_out",
        rung=rung,
        chunker=None if pipeline is None else pipeline.chunker,
        size=None if pipeline is None else pipeline.size,
        ranking=ranking,
        budget=budget,
        k=k,
        every_field=every_field,
        fraction=fraction,
        note=note,
    )


def choices_for_every_format():
    """The first standard pipeline at top-k 10, chosen for every slice format."""
    return Choices(
        choices=tuple(
            Choice(
                format=fmt, setting=Setting(pipeline=FIRST_PIPELINE, k=10), basis="tuned", every_field=1.0, wins=None
            )
            for fmt in FORMATS
        )
    )


def record(identifier, fmt, kind, split):
    """A question record: openapi-small over the certificate document, fhir over the patient bundle."""
    if fmt == TIED:
        return question(identifier, fmt=fmt, kind=kind, document=PATIENT, gold=PATIENT_GOLD, split=split)
    gold = FIELD_GOLD if kind == "deep_fact" else UNIT_GOLD
    return question(identifier, fmt=fmt, kind=kind, document=CERTS, gold=gold, split=split)


def records_for(rows):
    """The question records of every question the rows name, each once, in the set its row names."""
    seen = {}
    for row in rows:
        seen.setdefault(row.question, record(row.question, row.format, row.kind, row.split))
    return QuestionRecords(seed=7, questions=tuple(seen.values()), dropped=())
