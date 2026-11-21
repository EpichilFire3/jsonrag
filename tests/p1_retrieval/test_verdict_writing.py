"""VERDICT.md, written by write_verdict from a recorded run's directory: manifest.json, and in results/
the per-cell summaries (summaries.jsonl) and the analysis output (.spec/p1-retrieval-build.md,
Behaviour 14 and Failure 17; ticket #30, criteria 1, 9 to 13 and What to build; orchestrator rulings
R25 c and d). It reports the rule's application (carried and disqualified cells, a disqualified cell
still in the summaries), the analysis naming the fit step behind each claim (a fit that reached
step 4 still yields a verdict), the embedding re-check's interactions, rows off the decision set as
not decisive, results per overlap bin, the spend with the balance before and after from the manifest,
and every ruling passed in under its own heading, a flagged ruling's heading ending "(flagged for
Gate 2)". It says the W-BIG part of the re-check was skipped when no re-check row is on W-BIG. A
manifest whose status is partial or stopped, or no manifest at all, gets no verdict and nothing is
written (orchestrator ruling R25 e and the surface after fix wave 1).

The analysis output is a real run of p1_retrieval.analysis over table B1 (table B's query guru-q000
alone, seed 31), which reaches step 4 in both models (test_analysis_fit_procedure.py). The verdict's
layout is not specified, so its content is found by the ticket's own terms.
"""

import csv
import json
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from build_once import build_once

from jsonrag_eval.contracts import RunManifest
from jsonrag_eval.runs import RunEnd, RunPermit, finish_run
from p1_retrieval.analysis import run_analysis
from p1_retrieval.contracts import Check
from p1_retrieval.decision import COMPARATOR, CONTROL
from p1_retrieval.verdict import Ruling, read_analysis, write_verdict


ANALYSIS_OUTPUTS = (
    "analysis_effects.tsv",
    "analysis_pairs.tsv",
    "analysis_simple_effects.tsv",
    "analysis_models.tsv",
    "analysis_run.tsv",
)
STEP_4_QUERY = "guru-q000"
BOOTSTRAP_SEED = 31

C1 = "operation.terse.none.dense.off"
C2 = "operation+component.terse.none.dense.off"
BF = "operation.full.none.dense.off"
BL = "operation.terse.long.dense.off"
FAILING = "operation+component.full.none.bm25-ident.off"
FALSE_NEGATIVES = "operation.terse.none.hybrid.on"
OFF_SET = "operation+component.terse.long.bm25-default.off"
RUN_CELLS = (C1, C2, BF, BL, FAILING, FALSE_NEGATIVES, OFF_SET)
FAILED_CHECK = Check(name="every returned id exists", has_passed=False, detail="2 returned ids do not resolve")
RECHECK_MODEL = "text-embedding-3-large"

COST_USD = 1.25
CREDIT_BEFORE = 37.5
CREDIT_AFTER = 36.25

# R19, R23 and R25 are marked FLAG FOR GATE 2 in the orchestrator's ledger; R4, R9 and the PRB-07
# ruling are not.
RULINGS = (
    Ruling(
        key="R4",
        title="How many configurations are carried, and ties",
        text="Carry the top two eligible cells by the card's primary ordering when two or more are eligible.",
    ),
    Ruling(
        key="R9",
        title="Recorded-run gate",
        text="check_recordable returns a permit carrying the start commit.",
    ),
    Ruling(
        key="R19",
        title="The P1 analysis's time limit and reproducibility",
        text="No wall-clock time enters the analysis's decisions.",
        is_flagged=True,
    ),
    Ruling(
        key="R23",
        title="The filter false-negative rate",
        text="The rate is taken over the decision-set queries.",
        is_flagged=True,
    ),
    Ruling(
        key="R25",
        title="The decision rule and VERDICT.md",
        text="The 17 implementer rulings stand as posted.",
        is_flagged=True,
    ),
    Ruling(
        key="PRB-07",
        title="Recall@10 per 1k injected tokens is a ratio of means",
        text="The ratio of the row's mean recall@10 to its mean injected tokens at k = 10, times 1000.",
    ),
)


def manifest(read_version, status, failed_cells=()):
    """A run manifest in RunManifest's JSON shape with the status and failed cells given."""
    return {
        "schema_version": read_version(RunManifest),
        "commit": "626879883ec21bdc3dfbbbe1b81ff281c1fe719d",
        "schema_versions": {"UnitRecord": "1.0.0", "EmbeddingCacheEntry": "1.0.0"},
        "corpus_digest": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
        "model_revisions": {"BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"},
        "config": "experiments/p1-retrieval/config.toml",
        "cost_usd": COST_USD,
        "credit_before": CREDIT_BEFORE,
        "credit_after": CREDIT_AFTER,
        "diagnostics": {},
        "status": status,
        "failed_cells": list(failed_cells),
    }


def run_summaries(build_summary, cell_of, *, has_off_set_rows=True, has_w_big_recheck=False):
    """Every summary of the run, one per (stage, workload, condition, cell).

    Grid (W-GURU decision set): C1 and C2 are carried (recall per 1k 3.0 and 2.5); BF and BL are the
    best E = full and H = long cells; the control cell and operation + full + dense are below them;
    one cell failed a correctness check and one has a filter false-negative rate of 3.4 percent.
    Off the decision set (unless has_off_set_rows is false): OFF_SET, a cell with no other row, on
    W-BIG and in the pooled scope. Confirmation: C1, C2 and both comparators at 0.80 on W-REST and
    W-SOC. Re-check: C1 loses to BF by 6 points on W-GURU (E x M) and C2 loses to BL by 5 points on
    W-REST (H x M); with has_w_big_recheck, the four also have W-BIG re-check rows, off the decision
    set."""
    grid = {
        CONTROL: build_summary(CONTROL, recall=0.80, tokens=400.0),
        COMPARATOR: build_summary(COMPARATOR, recall=0.80, tokens=500.0),
    }
    named = {
        C1: {"recall": 0.90, "tokens": 300.0, "human_recall": 0.70},
        C2: {"recall": 0.89, "tokens": 356.0, "human_recall": 0.70},
        BF: {"recall": 0.91, "tokens": 455.0, "human_recall": 0.70},
        BL: {"recall": 0.905, "tokens": 475.0, "human_recall": 0.70},
        FAILING: {"recall": 0.70, "tokens": 300.0, "checks": (FAILED_CHECK,)},
        FALSE_NEGATIVES: {"recall": 0.85, "tokens": 500.0, "false_negative": 0.034},
    }
    grid.update({cell_of(cell): build_summary(cell, **fields) for cell, fields in named.items()})
    off_decision_set = (
        [
            build_summary(OFF_SET, recall=0.99, tokens=100.0, workload="w-big", decisive=False),
            build_summary(OFF_SET, recall=0.99, tokens=100.0, condition="pooled", decisive=False),
        ]
        if has_off_set_rows
        else []
    )
    confirmation = {
        (workload, cell): build_summary(cell, stage="confirmation", workload=workload, recall=0.80)
        for workload in ("w-rest", "w-soc")
        for cell in (CONTROL, COMPARATOR, cell_of(C1), cell_of(C2))
    }
    recalls = {
        ("w-guru", C1): 0.80,
        ("w-guru", C2): 0.84,
        ("w-guru", BF): 0.86,
        ("w-guru", BL): 0.82,
        ("w-rest", C1): 0.80,
        ("w-rest", C2): 0.70,
        ("w-rest", BF): 0.72,
        ("w-rest", BL): 0.75,
    }
    re_check = [
        build_summary(cell, stage="recheck", model=RECHECK_MODEL, workload=workload, recall=recall)
        for (workload, cell), recall in recalls.items()
    ]
    w_big_recheck = (
        [
            build_summary(cell, stage="recheck", model=RECHECK_MODEL, workload="w-big", recall=0.60, decisive=False)
            for cell in (C1, C2, BF, BL)
        ]
        if has_w_big_recheck
        else []
    )
    return [*grid.values(), *off_decision_set, *confirmation.values(), *re_check, *w_big_recheck]


def copy_analysis(source, results, fit_step=None):
    """The analysis output files from source into results; with a fit step, every fit_step column is
    rewritten to it."""
    for name in ANALYSIS_OUTPUTS:
        with (source / name).open(newline="", encoding="utf-8") as table:
            reader = csv.DictReader(table, delimiter="\t")
            rows = list(reader)
            fieldnames = reader.fieldnames
        if fit_step is None or fieldnames is None or "fit_step" not in fieldnames:
            shutil.copyfile(source / name, results / name)
            continue
        with (results / name).open("w", newline="", encoding="utf-8") as table:
            writer = csv.DictWriter(table, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows({**row, "fit_step": fit_step} for row in rows)


def lay_out_run(directory, run_manifest, summaries, analysis, fit_step=None):
    """A recorded run's directory: manifest.json (none when run_manifest is None), and results/ with
    summaries.jsonl and the analysis output."""
    if run_manifest is not None:
        (directory / "manifest.json").write_text(json.dumps(run_manifest), encoding="utf-8")
    results = directory / "results"
    results.mkdir(parents=True)
    (results / "summaries.jsonl").write_text(
        "".join(f"{summary.model_dump_json()}\n" for summary in summaries), encoding="utf-8"
    )
    copy_analysis(analysis, results, fit_step)


def every_path(directory):
    return sorted(path.relative_to(directory) for path in directory.rglob("*"))


def heading_lines(text):
    return [line for line in text.splitlines() if line.startswith("#")]


TOKEN_SEPARATORS = re.compile(r"[\s|,:;()\[\]`=]+")

# The factor claims of each model at step 4 (test_analysis_fit_procedure.py).
FACTOR_CLAIMS = [
    pytest.param("A", "partition", id="A-partition"),
    pytest.param("A", "breadcrumb", id="A-breadcrumb"),
    pytest.param("A", "retriever", id="A-retriever"),
    pytest.param("A", "filter", id="A-filter"),
    pytest.param("B", "partition", id="B-partition"),
    pytest.param("B", "embedded_text", id="B-embedded_text"),
    pytest.param("B", "breadcrumb", id="B-breadcrumb"),
    pytest.param("B", "retriever", id="B-retriever"),
    pytest.param("B", "filter", id="B-filter"),
]


def tokens(line):
    """The words and cells of one line of markdown, split at whitespace, pipes and punctuation."""
    return set(TOKEN_SEPARATORS.split(line)) - {""}


def claim_steps(text, contrasts):
    """For each contrast, whether some line of the verdict reporting it (naming its level and its
    factor or reference level) names a fit step, keyed by level, as the set of step tokens found."""
    return {
        contrast.level: {
            step
            for line in text.splitlines()
            if contrast.level in tokens(line) and {contrast.factor, contrast.reference} & tokens(line)
            for step in ("1", "2", "3", "4")
            if step in tokens(line)
        }
        for contrast in contrasts
    }


TABLE_RULE = re.compile(r":?-+:?")
FACTOR_CLAIMS_HEADER = ["model", "factor", "claim", "fit step"]


def table_rows(text):
    """The body rows of the Markdown table in the text, each as its list of stripped cells; the
    header row and the rule row left out."""
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.strip().startswith("|")
    ]
    return [row for row in rows if row != FACTOR_CLAIMS_HEADER and not all(TABLE_RULE.fullmatch(cell) for cell in row)]


def factor_claim_rows(text, model, factor):
    """The rows of the verdict's Factor claims table for one model and factor."""
    return [row for row in table_rows(section(text, "factor claims")) if row[:2] == [model, factor]]


def analysis_claim(results, model, factor):
    """What the analysis output says of one factor in one model: "inert" when its factor_inert is
    true, else "not inert" (the claim the Factor claims table reports)."""
    inert = {contrast.factor_inert for contrast in factor_contrasts(results, model, factor)}
    return "inert" if inert == {True} else "not inert"


def section(text, fragment):
    """The lines under the first heading containing the fragment (lower case), up to the next heading
    of the same or a higher level."""
    collected = []
    depth = None
    for line in text.splitlines():
        hashes = len(line) - len(line.lstrip("#"))
        if hashes and depth is not None and hashes <= depth:
            break
        if depth is not None:
            collected.append(line)
        elif hashes and fragment in line.lower():
            depth = hashes
    return "\n".join(collected)


@pytest.fixture(scope="module")
def step_4_analysis(tmp_path_factory, bootstrap_rows, write_per_query_table):
    """Table B1 analysed: both models reach step 4."""

    def build():
        directory = tmp_path_factory.mktemp("step-4-analysis")
        one_query = [row for row in bootstrap_rows if row["query_id"] == STEP_4_QUERY]
        write_per_query_table(directory, "per_query.tsv", one_query)
        run_analysis(directory, seed=BOOTSTRAP_SEED)
        return str(directory)

    return Path(build_once(tmp_path_factory, "p1-verdict-step-4", build))


@pytest.fixture(scope="module")
def written_run(tmp_path_factory, step_4_analysis, build_summary, cell_of, read_version):
    """The complete run above, with its step-4 analysis, after write_verdict with RULINGS."""
    directory = tmp_path_factory.mktemp("complete-run")
    lay_out_run(directory, manifest(read_version, "complete"), run_summaries(build_summary, cell_of), step_4_analysis)
    summaries = (directory / "results" / "summaries.jsonl").read_bytes()
    path = write_verdict(directory, RULINGS)
    return SimpleNamespace(
        directory=directory,
        path=path,
        text=(directory / "VERDICT.md").read_text(encoding="utf-8"),
        summaries=summaries,
    )


def test_read_analysis_reads_the_step_each_model_reached(step_4_analysis):
    analysis = read_analysis(step_4_analysis)
    assert {(fit.model, fit.fit_step) for fit in analysis.fits} == {("A", "4"), ("B", "4")}


def test_complete_run_with_a_step_4_analysis_gets_its_verdict_at_verdict_md(written_run):
    assert written_run.path == written_run.directory / "VERDICT.md"


@pytest.fixture(scope="module")
def step_2_run(tmp_path_factory, step_4_analysis, build_summary, cell_of, read_version):
    """The complete run with its analysis output rewritten to name step 2 as every claim's fit step,
    after write_verdict."""
    directory = tmp_path_factory.mktemp("step-2-run")
    lay_out_run(
        directory, manifest(read_version, "complete"), run_summaries(build_summary, cell_of), step_4_analysis, fit_step="2"
    )
    write_verdict(directory, RULINGS)
    return SimpleNamespace(directory=directory, text=(directory / "VERDICT.md").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def decisive_only_run(tmp_path_factory, step_4_analysis, build_summary, cell_of, read_version):
    """The complete run with no row off the decision set at all, after write_verdict."""
    directory = tmp_path_factory.mktemp("decisive-only-run")
    summaries = run_summaries(build_summary, cell_of, has_off_set_rows=False)
    lay_out_run(directory, manifest(read_version, "complete"), summaries, step_4_analysis)
    write_verdict(directory, RULINGS)
    return SimpleNamespace(directory=directory, text=(directory / "VERDICT.md").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def w_big_recheck_run(tmp_path_factory, step_4_analysis, build_summary, cell_of, read_version):
    """The complete run with W-BIG re-check rows for C1, C2, BF and BL, after write_verdict."""
    directory = tmp_path_factory.mktemp("w-big-recheck-run")
    summaries = run_summaries(build_summary, cell_of, has_w_big_recheck=True)
    lay_out_run(directory, manifest(read_version, "complete"), summaries, step_4_analysis)
    write_verdict(directory, RULINGS)
    return SimpleNamespace(directory=directory, text=(directory / "VERDICT.md").read_text(encoding="utf-8"))


def factor_contrasts(results, model, factor):
    return [contrast for contrast in read_analysis(results).effects if (contrast.model, contrast.factor) == (model, factor)]


@pytest.mark.parametrize(("model", "factor"), FACTOR_CLAIMS)
def test_each_factor_claim_names_step_4_when_the_fit_reached_it(model, factor, written_run):
    contrasts = factor_contrasts(written_run.directory / "results", model, factor)
    found = claim_steps(written_run.text, contrasts)
    assert {"4" in steps for steps in found.values()} == {True}


@pytest.mark.parametrize(("model", "factor"), FACTOR_CLAIMS)
def test_each_factor_claim_names_step_2_when_the_fit_stopped_there(model, factor, step_2_run):
    contrasts = factor_contrasts(step_2_run.directory / "results", model, factor)
    found = claim_steps(step_2_run.text, contrasts)
    assert {"2" in steps for steps in found.values()} == {True}


@pytest.mark.parametrize(("model", "factor"), FACTOR_CLAIMS)
def test_factor_claims_table_gives_each_factor_one_row_at_step_4(model, factor, written_run):
    claim = analysis_claim(written_run.directory / "results", model, factor)
    assert factor_claim_rows(written_run.text, model, factor) == [[model, factor, claim, "4"]]


@pytest.mark.parametrize(("model", "factor"), FACTOR_CLAIMS)
def test_factor_claims_table_gives_each_factor_one_row_at_step_2(model, factor, step_2_run):
    claim = analysis_claim(step_2_run.directory / "results", model, factor)
    assert factor_claim_rows(step_2_run.text, model, factor) == [[model, factor, claim, "2"]]


def test_factor_claims_table_holds_a_row_for_each_factor_the_analysis_reports_and_no_other(written_run):
    rows = table_rows(section(written_run.text, "factor claims"))
    assert sorted((row[0], row[1]) for row in rows) == [
        ("A", "breadcrumb"),
        ("A", "filter"),
        ("A", "partition"),
        ("A", "retriever"),
        ("B", "breadcrumb"),
        ("B", "embedded_text"),
        ("B", "filter"),
        ("B", "partition"),
        ("B", "retriever"),
    ]


@pytest.mark.parametrize("cell", [pytest.param(C1, id="first-carried"), pytest.param(C2, id="second-carried")])
def test_verdict_names_the_carried_configurations(cell, written_run):
    assert cell in written_run.text


@pytest.mark.parametrize(
    "cell",
    [
        pytest.param(FAILING, id="failed-correctness-check"),
        pytest.param(FALSE_NEGATIVES, id="filter-false-negative-rate-above-2-percent"),
    ],
)
def test_verdict_lists_each_disqualified_cell(cell, written_run):
    assert cell in written_run.text


def test_verdict_leaves_the_summaries_as_written(written_run):
    assert (written_run.directory / "results" / "summaries.jsonl").read_bytes() == written_run.summaries


@pytest.mark.parametrize("interaction", [pytest.param("E x M", id="e-x-m"), pytest.param("H x M", id="h-x-m")])
def test_verdict_reports_the_recheck_interaction_for_gate_2(interaction, written_run):
    assert interaction in written_run.text


def test_verdict_lists_rows_off_the_decision_set_under_not_decisive(written_run):
    assert OFF_SET in section(written_run.text, "not decisive")


def test_verdict_without_rows_off_the_decision_set_lists_none_under_not_decisive(decisive_only_run):
    listed = section(decisive_only_run.text, "not decisive")
    assert [cell for cell in RUN_CELLS if cell in listed] == []


W_BIG_SKIPPED = "The W-BIG part of the re-check was skipped"


def test_verdict_says_the_w_big_recheck_was_skipped_when_no_w_big_recheck_row_exists(written_run):
    assert W_BIG_SKIPPED in written_run.text


def test_verdict_does_not_say_the_w_big_recheck_was_skipped_when_a_w_big_recheck_row_exists(w_big_recheck_run):
    assert W_BIG_SKIPPED not in w_big_recheck_run.text


@pytest.mark.parametrize(
    "overlap_bin", [pytest.param("0 to 0.2", id="low-overlap"), pytest.param("above 0.5", id="high-overlap")]
)
def test_verdict_reports_results_per_overlap_bin(overlap_bin, written_run):
    assert overlap_bin in written_run.text


@pytest.mark.parametrize(
    "amount",
    [
        pytest.param("1.25", id="spend"),
        pytest.param("37.5", id="balance-before"),
        pytest.param("36.25", id="balance-after"),
    ],
)
def test_verdict_reports_the_spend_and_the_balance_before_and_after(amount, written_run):
    assert amount in written_run.text


@pytest.mark.parametrize("ruling", [pytest.param(ruling, id=ruling.key) for ruling in RULINGS])
def test_verdict_lists_each_ruling_under_its_own_heading(ruling, written_run):
    headings = [line for line in heading_lines(written_run.text) if ruling.title in line]
    assert (len(headings), ruling.text in written_run.text) == (1, True)


@pytest.mark.parametrize("ruling", [pytest.param(ruling, id=ruling.key) for ruling in RULINGS])
def test_flagged_ruling_heading_says_it_is_flagged_for_gate_2(ruling, written_run):
    (heading,) = [line for line in heading_lines(written_run.text) if ruling.title in line]
    assert heading.rstrip().endswith("(flagged for Gate 2)") is ruling.is_flagged


def test_complete_recorded_run_directory_holds_exactly_one_verdict_file_named_verdict_md(
    toy_repo, run_directory, run_end_fields, step_4_analysis, build_summary, cell_of
):
    directory = run_directory
    end = RunEnd(**run_end_fields())
    finish_run(toy_repo.path, directory, end, permit=RunPermit(commit=toy_repo.head()))
    results = directory / "results"
    results.mkdir(exist_ok=True)
    summaries = run_summaries(build_summary, cell_of)
    (results / "summaries.jsonl").write_text(
        "".join(f"{summary.model_dump_json()}\n" for summary in summaries), encoding="utf-8"
    )
    copy_analysis(step_4_analysis, results)
    write_verdict(directory, RULINGS)
    verdict_files = sorted(
        path.relative_to(directory).as_posix()
        for path in directory.rglob("*")
        if path.is_file() and "verdict" in path.name.lower()
    )
    assert verdict_files == ["VERDICT.md"]


def test_no_verdict_is_returned_for_a_directory_without_a_manifest(tmp_path, step_4_analysis, build_summary, cell_of):
    lay_out_run(tmp_path, None, run_summaries(build_summary, cell_of), step_4_analysis)
    assert write_verdict(tmp_path, RULINGS) is None


def test_no_verdict_is_written_for_a_directory_without_a_manifest(tmp_path, step_4_analysis, build_summary, cell_of):
    lay_out_run(tmp_path, None, run_summaries(build_summary, cell_of), step_4_analysis)
    before = every_path(tmp_path)
    write_verdict(tmp_path, RULINGS)
    assert every_path(tmp_path) == before


@pytest.mark.parametrize(
    ("status", "failed_cells"),
    [
        pytest.param(
            "partial",
            [{"cell": "operation.full.none.dense.off@text-embedding-3-large", "error": "HTTP 503 Service Unavailable"}],
            id="partial",
        ),
        pytest.param("stopped", [], id="stopped"),
    ],
)
def test_no_verdict_is_returned_for_a_run_that_did_not_complete(
    status, failed_cells, tmp_path, step_4_analysis, build_summary, cell_of, read_version
):
    lay_out_run(
        tmp_path, manifest(read_version, status, failed_cells), run_summaries(build_summary, cell_of), step_4_analysis
    )
    assert write_verdict(tmp_path, RULINGS) is None


@pytest.mark.parametrize(
    ("status", "failed_cells"),
    [
        pytest.param(
            "partial",
            [{"cell": "operation.full.none.dense.off@text-embedding-3-large", "error": "HTTP 503 Service Unavailable"}],
            id="partial",
        ),
        pytest.param("stopped", [], id="stopped"),
    ],
)
def test_no_verdict_is_written_for_a_run_that_did_not_complete(
    status, failed_cells, tmp_path, step_4_analysis, build_summary, cell_of, read_version
):
    lay_out_run(
        tmp_path, manifest(read_version, status, failed_cells), run_summaries(build_summary, cell_of), step_4_analysis
    )
    before = every_path(tmp_path)
    write_verdict(tmp_path, RULINGS)
    assert every_path(tmp_path) == before
