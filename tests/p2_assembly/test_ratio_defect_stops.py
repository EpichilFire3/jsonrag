"""A ratio defect stops the run before stage 2b, and a stage 2b render's stops its stage (.spec/p2-assembly-card.md,
Addendum 9 Behaviour 80 and Failure 86; ticket #81 criteria 2 and 4).

Every text written in a serialisation has its ratio of tokens to minified's checked against r, 0.75 for unquoted and
0.95 for the others. A ratio below r is a defect: the run stops, keeps its rows, and names the operation, pass,
serialisation and ratio, as "<operation id> <policy> <serialisation> pass <n> ratio <r>". One found by the preflight or by
stage 2a stops the run before stage 2b, so it costs no spend. One found in a stage 2b render stops that stage, rows kept,
as requirement 40's stops do: the run stops and records which stage was running.

The defect is real, with no double: the examples document is document D1 of the ledger's second bundle round, defined
once in tests/p2_assembly/conftest.py (examples_document), whose one operation, GET /x, holds a response example of 150
short members. Under deref-control, pointers and inline-stub its minified render counts 935 o200k_base tokens and its
unquoted render 637, a ratio of 0.681; every other serialisation is over 0.95 of minified. It holds no reference, so
every budgeted policy writes that one text too. The pets document is clean: its operation's description is 600 words of
"hello", which reads the same in every serialisation, so every text it writes is within its bound.

The corpus is hand-written under a temporary root by the shared stage 2a machinery of tests/p2_assembly/conftest.py
(hand_stage_2a), each workload holding only the files its queries need, each query naming one gold operation of its
document. The stage 2a runs count tokens under the real model tokenizers, so they need the network or a populated
Hugging Face cache; their clock never moves and notes the steps the stage's limits hold, so a test can see whether W-BIG
work began. The preflight runs on the committed plan with stage 2a restricted to the W-GURU examples document (ledger
ruling R12). Before any stage step it checks that phase 0's 40 prompts still count as phase 0 recorded them, which reads
phase 0's tasks from the corpus it is given, so its corpus is the hand corpus with the real W-GURU documents, query rows
and sample.json entries of phase 0's tasks copied in from the built corpus, unchanged, beside the examples document.
Stage 2b's renders are those render_task_texts makes for a request task on the examples document; the corpus directory's
W-GURU workload holds it (ruling R13).

Stage 2a's list cost renders each W-GURU decision query's own document's top operations under the 2b cells, which is a
render of its own beside the gold operation's: the wide document has 12 operations (over the 10 that put its query in the
decision set), GET /clean0 to /clean10, each shaped as the pets document's clean operation, and GET /x, the examples
document's operation, so a list of up to 20 holds all 12 and so holds the defective GET /x. The query names GET /clean0
as gold, so the one defective render belongs to a non-gold operation, which stage 2a's own pass over the gold operations
never measures. Stage 2a over the pets document then the wide document stops naming GET /x, and the preflight over the
wide document fails naming it (ledger ruling R21).

The recorded run reads those renders once, as its inventory, for the stages that send them. Its stage 2b stop is arranged
as a rehearsal's resume after the bridge check (the state, recorded_run.STATE, written as the State it reads back, with
the preflight, stage 2a, the dry run and the bridge check finished, and a row stage 2b had written in its rows file): the
run's plan is cut to one request task on the examples document, with the unquoted cell among its cells, and its corpus
is the hand corpus (ledger ruling R19). The stub is the shared provider stub standing in for OpenRouter, and the shared
connection guard refuses every connection off this machine's loopback.
"""

import copy
import json
import re
import shutil
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from gate_stub import DEEPSEEK, REPLY_PROVIDER

from p2_assembly.gates import read_gate_record
from p2_assembly.plan_2b import Cell, HarnessBugError
from p2_assembly.preflight import PreflightFailed, PreflightRecord, run_preflight
from p2_assembly.prompts import render_task_texts
from p2_assembly.recorded_run import STATE, Options, State, Stopped, start
from p2_assembly.stage_2b import ROWS, SIX_CELL_STAGE, MeasuredRow, read_rows
from p2_assembly.tasks import RequestTask

CHECKOUT = Path(__file__).resolve().parents[2]
COMMITTED_PLAN = CHECKOUT / "experiments" / "phase_2" / "P2-assembly" / "plan_2b.json"
GURU_EXAMPLES = "guru-examples.json"
GURU_PETS = "guru-pets.json"
BIG_EXAMPLES = "big-examples.json"
BIG_PETS = "big-pets.json"
GURU_WIDE = "guru-wide.json"
WIDE_DEFECT_OPERATION = f"{GURU_WIDE}#/paths/~1x/get"
GURU_EXAMPLES_GET = "guru-examples.json#/paths/~1x/get"
BIG_EXAMPLES_GET = "big-examples.json#/paths/~1x/get"
GURU_PETS_GET = "guru-pets.json#/paths/~1pets/get"
UNQUOTED_CELL = Cell("inline-stub", "unquoted")
ANCHOR_CELL = Cell("inline-stub", "minified")

SMALL_W_GURU = "sheetlabs.com__vedic-society__1.2__swagger.yaml"
HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
BALANCE = 10.0
FINISHED_THROUGH_THE_BRIDGE = ("preflight", "stage 2a", "dry run", "bridge check")
# The names the run may record a stop of stage 2b under: its own, or the stage's (as tests/p2_assembly/
# test_recorded_run_rehearsal.py allows).
STAGE_2B_NAMES = ("stage 2b", SIX_CELL_STAGE)
NAMED_UNQUOTED_DEFECT = re.escape(GURU_EXAMPLES_GET) + r" \S+ unquoted pass \d+ ratio [0-9.]+"

PETS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand pets", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "get": {
                "description": " ".join(["hello"] * 600),
                "operationId": "listPets",
                "summary": "List pets",
                "responses": {
                    "200": {
                        "description": "The pets",
                        "content": {"application/json": {"schema": {"type": "array", "items": {"type": "string"}}}},
                    }
                },
            }
        }
    },
}


@pytest.fixture(scope="module")
def hand_corpus(tmp_path_factory, examples_document, hand_stage_2a):
    """The hand-written corpus root: W-GURU and W-BIG, each with an examples and a pets document."""
    return hand_stage_2a.build_corpus(
        tmp_path_factory.mktemp("ratio-corpus"),
        [
            (GURU_EXAMPLES, examples_document, "GET", "/x", "read the example"),
            (GURU_PETS, PETS_DOCUMENT, "GET", "/pets", "list the pets"),
        ],
        [
            (BIG_EXAMPLES, examples_document, "GET", "/x", "read the example"),
            (BIG_PETS, PETS_DOCUMENT, "GET", "/pets", "list the pets"),
        ],
    )


@pytest.fixture(scope="module")
def guru_stop_run(hand_stage_2a, hand_corpus):
    """The W-GURU examples document, with the clean W-BIG pets document after it."""
    return hand_stage_2a.run(hand_corpus, [BIG_PETS, GURU_EXAMPLES])


@pytest.fixture(scope="module")
def big_stop_run(hand_stage_2a, hand_corpus):
    """The clean W-GURU pets document, then the W-BIG examples document."""
    return hand_stage_2a.run(hand_corpus, [GURU_PETS, BIG_EXAMPLES])


def named_serialisations(stop, operation):
    """The serialisations a stop names as ratio defects of the operation, each with its policy, pass and ratio."""
    return sorted({found for found in re.findall(re.escape(operation) + r" \S+ (\S+) pass \d+ ratio ", stop)})


def named_unquoted_ratios(stop, operation):
    """The distinct ratios a stop names for the operation's unquoted renders, as numbers."""
    found = re.findall(re.escape(operation) + r" \S+ unquoted pass \d+ ratio ([0-9.]+)", stop)
    return [float(ratio) for ratio in sorted(set(found))]


def test_w_guru_ratio_defect_stop_names_the_operation_and_unquoted_with_pass_and_ratio(guru_stop_run):
    result, _ = guru_stop_run
    assert named_serialisations(result.stop, GURU_EXAMPLES_GET) == ["unquoted"]


def test_w_guru_ratio_defect_stop_names_the_unquoted_ratio_of_0_681(guru_stop_run):
    result, _ = guru_stop_run
    assert named_unquoted_ratios(result.stop, GURU_EXAMPLES_GET) == [pytest.approx(0.681, abs=0.01)]


def test_w_guru_ratio_defect_stop_keeps_the_operations_rows(guru_stop_run, hand_stage_2a):
    result, _ = guru_stop_run
    assert sorted((row.document, row.policy, row.serialisation) for row in result.operation_rows) == [
        (GURU_EXAMPLES, policy, serialisation) for policy, serialisation in hand_stage_2a.grid
    ]


def test_w_guru_ratio_defect_stop_writes_every_stage_2a_table(guru_stop_run, hand_stage_2a):
    result, _ = guru_stop_run
    assert sorted(result.tables) == hand_stage_2a.tables


def test_w_guru_ratio_defect_stop_measures_no_w_big_operation(guru_stop_run, hand_stage_2a):
    _, steps = guru_stop_run
    assert hand_stage_2a.w_big_steps(steps) == []


def test_w_big_ratio_defect_stop_names_the_operation_and_unquoted_with_pass_and_ratio(big_stop_run):
    result, _ = big_stop_run
    assert named_serialisations(result.stop, BIG_EXAMPLES_GET) == ["unquoted"]


def test_w_big_ratio_defect_stop_keeps_every_w_guru_row(big_stop_run, hand_stage_2a):
    result, _ = big_stop_run
    assert sorted((row.document, row.policy, row.serialisation) for row in result.operation_rows) == [
        (GURU_PETS, policy, serialisation) for policy, serialisation in hand_stage_2a.grid
    ]


QUERY_FILES = ("queries.jsonl", "query_meta.jsonl", "gold_equiv.jsonl")


def read_json_rows(path):
    """The rows of one JSON Lines corpus file."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def merge_sample_entries(root, corpus_root, documents):
    """Append to root's w-guru/sample.json the built corpus's entries for `documents`, each in the same one of the two
    document lists ("docs" or "expansion_2026_11_11"."docs") it sits in there, after the hand entries."""
    hand_path = root / "w-guru" / "sample.json"
    hand = json.loads(hand_path.read_text(encoding="utf-8"))
    real = json.loads((corpus_root / "w-guru" / "sample.json").read_text(encoding="utf-8"))
    hand["docs"].extend(item for item in real["docs"] if item["doc"] in documents)
    hand["expansion_2026_11_11"]["docs"].extend(
        item for item in real["expansion_2026_11_11"]["docs"] if item["doc"] in documents
    )
    hand_path.write_text(json.dumps(hand), encoding="utf-8")


def build_preflight_corpus(hand_root, corpus_root, phase_0, tmp_path_factory, write_rows):
    """The hand corpus at hand_root with phase 0's W-GURU documents, query rows and sample entries copied in, unchanged,
    from the built corpus: the rows of each query file whose id is a phase 0 task's, after the hand rows, each document a
    phase 0 task or one of those query rows names, and each such document's sample.json entry with its quartile, after
    the hand entries (load_queries refuses a W-GURU query whose document sample.json gives no quartile)."""
    root = tmp_path_factory.mktemp("ratio-preflight-corpus")
    shutil.copytree(hand_root, root, dirs_exist_ok=True)
    tasks = phase_0.read_tasks()
    task_ids = {task.id for task in tasks}
    named = {task.doc for task in tasks}
    for name in QUERY_FILES:
        hand_rows = read_json_rows(root / "w-guru" / name)
        real_rows = [row for row in read_json_rows(corpus_root / "w-guru" / name) if row["id"] in task_ids]
        write_rows(root / "w-guru" / name, [*hand_rows, *real_rows])
        if name == "queries.jsonl":
            named |= {row["doc"] for row in real_rows}
    for document in sorted(named):
        target = root / "w-guru" / document
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(corpus_root / "w-guru" / document, target)
    merge_sample_entries(root, corpus_root, named)
    return root


@pytest.fixture(scope="module")
def preflight_corpus(hand_corpus, corpus_root, phase_0, tmp_path_factory, hand_stage_2a):
    """The hand corpus with phase 0's W-GURU documents, query rows and sample entries copied in."""
    return build_preflight_corpus(hand_corpus, corpus_root, phase_0, tmp_path_factory, hand_stage_2a.write_rows)


def run_preflight_over(corpus, root, documents):
    """The preflight over the committed plan with stage 2a restricted to the W-GURU documents given of `corpus`, its
    records in root / "preflight" and its ceiling record at root / "ceiling.json"."""
    directory = root / "preflight"
    directory.mkdir()
    reported = []
    run_preflight(
        COMMITTED_PLAN,
        directory,
        root / "ceiling.json",
        corpus=corpus,
        documents=documents,
        report=reported.append,
    )


def run_examples_preflight(corpus, root):
    """The preflight over the W-GURU examples document of `corpus`."""
    run_preflight_over(corpus, root, [GURU_EXAMPLES])


def test_preflight_fails_on_a_ratio_defect_naming_the_operation_and_unquoted(preflight_corpus, tmp_path):
    named = re.escape(GURU_EXAMPLES_GET) + r" \S+ unquoted pass \d+ ratio "
    with pytest.raises(PreflightFailed, match=named):
        run_examples_preflight(preflight_corpus, tmp_path)


@pytest.fixture
def failed_preflight_records(preflight_corpus, tmp_path, list_record_files):
    """The records the preflight wrote in its directory when it failed on the examples document."""
    with pytest.raises(PreflightFailed):
        run_examples_preflight(preflight_corpus, tmp_path)
    return [read_gate_record(PreflightRecord, path) for path in list_record_files(tmp_path / "preflight")]


def test_preflight_failed_on_a_ratio_defect_records_that_it_did_not_pass(failed_preflight_records):
    assert [record.has_passed for record in failed_preflight_records] == [False]


def build_wide_document(examples_document):
    """A document of 12 operations, over the 10 that make its query a decision query: GET /clean0 to /clean10, each
    shaped as the pets document's clean operation, and GET /x, the examples document's own operation."""
    clean = PETS_DOCUMENT["paths"]["/pets"]["get"]
    paths = {}
    for number in range(11):
        paths[f"/clean{number}"] = {"get": {**copy.deepcopy(clean), "operationId": f"listClean{number}"}}
    paths["/x"] = copy.deepcopy(examples_document["paths"]["/x"])
    return {"openapi": "3.0.3", "info": {"title": "Hand wide", "version": "1.0.0"}, "paths": paths}


@pytest.fixture(scope="module")
def wide_corpus(tmp_path_factory, examples_document, hand_stage_2a):
    """The hand corpus whose W-GURU workload holds the pets document and the wide document, the query on the wide
    document naming GET /clean0 as gold, and whose W-BIG workload holds the pets document."""
    return hand_stage_2a.build_corpus(
        tmp_path_factory.mktemp("ratio-wide-corpus"),
        [
            (GURU_PETS, PETS_DOCUMENT, "GET", "/pets", "list the pets"),
            (GURU_WIDE, build_wide_document(examples_document), "GET", "/clean0", "read the first clean report"),
        ],
        [(BIG_PETS, PETS_DOCUMENT, "GET", "/pets", "list the pets")],
    )


@pytest.fixture(scope="module")
def list_cost_stop_run(hand_stage_2a, wide_corpus):
    """Stage 2a over the clean W-GURU pets document, then the wide document."""
    return hand_stage_2a.run(wide_corpus, [GURU_PETS, GURU_WIDE])


@pytest.fixture(scope="module")
def wide_preflight_corpus(wide_corpus, corpus_root, phase_0, tmp_path_factory, hand_stage_2a):
    """The wide corpus with phase 0's W-GURU documents, query rows and sample entries copied in."""
    return build_preflight_corpus(wide_corpus, corpus_root, phase_0, tmp_path_factory, hand_stage_2a.write_rows)


def test_stage_2a_stops_on_a_ratio_defect_of_a_list_cost_render_naming_the_operation_and_unquoted(list_cost_stop_run):
    result, _ = list_cost_stop_run
    assert named_serialisations(result.stop, WIDE_DEFECT_OPERATION) == ["unquoted"]


def test_stage_2a_list_cost_ratio_defect_stop_names_the_unquoted_ratio_of_0_681(list_cost_stop_run):
    result, _ = list_cost_stop_run
    assert named_unquoted_ratios(result.stop, WIDE_DEFECT_OPERATION) == [pytest.approx(0.681, abs=0.01)]


def test_stage_2a_list_cost_ratio_defect_stop_keeps_the_rows_measured_before_it(list_cost_stop_run, hand_stage_2a):
    result, _ = list_cost_stop_run
    assert sorted(
        (row.document, row.policy, row.serialisation) for row in result.operation_rows if row.document == GURU_PETS
    ) == [(GURU_PETS, policy, serialisation) for policy, serialisation in hand_stage_2a.grid]


def test_stage_2a_list_cost_ratio_defect_stop_writes_every_stage_2a_table(list_cost_stop_run, hand_stage_2a):
    result, _ = list_cost_stop_run
    assert sorted(result.tables) == hand_stage_2a.tables


def test_preflight_fails_on_a_ratio_defect_of_a_list_cost_render_naming_the_operation_and_unquoted(
    wide_preflight_corpus, tmp_path
):
    named = re.escape(WIDE_DEFECT_OPERATION) + r" \S+ unquoted pass \d+ ratio "
    with pytest.raises(PreflightFailed, match=named):
        run_preflight_over(wide_preflight_corpus, tmp_path, [GURU_WIDE])


def test_stage_2b_render_under_its_ratio_bound_stops_with_a_harness_bug_naming_it(hand_corpus):
    task = RequestTask("guru-0001", GURU_EXAMPLES, GURU_EXAMPLES_GET, "llm", 0, 935)
    named = re.escape(f"{GURU_EXAMPLES_GET} inline-stub unquoted pass ") + r"\d+ ratio "
    with pytest.raises(HarnessBugError, match=named):
        render_task_texts(hand_corpus, [task], [UNQUOTED_CELL])


def test_stage_2b_renders_within_their_bounds_give_each_cells_text(hand_corpus):
    task = RequestTask("guru-0002", GURU_PETS, GURU_PETS_GET, "llm", 0, 700)
    texts = render_task_texts(hand_corpus, [task], [UNQUOTED_CELL])
    assert {key: sorted(cells) for key, cells in texts.items()} == {(GURU_PETS, GURU_PETS_GET): [UNQUOTED_CELL]}


def build_written_row(kind):
    """The one row stage 2b had written for the examples task before the stop, as stage 2b writes it."""
    return MeasuredRow(
        task="guru-0001",
        kind=kind,
        cell=ANCHOR_CELL.label,
        is_repeat=False,
        model=DEEPSEEK,
        served_model=DEEPSEEK,
        provider=REPLY_PROVIDER[DEEPSEEK],
        call=f"{DEEPSEEK} guru-0001",
        shared_with=(),
        content="not json",
        finish_reason="stop",
        usage=None,
        from_cache=False,
        sent_at=None,
        duration_seconds=None,
        attempts=1,
    )


@pytest.fixture
def run_after_the_bridge(
    tmp_path, hand_corpus, openrouter_stub, refuse_off_loopback, monkeypatch, read_row_kinds, read_head
):
    """A rehearsal bound for the stub, resumed over a scratch directory that holds the state of a run begun at this
    checkout's HEAD with the preflight, stage 2a, the dry run and the bridge check finished, and one row in stage 2b's
    rows file; its plan cut to one request task on the examples document with the unquoted cell among its cells, and
    its corpus the hand corpus. KEYS at a file that does not exist, Hugging Face offline."""
    monkeypatch.setattr("p2_assembly.recorded_run.KEYS", tmp_path / "no-keys" / "keys.env")
    for name in HUB_OFFLINE:
        monkeypatch.setenv(name, "1")
    directory = tmp_path / "scratch"
    directory.mkdir()
    state = State(commit=read_head(), balance_before=BALANCE, finished=FINISHED_THROUGH_THE_BRIDGE, is_rehearsal=True)
    (directory / STATE).write_text(state.model_dump_json(), encoding="utf-8")
    written = [build_written_row(read_row_kinds.request)]
    (directory / ROWS).write_text("".join(f"{row.model_dump_json()}\n" for row in written), encoding="utf-8")
    options = Options(
        directory=directory,
        base_url=openrouter_stub.base_url,
        documents=(SMALL_W_GURU,),
        is_stopping_after_2a=False,
    )
    run, _ = start(options, [].append)
    task = RequestTask("guru-0001", GURU_EXAMPLES, GURU_EXAMPLES_GET, "llm", 0, 935)
    cells = list(dict.fromkeys([*run.plan.cells, UNQUOTED_CELL]))
    run.plan = replace(run.plan, request_tasks=[task], factual_tasks=[], cells=cells)
    run.corpus = hand_corpus
    return SimpleNamespace(run=run, directory=directory, written=written)


@pytest.fixture
def stage_2b_defect_stop(run_after_the_bridge):
    """What the run's stages end in when stage 2b's renders meet the examples document's unquoted defect: the Stopped
    they raise (None when they end without one), and the run's directory and the row written before."""
    arranged = run_after_the_bridge
    stop = None
    try:
        arranged.run.run_stages()
    except Stopped as stopped:
        stop = stopped
    return SimpleNamespace(stop=stop, directory=arranged.directory, written=arranged.written)


def test_recorded_run_stops_when_a_stage_2b_render_is_under_its_ratio_bound_naming_stage_2b(stage_2b_defect_stop):
    assert getattr(stage_2b_defect_stop.stop, "stage", None) in STAGE_2B_NAMES


def test_recorded_run_stage_2b_stop_names_the_operation_unquoted_pass_and_ratio(stage_2b_defect_stop):
    reason = getattr(stage_2b_defect_stop.stop, "reason", "")
    assert re.search(NAMED_UNQUOTED_DEFECT, reason) is not None


def test_recorded_run_stage_2b_stop_keeps_the_rows_written_before_it(stage_2b_defect_stop):
    assert read_rows(stage_2b_defect_stop.directory) == stage_2b_defect_stop.written


@pytest.mark.parametrize("stage", ["dry run", "bridge check", "stage 2b"])
def test_inventory_read_over_a_render_under_its_ratio_bound_stops_the_stage_that_is_running(
    stage, run_after_the_bridge
):
    with pytest.raises(Stopped) as stop:
        run_after_the_bridge.run.read_inventory(stage)
    assert stop.value.stage == stage
