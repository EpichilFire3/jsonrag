"""The agent run of the generalization spec (requirement 32) on the derived FHIR mapping, as one command.

    OPENROUTER_API_KEY=... uv run python -m jsonrag_eval.fhir_agent --mapping M --metaschema S --questions qa.csv \
        --work DIR --output DIR --model deepseek/deepseek-v4.1-flash --limit 2.00 --seed 20261204

The sample is fixed first: 300 questions in proportion to their templates, in a random order, from the seed; it is
written to `--sample` as ids when the file is not there, and read from it when it is, so the order never changes after a
paid call. Each question is asked of the product built over that patient's Bundle, with the product's tools. The key
is read from the environment only. `--stub-cost C` replaces the model with a stub that answers at no cost and reports C
as the cost of each reply, to check the harness. A question is graded by the benchmark's own answer: every value of it
must appear in the agent's reply. The command prints the score over the questions answered and their number.
"""

import argparse
import ast
import csv
import json
import math
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from jsonrag.loader import LoadError
from jsonrag.mapping import load_mapping
from jsonrag.retriever import Retriever
from jsonrag.validation import DocumentRefused
from jsonrag_eval.agent_run import (
    MODEL,
    AgentModel,
    AnswerRow,
    Question,
    Unbuildable,
    connect,
    run_agent,
    sample_questions,
)
from jsonrag_eval.clients import ChatMessage, ToolSpec
from jsonrag_eval.fhir_transfer import StubEmbedder, bundle, make_class, read_resources, split_demo, template_ids
from jsonrag_eval.pinned import Completion, ToolCall, Usage

SAMPLE_SIZE = 300
HEADER = "position\tid\ttemplate\n"


class StubModel:
    """Asks one tool, then answers `stub`. Every reply reports the cost it was built with."""

    def __init__(self, cost: float) -> None:
        self.cost = cost
        self.calls = 0

    def call(self, messages: Sequence[ChatMessage], tag: str = "", tools: Sequence[ToolSpec] = ()) -> Completion:
        self.calls += 1
        usage = Usage(prompt_tokens=1, output_tokens=1, cost=self.cost)
        if any(message.role == "tool" for message in messages):
            return Completion(content="stub", model="stub", provider=None, usage=usage)
        call = ToolCall(id=f"stub-{self.calls}", name="search_options", arguments="{}")
        return Completion(content="", model="stub", provider=None, usage=usage, tool_calls=(call,))


def atoms(gold: str) -> list[object]:
    """The values of a benchmark answer, a list of rows."""
    rows = ast.literal_eval(gold)
    return [value for row in rows for value in (row if isinstance(row, list | tuple) else [row])]


def is_answer(gold: str, reply: str) -> bool:
    """Every value of the benchmark's answer is in the reply: a number within 1e-2 of a number written there, a string as
    written (a time to the minute, T or space), 1 and 0 as yes and no."""
    text = re.sub(r"(?<=\d)t(?=\d)", " ", reply.lower())
    numbers = [float(found) for found in re.findall(r"-?\d+\.?\d*", reply)]
    for value in atoms(gold):
        if isinstance(value, int | float) and not isinstance(value, bool):
            has_yes = bool(re.search(r"\b(yes|true)\b", text))
            has_no = bool(re.search(r"\b(no|false)\b", text))
            if value in (0, 1) and (has_yes or has_no) and (has_yes if value == 1 else has_no):
                continue
            if not any(math.isclose(found, float(value), rel_tol=1e-2, abs_tol=1e-2) for found in numbers):
                return False
        elif isinstance(value, str):
            wanted = value.lower()[:16] if re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d", value) else value.lower()
            if wanted not in text:
                return False
        else:
            return False
    return True


def read_sample(path: Path, questions: Sequence[Question], seed: int) -> tuple[Question, ...]:
    """The fixed sample: read from the file when it is there, else drawn from the seed and written, ids only."""
    if not path.exists():
        chosen = sample_questions(questions, SAMPLE_SIZE, seed)
        rows = "".join(f"{position}\t{q.id}\t{q.template}\n" for position, q in enumerate(chosen, 1))
        path.write_text(
            f"# seed {seed}; {len(chosen)} of {len(questions)} questions, in proportion to their templates\n"
            + HEADER
            + rows
        )
    by_id = {question.id: question for question in questions}
    ids = [line.split("\t")[1] for line in path.read_text().splitlines()[2:]]
    return tuple(by_id[question_id] for question_id in ids)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.fhir_agent", description=__doc__)
    for name in ("mapping", "metaschema", "questions", "work", "output", "sample"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--demo", type=Path, help="the demo zip, read once to split it into patients")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--limit", type=float, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--stub-cost", type=float, help="run a stub model that reports this cost for each reply")
    parser.add_argument("--count", type=int, default=SAMPLE_SIZE, help="ask only the first questions of the sample")
    arguments = parser.parse_args()
    patients = arguments.work / "patients"
    if not patients.exists():
        if arguments.demo is None:
            sys.exit("the patients are not split yet: pass --demo with the demo zip")
        patients.mkdir(parents=True)
        split_demo(arguments.demo, patients)
    csv.field_size_limit(10**9)
    with arguments.questions.open(newline="") as file:
        rows = list(csv.DictReader(file))
    ids = template_ids(rows)
    gold = {row["question_id"]: row["true_answer"] for row in rows}
    patient_of = {row["question_id"]: row["patient_fhir_id"] for row in rows}
    questions = [Question(id=row["question_id"], template=ids[row["template"]], text=row["question"]) for row in rows]
    sample = read_sample(arguments.sample, questions, arguments.seed)[: arguments.count]
    cls = make_class(arguments.metaschema, load_mapping(arguments.mapping))
    arguments.output.mkdir(parents=True, exist_ok=True)
    model: AgentModel
    if arguments.stub_cost is not None:
        model = StubModel(arguments.stub_cost)
    else:
        model = connect(
            "w-big", arguments.output / "responses", arguments.output / "cost.tsv", arguments.limit, arguments.model
        )
    held: dict[str, Retriever] = {}

    def open_toolbox(question: Question) -> Retriever:
        patient = patient_of[question.id]
        if patient not in held:
            held.clear()
            try:
                held[patient] = cls(
                    bundle(read_resources(patients / f"{patient}.ndjson"), arguments.output / "bundle.json"),
                    embedder=StubEmbedder(),
                )
            except (LoadError, DocumentRefused, ValueError) as error:
                raise Unbuildable(str(error)) from error
        return held[patient]

    with (arguments.output / "agent_rows.jsonl").open("a") as out:

        def record(row: AnswerRow) -> None:
            out.write(json.dumps(row.model_dump()) + "\n")
            out.flush()

        report = run_agent(
            model,
            open_toolbox,
            sample,
            lambda question, reply: is_answer(gold[question.id], reply),
            seed=arguments.seed,
            limit=arguments.limit,
            on_row=record,
        )
    score = "none" if report.score is None else f"{report.score:.4f}"
    print(
        f"score {score} over {len(report.rows)} answered questions of {len(sample)}; "
        f"spent USD {report.spent:.4f} of {report.limit:.2f}; stopped by the limit: {report.is_stopped}; seed {report.seed}"
    )


if __name__ == "__main__":
    main()
