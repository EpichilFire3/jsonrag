"""The pre-registered decision rule over stage 2b's graded rows (.spec/p2-assembly-card.md, Behaviour 20 and 23 to 27,
Failure 38, Addendum 1 requirements 42, 43 and 47, Addendum 6 requirements 66 and 67, Addendum 8 requirements 74 to 76).

Each non-anchor cell is compared with the anchor per model and per metric, paired by task. Request validity is decided
on the llm-style request tasks alone; factual accuracy on every factual task. A cell is clearly worse at a net loss of
more than 3n/100 tasks with a Holm-corrected sign-flip p below 0.05, clearly better at such a gain, equivalent when its
whole 95 percent paired bootstrap interval lies within 3 points, and unresolved otherwise. The Holm family is the
non-anchor cells that ran, within one model and metric. A cell clearly worse on DeepSeek or Gemma is eliminated;
requirement 24's order (clearly better on request validity on both DeepSeek and Gemma, then on factual accuracy, then the
lowest p95 tokens over the 2b task operations with differences under 2 percent tied, then lower complexity; several
clearly better on one metric go to the fewest tokens) picks a winner within each factor. Complexity ranks pointers,
inline-stub, budgeted-1k, then minified, pretty, unquoted, the sixth, policy first. When the two winners are not one
tested cell their combination runs as the convergence cell, a single uncorrected contrast; the default is the cell that
holds both winners, else the convergence cell unless it is clearly worse on DeepSeek or Gemma, else the single-factor
winner that ranks first. A default clearly worse on gpt-oss-20b alone carries a second configuration: the best surviving
cell on gpt-oss-20b under the same order, leaving out every non-anchor cell clearly worse there; the anchor stays a
candidate. The default budget is 1k unless budgeted-1k + minified is clearly worse on DeepSeek or Gemma, on either
metric. A run that is not complete chooses no default.

Rulings, not spec, tested as the code's documented contract (decision D14 among them): decide takes one list of graded
rows, the six cells' and, once it has run, the convergence cell's together, told apart by their cell label, and the one
RunStatus the run wrote last: the six-cell stage's at stage_2b.SIX_CELL_STAGE or, once the convergence cell has run,
its own at stage_2b.CONVERGENCE_STAGE. decide names the convergence cell and waits, with no default, until its rows are
among those given; a status other than complete, paused included, and at either stage, gives no default and no
contrasts; the p95 tie holds when a count is under 102 percent of the lowest. decide reads only a status's state (and
its reason, for the note), so every other RunStatus field is a fixed value here.

Named input errors (decision.DecisionInputError and its subclasses, decision D14), a defect upstream of the rule, raised
rather than decided around: MissingOperationRows when stage 2a has no row of the convergence cell over the 2b task
operations (a round-trip failure in those rows is a genuine result and still skips the cell with a reason, requirement
67); IncompleteScores when, in a complete run, a plan cell or the anchor has no graded rows on a pinned model or metric,
the convergence cell's rows for some models only included; NoSharedTasks when a cell and the anchor have rows on a model
and metric but no task in common.

The plan is built by hand (Plan2b, as tests/p2_assembly/test_plan_2b_report.py builds one): 300 llm-style and 24
human-style request tasks and 200 factual tasks, so 3n/100 is 9 tasks for request validity and 6 for factual accuracy,
both whole. Each task has an operation of its own. Every row is a GradedRow built as stage 2b writes one
(tests/p2_assembly/test_reply_grading.py), its kind read from the committed plan's own calls (gate_inputs). On each model
and metric the anchor misses the first 40 tasks and hits the rest; a cell given (losses, gains) hits the first `gains`
of those 40 and misses the `losses` tasks after them, and is the anchor's equal elsewhere, so every other contrast has
no non-zero difference (p of 1, interval [0, 0]). Sign-flip p values follow by hand: 10 losses give 2^-9 = 0.001953125,
9 give 2^-8, 7 give 2^-6, 6 give 2^-5; 16 losses and 4 gains give 1549/131072 = 0.0118179, which Holm over 5 cells
makes 0.0590897 and over 4 makes 0.0472717. Each bootstrap interval used for a label is far from 3 points: one loss and
one gain resample to within 3 tasks of zero, while 9 losses resample to a lower bound near -15.

Stage 2a's rows come from the shared operation_row_grid (build_operation_rows): every task operation carries the same count per policy and
serialisation, FLAT_TOKENS (500 everywhere) unless a case gives MEASURED_TOKENS or changes a cell, so a cell's p95 over
the task operations is its count. decide keys a task to stage 2a's rows by (task.doc, task.operation), for a request
task and a factual task alike.
"""

import re
from types import SimpleNamespace

import pytest
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER
from stage_stub import STANDING_USAGE

from p2_assembly.decision import IncompleteScores, MissingOperationRows, NoSharedTasks, decide, report
from p2_assembly.factual_tasks import FactualTask, derive_task_id
from p2_assembly.grading import GradedRow
from p2_assembly.plan_2b import Cell, Plan2b
from p2_assembly.stage_2b import CONVERGENCE_STAGE, SIX_CELL_STAGE, RunStatus, hash_plan, list_calls
from p2_assembly.tasks import RequestTask

MODELS = (DEEPSEEK, GEMMA, GPT_OSS)
REQUEST_VALIDITY = "request validity"
FACTUAL_ACCURACY = "factual accuracy"
# Not a metric: the effects key for the human-style request tasks, which decide nothing.
HUMAN_STYLE = "human-style request tasks"
WORSE = "clearly worse"
BETTER = "clearly better"
EQUIVALENT = "equivalent"
UNRESOLVED = "unresolved"

ANCHOR = Cell("inline-stub", "minified")
POINTERS = Cell("pointers", "minified")
BUDGETED = Cell("budgeted-1k", "minified")
PRETTY = Cell("inline-stub", "pretty")
UNQUOTED = Cell("inline-stub", "unquoted")
SIXTH = Cell("inline-stub", "yaml")
BUDGETED_UNQUOTED = Cell("budgeted-1k", "unquoted")
POINTERS_YAML = Cell("pointers", "yaml")

POLICIES = ("inline-stub", "pointers", "budgeted-1k")
SERIALISATIONS = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")
TASK_DOCUMENT = "w-guru-kennel.yaml"
LLM_TASKS = 300
HUMAN_TASKS = 24
FACTUAL_TASKS = 200
GAIN_SLOTS = {REQUEST_VALIDITY: 40, HUMAN_STYLE: 0, FACTUAL_ACCURACY: 40}
SPEND_CAP_REASON = "logged cost reached the USD 3.00 spend cap"
WALL_CLOCK_REASON = "stage 2b passed its 240-minute wall-clock budget"
# A commit for the status field decide does not read; any commit id serves.
STATUS_COMMIT = "4bd391eefd319a8feb87e61704f5218e0e9fd858"


def build_plan(cells, sixth):
    """A frozen plan over the cells given: 300 llm-style and 24 human-style request tasks and 200 factual tasks, each on
    an operation of its own in TASK_DOCUMENT, every serialisation round-tripping."""
    requests = [
        RequestTask(
            f"guru-{style}-{index:03d}",
            TASK_DOCUMENT,
            f"{TASK_DOCUMENT}#/paths/~1{style}~1{index:03d}/post",
            style,
            1,
            500,
        )
        for style, count in (("llm", LLM_TASKS), ("human", HUMAN_TASKS))
        for index in range(count)
    ]
    factuals = [
        FactualTask(
            doc=TASK_DOCUMENT,
            operation=f"{TASK_DOCUMENT}#/paths/~1facts~1{index:03d}/get",
            kind="required",
            logical=f"/paths/~1facts~1{index:03d}/get/parameters/0",
            physical=f"/paths/~1facts~1{index:03d}/get/parameters/0",
            subject=None,
            depth=0,
            answer=True,
            question=f"Is the parameter at /paths/~1facts~1{index:03d}/get/parameters/0 required?",
        )
        for index in range(FACTUAL_TASKS)
    ]
    return Plan2b(
        seed=20261109,
        request_tasks=requests,
        factual_tasks=factuals,
        cells=list(cells),
        p95_tokens={"ts-like": 455.0, "yaml": 382.0, "flat-paths": 617.0},
        round_trip=dict.fromkeys(SERIALISATIONS, True),
        over_cap=[],
        sixth=sixth,
        holm_contrasts=len(cells) - 1,
    )


SIX_CELL_PLAN = build_plan([ANCHOR, POINTERS, BUDGETED, PRETTY, UNQUOTED, SIXTH], "yaml")
FIVE_CELL_PLAN = build_plan([ANCHOR, POINTERS, BUDGETED, PRETTY, UNQUOTED], None)

LLM_IDS = [derive_task_id(task) for task in SIX_CELL_PLAN.request_tasks if task.style == "llm"]
FACTUAL_IDS = [derive_task_id(task) for task in SIX_CELL_PLAN.factual_tasks]
# Halves of each metric's tasks, so a cell and the anchor can be given rows on disjoint tasks.
LLM_FIRST_HALF = frozenset(LLM_IDS[:150])
LLM_SECOND_HALF = frozenset(LLM_IDS[150:])
FACTUAL_FIRST_HALF = frozenset(FACTUAL_IDS[:100])
FACTUAL_SECOND_HALF = frozenset(FACTUAL_IDS[100:])

FLAT_TOKENS = {policy: dict.fromkeys(SERIALISATIONS, 500) for policy in POLICIES}
MEASURED_TOKENS = {
    "inline-stub": {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617},
    "pointers": {"pretty": 610, "minified": 270, "unquoted": 255, "ts-like": 301, "yaml": 262, "flat-paths": 433},
    "budgeted-1k": {"pretty": 990, "minified": 812, "unquoted": 790, "ts-like": 845, "yaml": 801, "flat-paths": 950},
}


def build_tokens(overrides, base=FLAT_TOKENS):
    """Counts per policy and serialisation: base, with each cell in overrides at the count given."""
    tokens = {policy: dict(counts) for policy, counts in base.items()}
    for cell, count in overrides.items():
        tokens[cell.policy][cell.serialisation] = count
    return tokens


# Policy winner budgeted-1k (500) and serialisation winner unquoted (500), neither clearly better: tied on tokens.
TIED_WINNER_TOKENS = build_tokens(
    {ANCHOR: 600, POINTERS: 700, BUDGETED: 500, PRETTY: 700, UNQUOTED: 500, SIXTH: 700, BUDGETED_UNQUOTED: 450}
)
OTHER_OPERATIONS = [
    (TASK_DOCUMENT, f"{TASK_DOCUMENT}#/paths/~1others~1{index:03d}/get", build_tokens({POINTERS: 9000}))
    for index in range(100)
]

# Requirement 43's worked example: budgeted-1k + minified and inline-stub + unquoted clearly better on request validity.
BOTH_FACTORS_BETTER = {
    (DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (0, 10),
    (GEMMA, REQUEST_VALIDITY, BUDGETED): (0, 10),
    (DEEPSEEK, REQUEST_VALIDITY, UNQUOTED): (0, 10),
    (GEMMA, REQUEST_VALIDITY, UNQUOTED): (0, 10),
}
REQUEST_AND_FACTUAL_BETTER = {
    (DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (0, 10),
    (GEMMA, REQUEST_VALIDITY, BUDGETED): (0, 10),
    (DEEPSEEK, FACTUAL_ACCURACY, UNQUOTED): (0, 10),
    (GEMMA, FACTUAL_ACCURACY, UNQUOTED): (0, 10),
}
SIXTH_BETTER = {
    (DEEPSEEK, REQUEST_VALIDITY, SIXTH): (0, 10),
    (GEMMA, REQUEST_VALIDITY, SIXTH): (0, 10),
}
SIXTH_FAILS_UNDER_POINTERS = {("pointers", "yaml"): {"is_round_trip": False}}


def build_graded_rows(plan, kinds, cells, effects, repeats=False, repaired_misses=False):
    """Graded rows of every task of the plan in each cell given on each model. On each model and metric the anchor
    misses the first GAIN_SLOTS tasks and hits the rest; a cell with (losses, gains) in effects hits the first `gains`
    of those and misses the `losses` tasks after them. With repeats, each anchor row has an A/A repeat that misses;
    with repaired_misses, every repaired score is a hit in the anchor and a miss elsewhere."""
    groups = [
        (REQUEST_VALIDITY, kinds.request, [task for task in plan.request_tasks if task.style == "llm"]),
        (HUMAN_STYLE, kinds.request, [task for task in plan.request_tasks if task.style == "human"]),
        (FACTUAL_ACCURACY, kinds.factual, list(plan.factual_tasks)),
    ]
    scored = [
        (model, kind, derive_task_id(task), cell, index < gains or index >= GAIN_SLOTS[group] + losses, False)
        for model in MODELS
        for group, kind, tasks in groups
        for cell in cells
        for losses, gains in [effects.get((model, group, cell), (0, 0))]
        for index, task in enumerate(tasks)
    ]
    repeated = [(model, kind, task, cell, False, True) for model, kind, task, cell, _, _ in scored if cell == ANCHOR]
    return [
        GradedRow(
            task=task,
            kind=kind,
            cell=cell.label,
            is_repeat=is_repeat,
            model=model,
            served_model=model,
            provider=REPLY_PROVIDER[model],
            call=f"{model} {task} {cell.label} {is_repeat}",
            shared_with=(),
            content="",
            finish_reason="stop",
            usage=STANDING_USAGE,
            from_cache=False,
            sent_at=None,
            duration_seconds=None,
            attempts=1,
            strict=strict,
            repaired=cell == ANCHOR if repaired_misses else strict,
        )
        for model, kind, task, cell, strict, is_repeat in [*scored, *(repeated if repeats else [])]
    ]


def find_contrast(decision, model, metric, cell):
    """The decision's one contrast of the cell on the model and metric."""
    (contrast,) = [each for each in decision.contrasts if (each.model, each.metric, each.cell) == (model, metric, cell)]
    return contrast


def build_status(state, stage, reason, plan):
    """A run status of the state, stage and reason given, every other field fixed: decide reads only the state and
    the reason."""
    return RunStatus(
        state=state,
        reason=reason,
        stage=stage,
        call="",
        cost_usd=0.0,
        commit=STATUS_COMMIT,
        plan_hash=hash_plan(plan),
        ceiling_minutes=1,
        estimate_seconds=30.0,
        elapsed_seconds=0.0,
    )


def keep_every_row(row):
    """Every graded row is kept."""
    return True


@pytest.fixture(scope="module")
def run_decision(gate_inputs, operation_row_grid):
    """Run the decision rule as the run's records give it: over the plan given (the six-cell plan unless a test names
    the five-cell one), one list of graded rows and one status. The rows are the six cells' with the effects given and,
    when a convergence (cell, effects) is given, that cell's rows on every task and model after them; only the six-cell
    rows `keep` accepts and the convergence rows `keep_convergence` accepts are passed in. The status has the state and
    reason given, at the six-cell stage, or at the convergence stage when a convergence cell is given (the status the
    run writes once the convergence cell has run). Stage 2a's rows are at tokens, or the rows given. A row's kind is
    the kind the committed plan's own calls carry for a request or a factual task."""
    kind_of = {call.task: call.kind for call in list_calls(gate_inputs.plan, gate_inputs.inventory)}
    kinds = SimpleNamespace(
        request=kind_of[derive_task_id(gate_inputs.plan.request_tasks[0])],
        factual=kind_of[derive_task_id(gate_inputs.plan.factual_tasks[0])],
    )

    def run(
        effects=None,
        tokens=FLAT_TOKENS,
        *,
        plan=SIX_CELL_PLAN,
        convergence=None,
        state="complete",
        reason="",
        operation_rows=None,
        repeats=False,
        repaired_misses=False,
        keep=keep_every_row,
        keep_convergence=keep_every_row,
    ):
        built = build_graded_rows(plan, kinds, plan.cells, effects or {}, repeats, repaired_misses)
        rows = [row for row in built if keep(row)]
        cell, convergence_effects = convergence if convergence is not None else (None, {})
        converged = build_graded_rows(plan, kinds, [cell], convergence_effects) if cell is not None else []
        rows += [row for row in converged if keep_convergence(row)]
        measured = (
            operation_rows if operation_rows is not None else operation_row_grid.build_operation_rows(plan, tokens)
        )
        stage = CONVERGENCE_STAGE if cell is not None else SIX_CELL_STAGE
        return decide(rows, plan, measured, build_status(state, stage, reason, plan))

    return run


LABELS = [
    pytest.param((0, 0), EQUIVALENT, id="no-difference"),
    pytest.param((1, 1), EQUIVALENT, id="one-loss-one-gain-within-3-points"),
    pytest.param((10, 0), WORSE, id="ten-losses-above-3n-over-100"),
    pytest.param((9, 0), UNRESOLVED, id="nine-losses-at-3n-over-100"),
    pytest.param((0, 10), BETTER, id="ten-gains-above-3n-over-100"),
    pytest.param((0, 9), UNRESOLVED, id="nine-gains-at-3n-over-100"),
    pytest.param((16, 4), UNRESOLVED, id="sixteen-losses-four-gains-holm-p-above-0-05"),
]

FACTUAL_LABELS = [
    pytest.param((8, 0), WORSE, id="eight-losses-above-3n-over-100"),
    pytest.param((7, 0), UNRESOLVED, id="seven-losses-holm-p-above-0-05"),
    pytest.param((0, 8), BETTER, id="eight-gains-above-3n-over-100"),
]

ELIMINATING = [
    pytest.param({(DEEPSEEK, REQUEST_VALIDITY, POINTERS): (10, 0)}, id="deepseek-request-validity"),
    pytest.param({(GEMMA, FACTUAL_ACCURACY, POINTERS): (10, 0)}, id="gemma-factual-accuracy"),
]

POLICY_ORDER = [
    pytest.param(
        {(DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (0, 10), (GEMMA, REQUEST_VALIDITY, BUDGETED): (0, 10)},
        MEASURED_TOKENS,
        BUDGETED,
        id="better-on-request-validity-beats-fewer-tokens",
    ),
    pytest.param(
        {
            (DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (0, 10),
            (GEMMA, REQUEST_VALIDITY, BUDGETED): (0, 10),
            (DEEPSEEK, FACTUAL_ACCURACY, POINTERS): (0, 10),
            (GEMMA, FACTUAL_ACCURACY, POINTERS): (0, 10),
        },
        MEASURED_TOKENS,
        BUDGETED,
        id="request-validity-ranks-before-factual-accuracy",
    ),
    pytest.param(
        {(DEEPSEEK, FACTUAL_ACCURACY, BUDGETED): (0, 10), (GEMMA, FACTUAL_ACCURACY, BUDGETED): (0, 10)},
        MEASURED_TOKENS,
        BUDGETED,
        id="better-on-factual-accuracy-beats-fewer-tokens",
    ),
    pytest.param(
        {(DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (0, 10)},
        MEASURED_TOKENS,
        POINTERS,
        id="better-on-deepseek-alone-does-not-count",
    ),
    pytest.param(
        {(GEMMA, REQUEST_VALIDITY, BUDGETED): (0, 10)},
        MEASURED_TOKENS,
        POINTERS,
        id="better-on-gemma-alone-does-not-count",
    ),
    pytest.param(
        {
            (DEEPSEEK, REQUEST_VALIDITY, POINTERS): (0, 10),
            (GEMMA, REQUEST_VALIDITY, POINTERS): (0, 10),
            (DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (0, 10),
            (GEMMA, REQUEST_VALIDITY, BUDGETED): (0, 10),
        },
        build_tokens({POINTERS: 600, BUDGETED: 250}),
        BUDGETED,
        id="several-better-go-to-the-fewest-tokens",
    ),
    pytest.param({}, build_tokens({POINTERS: 600, BUDGETED: 300}), BUDGETED, id="none-better-go-to-the-fewest-tokens"),
    pytest.param(
        {},
        build_tokens({ANCHOR: 600, POINTERS: 509}),
        POINTERS,
        id="under-2-percent-more-tokens-ties-to-lower-complexity",
    ),
    pytest.param({}, build_tokens({ANCHOR: 600, POINTERS: 510}), BUDGETED, id="2-percent-more-tokens-does-not-tie"),
    pytest.param({}, FLAT_TOKENS, POINTERS, id="equal-tokens-go-to-pointers"),
    pytest.param({}, build_tokens({POINTERS: 700}), ANCHOR, id="inline-stub-ranks-before-budgeted-1k"),
]

SERIALISATION_ORDER = [
    pytest.param({}, FLAT_TOKENS, ANCHOR, id="equal-tokens-go-to-minified"),
    pytest.param({}, build_tokens({ANCHOR: 600}), PRETTY, id="pretty-ranks-before-unquoted-and-the-sixth"),
    pytest.param({}, build_tokens({ANCHOR: 600, PRETTY: 700}), UNQUOTED, id="unquoted-ranks-before-the-sixth"),
    pytest.param(SIXTH_BETTER, MEASURED_TOKENS, SIXTH, id="better-on-request-validity-beats-fewer-tokens"),
]

DEFAULTS_HOLDING_BOTH_WINNERS = [
    pytest.param({}, FLAT_TOKENS, POINTERS, id="pointers-and-minified"),
    pytest.param(
        {(DEEPSEEK, REQUEST_VALIDITY, UNQUOTED): (0, 10), (GEMMA, REQUEST_VALIDITY, UNQUOTED): (0, 10)},
        build_tokens({POINTERS: 600, BUDGETED: 600}),
        UNQUOTED,
        id="inline-stub-and-unquoted",
    ),
    pytest.param(
        {(DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (0, 10), (GEMMA, REQUEST_VALIDITY, BUDGETED): (0, 10)},
        FLAT_TOKENS,
        BUDGETED,
        id="budgeted-1k-and-minified",
    ),
]

CONVERGENCE_NOT_WORSE = [
    pytest.param({}, id="no-difference"),
    pytest.param(
        {(DEEPSEEK, FACTUAL_ACCURACY, BUDGETED_UNQUOTED): (6, 0)}, id="six-factual-losses-at-3n-over-100-on-deepseek"
    ),
    pytest.param(
        {(GEMMA, REQUEST_VALIDITY, BUDGETED_UNQUOTED): (9, 0)}, id="nine-request-losses-at-3n-over-100-on-gemma"
    ),
    pytest.param({(GPT_OSS, REQUEST_VALIDITY, BUDGETED_UNQUOTED): (10, 0)}, id="clearly-worse-on-gpt-oss-alone"),
]

CONVERGENCE_WORSE = [
    pytest.param(
        BOTH_FACTORS_BETTER,
        MEASURED_TOKENS,
        {(DEEPSEEK, REQUEST_VALIDITY, BUDGETED_UNQUOTED): (10, 0)},
        UNQUOTED,
        id="clearly-worse-on-deepseek-goes-to-the-fewest-tokens",
    ),
    pytest.param(
        BOTH_FACTORS_BETTER,
        MEASURED_TOKENS,
        {(GEMMA, FACTUAL_ACCURACY, BUDGETED_UNQUOTED): (7, 0)},
        UNQUOTED,
        id="seven-factual-losses-on-gemma-above-3n-over-100",
    ),
    pytest.param(
        REQUEST_AND_FACTUAL_BETTER,
        MEASURED_TOKENS,
        {(DEEPSEEK, REQUEST_VALIDITY, BUDGETED_UNQUOTED): (10, 0)},
        BUDGETED,
        id="request-validity-ranks-before-factual-accuracy",
    ),
    pytest.param(
        {},
        TIED_WINNER_TOKENS,
        {(DEEPSEEK, REQUEST_VALIDITY, BUDGETED_UNQUOTED): (10, 0)},
        UNQUOTED,
        id="tied-tokens-rank-by-policy-first",
    ),
]

CONVERGENCE_OUTCOMES = [
    pytest.param((0, 7), BETTER, id="seven-gains-above-3n-over-100"),
    pytest.param((0, 6), UNRESOLVED, id="six-gains-at-3n-over-100"),
    pytest.param((7, 0), WORSE, id="seven-losses-above-3n-over-100"),
    pytest.param((6, 0), UNRESOLVED, id="six-losses-at-3n-over-100"),
]

FAILING_SIXTH = [
    pytest.param(None, id="on-every-task-operation"),
    pytest.param(1, id="on-one-task-operation"),
]

SECOND_CONFIGURATIONS = [
    pytest.param(
        {(GPT_OSS, REQUEST_VALIDITY, POINTERS): (10, 0)},
        FLAT_TOKENS,
        None,
        ANCHOR,
        id="anchor-stays-a-candidate",
    ),
    pytest.param(
        {(GPT_OSS, REQUEST_VALIDITY, POINTERS): (10, 0), (GPT_OSS, REQUEST_VALIDITY, PRETTY): (0, 10)},
        FLAT_TOKENS,
        None,
        PRETTY,
        id="clearly-better-on-gpt-oss-wins-across-factors",
    ),
    pytest.param(
        {
            (GPT_OSS, REQUEST_VALIDITY, POINTERS): (10, 0),
            (GPT_OSS, REQUEST_VALIDITY, PRETTY): (0, 10),
            (GPT_OSS, FACTUAL_ACCURACY, PRETTY): (10, 0),
        },
        FLAT_TOKENS,
        None,
        ANCHOR,
        id="cell-clearly-worse-on-gpt-oss-is-left-out",
    ),
    pytest.param(
        {
            (GPT_OSS, REQUEST_VALIDITY, POINTERS): (10, 0),
            (GPT_OSS, REQUEST_VALIDITY, BUDGETED): (0, 10),
            (DEEPSEEK, FACTUAL_ACCURACY, BUDGETED): (10, 0),
        },
        FLAT_TOKENS,
        None,
        ANCHOR,
        id="eliminated-cell-is-left-out",
    ),
    pytest.param(
        BOTH_FACTORS_BETTER,
        MEASURED_TOKENS,
        (BUDGETED_UNQUOTED, {(GPT_OSS, REQUEST_VALIDITY, BUDGETED_UNQUOTED): (10, 0)}),
        POINTERS,
        id="convergence-default-carries-the-best-on-gpt-oss",
    ),
]

BUDGET_4K = [
    pytest.param({(DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (10, 0)}, id="deepseek-request-validity"),
    pytest.param({(DEEPSEEK, FACTUAL_ACCURACY, BUDGETED): (10, 0)}, id="deepseek-factual-accuracy"),
    pytest.param({(GEMMA, REQUEST_VALIDITY, BUDGETED): (10, 0)}, id="gemma-request-validity"),
    pytest.param({(GEMMA, FACTUAL_ACCURACY, BUDGETED): (10, 0)}, id="gemma-factual-accuracy"),
]

BUDGET_1K = [
    pytest.param({}, id="no-difference"),
    pytest.param({(GPT_OSS, REQUEST_VALIDITY, BUDGETED): (10, 0)}, id="clearly-worse-on-gpt-oss-alone"),
    pytest.param({(DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (9, 0)}, id="unresolved-at-3n-over-100-on-deepseek"),
]

STOPS = [
    pytest.param(SPEND_CAP_REASON, id="spend-cap"),
    pytest.param(WALL_CLOCK_REASON, id="wall-clock-budget"),
]

# The convergence stage's status when it did not complete: stopped at the spend cap or the wall-clock budget, or paused.
UNFINISHED_CONVERGENCE = [
    pytest.param("stopped", SPEND_CAP_REASON, id="stopped-at-the-spend-cap"),
    pytest.param("stopped", WALL_CLOCK_REASON, id="stopped-at-the-wall-clock-budget"),
    pytest.param("paused", "gpt-oss-20b used its 8 attempts", id="paused"),
]

# A named convergence cell whose stage 2a rows are left out: (six-cell effects, tokens, the cell).
CONVERGENCE_WITHOUT_ROWS = [
    pytest.param(BOTH_FACTORS_BETTER, MEASURED_TOKENS, BUDGETED_UNQUOTED, id="budgeted-1k-and-unquoted"),
    pytest.param(SIXTH_BETTER, MEASURED_TOKENS, POINTERS_YAML, id="pointers-and-the-sixth"),
]

# Rows a complete six-cell run lacks: a plan cell or the anchor without rows on a pinned model or metric.
INCOMPLETE_SIX_CELL_ROWS = [
    pytest.param(
        lambda row: (row.model, row.cell) != (GEMMA, PRETTY.label),
        id="cell-without-rows-on-one-model",
    ),
    pytest.param(
        lambda row: (row.model, row.cell) != (GPT_OSS, BUDGETED.label),
        id="cell-without-rows-on-gpt-oss",
    ),
    pytest.param(
        lambda row: not (row.model == DEEPSEEK and row.cell == PRETTY.label and row.task in FACTUAL_IDS),
        id="cell-without-rows-on-one-metric",
    ),
    pytest.param(
        lambda row: not (row.model == DEEPSEEK and row.cell == ANCHOR.label and row.task in LLM_IDS),
        id="anchor-without-rows-on-one-model-and-metric",
    ),
]

# Convergence rows on some models only.
INCOMPLETE_CONVERGENCE_ROWS = [
    pytest.param(lambda row: row.model != GPT_OSS, id="no-rows-on-gpt-oss"),
    pytest.param(lambda row: row.model not in (DEEPSEEK, GEMMA), id="rows-on-gpt-oss-only"),
    pytest.param(lambda row: not (row.model == GEMMA and row.task in FACTUAL_IDS), id="no-factual-rows-on-gemma"),
]


@pytest.mark.parametrize(("effect", "outcome"), LABELS)
def test_cell_outcome_follows_the_margin_and_the_holm_corrected_p(effect, outcome, run_decision):
    decision = run_decision({(DEEPSEEK, REQUEST_VALIDITY, PRETTY): effect})
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).outcome == outcome


@pytest.mark.parametrize(("effect", "outcome"), FACTUAL_LABELS)
def test_factual_outcome_follows_the_margin_over_its_own_tasks(effect, outcome, run_decision):
    decision = run_decision({(DEEPSEEK, FACTUAL_ACCURACY, PRETTY): effect})
    assert find_contrast(decision, DEEPSEEK, FACTUAL_ACCURACY, PRETTY).outcome == outcome


def test_contrast_raw_p_is_the_exact_sign_flip_p(run_decision):
    decision = run_decision({(DEEPSEEK, REQUEST_VALIDITY, PRETTY): (16, 4)})
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).raw_p == pytest.approx(0.01181793212890625)


def test_contrast_delta_is_the_net_change_in_points(run_decision):
    decision = run_decision({(DEEPSEEK, REQUEST_VALIDITY, PRETTY): (10, 0)})
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).delta == pytest.approx(-10 / 3)


def test_request_validity_pairs_the_llm_style_tasks(run_decision):
    decision = run_decision()
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).tasks == 300


def test_human_style_losses_do_not_change_the_outcome(run_decision):
    decision = run_decision({(DEEPSEEK, HUMAN_STYLE, PRETTY): (24, 0)})
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).outcome == EQUIVALENT


def test_factual_accuracy_pairs_every_factual_task(run_decision):
    decision = run_decision()
    assert find_contrast(decision, GEMMA, FACTUAL_ACCURACY, UNQUOTED).tasks == 200


def test_anchor_repeat_rows_do_not_enter_the_contrast(run_decision):
    decision = run_decision(repeats=True)
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).outcome == EQUIVALENT


def test_repaired_scores_do_not_decide(run_decision):
    decision = run_decision(repaired_misses=True)
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).outcome == EQUIVALENT


def test_holm_family_is_the_five_cells_of_a_six_cell_stage(run_decision):
    decision = run_decision({(DEEPSEEK, REQUEST_VALIDITY, PRETTY): (16, 4)})
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).p == pytest.approx(0.05908966064453125)


def test_holm_family_is_four_cells_when_no_sixth_ran(run_decision):
    decision = run_decision({(DEEPSEEK, REQUEST_VALIDITY, PRETTY): (16, 4)}, plan=FIVE_CELL_PLAN)
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).p == pytest.approx(0.047271728515625)


def test_cell_clearly_worse_in_a_four_cell_family(run_decision):
    decision = run_decision({(DEEPSEEK, REQUEST_VALIDITY, PRETTY): (16, 4)}, plan=FIVE_CELL_PLAN)
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, PRETTY).outcome == WORSE


def test_tied_cells_keep_a_monotone_holm_p(run_decision):
    decision = run_decision(
        {(DEEPSEEK, REQUEST_VALIDITY, PRETTY): (16, 4), (DEEPSEEK, REQUEST_VALIDITY, UNQUOTED): (16, 4)}
    )
    adjusted = [find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, cell).p for cell in (PRETTY, UNQUOTED)]
    assert adjusted == pytest.approx([0.05908966064453125, 0.05908966064453125])


def test_convergence_cell_stays_outside_the_holm_family(run_decision):
    decision = run_decision(BOTH_FACTORS_BETTER, MEASURED_TOKENS, convergence=(BUDGETED_UNQUOTED, {}))
    assert find_contrast(decision, DEEPSEEK, REQUEST_VALIDITY, BUDGETED).p == pytest.approx(0.009765625)


@pytest.mark.parametrize("effects", ELIMINATING)
def test_cell_clearly_worse_on_a_large_model_is_eliminated(effects, run_decision):
    decision = run_decision(effects)
    assert decision.eliminated == (POINTERS,)


def test_cell_clearly_worse_on_gpt_oss_alone_is_not_eliminated(run_decision):
    decision = run_decision({(GPT_OSS, REQUEST_VALIDITY, POINTERS): (10, 0)})
    assert decision.eliminated == ()


def test_eliminated_cell_cannot_win_its_factor(run_decision):
    decision = run_decision({(DEEPSEEK, REQUEST_VALIDITY, POINTERS): (10, 0)})
    assert decision.policy_winner == ANCHOR


@pytest.mark.parametrize(("effects", "tokens", "winner"), POLICY_ORDER)
def test_policy_winner_follows_the_order_of_requirement_24(effects, tokens, winner, run_decision):
    decision = run_decision(effects, tokens)
    assert decision.policy_winner == winner


@pytest.mark.parametrize(("effects", "tokens", "winner"), SERIALISATION_ORDER)
def test_serialisation_winner_follows_the_order_of_requirement_24(effects, tokens, winner, run_decision):
    decision = run_decision(effects, tokens)
    assert decision.serialisation_winner == winner


def test_tie_break_reads_only_the_task_operations_rows(run_decision, operation_row_grid):
    # 100 other operations at 9,000 tokens under pointers + minified would lift its p95 if read.
    rows = operation_row_grid.build_operation_rows(SIX_CELL_PLAN, FLAT_TOKENS, others=OTHER_OPERATIONS)
    decision = run_decision(operation_rows=rows)
    assert decision.policy_winner == POINTERS


def test_winners_in_one_tested_cell_form_no_convergence_cell(run_decision):
    decision = run_decision()
    assert decision.convergence is None


@pytest.mark.parametrize(("effects", "tokens", "default"), DEFAULTS_HOLDING_BOTH_WINNERS)
def test_cell_holding_both_winners_is_the_default(effects, tokens, default, run_decision):
    decision = run_decision(effects, tokens)
    assert decision.default == default


def test_winners_in_two_cells_name_their_convergence_cell(run_decision):
    decision = run_decision(BOTH_FACTORS_BETTER, MEASURED_TOKENS)
    assert decision.convergence == BUDGETED_UNQUOTED


def test_decision_waits_for_the_convergence_rows(run_decision):
    decision = run_decision(BOTH_FACTORS_BETTER, MEASURED_TOKENS)
    assert decision.default is None


@pytest.mark.parametrize("convergence_effects", CONVERGENCE_NOT_WORSE)
def test_convergence_cell_not_clearly_worse_becomes_the_default(convergence_effects, run_decision):
    decision = run_decision(BOTH_FACTORS_BETTER, MEASURED_TOKENS, convergence=(BUDGETED_UNQUOTED, convergence_effects))
    assert decision.default == BUDGETED_UNQUOTED


@pytest.mark.parametrize(("effects", "tokens", "convergence_effects", "default"), CONVERGENCE_WORSE)
def test_convergence_cell_clearly_worse_falls_back_to_the_first_ranked_winner(
    effects, tokens, convergence_effects, default, run_decision
):
    decision = run_decision(effects, tokens, convergence=(BUDGETED_UNQUOTED, convergence_effects))
    assert decision.default == default


def test_convergence_contrast_uses_the_uncorrected_p(run_decision):
    convergence = (BUDGETED_UNQUOTED, {(DEEPSEEK, FACTUAL_ACCURACY, BUDGETED_UNQUOTED): (0, 7)})
    decision = run_decision(BOTH_FACTORS_BETTER, MEASURED_TOKENS, convergence=convergence)
    assert find_contrast(decision, DEEPSEEK, FACTUAL_ACCURACY, BUDGETED_UNQUOTED).p == pytest.approx(0.015625)


@pytest.mark.parametrize(("effect", "outcome"), CONVERGENCE_OUTCOMES)
def test_convergence_outcome_at_and_above_the_margin(effect, outcome, run_decision):
    convergence = (BUDGETED_UNQUOTED, {(DEEPSEEK, FACTUAL_ACCURACY, BUDGETED_UNQUOTED): effect})
    decision = run_decision(BOTH_FACTORS_BETTER, MEASURED_TOKENS, convergence=convergence)
    assert find_contrast(decision, DEEPSEEK, FACTUAL_ACCURACY, BUDGETED_UNQUOTED).outcome == outcome


def test_convergence_with_a_round_tripping_sixth_is_named(run_decision):
    decision = run_decision(SIXTH_BETTER, MEASURED_TOKENS)
    assert decision.convergence == POINTERS_YAML


@pytest.mark.parametrize("changed", FAILING_SIXTH)
def test_convergence_with_a_failing_sixth_does_not_run(changed, run_decision, operation_row_grid):
    rows = operation_row_grid.build_operation_rows(
        SIX_CELL_PLAN, MEASURED_TOKENS, SIXTH_FAILS_UNDER_POINTERS, changed=changed
    )
    decision = run_decision(SIXTH_BETTER, operation_rows=rows)
    assert decision.default == SIXTH


@pytest.mark.parametrize(("effects", "tokens", "cell"), CONVERGENCE_WITHOUT_ROWS)
def test_convergence_cell_without_operation_rows_raises_missing_operation_rows(
    effects, tokens, cell, run_decision, operation_row_grid
):
    rows = operation_row_grid.build_operation_rows(SIX_CELL_PLAN, tokens, leave_out=cell)
    with pytest.raises(MissingOperationRows):
        run_decision(effects, operation_rows=rows)


@pytest.mark.parametrize("keep", INCOMPLETE_SIX_CELL_ROWS)
def test_six_cell_rows_missing_on_a_model_and_metric_raise_incomplete_scores(keep, run_decision):
    with pytest.raises(IncompleteScores):
        run_decision(keep=keep)


@pytest.mark.parametrize("keep_convergence", INCOMPLETE_CONVERGENCE_ROWS)
def test_convergence_rows_for_some_models_only_raise_incomplete_scores(keep_convergence, run_decision):
    with pytest.raises(IncompleteScores):
        run_decision(
            BOTH_FACTORS_BETTER,
            MEASURED_TOKENS,
            convergence=(BUDGETED_UNQUOTED, {}),
            keep_convergence=keep_convergence,
        )


def test_cell_with_no_task_shared_with_the_anchor_raises_no_shared_tasks(run_decision):
    # On DeepSeek's request validity, inline-stub + pretty keeps the first 150 llm-style tasks, the anchor the last 150.
    def keep(row):
        return not (
            row.model == DEEPSEEK
            and (
                (row.cell == PRETTY.label and row.task in LLM_SECOND_HALF)
                or (row.cell == ANCHOR.label and row.task in LLM_FIRST_HALF)
            )
        )

    with pytest.raises(NoSharedTasks):
        run_decision(keep=keep)


def test_convergence_cell_with_no_task_shared_with_the_anchor_raises_no_shared_tasks(run_decision):
    # On DeepSeek's factual accuracy, the anchor keeps the first 100 factual tasks, the convergence cell the last 100.
    def keep(row):
        return not (row.model == DEEPSEEK and row.cell == ANCHOR.label and row.task in FACTUAL_SECOND_HALF)

    def keep_convergence(row):
        return not (row.model == DEEPSEEK and row.task in FACTUAL_FIRST_HALF)

    with pytest.raises(NoSharedTasks):
        run_decision(
            BOTH_FACTORS_BETTER,
            MEASURED_TOKENS,
            convergence=(BUDGETED_UNQUOTED, {}),
            keep=keep,
            keep_convergence=keep_convergence,
        )


def test_convergence_not_run_note_names_the_round_trip(run_decision, operation_row_grid):
    rows = operation_row_grid.build_operation_rows(SIX_CELL_PLAN, MEASURED_TOKENS, SIXTH_FAILS_UNDER_POINTERS)
    decision = run_decision(SIXTH_BETTER, operation_rows=rows)
    assert re.search(r"round.?trip", decision.convergence_note, re.IGNORECASE) is not None


@pytest.mark.parametrize(("effects", "tokens", "convergence", "second"), SECOND_CONFIGURATIONS)
def test_default_clearly_worse_on_gpt_oss_alone_carries_a_second(effects, tokens, convergence, second, run_decision):
    decision = run_decision(effects, tokens, convergence=convergence)
    assert decision.second == second


def test_default_not_clearly_worse_on_gpt_oss_carries_no_second(run_decision):
    decision = run_decision()
    assert decision.second is None


@pytest.mark.parametrize("effects", BUDGET_4K)
def test_default_budget_is_4k_when_budgeted_1k_is_clearly_worse(effects, run_decision):
    decision = run_decision(effects)
    assert decision.budget == "4k"


@pytest.mark.parametrize("effects", BUDGET_1K)
def test_default_budget_is_1k_when_budgeted_1k_is_not_clearly_worse(effects, run_decision):
    decision = run_decision(effects)
    assert decision.budget == "1k"


def test_4k_budget_note_says_its_accuracy_is_untested(run_decision):
    decision = run_decision({(DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (10, 0)})
    assert "untested" in decision.budget_note.lower()


@pytest.mark.parametrize("reason", STOPS)
def test_stopped_run_chooses_no_default(reason, run_decision):
    decision = run_decision(state="stopped", reason=reason)
    assert decision.default is None


@pytest.mark.parametrize("reason", STOPS)
def test_stopped_run_is_marked_stopped(reason, run_decision):
    decision = run_decision(state="stopped", reason=reason)
    assert decision.state == "stopped"


def test_stopped_run_reports_no_contrasts(run_decision):
    decision = run_decision(state="stopped", reason=SPEND_CAP_REASON)
    assert decision.contrasts == ()


def test_stopped_run_carries_no_second_configuration(run_decision):
    decision = run_decision({(GPT_OSS, REQUEST_VALIDITY, POINTERS): (10, 0)}, state="stopped", reason=WALL_CLOCK_REASON)
    assert decision.second is None


def test_paused_run_chooses_no_default(run_decision):
    decision = run_decision(state="paused", reason="gpt-oss-20b used its 8 attempts")
    assert decision.default is None


@pytest.mark.parametrize(("state", "reason"), UNFINISHED_CONVERGENCE)
def test_unfinished_convergence_run_chooses_no_default(state, reason, run_decision):
    decision = run_decision(
        BOTH_FACTORS_BETTER, MEASURED_TOKENS, convergence=(BUDGETED_UNQUOTED, {}), state=state, reason=reason
    )
    assert decision.default is None


@pytest.mark.parametrize(("state", "reason"), UNFINISHED_CONVERGENCE)
def test_unfinished_convergence_run_is_marked_with_its_state(state, reason, run_decision):
    decision = run_decision(
        BOTH_FACTORS_BETTER, MEASURED_TOKENS, convergence=(BUDGETED_UNQUOTED, {}), state=state, reason=reason
    )
    assert decision.state == state


def test_rerun_on_the_recorded_tables_decides_the_same(run_decision):
    convergence = (BUDGETED_UNQUOTED, {(GPT_OSS, REQUEST_VALIDITY, BUDGETED_UNQUOTED): (10, 0)})
    first = run_decision(BOTH_FACTORS_BETTER, MEASURED_TOKENS, convergence=convergence)
    again = run_decision(BOTH_FACTORS_BETTER, MEASURED_TOKENS, convergence=convergence)
    assert (again.contrasts, again.default, again.second) == (first.contrasts, first.default, first.second)


def test_contrast_bounds_do_not_depend_on_the_other_cells(run_decision):
    alone = run_decision({(DEEPSEEK, REQUEST_VALIDITY, PRETTY): (16, 4)})
    among = run_decision(
        {
            (DEEPSEEK, REQUEST_VALIDITY, PRETTY): (16, 4),
            (DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (0, 10),
            (GEMMA, REQUEST_VALIDITY, PRETTY): (10, 0),
            (DEEPSEEK, FACTUAL_ACCURACY, UNQUOTED): (10, 0),
        }
    )
    first = find_contrast(alone, DEEPSEEK, REQUEST_VALIDITY, PRETTY)
    again = find_contrast(among, DEEPSEEK, REQUEST_VALIDITY, PRETTY)
    assert (again.low, again.high) == (first.low, first.high)


def test_report_names_the_default_cell(run_decision):
    decision = run_decision()
    assert POINTERS.label in report(decision)
