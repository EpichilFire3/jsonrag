"""The five arms of the end-to-end slice, each a function of (question, documents, model client): what the model is given.

- standard: the best standard pipeline's context, which tuning chose per format, at 8,000 tokens (no tools);
- jsonrag-context: the product's own context at 8,000 tokens under its default matching (no tools);
- jsonrag-tools: that context and the product's tools, the hybrid preset, its tool answers uncut;
- jq-agent: no context; jq, grep and a line range over a pretty-printed copy of the file;
- whole-document: the file's own text, whatever its size: the loop records "does not fit the window" when it does not.

An unseen format whose derive or build failed has no jsonrag arms: they record that failure (spec Addendum 1, item 3).
"""

import tempfile
from pathlib import Path
from typing import Literal, NamedTuple

from jsonrag_eval.clients import ChatMessage
from jsonrag_eval.question_sets import SplitQuestion
from jsonrag_eval.slice_agent import JqAgent, Jsonrag, Toolbox
from jsonrag_eval.slice_reply import KIND_FORMS, REPLY_FORM
from jsonrag_eval.sweep import Sweeper, scope_names
from jsonrag_eval.sweep_choice import CHOICE_BUDGET, Choices, Setting
from jsonrag_eval.sweep_rungs import BudgetRefused, Documents, RungUnavailable, assemble, retrieve_within

# Run 1's columns (rerun_columns) are arms too, so its rows are the slice's rows; ARMS stays run 0's five.
Arm = Literal[
    "standard",
    "jsonrag-context",
    "jsonrag-tools",
    "jq-agent",
    "whole-document",
    "standard-default",
    "standard-tuned",
    "jsonrag-default",
    "jsonrag-tuned",
    "jsonrag-tuned-tools",
]
ARMS: tuple[Arm, ...] = ("standard", "jsonrag-context", "jsonrag-tools", "jq-agent", "whole-document")
FRAMES: dict[Arm, str] = {
    "standard": "Parts of the document most likely to matter are given with the question.",
    "jsonrag-context": "A summary of the document and the parts most likely to matter are given with the question.",
    "jsonrag-tools": (
        "A summary of the document and the parts most likely to matter are given with the question. "
        "You have tools to look up other parts."
    ),
    "jq-agent": "You have tools to read the document: jq, grep and reading a range of lines. Nothing is given with the question.",
    "whole-document": "The whole document is given with the question.",
}


class NotBuilt(Exception):
    """An arm that cannot be built for the question, with the reason, recorded in place of a result."""


class Setup(NamedTuple):
    messages: list[ChatMessage]
    toolbox: Toolbox | None


class Arms:
    """Builds each arm's setup over documents under `root`, sharing the sweep's cuts, indexes and retrievers."""

    def __init__(self, sweeper: Sweeper, choices: Choices, root: Path, scratch: Path) -> None:
        self._sweeper = sweeper
        self._settings = {choice.format: choice.setting for choice in choices.choices}
        self._root = root
        self._scratch = scratch
        self._jq: dict[str, JqAgent] = {}

    def setup(self, question: SplitQuestion, arm: Arm) -> Setup:
        names = scope_names(question, self._root)
        if arm == "whole-document":
            context = "\n\n".join((self._root / name).read_text(encoding="utf-8") for name in names)
            return self._messages(question, FRAMES[arm], f"Document:\n{context}", None)
        documents = self._sweeper.documents(names)
        if arm == "standard":
            return self._standard_setup(question, self._settings[question.format], documents)
        if arm == "jq-agent":
            if len(names) != 1:
                raise NotBuilt(f"the question's document names {len(names)} files; the jq agent reads one")
            (name,) = names
            if name not in self._jq:
                self._jq[name] = JqAgent(documents[name], Path(tempfile.mkdtemp(dir=self._scratch)))
            return self._messages(question, FRAMES[arm], "", self._jq[name])
        try:
            retriever = self._sweeper.retriever(documents, "hybrid")
            context = retrieve_within(retriever, question.text, CHOICE_BUDGET).text
        except (RungUnavailable, BudgetRefused) as unavailable:
            raise NotBuilt(str(unavailable)) from unavailable
        return self._messages(question, FRAMES[arm], context, Jsonrag(retriever) if arm == "jsonrag-tools" else None)

    def _standard_setup(self, question: SplitQuestion, setting: Setting, documents: Documents) -> Setup:
        pool = self._sweeper.pool(documents, setting.pipeline.chunker, setting.pipeline.size)
        ranked = pool.rank(question.text, setting.pipeline.ranking)
        context = "\n\n".join(p.text for p in assemble(ranked, setting.k, CHOICE_BUDGET))
        return self._messages(question, FRAMES["standard"], context, None)

    @staticmethod
    def _messages(question: SplitQuestion, frame: str, context: str, toolbox: Toolbox | None) -> Setup:
        system = f"You answer a question about a document. {frame} {REPLY_FORM}"
        user = f"{context}\n\nQuestion: {question.text}\n{KIND_FORMS[question.kind]}".lstrip()
        return Setup([ChatMessage(role="system", content=system), ChatMessage(role="user", content=user)], toolbox)
