"""The end-to-end slice: held-out questions answered by two models under five arms, each reply graded by script and by
judge, stored as it is made, under a spend cap that pauses the run before the call that would pass it.

    uv run python -m jsonrag_eval.slice_run dry-run RECORDS ROOT CHOICES OUTPUT --cache DIR --cost-log FILE --judge-provider P
    uv run python -m jsonrag_eval.slice_run held-out RECORDS ROOT CHOICES OUTPUT --cache DIR --cost-log FILE --judge-provider P
    uv run python -m jsonrag_eval.slice_run bonus RECORDS ROOT CHOICES OUTPUT --cache DIR --cost-log FILE --judge-provider P

`dry-run` answers tuning questions of the shipped formats (8 per format, 20% of the main slice), checks that every shipped
format, arm and model has a row, and writes the held-out run's projected spend beside the cap. `held-out` answers 8 questions
of each kind per format; the draw is seeded by the question records' seed and written beside the rows. `bonus` pastes all
of Stripe's API description into DeepSeek V4.1 Flash for 20 held-out questions, stored apart. Every command resumes from
the rows already stored, under the same cap: a spend pause pauses again at the same check, and only a new cap goes on.
`--stub` runs a scripted model at no spend and reads no key. A real run reads OPENROUTER_API_KEY from the environment and
the OpenRouter balance before and after, and writes a manifest naming its commit.
"""

import argparse
import os
import random
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from statistics import fmean
from typing import Literal, NamedTuple

from jsonrag.contracts import Frozen
from jsonrag.local_embedder import default_embedder
from jsonrag.protocols import Embedder
from jsonrag.stage_limits import RunPaused
from jsonrag.tokens import count_tokens
from jsonrag_eval.agent_run import KEY_NAME, AgentModel
from jsonrag_eval.clients import ChatMessage, ClientFactory, ListedPrices, ToolSpec
from jsonrag_eval.fhir_transfer import StubEmbedder
from jsonrag_eval.pinned import PINS, Completion, Pin, ResponseCache
from jsonrag_eval.question_sets import (
    RETRIEVAL_ONLY,
    SHIPPED,
    UNSEEN,
    Format,
    Kind,
    QuestionRecords,
    Shortfall,
    SplitQuestion,
    measured_kinds,
)
from jsonrag_eval.runs import RunEnd, build_manifest, write_manifest
from jsonrag_eval.slice_agent import REPLY_ROOM, WINDOW_TOKENS, CallRecord, converse
from jsonrag_eval.slice_arms import ARMS, Arm, Arms, NotBuilt
from jsonrag_eval.slice_reply import JudgeGrade, judge_messages, read_verdict, script_grade
from jsonrag_eval.slice_stub import ScriptedModel
from jsonrag_eval.spend import CostLog, SpendCapReached
from jsonrag_eval.sweep_choice import Choices
from jsonrag_eval.sweep_embedding import SPEND_CAP_USD
from jsonrag_eval.sweep_run import make_sweeper, read_records, recording_label, recording_permit

DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GPT_OSS = "openai/gpt-oss-20b"
ANSWERING = (DEEPSEEK, GPT_OSS)
JUDGE = "qwen/qwen3.7-flash"
FORMATS: tuple[Format, ...] = tuple(f for f in (*SHIPPED, *UNSEEN) if f not in RETRIEVAL_ONLY)
PER_KIND = 8
RUN_1_PER_KIND = 16
# Run 0 drew none of FHIR's questions.
RUN_ZERO_FORMATS: tuple[Format, ...] = ("openapi-small", "openapi-large", "crd", "cyclonedx", "geojson")
# The 7.5 MB limit on a FHIR patient's document (decimal megabytes), which run 1's sample keeps every column under.
FHIR_LIMIT_BYTES = 7_500_000
DRY_PER_FORMAT = 8  # 20% of the 40 questions of a format
BONUS_COUNT = 20
BONUS_DOCUMENT = "w-big/stripe_spec3.json"
BONUS_WINDOW = 1_000_000
WHOLE_DOCUMENT: tuple[Arm, ...] = ("whole-document",)
# Listed prices per token in the experiment record's section B (docs/research/jsonrag/experiments.md); the judge's is ASSUMED
# equal to DeepSeek's, the repo holding none. A real run reads the listed prices of each pinned endpoint instead.
STUB_PRICES = {
    DEEPSEEK: ListedPrices(prompt=0.14e-6, completion=0.42e-6),
    GPT_OSS: ListedPrices(prompt=0.075e-6, completion=0.30e-6),
    JUDGE: ListedPrices(prompt=0.14e-6, completion=0.42e-6),
}
STUB_PINS = {DEEPSEEK: "DeepInfra", GPT_OSS: "Groq", JUDGE: "Judge"}
STUB_ANSWER = '{"answer": "stub", "explanation": "A scripted reply."}'


class Row(Frozen):
    """One question under one arm and one model. A reply has a script grade and a judge grade and its outcome is the script
    grade; with no reply (a window outcome, or an arm that was not built) there are no grades and the outcome says why.
    `given_tokens` is what the arm handed over with the question: for the whole-document arm that is the document's per-question
    cost, counted with no call when the document does not fit."""

    question: str
    format: Format
    kind: Kind
    split: Literal["tuning", "held_out"]
    arm: Arm
    model: str
    outcome: Literal["right", "wrong", "ran out of window", "does not fit the window", "not built"]
    script_grade: Literal["right", "wrong"] | None = None
    judge_grade: JudgeGrade | None = None
    reply: str | None = None
    judge_reply: str | None = None
    given_tokens: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    judge_prompt_tokens: int = 0
    judge_output_tokens: int = 0
    cost: float = 0.0
    judge_cost: float = 0.0
    llm_calls: int = 0
    calls: tuple[CallRecord, ...] = ()
    providers: tuple[str, ...] = ()
    note: str | None = None


class Draw(Frozen):
    seed: int
    split: Literal["tuning", "held_out"]
    ids: tuple[str, ...]
    short: tuple[Shortfall, ...]
    run_zero: tuple[str, ...] = ()
    left_out: int = 0


class Projection(Frozen):
    """The held-out run's projected spend beside the cap."""

    cap_usd: float
    logged_usd: float
    row_cost_usd: float
    held_out_usd: float
    bonus_usd: float | None
    projected_total_usd: float
    is_within_cap: bool


class Result(Frozen):
    status: Literal["complete", "paused"]
    reason: str | None
    rows: int
    of: int


def draw(
    records: QuestionRecords,
    split: Literal["tuning", "held_out"],
    quota: Callable[[Format], Mapping[Kind, int]],
    formats: Sequence[Format] = FORMATS,
    keep: Callable[[SplitQuestion], bool] = lambda question: True,
) -> Draw:
    """A seeded random draw per format and kind, the seed the question records', so a rerun takes the same questions. OpenAPI
    small is W-GURU's questions only. A kind with fewer questions than its quota gives all it has and is listed short."""
    ids: list[str] = []
    short: list[Shortfall] = []
    for fmt in formats:
        for kind, count in quota(fmt).items():
            pool = sorted(
                q.id
                for q in records.questions
                if (q.format, q.kind, q.split) == (fmt, kind, split)
                and (fmt != "openapi-small" or q.document.startswith("w-guru/"))
                and keep(q)
            )
            taken = random.Random(f"{records.seed}:{fmt}:{kind}").sample(pool, min(count, len(pool)))
            ids += taken
            if len(taken) < count:
                short.append(Shortfall(format=fmt, kind=kind, have=len(taken), need=count))
    return Draw(seed=records.seed, split=split, ids=tuple(ids), short=tuple(short))


def over_limit(questions: Iterable[SplitQuestion], split: Literal["tuning", "held_out"], root: Path) -> set[str]:
    """The FHIR patient documents of the split's questions over FHIR_LIMIT_BYTES: no question on one is drawn, in the
    sample or the dry run, so that every column is answered over documents the product accepts."""
    return {
        q.document
        for q in questions
        if q.format == "fhir" and q.split == split and (root / q.document).stat().st_size > FHIR_LIMIT_BYTES
    }


def draw_sample(records: QuestionRecords, root: Path, formats: Sequence[Format] = FORMATS) -> Draw:
    """Run 1's held-out sample: per format and kind, run 0's drawn questions (the main quota's draw over run 0's formats,
    repeated from the same seed) topped up by a seeded draw of the never-drawn ones to 16. Run 0 never drew FHIR, so its
    sample is the seeded draw alone. A FHIR question on a patient document over the limit is never taken, and `left_out`
    counts those documents."""
    too_big = over_limit(records.questions, "held_out", root)
    zero = draw(records, "held_out", main_quota, tuple(f for f in formats if f in RUN_ZERO_FORMATS)).ids
    by_id = {q.id: q for q in records.questions}
    held = Counter((by_id[i].format, by_id[i].kind) for i in zero)
    more = draw(
        records,
        "held_out",
        lambda fmt: {kind: RUN_1_PER_KIND - held[fmt, kind] for kind in measured_kinds(fmt)},
        formats,
        lambda q: q.id not in zero and q.document not in too_big,
    )
    return Draw(
        seed=records.seed, split="held_out", ids=zero + more.ids, short=more.short, run_zero=zero, left_out=len(too_big)
    )


def main_quota(fmt: Format) -> dict[Kind, int]:
    return dict.fromkeys(measured_kinds(fmt), PER_KIND)


def dry_quota(seed: int) -> Callable[[Format], dict[Kind, int]]:
    """8 questions of a format over its five kinds: one each and the three left over to kinds in a seeded order."""

    def quota(fmt: Format) -> dict[Kind, int]:
        kinds = list(measured_kinds(fmt))
        random.Random(f"{seed}:{fmt}:kinds").shuffle(kinds)
        return {
            kind: DRY_PER_FORMAT // len(kinds) + (index < DRY_PER_FORMAT % len(kinds))
            for index, kind in enumerate(kinds)
        }

    return quota


def bonus_quota(_: Format) -> dict[Kind, int]:
    return dict.fromkeys(measured_kinds("openapi-large"), BONUS_COUNT // 5)


class Client:
    """A model on its pin and its listed prices. A reply from another provider is never returned: the strict pinned client
    and the scripted model both log its cost and raise OffPinProvider, which pauses the run."""

    def __init__(self, name: str, model: AgentModel, pin: Pin, prices: ListedPrices) -> None:
        self.name = name
        self.pin = pin
        self.prices = prices
        self._model = model

    def call(self, messages: Sequence[ChatMessage], tag: str = "", tools: Sequence[ToolSpec] = ()) -> Completion:
        return self._model.call(messages, tag, tools)


class Guard:
    """The spend checks, before a call and before a row. A call that could bill past the cap (the prompt at the listed
    input price and a full reply at the output price) or a projection of the rows still to come past what is left of the cap
    pauses the run. Both read only the cost log and the stored rows, so a resume under the same cap pauses at the same check."""

    def __init__(self, log: CostLog, cap: float, initial_row_cost: float | None = None) -> None:
        self._log = log
        self._cap = cap
        self._initial = initial_row_cost

    def before_call(self, client: Client, prompt_tokens: int) -> None:
        bound = prompt_tokens * client.prices.prompt + REPLY_ROOM * client.prices.completion
        if self._log.total + bound > self._cap:
            raise RunPaused(
                "cap",
                client.name,
                f"the next call could bill USD {bound:.4f} on USD {self._log.total:.4f} logged of {self._cap}",
            )

    def before_row(self, rows_left: int, stored: Sequence[Row]) -> None:
        per_row = fmean(r.cost + r.judge_cost for r in stored) if stored else self._initial
        if per_row is not None and self._log.total + per_row * rows_left > self._cap:
            raise RunPaused(
                "projection over cap",
                "slice",
                f"{rows_left} rows at USD {per_row:.4f} on USD {self._log.total:.4f} logged pass the cap {self._cap}",
            )


def read_stored(path: Path) -> list[Row]:
    if not path.exists():
        return []
    return [Row.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


class Slice:
    """Answers and grades a list of questions into `rows.jsonl` under `directory`, one row at a time."""

    def __init__(
        self,
        arms: Arms,
        clients: Mapping[str, Client],
        judge: Client,
        guard: Guard,
        directory: Path,
        window: int = WINDOW_TOKENS,
    ) -> None:
        self._arms = arms
        self._clients = clients
        self._judge = judge
        self._guard = guard
        self._path = directory / "rows.jsonl"
        self._window = window
        directory.mkdir(parents=True, exist_ok=True)

    def run(
        self, questions: Iterable[SplitQuestion], arms: Sequence[Arm] = ARMS, models: Sequence[str] = ANSWERING
    ) -> Result:
        stored = read_stored(self._path)
        done = {(r.question, r.arm, r.model) for r in stored}
        cells = [(q, arm, model) for q in questions for arm in arms for model in models]
        todo = [cell for cell in cells if (cell[0].id, cell[1], cell[2]) not in done]
        for index, (question, arm, model) in enumerate(todo):
            try:
                self._guard.before_row(len(todo) - index, stored)
                row = self._answer(question, arm, model)
            except (RunPaused, SpendCapReached) as paused:
                return Result(status="paused", reason=str(paused), rows=len(stored), of=len(cells))
            stored.append(row)
            with self._path.open("a", encoding="utf-8") as file:
                file.write(row.model_dump_json() + "\n")
        return Result(status="complete", reason=None, rows=len(stored), of=len(cells))

    def _answer(self, question: SplitQuestion, arm: Arm, model: str) -> Row:
        client = self._clients[model]
        key = {"question": question.id, "format": question.format, "kind": question.kind, "split": question.split}
        key |= {"arm": arm, "model": model}
        try:
            setup = self._arms.setup(question, arm)
        except NotBuilt as unbuilt:
            return Row.model_validate(key | {"outcome": "not built", "note": str(unbuilt)})
        exchange = converse(
            client,
            setup.messages,
            setup.toolbox,
            window=self._window,
            before_call=lambda t: self._guard.before_call(client, t),
        )
        fields: dict[str, object] = key | {
            "given_tokens": count_tokens(setup.messages[1].content),
            "prompt_tokens": exchange.prompt_tokens,
            "output_tokens": exchange.output_tokens,
            "cost": exchange.cost,
            "llm_calls": exchange.llm_calls,
            "calls": exchange.calls,
            "providers": exchange.providers,
        }
        if exchange.outcome != "replied":
            return Row.model_validate(fields | {"outcome": exchange.outcome})
        script = script_grade(question.gold, exchange.reply)
        judged = converse(
            self._judge,
            judge_messages(question.text, question.gold, exchange.reply),
            None,
            before_call=lambda t: self._guard.before_call(self._judge, t),
        )
        return Row.model_validate(
            fields
            | {
                "outcome": script,
                "script_grade": script,
                "reply": exchange.reply,
                "judge_grade": read_verdict(judged.reply) if judged.reply is not None else "unreadable",
                "judge_reply": judged.reply,
                "judge_prompt_tokens": judged.prompt_tokens,
                "judge_output_tokens": judged.output_tokens,
                "judge_cost": judged.cost,
            }
        )


class Missing(NamedTuple):
    format: Format
    arm: Arm
    model: str


def missing(
    rows: Iterable[Row], formats: Sequence[Format], arms: Sequence[Arm], models: Sequence[str]
) -> list[Missing]:
    """The format, arm and model combinations with no row."""
    held = {(r.format, r.arm, r.model) for r in rows}
    return [Missing(f, a, m) for f in formats for a in arms for m in models if (f, a, m) not in held]


def project(rows: Sequence[Row], logged: float, cap: float, bonus_usd: float | None = None) -> Projection:
    """The held-out run's spend from the dry run's rows: the mean cost (answer and judge) of a format, arm and model times
    the 40 questions of a format, an unseen format taking the mean of its arm and model over the dry formats."""
    costs: dict[tuple[Format, Arm, str], list[float]] = defaultdict(list)
    by_cell: dict[tuple[Arm, str], list[float]] = defaultdict(list)
    for row in rows:
        costs[row.format, row.arm, row.model].append(row.cost + row.judge_cost)
        by_cell[row.arm, row.model].append(row.cost + row.judge_cost)
    held_out = 0.0
    for fmt in FORMATS:
        for arm in ARMS:
            for model in ANSWERING:
                found = costs.get((fmt, arm, model)) or by_cell.get((arm, model)) or [0.0]
                held_out += fmean(found) * PER_KIND * len(measured_kinds(fmt))
    total = logged + held_out + (bonus_usd or 0.0)
    return Projection(
        cap_usd=cap,
        logged_usd=logged,
        row_cost_usd=fmean(r.cost + r.judge_cost for r in rows) if rows else 0.0,
        held_out_usd=held_out,
        bonus_usd=bonus_usd,
        projected_total_usd=total,
        is_within_cap=total <= cap,
    )


def bonus_projection(document_tokens: int, answering: ListedPrices, judge: ListedPrices) -> float:
    """Twenty calls that each paste the document and get a short reply, and their judge calls, at the listed prices."""
    return BONUS_COUNT * (
        document_tokens * answering.prompt + 100 * answering.completion + 600 * judge.prompt + 60 * judge.completion
    )


def stub_clients(log: CostLog) -> tuple[dict[str, Client], Client]:
    def make(name: str, final: str) -> Client:
        pin = Pin(provider=STUB_PINS[name], quantization=None, reasoning={})
        return Client(name, ScriptedModel(name, pin.provider, log, final), pin, STUB_PRICES[name])

    return {m: make(m, STUB_ANSWER) for m in ANSWERING}, make(JUDGE, '{"verdict": "wrong"}')


def real_clients(log: CostLog, judge_provider: str) -> tuple[dict[str, Client], Client, Callable[[], float]]:
    """The pinned clients through OpenRouter, built under the restricted workload's guard (FHIR rides in the slice; every pin
    denies data collection). Reads the key from the environment and the listed price of each pinned endpoint."""

    key = os.environ.get(KEY_NAME)
    if not key:
        raise OSError(f"the environment variable {KEY_NAME} is not set")
    factory = ClientFactory("w-rest", log)
    responses = ResponseCache(log.path.parent / "slice-responses")

    def make(name: str, pin: Pin) -> Client:
        model = factory.pinned_llm(api_key=key, model=name, cache=responses, is_agent=True, pin=pin)
        return Client(name, model, pin, factory.listed_prices(key, name, pin=pin))

    judge_pin = Pin(provider=judge_provider, quantization=None, reasoning={"enabled": False})
    return {m: make(m, PINS[m]) for m in ANSWERING}, make(JUDGE, judge_pin), lambda: factory.credit(key)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.slice_run")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("dry-run", "held-out", "bonus"):
        each = commands.add_parser(name)
        each.add_argument("records", type=Path, help="the question records")
        each.add_argument("root", type=Path, help="the directory the documents are named from")
        each.add_argument("choices", type=Path, help="the choices the tuning wrote")
        each.add_argument("output", type=Path)
        each.add_argument("--cache", type=Path, required=True, help="the shared embedding cache")
        each.add_argument("--cost-log", type=Path, required=True)
        each.add_argument("--judge-provider", required=True, help="the one provider Qwen3.7 Flash is pinned to")
        each.add_argument("--cap", type=float, default=SPEND_CAP_USD)
        each.add_argument(
            "--projection", type=Path, help="the dry run's projection.json, which seeds the row projection"
        )
        each.add_argument("--scratch", action="store_true", help="run from any tree, labelled scratch")
        each.add_argument("--stub", action="store_true", help="a scripted model at no spend; no key is read")
        each.add_argument(
            "--formats",
            nargs="+",
            choices=FORMATS,
            default=FORMATS,
            help="run these formats only; each format's draw is seeded on its own, so a later run of the rest draws the "
            "same questions and resumes beside these rows",
        )
    arguments = parser.parse_args(argv)
    records: QuestionRecords = read_records(arguments.records)
    choices = Choices.model_validate_json(arguments.choices.read_text(encoding="utf-8"))
    repo = Path.cwd()
    is_dry = arguments.command == "dry-run"
    permit = None if is_dry else recording_permit(arguments.scratch, repo, arguments.output)
    directory = arguments.output / recording_label(permit) / arguments.command
    log = CostLog(arguments.cost_log, arguments.cap)
    if arguments.stub:
        clients, judge = stub_clients(log)
        embedder: Embedder = StubEmbedder()
        credit: Callable[[], float] = lambda: 0.0
    else:
        clients, judge, credit = real_clients(log, arguments.judge_provider)
        embedder = default_embedder()
    before = credit()
    seeded = (
        Projection.model_validate_json(arguments.projection.read_text()).row_cost_usd if arguments.projection else None
    )
    window = BONUS_WINDOW if arguments.command == "bonus" else WINDOW_TOKENS
    with tempfile.TemporaryDirectory() as scratch:
        sweeper = make_sweeper(argparse.Namespace(root=arguments.root, cache=arguments.cache), embedder)
        slicer = Slice(
            Arms(sweeper, choices, arguments.root, Path(scratch)),
            clients,
            judge,
            Guard(log, arguments.cap, seeded),
            directory,
            window,
        )
        wanted_formats = tuple(f for f in FORMATS if f in arguments.formats)
        if is_dry:
            chosen = draw(records, "tuning", dry_quota(records.seed), tuple(f for f in wanted_formats if f in SHIPPED))
        elif arguments.command == "held-out":
            chosen = draw(records, "held_out", main_quota, wanted_formats)
        else:
            chosen = draw(records, "held_out", bonus_quota, ("openapi-large",), lambda q: q.document == BONUS_DOCUMENT)
        (directory / "draw.json").write_text(chosen.model_dump_json(indent=1) + "\n", encoding="utf-8")
        wanted = set(chosen.ids)
        questions = [q for q in records.questions if q.id in wanted]
        result = slicer.run(
            questions,
            WHOLE_DOCUMENT if arguments.command == "bonus" else ARMS,
            (DEEPSEEK,) if arguments.command == "bonus" else ANSWERING,
        )
    rows = read_stored(directory / "rows.jsonl")
    if is_dry:
        stripe = arguments.root / BONUS_DOCUMENT
        bonus = (
            bonus_projection(count_tokens(stripe.read_text(encoding="utf-8")), clients[DEEPSEEK].prices, judge.prices)
            if stripe.exists()
            else None
        )
        projection = project(rows, log.total, arguments.cap, bonus)
        (directory / "projection.json").write_text(projection.model_dump_json(indent=1) + "\n", encoding="utf-8")
        print(
            f"projected held-out USD {projection.held_out_usd:.2f} of cap USD {projection.cap_usd}; within: {projection.is_within_cap}"
        )
        print("missing:", missing(rows, tuple(f for f in FORMATS if f in SHIPPED), ARMS, ANSWERING) or "none")
    if permit is not None:
        end = RunEnd(
            config=" ".join(sys.argv),
            model_revisions={},
            cost_usd=log.total,
            credit_before=before,
            credit_after=credit(),
            diagnostics=(),
            tables={},
            stopped=result.status == "paused",
        )
        write_manifest(directory, build_manifest(repo, end, permit))
    print(result.model_dump_json())


if __name__ == "__main__":
    main()
