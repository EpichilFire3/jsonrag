"""The recorded P3 run's pieces (the P3-agent spec, data flow Task sets 3, Run start 2 to 4, Stage 3a and One agent task;
Addendum 3): the frozen task sets as drawn, every LLM and embedding call through the client factory under the run's
cost log, the 3-large endpoint and embedding cache P1's re-check used, so cached vectors are found under the keys P1
wrote, and stage 3a's choice per size class in every later list. The missing vectors are embedded only after the drift
check passes (requirement 42).

The preflight on the corpus's worst-case inputs (requirement 71) and corpus verification are the caller's."""

import json
import tomllib
from collections.abc import Callable, Sequence
from functools import cache
from pathlib import Path

from jsonrag.contracts import UnitGraph
from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from jsonrag.preflight import PreflightStep
from jsonrag.remote import ProviderPreferences
from jsonrag.run_start import draw_drift_texts
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.pinned import PINS, ResponseCache
from jsonrag_eval.queries import load_queries
from jsonrag_eval.runs import RunEnd, build_manifest, check_recordable
from jsonrag_eval.spend import CostLog
from p1_retrieval.run import CARD, Config
from p2_assembly.serialisations import Serialisation
from p3_agent.agent_task import AgentModel, size_class_list
from p3_agent.plan_grading import PlanGrader, load_harnesses
from p3_agent.run import CONVERGE_MODELS, Pieces, TaskInputs
from p3_agent.spec_card import build_spec_card
from p3_agent.stage_3a import CLIP_ENCODING, CORE, HYBRID, Retrieval, fill_after_drift_check, run_stage_3a
from p3_agent.task_sets import EXPERIMENTS, TaskSets, load_set
from p3_agent.tools import OperationIndex
from p3_agent.verdict import Manifest, main, read_choices

REPO = EXPERIMENTS.parent


def build_pieces(
    directory: Path,
    task_sets: TaskSets,
    corpus: Path,
    api_key: str,
    cost_log: CostLog,
    preflight: Sequence[PreflightStep],
    verify_corpus: Callable[[], Sequence[str]],
) -> Pieces:
    """The pieces of the recorded run in `directory` over the frozen `task_sets` (`task_sets.read_task_sets`) and the
    corpus at `corpus`. `cost_log` is the run's, given to P3Run too, so the embedder's spend counts against its cap."""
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
        run_stage_3a(tasks, soc, graph_for, core, hybrid, out)

    def connect(model: str, log: CostLog, responses: ResponseCache) -> AgentModel:
        return ClientFactory("w-guru", log).pinned_llm(api_key=api_key, model=model, cache=responses, is_agent=True)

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
            build_list=size_class_list(graph, read_choices(directory), rank, serialisation),
        )

    def describe_run() -> Manifest:
        """Refuses a tree that is not clean at a commit reachable from the integration branch, the run's own directory
        aside."""
        end = RunEnd(
            config=json.dumps(task_sets),
            model_revisions={
                **{model: f"{pin.provider} {pin.quantization or 'any quantization'}" for model, pin in PINS.items()},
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
        prices={model: factory.listed_prices(api_key, model) for model in CONVERGE_MODELS},
        grader=PlanGrader(harnesses["w-guru"], queries, harnesses),
        build_manifest=describe_run,
        write_verdict=lambda run: main([str(run)]),
    )
