"""The free check of the query-aware card on the tuning set (spec item 23): how often its block holds the gold count or
gold list of a counting or listing question, and whether it pushes a gold part out of the context that held it without.

    uv run python -m jsonrag_eval.query_card_check RECORDS ROOT OUTPUT --cache DIR

The block is written for the question; the context with it is the context at the budget less the block and its
separator, which is what the card's place in the text costs the list. Nothing is sent off the machine and nothing is paid.
"""

import argparse
import re
import tempfile
from collections.abc import Iterable
from pathlib import Path

from pydantic import JsonValue

from jsonrag.context import CARD_SEPARATOR
from jsonrag.contracts import Frozen
from jsonrag.local_embedder import default_embedder
from jsonrag.tokens import count_tokens
from jsonrag_eval.question_gold import FieldGold
from jsonrag_eval.question_sets import QuestionRecords, SplitQuestion
from jsonrag_eval.sweep import Sweeper, scope_names
from jsonrag_eval.sweep_run import Classes
from jsonrag_eval.sweep_rungs import BudgetRefused, RungUnavailable, jsonrag_context
from jsonrag_eval.sweep_scoring import score_context

BUDGET = 8_000
MINIMUM_HELD = 0.30  # of the counting and listing questions
MAXIMUM_PUSHED = 0.02  # of all tuning questions


class QueryCardCheck(Frozen):
    counting_listing: int
    held: int
    questions: int
    pushed_out: int

    @property
    def held_share(self) -> float:
        return self.held / self.counting_listing if self.counting_listing else 0.0

    @property
    def pushed_share(self) -> float:
        return self.pushed_out / self.questions if self.questions else 0.0

    @property
    def passed(self) -> bool:
        return self.held_share >= MINIMUM_HELD and self.pushed_share <= MAXIMUM_PUSHED


def is_held(answer: JsonValue, block: str) -> bool:
    """Whether the block states the gold: a number as a number of its own, a text or each text of a list as written."""
    if isinstance(answer, bool) or answer is None:
        return False
    if isinstance(answer, int | float):
        return re.search(rf"(?<![\d.]){re.escape(str(answer))}(?![\d.])", block) is not None
    if isinstance(answer, str):
        return answer.casefold() in block.casefold()
    if isinstance(answer, list):
        return bool(answer) and all(is_held(item, block) for item in answer)
    return False


def check_query_card(sweeper: Sweeper, questions: Iterable[SplitQuestion], root: Path) -> QueryCardCheck:
    """The two shares over the tuning questions. A question whose retriever cannot be built or whose budget the card
    leaves too little for counts in the denominators and holds and pushes nothing."""
    counting_listing = held = total = pushed_out = 0
    for question in questions:
        total += 1
        documents = sweeper.documents(scope_names(question, root))
        try:
            retriever = sweeper.retriever(documents, "hybrid")
        except RungUnavailable:  # a scope the product cannot build: counted, and neither held nor pushed out
            continue
        block = retriever.write_query_card(question.text)
        if question.kind == "count_list" and isinstance(question.gold, FieldGold):
            counting_listing += 1
            held += is_held(question.gold.answer, block)
        if not block or score_context(question.gold, []) is None:
            continue
        cost = count_tokens(CARD_SEPARATOR + block)
        try:
            without = jsonrag_context(retriever, question.text, BUDGET, root, documents)
            within = jsonrag_context(retriever, question.text, BUDGET - cost, root, documents)
        except BudgetRefused:
            continue
        before, after = score_context(question.gold, without), score_context(question.gold, within)
        pushed_out += bool(before and after and before.every_field and not after.every_field)
    return QueryCardCheck(counting_listing=counting_listing, held=held, questions=total, pushed_out=pushed_out)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.query_card_check")
    parser.add_argument("records", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache", type=Path, required=True)
    arguments = parser.parse_args(argv)
    records = QuestionRecords.model_validate_json(arguments.records.read_text(encoding="utf-8"))
    sweeper = Sweeper(arguments.root, Classes(Path(tempfile.mkdtemp())), default_embedder(), arguments.cache)
    tuning = [question for question in records.questions if question.split == "tuning"]
    result = check_query_card(sweeper, tuning, arguments.root)
    arguments.output.write_text(
        result.model_dump_json(indent=1) + f"\n# held {result.held_share:.3f} (at least {MINIMUM_HELD}), "
        f"pushed out {result.pushed_share:.3f} (at most {MAXIMUM_PUSHED}): {'pass' if result.passed else 'fail'}\n",
        encoding="utf-8",
    )
    print(result.model_dump_json(), "pass" if result.passed else "fail")


if __name__ == "__main__":
    main()
