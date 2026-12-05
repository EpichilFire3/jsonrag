"""The agent run on the FHIR product, as one command: the built-in `FHIRR4Retriever`, or the class of `--metaschema` and `--mapping`.

    OPENROUTER_API_KEY=... uv run python -m jsonrag_eval.fhir_agent --questions qa.csv \
        --work DIR --output DIR --model deepseek/deepseek-v4.1-flash --limit 2.00 --seed 20261204 [--max-units N]

The sample is fixed first: 300 questions in proportion to their templates, in a random order, from the seed; it is
written to `--sample` as ids when the file is not there, and read from it when it is, so the order never changes after a
paid call. Each question is asked of the product built over that patient's Bundle, with the product's tools. The key
is read from the environment only. `--stub-cost C` replaces the model with a stub that answers at no cost and reports C
as the cost of each reply, to check the harness. A question is graded by the benchmark's own answer: every value of it
must appear in the agent's reply. Every product is built with `ranking="lexical"`, which embeds nothing, and with `--max-units` as its units limit
(default: the product's); a Bundle over the limit is a question the model is never asked, and `run.json` keeps the value. The command
prints the score over the questions answered and their number, the cost per question that reached the model, and the
size of the paired sample that cost allows (two runs together under USD 2.00); a pilot is this command with
`--count 10`. It writes `run.json` to `--output`, and `--baseline run.json` of an earlier run adds the comparison on the questions
both answered. A run that spends starts only from a clean tree at a commit reachable from `development`
(`runs.check_recordable`, before the first paid call; the command is refused otherwise) and `run.json` carries that
commit; a `--stub-cost` run is a scratch run, not checked, and its `run.json` has no commit.

A run started again with the same `--output` resumes: the cache in `responses` answers every request already paid for at
no cost, `cost.tsv` keeps its total, so `--limit` counts the earlier spend once, and `agent_rows.jsonl` is written afresh,
one row per question. A pilot and the run after it share one `--output`, and the run replays the pilot's questions.
"""

import argparse
import csv
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from jsonrag.loader import LoadError
from jsonrag.mapping import load_mapping
from jsonrag.matching import Ranking
from jsonrag.retriever import Retriever
from jsonrag.validation import DocumentRefused
from jsonrag_eval.agent_run import (
    MODEL,
    AgentModel,
    AgentReport,
    AnswerRow,
    Question,
    Unbuildable,
    connect,
    run_agent,
    sample_questions,
)
from jsonrag_eval.clients import ChatMessage, ToolSpec
from jsonrag_eval.fhir_transfer import (
    bundle,
    is_answer,
    read_resources,
    refuse_lone_class_flag,
    split_demo,
    template_ids,
)
from jsonrag_eval.pinned import Completion, ToolCall, Usage
from jsonrag_eval.runs import RunRefused, check_recordable
from jsonrag_eval.scripted_questions import make_class

SAMPLE_SIZE = 300
PAIR_BUDGET = 2.00
RANKING: Ranking = "lexical"
HEADER = "position\tid\ttemplate\n"
CHECKOUT = Path(__file__).resolve().parents[3]


class RunRecord(AgentReport):
    """A finished run as `run.json` keeps it: the report, with the commit it ran on and the size of its sample. A
    scratch run (`--stub-cost`) has no commit: no permit named one."""

    commit: str | None
    ranking: Ranking
    count: int
    max_units: int | None = None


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


def cost_per_question(report: AgentReport) -> float | None:
    """The mean cost of the questions that reached the model: a refused question costs nothing in any run, and
    counting it would understate what the paired sample has to pay for."""
    paid = [row.cost for row in report.rows if row.cost > 0]
    return sum(paid) / len(paid) if paid else None


def paired_size(cost: float) -> int:
    """The questions each of two runs asks so that the two together are expected to cost PAIR_BUDGET."""
    return min(SAMPLE_SIZE, int(PAIR_BUDGET / (2 * cost)))


def compare_runs(baseline: AgentReport, after: AgentReport) -> str:
    """Both runs' scores over the questions both answered, and their number; a run that stopped early answered fewer."""
    first = {row.question: row.is_right for row in baseline.rows}
    second = {row.question: row.is_right for row in after.rows}
    shared = first.keys() & second.keys()
    if not shared:
        return "compared on 0 questions both answered"
    return (
        f"compared on {len(shared)} questions both answered ({len(first)} in the baseline, {len(second)} in this run): "
        f"baseline {sum(first[q] for q in shared) / len(shared):.4f}, "
        f"this run {sum(second[q] for q in shared) / len(shared):.4f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.fhir_agent", description=__doc__)
    for name in ("questions", "work", "output", "sample"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument(
        "--metaschema", type=Path, help="with --mapping, the class codegen would write; else the built-in"
    )
    parser.add_argument("--mapping", type=Path, help="a mapping to ask; default: `FHIRR4Retriever`, as shipped")
    parser.add_argument("--demo", type=Path, help="the demo zip, read once to split it into patients")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--limit", type=float, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--stub-cost", type=float, help="run a stub model that reports this cost for each reply")
    parser.add_argument("--count", type=int, default=SAMPLE_SIZE, help="ask only the first questions of the sample")
    parser.add_argument("--max-units", type=int, help="the units limit of every build; default: the product's")
    parser.add_argument("--baseline", type=Path, help="the run.json of the run to compare this one with")
    arguments = parser.parse_args()
    refuse_lone_class_flag(parser, arguments)
    commit = None
    if arguments.stub_cost is None:
        inside = arguments.output.resolve().is_relative_to(CHECKOUT)
        try:
            commit = check_recordable(CHECKOUT, outputs=arguments.output if inside else None).commit
        except RunRefused as refused:
            sys.exit(str(refused))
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
    if arguments.mapping is None:
        from jsonrag.known_retrievers import FHIRR4Retriever  # downloads the FHIR schema at first import

        cls: type[Retriever] = FHIRR4Retriever
    else:
        cls = make_class(arguments.metaschema, load_mapping(arguments.mapping))
    arguments.output.mkdir(parents=True, exist_ok=True)
    model: AgentModel
    if arguments.stub_cost is not None:
        model = StubModel(arguments.stub_cost)
    else:
        model = connect(
            "w-big", arguments.output / "responses", arguments.output / "cost.tsv", arguments.limit, arguments.model
        )
    limits = {} if arguments.max_units is None else {"max_units": arguments.max_units}
    held: dict[str, Retriever] = {}

    def open_toolbox(question: Question) -> Retriever:
        patient = patient_of[question.id]
        if patient not in held:
            held.clear()
            try:
                held[patient] = cls(
                    bundle(read_resources(patients / f"{patient}.ndjson"), arguments.output / "bundle.json"),
                    ranking=RANKING,
                    **limits,
                )
            except (LoadError, DocumentRefused, ValueError) as error:
                raise Unbuildable(str(error)) from error
        return held[patient]

    with (arguments.output / "agent_rows.jsonl").open("w") as out:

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
    result = RunRecord(
        **report.model_dump(), commit=commit, ranking=RANKING, count=len(sample), max_units=arguments.max_units
    )
    (arguments.output / "run.json").write_text(result.model_dump_json(indent=2))
    score = "none" if report.score is None else f"{report.score:.4f}"
    cost = cost_per_question(report)
    print(
        f"score {score} over {len(report.rows)} answered questions of {len(sample)}; "
        f"spent USD {report.spent:.4f} of {report.limit:.2f}; stopped by the limit: {report.is_stopped}; "
        f"seed {report.seed}; "
        f"commit {result.commit}; ranking {RANKING}; max_units {arguments.max_units or 'default'}"
    )
    if cost is not None:
        print(
            f"cost per question USD {cost:.4f}; a paired sample of {paired_size(cost)} questions "
            f"keeps two runs under USD {PAIR_BUDGET:.2f}"
        )
    if arguments.baseline is not None:
        print(compare_runs(RunRecord.model_validate_json(arguments.baseline.read_text()), result))


if __name__ == "__main__":
    main()
