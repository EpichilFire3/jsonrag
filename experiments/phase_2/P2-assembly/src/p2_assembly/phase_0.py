"""Phase 0's own harness, imported by path and never changed (the P2-assembly spec, requirements 21 and 37; ticket #65's
ruling D7): its cycles-only stub-minified render, its request prompt, its grader and its selftest's request builder. The run record holds the sha256 of
the three files, and `check_input_tokens` re-renders phase 0's 40 tasks to the input token counts phase 0 recorded, so a
change in how the harness is read shows with no paid call.

The harness finds its corpus relative to the experiment's own repository, which the tracked copy does not have (its
PROVENANCE.md), so its `common` module is loaded and then pointed at this repository's corpus; the harness files are
read as they are."""

import csv
import hashlib
import importlib
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import NamedTuple

import numpy as np

from jsonrag.pointers import unescape
from p2_assembly.tasks import PHASE_0_TASKS, RequestTask

REPO = Path(__file__).parents[5]
SCREEN = REPO / "experiments" / "phase_0" / "P0-llm-screen"
HARNESS = SCREEN / "harness"
SMALL_ROWS = SCREEN / "runs" / "small.tsv"  # gpt-oss-20b, directly on Groq: the arm the bridge check bridges to
BRIDGE_RENDER = "stub-minified"
SMALL_MODEL = "openai/gpt-oss-20b"
ARM_ROWS = {  # each carried model's phase 0 rows
    "deepseek/deepseek-v4.1-flash": "control",
    "google/gemma-4-31b-it": "medium",
    "openai/gpt-oss-20b": "small",
}
FILES = {"grader": "grade.py", "render": "render.py", "prompt": "run.py"}
_NAMES = (
    "common",
    "render",
    "grade",
    "llm",
    "run",
    "selftest",
)  # the harness imports its own modules by these bare names


class Phase0Task(NamedTuple):
    id: str
    doc: str
    gold: tuple[str, str]  # method, path
    query: str


def grader_task(task: RequestTask) -> Phase0Task:
    """The task phase 0's grader needs for a request task: the operation the task renders (its pointer's method and
    path), so grading and the render agree on one operation. The query text is not needed to grade."""
    escaped, _, method = task.operation.partition("#/paths/")[2].rpartition("/")
    return Phase0Task(task.query_id, task.doc, (method.upper(), unescape(escaped)), "")


class Phase0(NamedTuple):
    common: ModuleType
    render: ModuleType
    grade: ModuleType
    system: str
    user: str  # the template, with {render} and {query}
    selftest: ModuleType  # its builder of a synthetic request that grades valid

    def read_tasks(self) -> list[Phase0Task]:
        """The 40 tasks, in phase 0's file order."""
        texts = {query["id"]: query["query"] for query in self.common.queries()}
        listed = json.loads(PHASE_0_TASKS.read_text(encoding="utf-8"))["tasks"]
        return [Phase0Task(task["id"], task["doc"], tuple(task["gold_op"]), texts[task["id"]]) for task in listed]

    def build_unit(self, task: Phase0Task) -> dict[str, object]:
        return self.common.operation_unit(self.common.load_doc(task.doc), *task.gold)

    def build_user_text(self, task: Phase0Task) -> str:
        """The prompt's user turn: the cycles-only stub-minified render of the gold operation and the query."""
        render = self.render.render(self.common.load_doc(task.doc), self.build_unit(task), BRIDGE_RENDER)
        return self.user.format(render=render, query=task.query)

    def build_gold_request(self, task: Phase0Task) -> dict[str, object]:
        """The synthetic request the harness's own selftest builds for the task's gold operation: one its grader
        passes. The selftest draws strings for patterns from Python's global random, which the caller seeds."""
        return self.selftest.build_request(self.common.load_doc(task.doc), self.build_unit(task), task.gold)

    def parse(self, reply: str) -> dict[str, object] | None:
        """Phase 0's parser of a reply: the JSON object it holds, or None."""
        return self.grade.parse(reply)

    def is_valid(self, task: Phase0Task, reply: str) -> bool:
        return self.grade.grade(task.doc, self.build_unit(task), task.gold, reply)[0]


def load_phase_0(corpus: Path) -> Phase0:
    """The harness's render, grader and prompt, with `corpus` (the directory holding w-guru) as its corpus."""
    saved_modules = {name: sys.modules.pop(name, None) for name in _NAMES}
    saved_path = list(sys.path)
    sys.path[:0] = [str(HARNESS), str(REPO / "eval" / "corpus")]  # the second is where `common` finds corpuslib
    try:
        common = importlib.import_module("common")
        vars(common)["GURU"] = str(corpus / "w-guru")  # the harness reads its corpus from this module global
        run = importlib.import_module("run")
        selftest = importlib.import_module("selftest")
        return Phase0(common, sys.modules["render"], sys.modules["grade"], run.SYSTEM, run.USER, selftest)
    finally:
        sys.path[:] = saved_path
        for name, module in saved_modules.items():
            sys.modules.pop(name, None)
            if module is not None:
                sys.modules[name] = module


def hash_harness() -> dict[str, str]:
    """The sha256 of phase 0's grader, render and prompt files."""
    return {name: hashlib.sha256((HARNESS / file).read_bytes()).hexdigest() for name, file in FILES.items()}


def read_first_sample() -> dict[str, bool]:
    """Validity of phase 0's first sample (rep1) of the bridge render on gpt-oss-20b, by task id."""
    with SMALL_ROWS.open(encoding="utf-8", newline="") as rows:
        return {
            row["task"]: row["valid"] == "1"
            for row in csv.DictReader(rows, delimiter="\t")
            if row["render"] == BRIDGE_RENDER and row["rep"] == "rep1" and row["requested_model"] == SMALL_MODEL
        }


def check_input_tokens(phase_0: Phase0) -> list[str]:
    """One line for each of phase 0's tasks whose prompt now counts differently from the input_o200k phase 0 recorded
    for it; empty when all 40 agree. Free: no call is made."""
    with SMALL_ROWS.open(encoding="utf-8", newline="") as rows:
        recorded = {
            row["task"]: int(row["input_o200k"])
            for row in csv.DictReader(rows, delimiter="\t")
            if row["render"] == BRIDGE_RENDER and row["rep"] == "rep1"
        }
    system = phase_0.common.ntok(phase_0.system)
    counts = {task.id: system + phase_0.common.ntok(phase_0.build_user_text(task)) for task in phase_0.read_tasks()}
    return [
        f"{task}: recorded {recorded.get(task)} tokens, now {count}"
        for task, count in counts.items()
        if recorded.get(task) != count
    ]


def read_output_p95() -> dict[str, int]:
    """Phase 0's p95 of the output tokens one call billed (reasoning included), by model, rounded up."""
    p95 = {}
    for model, arm in ARM_ROWS.items():
        with (SCREEN / "runs" / f"{arm}.tsv").open(encoding="utf-8", newline="") as rows:
            counts = [
                int(row["completion_tokens"])
                for row in csv.DictReader(rows, delimiter="\t")
                if row["requested_model"] == model and row["completion_tokens"].isdigit()
            ]
        p95[model] = math.ceil(np.percentile(counts, 95))
    return p95
