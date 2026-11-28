"""The P3 run's wiring to the pieces it reads and writes, on fixtures with no network (.epf3/spec/p3-agent-card.md, ticket
#105 "The P3 run end to end", Failure 66 (Addendum 1), requirement 42; p3_agent.run.P3Run, p3_agent.verdict).

Three things a black box reaches without a key or a network connection:

- The verdict carries stage 3a's list budget choice per size class, and says which is a fallback (Failure 66: a size
  class with no P3 task falls back to 8k with rank-greedy, recorded as a fallback in the verdict). `render_verdict` is
  given the choices; `read_choices` reads them from the run directory's stage_3a/ results (none before stage 3a has
  written them); `read_run` returns them; and the VERDICT.md that `python -m p3_agent.verdict` writes over a finished
  fixture run lists them. The finished run is the fixture run of p3_run_fixtures.py (complete under USD 8.00), whose
  stage 3a piece runs the real stage 3a over two hand documents with one W-GURU task and none in W-BIG, so the small size
  class is measured and the large one, with no task, falls back to 8k with rank-greedy.
- P3Run takes the cost log the pieces also log into, and refuses one that is not the run directory's cost log under the
  cap in force (its docstring). Which error it raises is not said, so a refusal is any error raised before any paid
  call; the run given the directory's own log under the cap, at USD 0.05 a call, pauses on its first slice's projection
  as that tariff does, with the 140 first-slice calls paid.
- build_pieces (p3_agent.recorded_run) is not tested: it reads the real corpus and the listed prices from OpenRouter
  with no URL a test can point at the provider stub, and needs a key (ledger ruling, this ticket's matrix).

The verdict's "List budgets" section is read as a markdown heading containing those words and the lines below it up to
the next heading; its layout is not specified beyond naming each size class, its budget, its rule and whether it is a
fallback, so a line is matched by what it names.
"""

import copy
import re
from dataclasses import replace
from types import SimpleNamespace

import pytest
import tiktoken
from agent_rows import SPEND, VERDICT_STATUS, build_run_rows
from p3_run_fixtures import (
    OVER_CAP_TASK_COST,
    TASK_COST,
    RunClock,
    build_harness,
    build_pieces,
    build_run,
    build_task_sets,
    flat,
    new_observed,
    read_cost_rows,
)

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import GoldOp, Query
from jsonrag_eval.spend import CostLog
from p3_agent.stage_3a import CORE, HYBRID, Choice, Retrieval, Stage3a, run_stage_3a
from p3_agent.verdict import COST_LOG, STAGE_3A, VERDICT, main, read_choices, read_run, render_verdict

# Loaded before the connection guard stands, the way every real run has it loaded before stage 3a.
O200K_BASE = tiktoken.get_encoding("o200k_base")

SOC = "soc-alerts.json"
GURU = "guru-kennels.json"
SHAS = {
    SOC: "7a8b9c0d1e2f3a4b7a8b9c0d1e2f3a4b7a8b9c0d1e2f3a4b7a8b9c0d1e2f3a4b",
    GURU: "8b9c0d1e2f3a4b5c8b9c0d1e2f3a4b5c8b9c0d1e2f3a4b5c8b9c0d1e2f3a4b5c",
}
FALLBACK_BUDGET = re.compile(r"\b8[,_ ]?000\b|\b8k\b")
SMALL_BUDGET = re.compile(r"\b4[,_ ]?000\b|\b4k\b")
FALLBACK_MARKS = ("fallback", "true", "yes")
RUN_CAP = 8.0
OTHER_CAP = 100.0

LARGE_FALLBACK = Choice(size_class="large", budget=8_000, rule="rank-greedy", is_fallback=True)
SMALL_MEASURED = Choice(size_class="small", budget=4_000, rule="equal-split", is_fallback=False)


def two_operations(title, path, listing, adding):
    """A document of two small operations on path: GET (listing) and POST (adding)."""
    return {
        "openapi": "3.0.3",
        "info": {"title": title, "version": "1.0.0"},
        "paths": {
            path: {
                "get": {
                    "operationId": f"list{listing}",
                    "summary": f"List the {listing.lower()}",
                    "description": f"Every {listing.lower()} on record",
                    "responses": {"200": {"description": "ok"}},
                },
                "post": {
                    "operationId": f"add{adding}",
                    "summary": f"Add one {adding.lower()}",
                    "description": f"Records a new {adding.lower()}",
                    "responses": {"201": {"description": "created"}},
                },
            }
        },
    }


DOCUMENTS = {
    SOC: two_operations("Alert Desk", "/alerts", "Alerts", "Alert"),
    GURU: two_operations("Kennel Desk", "/kennels", "Kennels", "Kennel"),
}


def build_query(query_id, workload, style, document, path, gold_pointer):
    """A query on document whose one gold operation is GET path."""
    return Query(
        id=query_id,
        workload=workload,
        doc=document,
        style=style,
        text=f"which call lists everything under {path}",
        gold=(GoldOp(method="GET", path=path, files=(document,), equivalents=()),),
        gold_pointer=gold_pointer,
        author="annotator-1",
        scope=(document,),
        quartile=1 if workload == "w-guru" else None,
    )


GURU_TASK = build_query("guru-0001", "w-guru", "llm", GURU, "/kennels", "/paths/~1kennels/get/description")
SOC_QUERIES = [build_query("soc-0001", "w-soc", "benchmark", SOC, "/alerts", None)]


def run_hand_stage_3a(out, embedding_root, make_hash_embedder):
    """Stage 3a over the two hand documents for the one W-GURU task, its vectors filled first, results in out."""
    graphs = {
        name: OpenApiAdapter().build(copy.deepcopy(document), name, SHAS[name]) for name, document in DOCUMENTS.items()
    }
    cache = FileEmbeddingCache(embedding_root)
    core = Retrieval(CORE, make_hash_embedder(), cache, graphs.__getitem__)
    hybrid = Retrieval(HYBRID, make_hash_embedder(), cache, graphs.__getitem__)
    core.prepare([GURU_TASK, *SOC_QUERIES])
    hybrid.prepare([GURU_TASK, *SOC_QUERIES])
    run_stage_3a([GURU_TASK], SOC_QUERIES, graphs.__getitem__, core, hybrid, out)


def read_list_budget_lines(verdict_text):
    """The lines under the verdict's "List budgets" heading, up to the next heading; none when it has no such heading."""
    lines = verdict_text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("#") and "list budgets" in line.lower()]
    if not starts:
        return []
    section = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("#"):
            break
        section.append(line)
    return section


def lines_naming(section, size_class):
    """The lines of the section that name the size class, lower-cased."""
    return [line.lower() for line in section if size_class in line.lower()]


def says_fallback(line):
    """Whether a lower-cased line marks its choice as a fallback."""
    return any(mark in line for mark in FALLBACK_MARKS)


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    """Phase 0's harness over the kennels corpus, and the plan it grades a success."""
    return build_harness(tmp_path_factory.mktemp("wiring-corpus"))


@pytest.fixture(scope="module")
def finished_run(tmp_path_factory, kennels_index, harness, make_hash_embedder, refuse_connections):
    """One complete fixture run whose stage 3a piece is the real stage 3a over the hand documents: the run directory,
    the outcome and the Stage3a it wrote, with no connection off the process allowed while it runs."""
    directory = tmp_path_factory.mktemp("wiring-run")
    embedding_root = tmp_path_factory.mktemp("wiring-embeddings")
    task_sets = build_task_sets()
    written = []

    def run_real_stage_3a(out):
        out.mkdir(parents=True, exist_ok=True)
        run_hand_stage_3a(out, embedding_root, make_hash_embedder)
        written.append(Stage3a.model_validate_json((out / "stage_3a.json").read_text(encoding="utf-8")))

    pieces = build_pieces(directory, kennels_index, harness, task_sets, new_observed(), charge=flat(TASK_COST))
    pieces = replace(pieces, run_stage_3a=run_real_stage_3a)
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        outcome = build_run(directory, pieces, RunClock(), task_sets).run()
    return SimpleNamespace(directory=directory, outcome=outcome, stage_3a=written[0])


def summarise(choices):
    """The choices as sorted (size class, budget, rule, is fallback) tuples."""
    return sorted((choice.size_class, choice.budget, choice.rule, choice.is_fallback) for choice in choices)


def test_read_choices_before_stage_3a_has_written_its_results_is_empty(tmp_path):
    assert read_choices(tmp_path) == ()


def test_read_run_of_a_finished_run_returns_the_choices_stage_3a_wrote(finished_run):
    *_, choices = read_run(finished_run.directory)
    assert summarise(choices) == summarise(finished_run.stage_3a.choices)


def test_finished_run_records_the_size_class_with_no_task_as_the_8k_rank_greedy_fallback(finished_run):
    choices = {choice.size_class: choice for choice in read_choices(finished_run.directory)}
    assert (choices["large"].budget, choices["large"].rule, choices["large"].is_fallback) == (
        8_000,
        "rank-greedy",
        True,
    )


def test_finished_run_reads_its_choices_from_the_stage_3a_directory(finished_run):
    assert (finished_run.directory / STAGE_3A / "stage_3a.json").is_file()


def test_verdict_written_over_a_finished_run_lists_the_fallback_size_class(finished_run):
    main([str(finished_run.directory)])
    section = read_list_budget_lines((finished_run.directory / VERDICT).read_text(encoding="utf-8"))
    large = lines_naming(section, "large")
    assert any(says_fallback(line) and "rank-greedy" in line and FALLBACK_BUDGET.search(line) for line in large)


def test_verdict_written_over_a_finished_run_lists_the_measured_size_class_with_its_rule(finished_run):
    main([str(finished_run.directory)])
    section = read_list_budget_lines((finished_run.directory / VERDICT).read_text(encoding="utf-8"))
    measured = next(choice for choice in finished_run.stage_3a.choices if choice.size_class == "small")
    assert any(measured.rule in line for line in lines_naming(section, "small"))


@pytest.fixture(scope="module")
def rendered_with_choices():
    """The verdict of a complete run given stage 3a's two choices: a measured small class and a fallback large one."""
    rows = build_run_rows()
    return render_verdict(rows, VERDICT_STATUS, SPEND, choices=[SMALL_MEASURED, LARGE_FALLBACK])


def test_rendered_verdict_lists_the_large_fallback_with_its_budget_and_rule(rendered_with_choices):
    large = lines_naming(read_list_budget_lines(rendered_with_choices), "large")
    assert any(says_fallback(line) and "rank-greedy" in line and FALLBACK_BUDGET.search(line) for line in large)


def test_rendered_verdict_lists_the_measured_small_class_with_its_budget_and_rule(rendered_with_choices):
    small = lines_naming(read_list_budget_lines(rendered_with_choices), "small")
    assert any("equal-split" in line and SMALL_BUDGET.search(line) for line in small)


def build_with_cost_log(directory, kennels_index, harness, charge, cost_log):
    """A run in directory over the fixture pieces, given the cost log."""
    task_sets = build_task_sets()
    pieces = build_pieces(directory, kennels_index, harness, task_sets, new_observed(), charge=charge)
    return build_run(directory, pieces, RunClock(), task_sets, cost_log=cost_log)


def test_run_refuses_a_cost_log_that_is_not_the_run_directorys(tmp_path, kennels_index, harness):
    directory = tmp_path / "run"
    other = tmp_path / "other"
    directory.mkdir()
    other.mkdir()
    cost_log = CostLog(other / COST_LOG, hard_cap=RUN_CAP)
    with pytest.raises(ValueError):
        build_with_cost_log(directory, kennels_index, harness, flat(TASK_COST), cost_log).run()
    assert (read_cost_rows(directory), read_cost_rows(other)) == ([], [])


def test_run_refuses_the_directorys_cost_log_under_another_cap_than_the_one_in_force(tmp_path, kennels_index, harness):
    cost_log = CostLog(tmp_path / COST_LOG, hard_cap=OTHER_CAP)
    with pytest.raises(ValueError):
        build_with_cost_log(tmp_path, kennels_index, harness, flat(TASK_COST), cost_log).run()
    assert read_cost_rows(tmp_path) == []


def test_run_given_the_directorys_cost_log_under_the_cap_in_force_pays_into_it(tmp_path, kennels_index, harness):
    cost_log = CostLog(tmp_path / COST_LOG, hard_cap=RUN_CAP)
    outcome = build_with_cost_log(tmp_path, kennels_index, harness, flat(OVER_CAP_TASK_COST), cost_log).run()
    assert (outcome.state, outcome.reason, len(read_cost_rows(tmp_path))) == ("paused", "projection over cap", 140)
