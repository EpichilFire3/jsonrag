"""The recorded P3 run's pieces (the P3-agent spec, data flow Task sets 3, Run start 2 to 4, Stage 3a and One agent task;
Addendum 3): the frozen task sets as drawn, every LLM and embedding call through the client factory under the run's
cost log, the 3-large endpoint and embedding cache P1's re-check used, so cached vectors are found under the keys P1
wrote, and stage 3a's choice per size class in every later list. The missing vectors are embedded only after the drift
check passes (requirement 42).

The preflight on the corpus's worst-case inputs (requirement 71) and corpus verification are the caller's, and the
caller is `main`, the one command that starts the recorded run and resumes it:

    python -m p3_agent.recorded_run [--cap USD] [--resume-across-commits]
    python -m p3_agent.recorded_run --end

The run is written in `results/`, under USD 8.50 unless `--cap` raises it; a resume with no `--cap` keeps the cap in
force (the manifest's). A resume on a commit other than the one the run last ran at is refused, unless `--resume-across-commits` is given and the commit descends from it; the move is then recorded in the manifest (Addendum 9). The key is read into this process only. The
same command after a pause resumes: a cap pause resumes only under a cap raised with `--cap`, and a drift pause never
resumes. `--end` is the user's other choice at any pause: the run is marked stopped, keeps its rows and chooses
nothing. A stopped or complete run is refused a rerun."""

import argparse
import json
import subprocess
import tomllib
from collections.abc import Callable, Mapping, Sequence
from functools import cache
from pathlib import Path

from jsonrag.contracts import UnitGraph
from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from jsonrag.preflight import PreflightStep
from jsonrag.remote import ProviderPreferences
from jsonrag.run_start import RunStartFailed, draw_drift_texts
from jsonrag_eval.clients import ClientFactory, ListedPrices, PinNotListed
from jsonrag_eval.pinned import PINS, Pin, ResponseCache
from jsonrag_eval.queries import load_queries
from jsonrag_eval.runs import RunEnd, build_manifest, check_recordable
from jsonrag_eval.spend import CostLog
from p1_retrieval.run import CARD, CORPUS, Config, find_main_checkout, read_key
from p2_assembly.serialisations import Serialisation
from p3_agent.agent_task import AgentModel, size_class_list
from p3_agent.decision import GEMMA, RunStatus
from p3_agent.lists import Renders
from p3_agent.plan_grading import PlanGrader, load_harnesses
from p3_agent.run import CONVERGE_MODELS, PAUSE, P3Run, Pieces, TaskInputs, cap_in_force
from p3_agent.spec_card import build_spec_card
from p3_agent.stage_3a import CLIP_ENCODING, CORE, HYBRID, Retrieval, fill_after_drift_check, run_stage_3a
from p3_agent.task_sets import EXPERIMENTS, TaskSets, load_set, read_task_sets
from p3_agent.tools import OperationIndex
from p3_agent.verdict import COST_LOG, STATUS, Manifest, read_choices
from p3_agent.verdict import main as write_verdict
from p3_agent.worst_case import cached_worst_case_picks, code_digest

REPO = EXPERIMENTS.parent
RESULTS = Path(__file__).parents[2] / "results"
KEYS = Path("~/.config/jsonrag/keys.env")
KEY_NAME = "OPENROUTER_API_KEY"
VERIFY_SCRIPT = Path("eval/corpus/verify.py")
VERIFY_TIMEOUT_SECONDS = 600
# The preflight's worst-case picks, cached by corpus and code (worst_case.cached_worst_case_picks): searching them
# renders every operation the run reads, about 14 minutes of each start and resume.
PICKS_CACHE = Path("~/.cache/jsonrag/p3_worst_case")
PICKS_CODE = (
    REPO / "src/jsonrag",
    REPO / "experiments/phase_2/P2-assembly/src",
    Path(__file__).parent / "worst_case.py",
    Path(__file__).parent / "lists.py",
    REPO / "uv.lock",
)
# Gemma's shared pin, Novita bf16, is no longer supported: OpenRouter stopped listing that endpoint for
# google/gemma-4-31b-it with no notice from OpenRouter, Novita or Google (found 2026-11-29, PinNotListed at the run's
# start). P3 pins Gemma to Crusoe bf16, the one other bf16 endpoint, at the same list price (USD 0.14 / 0.40 per
# million). P2 ran on Novita and keeps that pin, so P3's Gemma rows are not directly comparable with P2's.
P3_PINS = {**PINS, GEMMA: Pin(provider="Crusoe", quantization="bf16", reasoning=PINS[GEMMA].reasoning)}


def descends(began: str, now: str) -> bool:
    """Whether commit `now` descends from `began` in the repository (git merge-base --is-ancestor)."""
    done = subprocess.run(
        ["git", "-C", str(REPO), "merge-base", "--is-ancestor", began, now], capture_output=True, check=False
    )
    return done.returncode == 0


def listed_prices(
    factory: ClientFactory, api_key: str, unlisted_ok: bool, pins: Mapping[str, Pin] = P3_PINS
) -> dict[str, ListedPrices]:
    prices = {}
    for model in CONVERGE_MODELS:
        try:
            prices[model] = factory.listed_prices(api_key, model, pin=pins[model])
        except PinNotListed:
            if not unlisted_ok:
                raise
    return prices


def build_pieces(
    directory: Path,
    task_sets: TaskSets,
    corpus: Path,
    api_key: str,
    cost_log: CostLog,
    preflight: Sequence[PreflightStep],
    verify_corpus: Callable[[], Sequence[str]],
    unlisted_ok: bool = False,
    pins: Mapping[str, Pin] = P3_PINS,
) -> Pieces:
    """The pieces of the recorded run in `directory` over the frozen `task_sets` (`task_sets.read_task_sets`) and the
    corpus at `corpus`. `cost_log` is the run's, given to P3Run too, so the embedder's spend counts against its cap.
    A model whose pin OpenRouter does not list refuses the pieces (PinNotListed), unless `unlisted_ok`: it then has no
    listed price, and a follow-up (`follow_up`) pauses before its slots (Addendum 11). `pins` are the run's pins unless a
    follow-up gives its own (Addendum 11: gemma on Crusoe, its quantization unrecorded)."""
    factory = ClientFactory("w-guru", cost_log)  # W-GURU, W-BIG and W-SOC are all open data
    config = Config.model_validate(tomllib.loads((CARD / "card.toml").read_text(encoding="utf-8")))
    recheck = config.recheck
    embedder = factory.embedder(
        provider=recheck.provider,
        api_key=api_key,
        model=recheck.model,
        revision=recheck.revision,
        input_limit=recheck.input_limit,
        prefixes={"document": "", "query": ""},
        token_counter=lambda text: len(CLIP_ENCODING.encode(text, disallowed_special=())),
        routing=ProviderPreferences(data_collection="deny"),
        base_url=recheck.base_url,
        price_per_token=recheck.price_per_token,
        backoff=recheck.backoff_seconds,
    )
    vectors = FileEmbeddingCache(Path(config.cache).expanduser())
    tasks = [query for name in task_sets["sets"] for query in load_set(task_sets, name, corpus)]
    queries = {query.id: query for query in tasks}
    soc = load_queries("w-soc", corpus)
    roots = {file: corpus / query.workload for query in (*tasks, *soc) for file in query.scope}

    @cache
    def graph_for(file: str) -> UnitGraph:
        source = load(roots[file], file)
        return OpenApiAdapter(roots[file]).build(source.document, source.uri, source.sha256)

    core, hybrid = (Retrieval(cell, embedder, vectors, graph_for) for cell in (CORE, HYBRID))
    renders = Renders()  # stage 3a's renders, reused by every agent list (the preflight renders its own)

    def check_drift() -> None:
        """The drift sample is drawn from the document texts of every query's scope that are cached already."""
        pools: dict[str, dict[str, None]] = {}
        for query in (*tasks, *soc):
            found = (text for piece in core.find_scope(query).pieces for entry in piece.texts for text in entry)
            pools.setdefault(query.workload, {}).update(dict.fromkeys(found))
        texts = [text for pool in pools.values() for text in pool]
        held = vectors.get([make_cache_key(embedder, "document", text) for text in texts])
        cached = {text for text, vector in zip(texts, held, strict=True) if vector is not None}
        drawn = draw_drift_texts({w: list(pool) for w, pool in pools.items()}, task_sets["seed"], cached.__contains__)
        fill_after_drift_check(embedder, vectors, drawn, (core, hybrid), (*tasks, *soc))

    def run_stage(out: Path) -> None:
        run_stage_3a(tasks, soc, graph_for, core, hybrid, out, renders)

    def connect(model: str, log: CostLog, responses: ResponseCache) -> AgentModel:
        return ClientFactory("w-guru", log).pinned_llm(
            api_key=api_key, model=model, cache=responses, is_agent=True, pin=pins[model]
        )

    @cache
    def index_for(file: str, serialisation: Serialisation) -> OperationIndex:
        return OperationIndex(graph_for(file), core.vectors, serialisation)

    def prepare(task: str, serialisation: Serialisation) -> TaskInputs:
        """The minified cell's list, get_operation and expand_ref all render minified (requirement 27)."""
        query = queries[task]
        graph = graph_for(query.doc)

        def rank(text: str) -> list[str]:
            # A query retriever-tool's model writes was not filled at run start, so it is embedded here, inside the cap.
            asked = query.model_copy(update={"text": text})
            core.prepare([asked])
            return core.rank(asked)

        return TaskInputs(
            query=query.text,
            index=index_for(query.doc, serialisation),
            card=build_spec_card(graph),
            build_list=size_class_list(graph, read_choices(directory), rank, serialisation, renders),
        )

    def describe_run() -> Manifest:
        """Refuses a tree that is not clean at a commit reachable from the integration branch, the run's own directory
        aside."""
        end = RunEnd(
            config=json.dumps(task_sets),
            model_revisions={
                **{model: f"{pin.provider} {pin.quantization or 'any quantization'}" for model, pin in pins.items()},
                recheck.model: recheck.revision,
            },
            cost_usd=0.0,
            credit_before=0.0,
            credit_after=0.0,
            diagnostics=(),
            tables={},
        )
        manifest = build_manifest(REPO, end, check_recordable(REPO, outputs=directory))
        return Manifest.model_validate({**manifest.model_dump(), "cap_usd": cost_log.hard_cap})

    harnesses = load_harnesses(corpus)
    return Pieces(
        preflight=preflight,
        verify_corpus=verify_corpus,
        read_balance=lambda: factory.credit(api_key),
        check_drift=check_drift,
        run_stage_3a=run_stage,
        connect=connect,
        prepare=prepare,
        prices=listed_prices(factory, api_key, unlisted_ok, pins),
        grader=PlanGrader(harnesses["w-guru"], queries, harnesses),
        build_manifest=describe_run,
        write_verdict=lambda run: write_verdict([str(run)]),
        descends=descends,
    )


def corpus_graphs(task_sets: TaskSets, corpus: Path) -> dict[str, list[UnitGraph]]:
    """The specifications the run reads, per workload: every document in the scope of a task or a W-SOC query."""
    queries = [query for name in task_sets["sets"] for query in load_set(task_sets, name, corpus)]
    files: dict[str, dict[str, None]] = {}
    for query in (*queries, *load_queries("w-soc", corpus)):
        files.setdefault(query.workload, {}).update(dict.fromkeys(query.scope))
    graphs: dict[str, list[UnitGraph]] = {}
    for workload, names in files.items():
        for file in names:
            source = load(corpus / workload, file)
            graphs.setdefault(workload, []).append(
                OpenApiAdapter(corpus / workload).build(source.document, source.uri, source.sha256)
            )
    return graphs


def verify_corpus_script(root: Path) -> list[str]:
    """The corpus verification, `eval/corpus/verify.py` run as the uv script it is; its problems, none when it passes."""
    done = subprocess.run(
        ["uv", "run", "--script", str(root / VERIFY_SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
        timeout=VERIFY_TIMEOUT_SECONDS,
    )
    if done.returncode == 0:
        return []
    return [line for line in (done.stdout + done.stderr).splitlines() if line.strip()] or [
        f"verify.py exited {done.returncode}"
    ]


def run_recorded(
    directory: Path,
    cap: float | None,
    is_ending: bool,
    make_pieces: Callable[[TaskSets, CostLog], Pieces],
    read_sets: Callable[[], TaskSets] = read_task_sets,
    report: Callable[[str], None] = print,
    may_move_commit: bool = False,
) -> RunStatus:
    """Starts the recorded run in `directory` under `cap` (none: the cap in force, `cap_in_force`), resumes it when it paused, or with `is_ending` ends the pause
    it is at. `make_pieces` builds the run's pieces over the frozen task sets and the run's cost log. A run that is
    stopped or complete is refused, and so is ending a run that is not paused. A drift pause, or a cap pause under a
    cap that was not raised, is refused by the run before any paid call (`RunStartFailed`, from `P3Run.run`)."""
    status_path = directory / STATUS
    if status_path.exists() and (state := RunStatus.model_validate_json(status_path.read_text()).state) != "paused":
        raise RunStartFailed("rerun", f"the run in {directory} is {state}; the user decides, nothing is rerun")
    if is_ending and not (directory / PAUSE).exists():
        raise RunStartFailed("end", f"the run in {directory} is not paused")
    task_sets = read_sets()
    directory.mkdir(parents=True, exist_ok=True)
    cap = cap_in_force(directory, cap)
    cost_log = CostLog(directory / COST_LOG, cap)
    pieces = make_pieces(task_sets, cost_log)
    run = P3Run(directory, task_sets, pieces, cap, report=report, cost_log=cost_log, may_move_commit=may_move_commit)
    return run.end() if is_ending else run.run()


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m p3_agent.recorded_run", description="The recorded P3 run.")
    parser.add_argument(
        "--cap",
        type=float,
        default=None,
        help="the cap in force (default: the run's own, USD 8.50 at a start); a cap pause resumes under a raise",
    )
    parser.add_argument("--end", action="store_true", help="end the paused run, keeping its rows")
    parser.add_argument(
        "--resume-across-commits",
        action="store_true",
        help="resume a paused run at a commit that descends from the one it last ran at, recording the move",
    )
    arguments = parser.parse_args(argv)
    corpus = find_main_checkout() / CORPUS

    def make_pieces(task_sets: TaskSets, cost_log: CostLog) -> Pieces:
        return build_pieces(
            RESULTS,
            task_sets,
            corpus,
            read_key(KEYS.expanduser(), KEY_NAME),
            cost_log,
            [
                pick.step()
                for pick in cached_worst_case_picks(
                    corpus_graphs(task_sets, corpus), PICKS_CACHE.expanduser(), code_digest(PICKS_CODE)
                )
            ],
            lambda: verify_corpus_script(find_main_checkout()),
        )

    try:
        status = run_recorded(
            RESULTS, arguments.cap, arguments.end, make_pieces, may_move_commit=arguments.resume_across_commits
        )
    except RunStartFailed as refused:
        raise SystemExit(str(refused)) from refused
    if status.state != "complete":
        raise SystemExit(f"{status.state} at {status.stage}: {status.reason}")
    print(f"complete; commit {status.commit}")


if __name__ == "__main__":
    main()
# Edit: `json-rag -> jsonrag for consistency`
