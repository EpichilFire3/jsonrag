"""What the decision rule tests and the verdict tests share (.spec/p2-assembly-card.md, Behaviour 20 and 23 to 30a).

build_plan builds a frozen plan by hand (Plan2b, as tests/p2_assembly/test_plan_2b_report.py builds one): 300
llm-style and 24 human-style request tasks and 200 factual tasks, each on an operation of its own in TASK_DOCUMENT,
every serialisation round-tripping. Each llm-style request task sits at the request-side depth given for its index (1
when none is given) and each human-style one at depth 1; each factual task sits at the reference depth given for its
index (0 when none is given). The plan's render hashes are given or left to the plan's own default.

build_graded_rows builds every row as stage 2b writes one (tests/p2_assembly/test_reply_grading.py). On each model and
metric the anchor misses the first GAIN_SLOTS tasks and hits the rest; a cell given (losses, gains) hits the first
`gains` of those and misses the `losses` tasks after them, and is the anchor's equal elsewhere. The human-style request
tasks have no gain slots: the anchor hits them all, and a cell's losses are their first tasks.

build_status builds a run status of which decide reads only the state and the reason, every other field fixed.
"""

from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER
from stage_stub import STANDING_USAGE

from p2_assembly.factual_tasks import FactualTask, derive_task_id
from p2_assembly.grading import GradedRow
from p2_assembly.plan_2b import Cell, Plan2b
from p2_assembly.stage_2b import RunStatus, hash_plan
from p2_assembly.tasks import RequestTask

MODELS = (DEEPSEEK, GEMMA, GPT_OSS)
REQUEST_VALIDITY = "request validity"
FACTUAL_ACCURACY = "factual accuracy"
# Not a metric: the effects key for the human-style request tasks, which decide nothing.
HUMAN_STYLE = "human-style request tasks"

ANCHOR = Cell("inline-stub", "minified")
POINTERS = Cell("pointers", "minified")
BUDGETED = Cell("budgeted-1k", "minified")
PRETTY = Cell("inline-stub", "pretty")
UNQUOTED = Cell("inline-stub", "unquoted")
SIXTH = Cell("inline-stub", "yaml")

POLICIES = ("inline-stub", "pointers", "budgeted-1k")
SERIALISATIONS = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")
TASK_DOCUMENT = "w-guru-kennel.yaml"
LLM_TASKS = 300
HUMAN_TASKS = 24
FACTUAL_TASKS = 200
GAIN_SLOTS = {REQUEST_VALIDITY: 40, HUMAN_STYLE: 0, FACTUAL_ACCURACY: 40}
CANDIDATE_P95 = {"ts-like": 455.0, "yaml": 382.0, "flat-paths": 617.0}
# A commit for the status field decide does not read; any commit id serves.
STATUS_COMMIT = "4bd391eefd319a8feb87e61704f5218e0e9fd858"

SIXTH_BETTER = {
    (DEEPSEEK, REQUEST_VALIDITY, SIXTH): (0, 10),
    (GEMMA, REQUEST_VALIDITY, SIXTH): (0, 10),
}
SIXTH_FAILS_UNDER_POINTERS = {("pointers", "yaml"): {"is_round_trip": False}}


def build_plan(cells, sixth, request_depths=None, factual_depths=None, render_hashes=None, p95_tokens=None):
    """A frozen plan over the cells given: 300 llm-style and 24 human-style request tasks and 200 factual tasks, each on
    an operation of its own in TASK_DOCUMENT, at the depths given by index, every serialisation round-tripping."""
    llm_depths = request_depths or [1] * LLM_TASKS
    fact_depths = factual_depths or [0] * FACTUAL_TASKS
    requests = [
        RequestTask(
            f"guru-{style}-{index:03d}",
            TASK_DOCUMENT,
            f"{TASK_DOCUMENT}#/paths/~1{style}~1{index:03d}/post",
            style,
            llm_depths[index] if style == "llm" else 1,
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
            depth=fact_depths[index],
            answer=True,
            question=f"Is the parameter at /paths/~1facts~1{index:03d}/get/parameters/0 required?",
        )
        for index in range(FACTUAL_TASKS)
    ]
    hashes = {} if render_hashes is None else {"render_hashes": render_hashes}
    return Plan2b(
        seed=20261109,
        request_tasks=requests,
        factual_tasks=factuals,
        cells=list(cells),
        p95_tokens=dict(p95_tokens or CANDIDATE_P95),
        round_trip=dict.fromkeys(SERIALISATIONS, True),
        over_cap=[],
        sixth=sixth,
        holm_contrasts=len(cells) - 1,
        **hashes,
    )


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
