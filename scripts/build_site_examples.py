"""Builds site/examples.json, the recorded replays the explainer site plays.

    uv run --frozen python scripts/build_site_examples.py [--corpus eval/corpus/data] [--out site/examples.json]

site/wall.json, the trimmed Stripe excerpt of the hero, is written by hand and not built here.
Nothing is embedded and nothing leaves the machine: a text the local embedding cache lacks stops the run.

- retrieval and filter: P1's own retrieval run over the W-GURU decision queries below, from the bge-small vectors in
  ~/.cache/jsonrag/embeddings. P1 recorded recall@10 per query but not the ranked lists, so the lists are recomputed;
  the experiment's recall@10 (0.757 and 0.904) and the cell latencies, which the clocks show, are in
  experiments/phase_1/P1-retrieval/VERDICT.md.
- agent: two W-BIG screen tasks of experiments/phase_3/P3-agent/results. The recorded model calls (reply, duration,
  send time) come from response_cache.jsonl.gz and graded_rows.jsonl, the tool results are replayed over the cached
  text-embedding-3-large vectors, and the time the task took beyond its model calls is split over the tool batches,
  because the run recorded no tool timing.
"""

import argparse
import gzip
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import NamedTuple, NotRequired, TypedDict

from pydantic import BaseModel

from jsonrag.contracts import UnitGraph
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from jsonrag.pointers import unescape
from jsonrag_eval.pinned import ToolCall
from jsonrag_eval.queries import Query, load_queries
from jsonrag_eval.scoring import counts_for
from p1_retrieval.contracts import Cell
from p1_retrieval.indexes import Build, Embeddings, Piece, Scope
from p1_retrieval.measures import answer
from p3_agent.agent_task import size_class_list
from p3_agent.cells import CELLS
from p3_agent.lists import Renders
from p3_agent.stage_3a import CORE, Choice, Retrieval
from p3_agent.tools import OperationIndex, ToolAnswer, answer_call
from p3_agent.verdict import read_choices

REPO = Path(__file__).resolve().parents[1]
P3_RESULTS = REPO / "experiments/phase_3/P3-agent/results"
EMBEDDING_CACHE = Path("~/.cache/jsonrag/embeddings").expanduser()
BGE_SMALL = ("BAAI/bge-small-en-v1.5", "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", 512)
TEXT_EMBEDDING_3_LARGE = ("openai/text-embedding-3-large", "openrouter-api", 8191)
SHOWN = 5
WINDOW = 224


class ArmSpec(NamedTuple):
    label: str
    sub_label: str
    cell: str  # the P1 cell, partition.embedded_text.breadcrumb.retriever.filter
    p50_ms: float  # that cell's recorded p50 over the 600 decision queries


SIZE_VS_OPERATION = [
    ArmSpec("Cut by size", "Generic JSON splitter", "recursive-json..none.dense.off", 11.5),
    ArmSpec("Whole operations", "Same small embedding model", "operation.multi-view.none.dense.off", 11.4),
]
FILTER_OFF_ON = [
    ArmSpec("Filter off", "Rank every operation", "operation.full.none.dense.off", 11.6),
    ArmSpec("Filter first", "", "operation.full.none.dense.on", 11.7),
]
RETRIEVAL_QUERIES = {
    "guru-67-18": "Payroll staff list",
    "guru-42-02": "Roll back a warehouse",
    "guru-84-05": "Delete a call log",
}
FILTER_QUERIES = {"guru-32-09": "Issue a new key", "guru-68-10": "What a role may do"}
RETRIEVAL_NOTE = (
    "Real results, re-ranked offline from the experiment's saved embeddings (70 public API specs, top results shown). "
    "Search takes milliseconds on every side, and the clocks show each setup's median in the research experiment, "
    "so the lines print at one steady pace."
)

AGENT_TASKS = {"big-k8s-015": "Kubernetes: delete old controllers", "big-stripe-039": "Stripe: cancel a top-up"}
AGENT_ARMS = {
    "explicit": ("Tools only", "Starts with nothing; searches the spec with tools"),
    "implicit": ("Pieces handed over", "Gets the best-matching operations with the task"),
}
# Read from the two rows: the strict grader's reason, which the success flags alone do not give.
AGENT_VERDICTS = {
    ("big-k8s-015", "explicit"): ("Fails strict grading: right answer, wrapped in prose. Passes forgiving.", False),
    ("big-stripe-039", "explicit"): ("Fails both gradings: right operation, path parameter left out.", False),
}
AGENT_NOTE = (
    "Recorded runs of DeepSeek V4.1 Flash on the Stripe, GitHub and Kubernetes specs. Model-call times are recorded; tool and context-building times "
    "are split from the recorded task total. Tool outputs are regenerated from the same index."
)
OPERATION_POINTER = re.compile(r"^/paths/(.+)/(get|post|put|patch|delete|head|options|trace)$")
ToolRunner = Callable[[str, ToolCall], ToolAnswer]


class TextStep(TypedDict):
    t: float
    d: float
    kind: str
    text: str


class AgentStep(TypedDict):
    t: float
    d: float
    kind: str
    prefix: str
    text: str
    wait: NotRequired[bool]


class RetrievalArm(TypedDict):
    label: str
    sub: str
    steps: list[TextStep]
    verdict: str
    ok: bool
    clock: str


class AgentArm(TypedDict):
    label: str
    sub: str
    steps: list[AgentStep]
    verdict: str
    ok: bool


class RetrievalSet(TypedDict):
    short: str
    query: str
    speed: int
    arms: list[RetrievalArm]
    note: str


class AgentSet(TypedDict):
    short: str
    query: str
    arms: list[AgentArm]
    note: str


@dataclass(frozen=True)
class Draft:
    """A step as the run's timeline has it, before it is shaped for the page."""

    t: float
    d: float
    kind: str
    text: str
    is_wait: bool = False


class RecordedCall(BaseModel):
    name: str
    arguments: str


class Grade(BaseModel):
    is_success: bool


class AgentRun(BaseModel):
    task: str
    cell: str
    model: str
    plan: str | None
    calls: list[RecordedCall]
    prompt_tokens: int
    output_tokens: int
    seconds: float


class GradedRow(BaseModel):
    stage: str
    agent: AgentRun
    grade: Grade


class SecondReading(BaseModel):
    stage: str
    label: str
    model: str
    task: str
    grade: Grade


class Tokens(BaseModel):
    prompt_tokens: int
    output_tokens: int


class Reply(BaseModel):
    """One model reply of response_cache.jsonl.gz, the part of it the replay reads."""

    content: str
    usage: Tokens
    tool_calls: list[ToolCall] = []
    sent_at: str
    duration_seconds: float


@dataclass(frozen=True)
class Recording:
    rows: list[GradedRow]
    replies: list[Reply]
    forgiving: dict[tuple[str, str, str], bool]  # (task, cell, model) to the second reading's verdict


class CachedOnly:
    """A cached model's identity. Embedding is refused, so a missing vector stops the run instead of costing a call."""

    def __init__(self, identity: tuple[str, str, int]) -> None:
        self.model, self.revision, self.input_limit = identity

    def count_tokens(self, texts, mode):
        if texts:
            raise RuntimeError(f"{len(texts)} {mode} texts are not in the embedding cache")
        return []

    def embed(self, texts, mode):
        raise RuntimeError(f"{len(texts)} {mode} texts are not in the embedding cache")


def label_hit(pointers: list[str]) -> str:
    """The operation a hit is, or the piece of a spec it starts at."""
    pointer = next((p for p in pointers if OPERATION_POINTER.match(p)), None)
    pointer = pointer or next((p for p in pointers if p.startswith("/paths/") and not p.endswith("/parameters")), None)
    more = ""
    if pointer is None:
        pointer = pointers[0]
        more = f" (+{len(pointers) - 1} more)" if len(pointers) > 1 else ""
    segments = [unescape(part) for part in pointer.strip("/").split("/")]
    if segments[0] == "paths":
        path = re.sub(r"#X-Amz-Target=[A-Za-z]+\.", "…", segments[1])
        if len(segments) == 2:
            return path
        if len(segments) == 3:
            return f"{segments[2].upper()} {path}"
        return f"piece of {segments[2].upper()} {path} › " + " › ".join(segments[3:]) + more
    if segments[0] == "components":
        return f"piece of schema {segments[2]} › " + " › ".join(segments[3:]) + more
    return " › ".join(segments) + more


def build_retrieval_arm(arm: ArmSpec, query: Query, graphs: dict[str, UnitGraph], vectors: Embeddings) -> RetrievalArm:
    partition, embedded_text, breadcrumb, retriever, filtering = arm.cell.split(".")
    cell = Cell(
        partition=partition,
        embedded_text=embedded_text or None,
        breadcrumb=breadcrumb,
        retriever=retriever,
        filter=filtering,
    )
    pieces = {file: Piece(Build.of(cell), graphs[file], WINDOW) for file in query.scope}
    vectors.fill([text for piece in pieces.values() for entry in piece.texts for text in entry], "document")
    vectors.fill([query.text], "query")
    scope = Scope(list(pieces.values()))
    (found,) = answer(cell, scope, [query], vectors.view(None))
    steps: list[TextStep] = []
    shown_rank, top10_rank, t = None, None, 0.0
    for rank, hit in enumerate(found.hits[:10], 1):
        is_gold = any(counts_for(hit, op) for gold in query.gold for op in gold.operations)
        top10_rank = top10_rank or (rank if is_gold else None)
        if rank > SHOWN:
            continue
        shown_rank = shown_rank or (rank if is_gold else None)
        snippet = re.sub(r"\s+", " ", hit.text[:250])[:64]
        # A segment names its unit, so an operation keeps its method; a hit covering a path item lists only the path.
        position = next(i for i, found_hit in enumerate(scope.hits) if found_hit is hit)
        pointers = [scope.segments[position].units[0].partition("#")[2]] if scope.segments else list(hit.pointers)
        steps.append(
            {
                "t": t,
                "d": 0.6,
                "kind": "gold" if is_gold else "tool_call",
                "text": f"#{rank}  {label_hit(pointers)}{'  right answer' if is_gold else ''}",
            }
        )
        steps.append({"t": round(t + 0.65, 2), "d": 0.6, "kind": "tool_result", "text": f"    {snippet}…"})
        t += 1.5
    if shown_rank:
        verdict = f"Right answer at rank {shown_rank}"
    else:
        verdict = "Right answer below rank 5" if top10_rank else "Right answer not in the top 10"
    extracted = ""
    if filtering == "on":
        selection = scope.filter().select(query.text)
        extracted = ", ".join(f"{x.key}={x.value}" for x in selection.extracted)
    return {
        "label": arm.label,
        "sub": arm.sub_label or f"Filter: {extracted}",
        "steps": steps,
        "verdict": verdict,
        "ok": shown_rank == 1,
        "clock": f"about {round(arm.p50_ms)} ms",
    }


def build_retrieval_sets(corpus: Path, picks: dict[str, str], arms: Sequence[ArmSpec]) -> list[RetrievalSet]:
    queries = {q.id: q for q in load_queries("w-guru", corpus)}
    graphs: dict[str, UnitGraph] = {}
    for qid in picks:
        for file in queries[qid].scope:
            source = load(corpus / "w-guru", file)
            graphs[file] = OpenApiAdapter(corpus / "w-guru").build(source.document, source.uri, source.sha256)
    vectors = Embeddings(CachedOnly(BGE_SMALL), FileEmbeddingCache(EMBEDDING_CACHE))
    return [
        {
            "short": short,
            "query": queries[qid].text,
            "speed": 1,
            "arms": [build_retrieval_arm(arm, queries[qid], graphs, vectors) for arm in arms],
            "note": RETRIEVAL_NOTE,
        }
        for qid, short in picks.items()
    ]


def find_recorded_chains(run: AgentRun, replies: list[Reply]) -> list[list[Reply]]:
    """Every sequence of cached model replies that adds up to the task's recorded calls, tokens and final plan."""
    calls = [(c.name, c.arguments) for c in run.calls]
    plan = (run.plan or "").strip()
    chains: list[list[Reply]] = []

    def extend(at: int, chain: list[Reply], prompt: int, output: int) -> None:
        if at == len(calls):
            for reply in replies:
                if (
                    not reply.tool_calls
                    and reply.content.strip() == plan
                    and prompt + reply.usage.prompt_tokens == run.prompt_tokens
                    and output + reply.usage.output_tokens == run.output_tokens
                ):
                    chains.append([*chain, reply])
            return
        for reply in replies:
            sent = [(t.name, t.arguments) for t in reply.tool_calls]
            if sent and sent == calls[at : at + len(sent)]:
                extend(
                    at + len(sent),
                    [*chain, reply],
                    prompt + reply.usage.prompt_tokens,
                    output + reply.usage.output_tokens,
                )

    extend(0, [], 0, 0)
    return chains


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else f"{text[:limit]} ...[+{len(text) - limit} chars]"


def build_agent_arm(task: str, cell: str, run_tool: ToolRunner, recording: Recording) -> AgentArm:
    row = next(r for r in recording.rows if r.agent.task == task and r.agent.cell == cell)
    run = row.agent
    # A cached reply is shared by identical requests; the chain whose send times only rise is the task's own.
    chain = next(c for c in find_recorded_chains(run, recording.replies) if (s := [r.sent_at for r in c]) == sorted(s))
    model_seconds = sum(r.duration_seconds for r in chain)
    outside_model = run.seconds - model_seconds
    steps: list[Draft] = []
    clock = 0.0
    if CELLS[cell].has_list:
        # Retrieval and list building ran before the first model call; the run did not time them apart.
        steps.append(
            Draft(
                0.0,
                outside_model,
                "thought",
                f"[context ready: spec summary + best-matching operations, about {run.prompt_tokens:,} tokens, sent with the task]",
                is_wait=True,
            )
        )
        clock, per_tool_batch = outside_model, 0.0
    else:
        per_tool_batch = outside_model / max(sum(1 for r in chain if r.tool_calls), 1)
    for position, reply in enumerate(chain):
        has_content = bool(reply.content.strip())
        if has_content:
            is_last = not reply.tool_calls and position == len(chain) - 1
            steps.append(
                Draft(
                    clock,
                    reply.duration_seconds,
                    "answer" if is_last else "thought",
                    clip(reply.content, 900 if not reply.tool_calls else 400),
                )
            )
        elif not reply.tool_calls:
            steps.append(Draft(clock, reply.duration_seconds, "answer", ""))
        for call in reply.tool_calls:
            steps.append(Draft(clock + reply.duration_seconds, 0, "tool_call", f"{call.name}({call.arguments})"))
        clock += reply.duration_seconds
        for call in reply.tool_calls:
            result = run_tool(cell, call)
            steps.append(
                Draft(
                    clock,
                    per_tool_batch / len(reply.tool_calls),
                    "tool_result",
                    ("[error] " if result.is_error else "") + result.text,
                )
            )
            clock += per_tool_batch / len(reply.tool_calls)
    shown: list[AgentStep] = []
    previous_end = 0.0
    for step in steps:
        if step.kind in ("thought", "answer"):
            entry: AgentStep = {
                "t": step.t,
                "d": step.d,
                "kind": step.kind,
                "prefix": "answer  " if step.kind == "answer" else "",
                "text": step.text[:700],
            }
            if step.is_wait:
                entry["wait"] = True
        elif step.kind == "tool_call":
            start, length = (previous_end, step.t - previous_end) if step.t - previous_end > 0.05 else (step.t, 0)
            entry = {"t": start, "d": length, "kind": step.kind, "prefix": "→ ", "text": step.text}
        else:
            one_line = re.sub(r"\s+", " ", step.text)
            entry = {
                "t": step.t,
                "d": step.d,
                "kind": step.kind,
                "wait": True,
                "prefix": "← ",
                "text": one_line[:150] + ("…" if len(one_line) > 150 else ""),
            }
        entry["t"], entry["d"] = round(entry["t"], 2), round(entry["d"], 2)
        shown.append(entry)
        previous_end = max(previous_end, entry["t"] + entry["d"])
    is_strict = row.grade.is_success
    is_forgiving = recording.forgiving[(task, cell, run.model)]
    default = (
        ("Passes, strict and forgiving.", True)
        if is_strict and is_forgiving
        else (f"strict {is_strict}, forgiving {is_forgiving}", is_strict)
    )
    verdict, is_ok = AGENT_VERDICTS.get((task, cell), default)
    label, sub_label = AGENT_ARMS[cell]
    return {"label": label, "sub": sub_label, "steps": shown, "verdict": verdict, "ok": is_ok}


def build_agent_set(task: str, short: str, query: Query, run_tool: ToolRunner, recording: Recording) -> AgentSet:
    arms = [build_agent_arm(task, cell, run_tool, recording) for cell in AGENT_ARMS]
    return {"short": short, "query": query.text, "arms": arms, "note": AGENT_NOTE}


def build_agent_sets(corpus: Path) -> list[AgentSet]:
    with gzip.open(P3_RESULTS / "response_cache.jsonl.gz", "rt") as cached:
        replies = [Reply.model_validate(json.loads(line)["reply"]) for line in cached]
    rows = [
        row
        for row in map(GradedRow.model_validate_json, (P3_RESULTS / "graded_rows.jsonl").read_text().splitlines())
        if row.stage == "screen" and "deepseek" in row.agent.model
    ]
    readings = map(SecondReading.model_validate_json, (P3_RESULTS / "second_reading.jsonl").read_text().splitlines())
    forgiving = {(r.task, r.label, r.model): r.grade.is_success for r in readings if r.stage == "screen"}
    queries = {q.id: q for q in load_queries("w-big", corpus)}

    @cache
    def graph_for(file: str) -> UnitGraph:
        source = load(corpus / "w-big", file)
        return OpenApiAdapter(corpus / "w-big").build(source.document, source.uri, source.sha256)

    retrieval = Retrieval(CORE, CachedOnly(TEXT_EMBEDDING_3_LARGE), FileEmbeddingCache(EMBEDDING_CACHE), graph_for)
    renders, choices = Renders(), read_choices(P3_RESULTS)
    recording = Recording(rows, replies, forgiving)
    return [
        build_agent_set(
            task,
            short,
            queries[task],
            make_tool_runner(queries[task], graph_for, retrieval, choices, renders),
            recording,
        )
        for task, short in AGENT_TASKS.items()
    ]


def make_tool_runner(
    query: Query,
    graph_for: Callable[[str], UnitGraph],
    retrieval: Retrieval,
    choices: Sequence[Choice],
    renders: Renders,
) -> ToolRunner:
    """Answers a recorded tool call over the task's own spec: the index and the budgeted list as the run built them."""
    graph = graph_for(query.doc)

    def rank(text: str) -> Sequence[str]:
        asked = query.model_copy(update={"text": text})
        retrieval.prepare([asked])
        return retrieval.rank(asked)

    listing = size_class_list(graph, choices, rank, "unquoted", renders)
    index = OperationIndex(graph, retrieval.vectors, "unquoted")

    def run_tool(cell: str, call: ToolCall) -> ToolAnswer:
        definition = CELLS[cell]
        return answer_call(call, definition.tools, index, listing, is_pointers=definition.is_pointers)

    return run_tool


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--corpus", type=Path, default=REPO / "eval/corpus/data")
    parser.add_argument("--out", type=Path, default=REPO / "site/examples.json")
    args = parser.parse_args()
    examples = {
        "retrieval": build_retrieval_sets(args.corpus, RETRIEVAL_QUERIES, SIZE_VS_OPERATION),
        "agent": build_agent_sets(args.corpus),
        "filter": build_retrieval_sets(args.corpus, FILTER_QUERIES, FILTER_OFF_ON),
    }
    args.out.write_text(json.dumps(examples, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
