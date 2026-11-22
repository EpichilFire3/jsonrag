"""A ratio defect stops the run before stage 2b, and a stage 2b render's stops its stage (.spec/p2-assembly-card.md,
Addendum 9 Behaviour 80 and Failure 86; ticket #81 criteria 2 and 4).

Every text written in a serialisation has its ratio of tokens to minified's checked against r, 0.75 for unquoted and
0.95 for the others. A ratio below r is a defect: the run stops, keeps its rows, and names the operation, pass,
serialisation and ratio, as "<operation id> <policy> <serialisation> pass <n> ratio <r>". One found by the preflight or by
stage 2a stops the run before stage 2b, so it costs no spend. One found in a stage 2b render stops that stage, rows kept.

The defect is real, with no double: the examples document is document D1 of the ledger's second bundle round, whose one
operation, GET /x, holds a response example of 150 short members. Under deref-control, pointers and inline-stub its
minified render counts 935 o200k_base tokens and its unquoted render 637, a ratio of 0.681; every other serialisation
is over 0.95 of minified. It holds no reference, so every budgeted policy writes that one text too. The pets document
is clean: its operation's description is 600 words of "hello", which reads the same in every serialisation, so every
text it writes is within its bound.

The corpus is hand-written under a temporary root as tests/p2_assembly/test_stage_2a_round_trip_stop.py writes its
own, each workload holding only the files its queries need (queries.jsonl, query_meta.jsonl, gold_equiv.jsonl, and
sample.json for W-GURU), each query naming one gold operation of its document. The stage 2a runs count tokens under the
real model tokenizers, so they need the network or a populated Hugging Face cache; their clock never moves and notes the
steps the stage's limits hold, so a test can see whether W-BIG work began. The preflight runs on the committed plan with
stage 2a restricted to the W-GURU examples document (ledger ruling R12). Before any stage step it checks that phase 0's
40 prompts still count as phase 0 recorded them, which reads phase 0's tasks from the corpus it is given, so its corpus
is the hand corpus with the real W-GURU documents, query rows and sample.json entries of phase 0's tasks copied in from
the built corpus, unchanged, beside the examples document. Stage 2b's renders are those render_task_texts makes for a request task on the
examples document; the corpus directory's W-GURU workload holds it (ruling R13).
"""

import json
import re
import shutil
from pathlib import Path

import pytest

from p2_assembly.gates import read_gate_record
from p2_assembly.plan_2b import Cell, HarnessBugError
from p2_assembly.preflight import PreflightFailed, PreflightRecord, run_preflight
from p2_assembly.prompts import render_task_texts
from p2_assembly.stage_2a import run_stage_2a
from p2_assembly.stage_limits import StageLimits
from p2_assembly.tasks import RequestTask

COMMITTED_PLAN = Path(__file__).resolve().parents[2] / "experiments" / "phase_2" / "P2-assembly" / "plan_2b.json"
GURU_EXAMPLES = "guru-examples.json"
GURU_PETS = "guru-pets.json"
BIG_EXAMPLES = "big-examples.json"
BIG_PETS = "big-pets.json"
GURU_EXAMPLES_GET = "guru-examples.json#/paths/~1x/get"
BIG_EXAMPLES_GET = "big-examples.json#/paths/~1x/get"
GURU_PETS_GET = "guru-pets.json#/paths/~1pets/get"
ROW_POLICIES = ["budgeted-1k", "inline-stub", "pointers"]
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
GRID = [(policy, serialisation) for policy in ROW_POLICIES for serialisation in SIX]
TABLES = [
    "stage_2a_cells",
    "stage_2a_document_p95",
    "stage_2a_excluded",
    "stage_2a_fields",
    "stage_2a_list_cost",
    "stage_2a_reachability",
    "stage_2a_shares",
    "stage_2a_status",
]
RARE_POLL = 3600.0
UNQUOTED_CELL = Cell("inline-stub", "unquoted")

EXAMPLES_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "t", "version": "1"},
    "paths": {
        "/x": {
            "get": {
                "operationId": "getX",
                "responses": {
                    "200": {
                        "description": "ok",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "example": {f"k{index}": f"v{index}" for index in range(150)},
                                }
                            }
                        },
                    }
                },
            }
        }
    },
}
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


def write_rows(path, rows):
    """One JSON Lines corpus file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def write_workload(root, workload, prefix, examples_name, pets_name):
    """A workload of the two documents, with one query per document naming its one operation as gold."""
    directory = root / workload
    directory.mkdir(parents=True, exist_ok=True)
    (directory / examples_name).write_text(json.dumps(EXAMPLES_DOCUMENT) + "\n", encoding="utf-8")
    (directory / pets_name).write_text(json.dumps(PETS_DOCUMENT) + "\n", encoding="utf-8")
    queries = [
        (f"{prefix}-0001", examples_name, "read the example", ["GET", "/x"]),
        (f"{prefix}-0002", pets_name, "list the pets", ["GET", "/pets"]),
    ]
    write_rows(
        directory / "queries.jsonl",
        [
            {
                "id": query_id,
                "workload": workload,
                "doc": document,
                "style": "llm",
                "query": text,
                "gold_ops": [gold],
                "gold_pointer": None,
            }
            for query_id, document, text, gold in queries
        ],
    )
    write_rows(
        directory / "query_meta.jsonl",
        [{"id": query_id, "kind": "llm", "persona": "developer", "author": None} for query_id, *_ in queries],
    )
    write_rows(directory / "gold_equiv.jsonl", [{"id": query_id, "equiv": [[]]} for query_id, *_ in queries])


@pytest.fixture(scope="module")
def hand_corpus(tmp_path_factory):
    """The hand-written corpus root: W-GURU and W-BIG, each with an examples and a pets document."""
    root = tmp_path_factory.mktemp("ratio-corpus")
    write_workload(root, "w-guru", "guru", GURU_EXAMPLES, GURU_PETS)
    write_workload(root, "w-big", "big", BIG_EXAMPLES, BIG_PETS)
    sample = {
        "docs": [{"doc": GURU_EXAMPLES, "quartile": 1}, {"doc": GURU_PETS, "quartile": 1}],
        "expansion_2026_11_11": {"docs": []},
    }
    (root / "w-guru" / "sample.json").write_text(json.dumps(sample), encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def run_hand_documents(hand_corpus, late_after_w_big_clock):
    """Run stage 2a over the hand documents given, with no plan and a clock that never moves; the result and the steps
    its limits held, in the order first seen."""

    def run(documents):
        clock = late_after_w_big_clock(0.0)
        limits = StageLimits(budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=clock, poll_seconds=RARE_POLL)
        clock.limits = limits
        reported = []
        result = run_stage_2a(documents=documents, limits=limits, report=reported.append, root=hand_corpus)
        return result, clock.steps

    return run


@pytest.fixture(scope="module")
def guru_stop_run(run_hand_documents):
    """The W-GURU examples document, with the clean W-BIG pets document after it."""
    return run_hand_documents([BIG_PETS, GURU_EXAMPLES])


@pytest.fixture(scope="module")
def big_stop_run(run_hand_documents):
    """The clean W-GURU pets document, then the W-BIG examples document."""
    return run_hand_documents([GURU_PETS, BIG_EXAMPLES])


def w_big_steps(steps):
    """The steps of W-BIG work among those held."""
    return [step for step in steps if step.startswith("2a w-big/")]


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


def test_w_guru_ratio_defect_stop_keeps_the_operations_rows(guru_stop_run):
    result, _ = guru_stop_run
    assert sorted((row.document, row.policy, row.serialisation) for row in result.operation_rows) == [
        (GURU_EXAMPLES, policy, serialisation) for policy, serialisation in GRID
    ]


def test_w_guru_ratio_defect_stop_writes_every_stage_2a_table(guru_stop_run):
    result, _ = guru_stop_run
    assert sorted(result.tables) == TABLES


def test_w_guru_ratio_defect_stop_measures_no_w_big_operation(guru_stop_run):
    _, steps = guru_stop_run
    assert w_big_steps(steps) == []


def test_w_big_ratio_defect_stop_names_the_operation_and_unquoted_with_pass_and_ratio(big_stop_run):
    result, _ = big_stop_run
    assert named_serialisations(result.stop, BIG_EXAMPLES_GET) == ["unquoted"]


def test_w_big_ratio_defect_stop_keeps_every_w_guru_row(big_stop_run):
    result, _ = big_stop_run
    assert sorted((row.document, row.policy, row.serialisation) for row in result.operation_rows) == [
        (GURU_PETS, policy, serialisation) for policy, serialisation in GRID
    ]


QUERY_FILES = ("queries.jsonl", "query_meta.jsonl", "gold_equiv.jsonl")


def read_rows(path):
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


@pytest.fixture(scope="module")
def preflight_corpus(hand_corpus, corpus_root, phase_0, tmp_path_factory):
    """The hand corpus with phase 0's W-GURU documents, query rows and sample entries copied in, unchanged, from the
    built corpus: the rows of each query file whose id is a phase 0 task's, after the hand rows, each document a phase 0
    task or one of those query rows names, and each such document's sample.json entry with its quartile, after the hand
    entries (load_queries refuses a W-GURU query whose document sample.json gives no quartile)."""
    root = tmp_path_factory.mktemp("ratio-preflight-corpus")
    shutil.copytree(hand_corpus, root, dirs_exist_ok=True)
    tasks = phase_0.read_tasks()
    task_ids = {task.id for task in tasks}
    named = {task.doc for task in tasks}
    for name in QUERY_FILES:
        hand_rows = read_rows(root / "w-guru" / name)
        real_rows = [row for row in read_rows(corpus_root / "w-guru" / name) if row["id"] in task_ids]
        write_rows(root / "w-guru" / name, [*hand_rows, *real_rows])
        if name == "queries.jsonl":
            named |= {row["doc"] for row in real_rows}
    for document in sorted(named):
        target = root / "w-guru" / document
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(corpus_root / "w-guru" / document, target)
    merge_sample_entries(root, corpus_root, named)
    return root


def run_examples_preflight(corpus, root):
    """The preflight over the committed plan with stage 2a restricted to the W-GURU examples document of `corpus`, its
    records in root / "preflight" and its ceiling record at root / "ceiling.json"."""
    directory = root / "preflight"
    directory.mkdir()
    reported = []
    run_preflight(
        COMMITTED_PLAN,
        directory,
        root / "ceiling.json",
        corpus=corpus,
        documents=[GURU_EXAMPLES],
        report=reported.append,
    )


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


def test_stage_2b_render_under_its_ratio_bound_stops_with_a_harness_bug_naming_it(hand_corpus):
    task = RequestTask("guru-0001", GURU_EXAMPLES, GURU_EXAMPLES_GET, "llm", 0, 935)
    named = re.escape(f"{GURU_EXAMPLES_GET} inline-stub unquoted pass ") + r"\d+ ratio "
    with pytest.raises(HarnessBugError, match=named):
        render_task_texts(hand_corpus, [task], [UNQUOTED_CELL])


def test_stage_2b_renders_within_their_bounds_give_each_cells_text(hand_corpus):
    task = RequestTask("guru-0002", GURU_PETS, GURU_PETS_GET, "llm", 0, 700)
    texts = render_task_texts(hand_corpus, [task], [UNQUOTED_CELL])
    assert {key: sorted(cells) for key, cells in texts.items()} == {(GURU_PETS, GURU_PETS_GET): [UNQUOTED_CELL]}
