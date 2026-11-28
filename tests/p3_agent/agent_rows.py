"""What the P3-agent decision and verdict tests share (.epf3/spec/p3-agent-card.md, requirements 24 to 32, 43, 45, 48
and Addendum 2's 72): graded rows built by hand, as the run appends them, and the run statuses decide reads.

Every row is finished, with 2 tool calls and 1 selected, so its primary success (success at limit 8) is its is_success.
Task i is llm-style when i % 3 == 0 and human-persona otherwise, so two thirds of every task set is human-persona, as in
the eligible W-GURU pool.

Screen (requirement 24 to 26): 150 tasks, 0 to 99 on W-GURU and 100 to 149 on W-BIG, on DeepSeek and gpt-oss-20b, in
the seven screen cells. whole-spec has rows on the 100 W-GURU tasks only: a cell that cannot run on a specification has
no row. A cell's misses on a model are given as a count k (it misses tasks 0 to k-1) or as a set of task indices, so
against a lead that misses the first k_lead tasks a cell missing the first k is |k - k_lead| one-way differences. With 150
tasks 3n/100 is 4.5: 10 losses are clearly worse (exact sign-flip p 2^-9, under 0.05 after Holm over five), 4 losses
are inside the margin and unresolved (the bootstrap reaches about -8 tasks), 1 loss is equivalent (its interval is
within -3 tasks, -2 points).

Converge (requirements 28 to 32, 72): 100 W-GURU and 100 W-BIG tasks on DeepSeek, Gemma and gpt-oss-20b. The arms are
the anchor (the lead, hybrid, unquoted), the minified cell (hybrid, minified), the runner-up when carried (explicit,
unquoted) and the anchor's A/A repeat on the 100 W-GURU tasks. On each model and workload the anchor misses the first 10
tasks; an arm given (losses, gains) hits the first `gains` of those 10 and misses the `losses` tasks after them. 3n/100
is 3 tasks: 10 losses or gains are clearly worse or better, 5 gains and 2 or 4 losses are unresolved, none is
equivalent. Tokens per row: the anchor 10000 prompt + 1000 output, the minified cell 5 percent fewer, the runner-up 5
percent more unless a case gives its own; each arm makes 4 LLM calls per task unless a case gives its own.

Every row costs USD 0.0005; each model is served by a provider of its own (PROVIDERS).
"""

from p3_agent.agent_task import AgentRow, CallRecord
from p3_agent.decision import DEEPSEEK, GEMMA, GPT_OSS, ConvergeDecision, Decision, GradedRow, RunStatus
from p3_agent.plan_grading import PlanGrade
from p3_agent.verdict import Spend

LEAD = "hybrid"
IMPLICIT = "implicit"
EXPLICIT = "explicit"
CARD_TOOLS = "card+tools"
RETRIEVER = "retriever-tool"
WHOLE_SPEC = "whole-spec"
POINTERS = "explicit-pointers"

SCREEN_MODELS = (DEEPSEEK, GPT_OSS)
CONVERGE_MODELS = (DEEPSEEK, GEMMA, GPT_OSS)
WORKLOADS = ("w-guru", "w-big")

SCREEN_TASKS = 150
SCREEN_GURU_TASKS = 100
CONVERGE_TASKS = 100
ANCHOR_MISSES = 10

ROW_COST = 0.0005
ROW_SECONDS = 12.0
PROVIDERS = {DEEPSEEK: ("Parasail",), GEMMA: ("Nebius",), GPT_OSS: ("Cerebras",)}
BASE_TOKENS = (10_000, 1_000)
BASE_CALLS = 4

# (DeepSeek misses, gpt-oss-20b misses) per screen cell. hybrid leads (4 pooled misses); explicit is 4 losses behind on
# DeepSeek (unresolved) and equal on gpt-oss-20b, so it is the runner-up (8 pooled misses); implicit is clearly worse on
# both and eliminated; card+tools is clearly worse on gpt-oss-20b alone and retriever-tool on DeepSeek alone (14 each);
# whole-spec is clearly worse on both on its 100 tasks; explicit-pointers equals explicit.
SCREEN_MISSES = {
    LEAD: (2, 2),
    EXPLICIT: (6, 2),
    IMPLICIT: (12, 12),
    CARD_TOOLS: (2, 12),
    RETRIEVER: (12, 2),
    WHOLE_SPEC: (12, 12),
    POINTERS: (6, 2),
}
# The best survivor, explicit, one loss behind on DeepSeek (equivalent) and equal on gpt-oss-20b, so no runner-up is
# carried; retriever-tool, unresolved on DeepSeek (4 losses), survives behind it (8 pooled misses against 5).
NO_RUNNER_UP_MISSES = {**SCREEN_MISSES, EXPLICIT: (3, 2), RETRIEVER: (6, 2)}

# Converge tokens per row (prompt, output).
MINIFIED_TOKENS = (9_500, 950)
DEARER_TOKENS = (10_500, 1_050)
CHEAPER_2_PERCENT = (9_800, 980)
CHEAPER_1_9_PERCENT = (9_810, 981)
CHEAPER_10_PERCENT = (9_000, 900)

# The A/A repeat against the anchor's first run on each model: 4 of its misses hit and 2 more tasks miss, 6 flips.
REPEAT_EFFECT = (2, 4)

COMPLETE = RunStatus(state="complete", stage="converge")
VERDICT_STATUS = COMPLETE
PAUSED_REASON = "the converge stage passed its wall-clock limit"

# 4100 rows at ROW_COST log USD 2.05; the balance is USD 9.13 before the run and 7.08 after, under a cap of USD 8.
SPEND = Spend(cap_usd=8.0, logged_usd=2.05, credit_before=9.13, credit_after=7.08)
PLAN = "[]"
TOOL_CALL = CallRecord(name="find_operations", arguments="{}", is_error=False)


def style_of(index):
    """Task index's query style: llm-style for every third task, human-persona for the rest."""
    return "llm" if index % 3 == 0 else "human"


def screen_workload(index):
    """W-GURU for the first 100 screen tasks, W-BIG for the last 50."""
    return "w-guru" if index < SCREEN_GURU_TASKS else "w-big"


def gold_of(workload, index):
    """One gold operation, except two on the second half of each W-BIG set (multi-operation tasks): screen tasks 125 to
    149 of the 100 to 149 W-BIG tasks, and converge tasks 50 to 99 of the 0 to 99 W-BIG tasks."""
    screen_half = SCREEN_GURU_TASKS + (SCREEN_TASKS - SCREEN_GURU_TASKS) // 2
    return 2 if workload == "w-big" and (index >= screen_half or 50 <= index < CONVERGE_TASKS) else 1


def first_human(count, after=0):
    """The first `count` human-persona screen task indices at or after `after`."""
    return frozenset([index for index in range(after, SCREEN_TASKS) if style_of(index) == "human"][:count])


def as_tasks(missed):
    """A miss count k as the first k task indices; a set of indices as itself."""
    return frozenset(range(missed)) if isinstance(missed, int) else frozenset(missed)


def build_row(stage, task, cell, model, workload, style, is_success, **fields):
    """One graded row: finished, 2 tool calls, 1 selected, the base tokens and calls unless fields give others."""
    prompt, output = fields.pop("tokens", BASE_TOKENS)
    tool_calls = fields.pop("tool_calls", 2)
    grade = PlanGrade(
        cell=cell,
        model=model,
        task=task,
        tool_calls=tool_calls,
        is_finished=True,
        gold=fields.pop("gold", 1),
        selected=1,
        extras=0,
        is_success=is_success,
    )
    agent = AgentRow(
        task=task,
        cell=cell,
        model=model,
        outcome="plan",
        plan=PLAN,
        calls=(TOOL_CALL,) * tool_calls,
        refused_calls=0,
        llm_calls=fields.pop("llm_calls", BASE_CALLS),
        prompt_tokens=prompt,
        output_tokens=output,
        cost=ROW_COST,
        providers=PROVIDERS[model],
        seconds=fields.pop("seconds", ROW_SECONDS),
    )
    return GradedRow(
        agent=agent,
        grade=grade,
        stage=stage,
        serialisation=fields.pop("serialisation", "unquoted"),
        workload=workload,
        style=style,
        is_repeat=fields.pop("is_repeat", False),
    )


def build_screen_rows(misses=SCREEN_MISSES, tokens=None, calls=None, tool_calls=None):
    """The screen's rows: each cell in misses on each screen model, missing the tasks given for that model; whole-spec
    on the W-GURU tasks only. tokens gives a cell's (prompt, output) per row, BASE_TOKENS otherwise; calls gives a
    cell's LLM calls per row, BASE_CALLS otherwise; tool_calls gives a cell's tool calls per row, 2 otherwise."""
    tokens = tokens or {}
    calls = calls or {}
    tool_calls = tool_calls or {}
    return [
        build_row(
            "screen",
            f"screen-{index:03d}",
            cell,
            model,
            screen_workload(index),
            style_of(index),
            index not in as_tasks(missed),
            tokens=tokens.get(cell, BASE_TOKENS),
            llm_calls=calls.get(cell, BASE_CALLS),
            tool_calls=tool_calls.get(cell, 2),
            gold=gold_of(screen_workload(index), index),
        )
        for cell, by_model in misses.items()
        for model, missed in zip(SCREEN_MODELS, by_model, strict=True)
        for index in range(SCREEN_GURU_TASKS if cell == WHOLE_SPEC else SCREEN_TASKS)
    ]


def converge_misses(losses, gains):
    """The converge task indices an arm misses: the anchor's first 10 less the first `gains`, then `losses` more."""
    return frozenset(range(gains, ANCHOR_MISSES)) | frozenset(range(ANCHOR_MISSES, ANCHOR_MISSES + losses))


CONVERGE_ARMS = {
    "anchor": (LEAD, "unquoted"),
    "minified": (LEAD, "minified"),
    "runner-up": (EXPLICIT, "unquoted"),
}
ARM_TOKENS = {"anchor": BASE_TOKENS, "minified": MINIFIED_TOKENS, "runner-up": DEARER_TOKENS}


def build_converge_rows(effects=None, *, runner_up=True, tokens=None, calls=None, seconds=None, repeat=REPEAT_EFFECT):
    """Converge's rows: the anchor, the minified cell and, when runner_up, the runner-up, on every task and converge
    model, each arm with the (losses, gains) effects give it per (model, arm, workload); then the anchor's A/A repeat on
    the W-GURU tasks of every model with the repeat effect. tokens, calls and seconds give an arm's own per-row values."""
    effects = effects or {}
    tokens = {**ARM_TOKENS, **(tokens or {})}
    calls = calls or {}
    seconds = seconds or {}
    arms = ["anchor", "minified", *(["runner-up"] if runner_up else [])]
    rows = [
        build_row(
            "converge",
            f"converge-{workload}-{index:03d}",
            CONVERGE_ARMS[arm][0],
            model,
            workload,
            style_of(index),
            index not in converge_misses(*effects.get((model, arm, workload), (0, 0))),
            serialisation=CONVERGE_ARMS[arm][1],
            tokens=tokens[arm],
            llm_calls=calls.get(arm, BASE_CALLS),
            seconds=seconds.get(arm, ROW_SECONDS),
            gold=gold_of(workload, index),
        )
        for model in CONVERGE_MODELS
        for workload in WORKLOADS
        for arm in arms
        for index in range(CONVERGE_TASKS)
    ]
    repeated = [
        build_row(
            "converge",
            f"converge-w-guru-{index:03d}",
            LEAD,
            model,
            "w-guru",
            style_of(index),
            index not in converge_misses(*repeat),
            is_repeat=True,
        )
        for model in CONVERGE_MODELS
        for index in range(CONVERGE_TASKS)
    ]
    return rows + repeated


def build_run_rows(
    effects=None,
    *,
    runner_up=True,
    screen_misses=None,
    screen_tokens=None,
    screen_calls=None,
    screen_tool_calls=None,
    **converge,
):
    """A whole run's rows: the screen (SCREEN_MISSES when a runner-up is carried, NO_RUNNER_UP_MISSES when not, unless
    screen_misses gives others; screen_tokens, screen_calls and screen_tool_calls give a screen cell's own tokens, LLM
    calls and tool calls per row) and then converge's rows as build_converge_rows builds them."""
    misses = screen_misses or (SCREEN_MISSES if runner_up else NO_RUNNER_UP_MISSES)
    screen = build_screen_rows(misses, screen_tokens, screen_calls, screen_tool_calls)
    return screen + build_converge_rows(effects, runner_up=runner_up, **converge)


def unfinished_status(state):
    """A run status of the state given, at the converge stage, for a run that did not finish."""
    return RunStatus(state=state, reason=PAUSED_REASON, stage="converge")


def converge_of(decision: Decision) -> ConvergeDecision:
    """The decision's converge part, which a complete run with converge rows has: asserted, so it is narrowed."""
    converge = decision.converge
    assert converge is not None
    return converge
