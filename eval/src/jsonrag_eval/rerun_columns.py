"""Run 1's seven columns, each a function of (question, documents, model client): what the model is given.

- standard-default: the stored file text cut by the 1,000-character splitter, embedding ranking, until 8,000 tokens are full;
- standard-tuned: the standard pipeline and top-k tuning chose per format, at 8,000 tokens;
- jsonrag-default: the product's Context at its shipped settings, at 8,000 tokens (no tools);
- jsonrag-tuned: the product's Context at the run-time setting tuning chose per format (no tools);
- jsonrag-tuned-tools: that Context and the preset's seven tools, under a frame that says the parts may be incomplete;
- jq-agent and whole-document: run 0's arms, unchanged.

A document the product refuses to build has no jsonrag columns: they record the refusal (spec Failure 30).
"""

from pathlib import Path

from jsonrag_eval.question_sets import SplitQuestion
from jsonrag_eval.rerun_product import SHIPPED_SETTING, ProductSetting, SevenTools
from jsonrag_eval.rerun_sweep import STANDARD_DEFAULT, ProductChoices
from jsonrag_eval.slice_arms import FRAMES, Arm, Arms, NotBuilt, Setup
from jsonrag_eval.sweep import Sweeper, scope_names
from jsonrag_eval.sweep_choice import CHOICE_BUDGET, Choices, Setting
from jsonrag_eval.sweep_rungs import UNTIL_FULL, BudgetRefused, Documents, RungUnavailable, assemble, retrieve_within

COLUMNS: tuple[Arm, ...] = (
    "standard-default",
    "standard-tuned",
    "jsonrag-default",
    "jsonrag-tuned",
    "jsonrag-tuned-tools",
    "jq-agent",
    "whole-document",
)
JSONRAG_COLUMNS: tuple[Arm, ...] = ("jsonrag-default", "jsonrag-tuned", "jsonrag-tuned-tools")
TOOLS_FRAME = (
    "A summary of the document and the parts most likely to matter are given with the question. The given parts may be "
    "incomplete: check counts, lists and places with the tools."
)
COLUMN_FRAMES: dict[Arm, str] = {
    "standard-default": FRAMES["standard"],
    "standard-tuned": FRAMES["standard"],
    "jsonrag-default": FRAMES["jsonrag-context"],
    "jsonrag-tuned": FRAMES["jsonrag-context"],
    "jsonrag-tuned-tools": TOOLS_FRAME,
}


class Columns(Arms):
    """Builds each column's setup, run 0's jq agent and whole document through the arms they are."""

    def __init__(self, sweeper: Sweeper, standard: Choices, product: ProductChoices, root: Path, scratch: Path) -> None:
        super().__init__(sweeper, standard, root, scratch)
        self._standard = {choice.format: choice.setting for choice in standard.choices}
        self._product = product

    def setup(self, question: SplitQuestion, arm: Arm) -> Setup:
        if arm in ("jq-agent", "whole-document"):
            return super().setup(question, arm)
        documents = self._sweeper.documents(scope_names(question, self._root))
        if arm == "standard-default":
            return self._standard_setup(question, Setting(pipeline=STANDARD_DEFAULT, k=UNTIL_FULL), documents)
        if arm == "standard-tuned":
            return self._standard_setup(question, self._standard[question.format], documents)
        setting: ProductSetting = (
            SHIPPED_SETTING if arm == "jsonrag-default" else self._product.setting_of(question.format)
        )
        try:
            retriever = self._sweeper.product_retriever(documents, setting)
            context = retrieve_within(retriever, question.text, CHOICE_BUDGET).text
        except (RungUnavailable, BudgetRefused) as refused:
            raise NotBuilt(str(refused)) from refused
        toolbox = SevenTools(retriever) if arm == "jsonrag-tuned-tools" else None
        return self._messages(question, COLUMN_FRAMES[arm], context, toolbox)

    def _standard_setup(self, question: SplitQuestion, setting: Setting, documents: Documents) -> Setup:
        pool = self._sweeper.pool(documents, setting.pipeline.chunker, setting.pipeline.size)
        ranked = pool.rank(question.text, setting.pipeline.ranking)
        context = "\n\n".join(p.text for p in assemble(ranked, setting.k, CHOICE_BUDGET))
        return self._messages(question, FRAMES["standard"], context, None)
