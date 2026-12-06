"""Fixture clients, arms and questions shared by the end-to-end slice's tests (tests/eval/test_slice_*.py).

Every model is a stub: the experiment's own ScriptedModel behind a pinned Client, at prices the test sets, logging to a
cost log inside the test's temporary directory. No key is read, no network is reached, nothing is written under any
results/ directory. The arms are built over the small fixture documents of sweep_fixtures (and any extra document a test
writes beside them), with the hash embedder.
"""

import json
from pathlib import Path

from sweep_fixtures import FIELD_GOLD, FIRST_PIPELINE, build_sweeper, question

from jsonrag_eval.clients import ListedPrices
from jsonrag_eval.pinned import Pin
from jsonrag_eval.slice_arms import ARMS, Arms
from jsonrag_eval.slice_run import Client
from jsonrag_eval.slice_stub import ScriptedModel
from jsonrag_eval.spend import CostLog
from jsonrag_eval.sweep_choice import Choice, Choices, Setting

CAP = 8.0
ANSWERER = "stub/answerer"
ANSWERER_PROVIDER = "StubAnswers"
JUDGE_NAME = "stub/judge"
JUDGE_PROVIDER = "StubJudge"
FREE = ListedPrices(prompt=0.0, completion=0.0)
# USD 1.00 per output token: any call could bill past what is left of an USD 8.00 cap once USD 7.50 is spent.
DEAR = ListedPrices(prompt=0.0, completion=1.0)

# A reply with no answer field: the repair parser cannot read it.
UNREADABLE = "I could not find that in what I was given."
# A judge reply with no verdict field: Addendum 1 clarification 10 makes its judge grade "unreadable".
JUDGE_REPLY = "I have read the reply beside the correct one."

CHOICES = Choices(
    choices=(
        Choice(
            format="openapi-small",
            setting=Setting(pipeline=FIRST_PIPELINE, k=10),
            basis="tuned",
            every_field=1.0,
            wins=None,
        ),
    )
)


def held_out_question(identifier, **changes):
    """A held-out deep-fact question over the certificate document, its gold the operation id."""
    return question(identifier, **{"kind": "deep_fact", "gold": FIELD_GOLD, "split": "held_out", **changes})


def cost_log(directory: Path) -> CostLog:
    return CostLog(directory / "costs.tsv", hard_cap=CAP)


def pinned_client(name, provider, log, final, *, prices=FREE, cost=0.0, tool_calls=0, served_by=None) -> Client:
    """A ScriptedModel on its own pin: tool_calls tool requests (forever with None), then `final`."""
    model = ScriptedModel(name, provider, log, final, cost=cost, tool_calls=tool_calls, served_by=served_by)
    return Client(name, model, Pin(provider=provider, quantization=None, reasoning={}), prices, log)


def judge_client(log) -> Client:
    return pinned_client(JUDGE_NAME, JUDGE_PROVIDER, log, JUDGE_REPLY)


def build_arms(directory: Path, embedder, extra=None) -> Arms:
    """Arms over the fixture documents (and `extra`, name to document) under directory/corpus."""
    root = directory / "corpus"
    for name, document in (extra or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document), encoding="utf-8")
    sweeper = build_sweeper(directory, embedder)
    scratch = directory / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    return Arms(sweeper, CHOICES, root, scratch)


def agent_arms(arms: Arms, probe) -> tuple:
    """The arms whose setup carries a toolbox: jsonrag context plus tools and the jq agent."""
    return tuple(arm for arm in ARMS if arms.setup(probe, arm).toolbox is not None)
