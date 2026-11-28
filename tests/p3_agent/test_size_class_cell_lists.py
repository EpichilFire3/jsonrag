"""The lists the agent cells build under their specification's size-class pair, and get_operation's render of an operation
over 4k (.epf3/spec/p3-agent-card.md, Addendum 1 Behaviour 60 and 61, requirement 4; ticket #106 criteria 4 and 7).

Every list built after stage 3a (implicit, hybrid, retriever-tool) uses the pair chosen for its specification's size
class: implicit and hybrid inject the list for the task's query, retriever-tool returns it for the model's. The list a
cell takes is size_class_list(graph, choices, rank) (ledger, Bundle round 2). get_operation still returns an operation
over 4k before any expansion unexpanded, whatever list pair its class reads.

Two hand documents are built through the real OpenAPI adapter and indexed by the real OperationIndex over the hash
embedder. The small one holds 5 operations; the large one holds 101, one over the 100-operation bound. Both hold the same
four ranked results, each with its own marker word at the start of its description, so a marker in the prompt or the
tool answer shows that result rendered and its absence shows a stub (a stub is method, path and summary). Each long text
is words of "hello", one o200k_base token each (tests/p2_assembly/test_budgeted_renders.py):

- big1 to big3: 1,400 words each, a render of 1,400 tokens and a little more.
- mid: 600 words, a render under an 800 share (8,000 / 10) and over a 400 share (4,000 / 10).

Ranked big1, big2, big3, mid, the four pairs give four different lists:

- 4k rank-greedy: big1 and big2 rendered; big3 does not fit what is left, so it and mid are stubs.
- 8k rank-greedy: all four rendered.
- 4k equal split: all four over their 400 share, all stubs.
- 8k equal split: big1 to big3 over their 800 share, stubs; mid rendered.

The small class is chosen 4k rank-greedy and the large class 8k equal split, the large class's pair listed first, so a
fixed pair, the first choice, swapped classes, the right rule at the wrong budget or the right budget under the wrong
rule each gives a list that shows.

annualReport (small document only) holds 4,500 words in its own description and references Report, small: over 4k
before any expansion. The rank callable returns ids as lists.build_list takes them, <document>#<pointer> (ledger ruling
R20); get_operation takes the operation's JSON Pointer (agent_fixtures.py).

The minified cell's list is size_class_list(..., serialisation="minified") (ledger Round 4, ruling SPEC 1; requirement
27: every rendered operation the model sees is minified). A minified render is P2's: its method and path on the first
line, then the operation object as JSON on one line (tests/p2_assembly/test_operation_render.py); the unquoted default
is not JSON and the other serialisations span lines.

An operation sent unexpanded and flagged is flagged in its row, never by a mark in the text sent (ledger Round 4,
ruling SPEC 2): AgentRow.flagged names it, whether it came in a list or from get_operation. Ranked annualReport then
big1 under 8k rank-greedy, annualReport (about 4,500 tokens unexpanded) fits the 8,000 alone and is sent unexpanded and
flagged, and big1 (about 1,400) fits what is left, rendered and not flagged. A flagged id is matched by its pointer
ending, so the row may name it in the list's form or in get_operation's (ledger ruling R23).
"""

import copy
import json
from types import SimpleNamespace

import pytest
from agent_fixtures import CARD, DEEPSEEK, PLAN, QUERY, TASK, ScriptedModel, prompt_text, tool_contents

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.pinned import ToolCall
from p1_retrieval.indexes import Embeddings
from p3_agent.agent_task import run_agent_task, size_class_list
from p3_agent.cells import CELLS
from p3_agent.stage_3a import Choice
from p3_agent.tools import OperationIndex, answer_call

SMALL_NAME = "kennel-lists-small.json"
SMALL_SHA = "6a7b8c9d0e1f2a3b6a7b8c9d0e1f2a3b6a7b8c9d0e1f2a3b6a7b8c9d0e1f2a3b"
LARGE_NAME = "kennel-lists-large.json"
LARGE_SHA = "7b8c9d0e1f2a3b4c7b8c9d0e1f2a3b4c7b8c9d0e1f2a3b4c7b8c9d0e1f2a3b4c"
LARGE_FILLERS = 97
MODEL_QUERY = "kennels near the river"

# (path, marker word, words of "hello") of each ranked result, in rank order.
RANKED = [
    ("/big1", "Alderwood", 1400),
    ("/big2", "Birchmont", 1400),
    ("/big3", "Cedarvale", 1400),
    ("/mid", "Dunmore", 600),
]
MARKERS = [marker for _, marker, _ in RANKED]

REPORT_POINTER = "/paths/~1reports/get"
REPORT_WORD = "Dogs placed this year"


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


HELLO_4500 = hello(4500)


def ranked_paths():
    """The four ranked results as path items: one GET each, its marker word opening its description."""
    return {
        path: {
            "get": {
                "operationId": f"list{marker}",
                "summary": f"Kennel group at {path[1:]}",
                "description": f"{marker} {hello(words)}",
                "responses": {"200": {"description": "ok"}},
            }
        }
        for path, marker, words in RANKED
    }


SMALL_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Lists Small", "version": "1.0.0"},
    "paths": {
        **ranked_paths(),
        "/reports": {
            "get": {
                "operationId": "annualReport",
                "summary": "Read the annual report",
                "description": HELLO_4500,
                "responses": {
                    "200": {
                        "description": "The report",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Report"}}},
                    }
                },
            }
        },
    },
    "components": {
        "schemas": {
            "Report": {
                "type": "object",
                "properties": {"total": {"type": "integer", "description": REPORT_WORD}},
            }
        }
    },
}

LARGE_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Lists Large", "version": "1.0.0"},
    "paths": {
        **ranked_paths(),
        **{
            f"/filler{number:03d}": {
                "get": {
                    "operationId": f"listFiller{number:03d}",
                    "summary": f"Filler entry {number:03d}",
                    "responses": {"200": {"description": "ok"}},
                }
            }
            for number in range(1, LARGE_FILLERS + 1)
        },
    },
}

# The large class's pair first, and the two pairs distinct in budget and rule.
CHOICES = (
    Choice(size_class="large", budget=8_000, rule="equal-split", is_fallback=False),
    Choice(size_class="small", budget=4_000, rule="rank-greedy", is_fallback=False),
)

# (marker of big1, big2, big3, mid in the list) under each class's pair.
SMALL_LIST = (True, True, False, False)
LARGE_LIST = (False, False, False, True)


def build_spec(document, name, sha, cache_root, embedder):
    """A specification as the cells read it: its unit graph, its OperationIndex, and a rank callable giving the four
    ranked results for any query."""
    graph = OpenApiAdapter().build(copy.deepcopy(document), name, sha)
    index = OperationIndex(graph, Embeddings(embedder, FileEmbeddingCache(cache_root)))
    ranking = [f"{name}#/paths/{path.replace('/', '~1')}/get" for path, _, _ in RANKED]

    def rank(query):
        return ranking

    return SimpleNamespace(graph=graph, index=index, rank=rank)


@pytest.fixture(scope="module")
def specs(tmp_path_factory, make_hash_embedder):
    """The small and the large specification, by size class."""
    return {
        "small": build_spec(
            SMALL_DOCUMENT, SMALL_NAME, SMALL_SHA, tmp_path_factory.mktemp("cache"), make_hash_embedder()
        ),
        "large": build_spec(
            LARGE_DOCUMENT, LARGE_NAME, LARGE_SHA, tmp_path_factory.mktemp("cache"), make_hash_embedder()
        ),
    }


BIG1_POINTER = "/paths/~1big1/get"

# The small class chosen 8k rank-greedy: annualReport, over 4k before any expansion, fits the list budget alone.
SMALL_8K_RANK_GREEDY = (
    CHOICES[0],
    Choice(size_class="small", budget=8_000, rule="rank-greedy", is_fallback=False),
)


def report_first(query):
    """annualReport then big1, in the form lists.build_list takes (ledger ruling R20)."""
    return [f"{SMALL_NAME}#{REPORT_POINTER}", f"{SMALL_NAME}#{BIG1_POINTER}"]


def is_minified(text):
    """Whether a render is P2's minified text: method and path, then the operation object as JSON on one line."""
    _, _, body = text.partition("\n")
    try:
        operation = json.loads(body)
    except json.JSONDecodeError:
        return False
    return "\n" not in body and isinstance(operation, dict)


def names_report(flagged):
    """For each flagged id, whether it names annualReport (ledger ruling R23)."""
    return tuple(flag.endswith(REPORT_POINTER) for flag in flagged)


def run_cell(model, cell, spec, choices):
    """The kennel task run by model in cell over spec, its list built under the pair choices give spec's class."""
    build_list = size_class_list(spec.graph, choices, spec.rank)
    return run_agent_task(model, DEEPSEEK, cell, TASK, QUERY, index=spec.index, card=CARD, build_list=build_list)


def shown(text):
    """Whether each ranked result's marker is in the text: rendered (True) or a stub (False), in rank order."""
    return tuple(marker in text for marker in MARKERS)


@pytest.mark.parametrize(
    ("cell", "spec_class", "expected"),
    [
        pytest.param("implicit", "small", SMALL_LIST, id="implicit-small-4k-rank-greedy"),
        pytest.param("implicit", "large", LARGE_LIST, id="implicit-large-8k-equal-split"),
        pytest.param("hybrid", "small", SMALL_LIST, id="hybrid-small-4k-rank-greedy"),
        pytest.param("hybrid", "large", LARGE_LIST, id="hybrid-large-8k-equal-split"),
    ],
)
def test_injected_list_is_built_under_its_specifications_size_class_pair(cell, spec_class, expected, specs):
    model = ScriptedModel(PLAN)
    run_cell(model, cell, specs[spec_class], CHOICES)
    assert shown(prompt_text(model.received[0].messages)) == expected


@pytest.mark.parametrize(
    ("spec_class", "expected"),
    [
        pytest.param("small", SMALL_LIST, id="small-4k-rank-greedy"),
        pytest.param("large", LARGE_LIST, id="large-8k-equal-split"),
    ],
)
def test_retriever_tool_returns_the_list_built_under_its_specifications_size_class_pair(spec_class, expected, specs):
    retriever = CELLS["retriever-tool"].tools[0]
    model = ScriptedModel([(retriever, json.dumps({"query": MODEL_QUERY}))], PLAN)
    run_cell(model, "retriever-tool", specs[spec_class], CHOICES)
    [answer] = tool_contents(model.received[1].messages, "call-1")
    assert shown(answer) == expected


@pytest.mark.parametrize(
    "small_pair",
    [
        pytest.param(
            Choice(size_class="small", budget=4_000, rule="rank-greedy", is_fallback=False),
            id="4k-rank-greedy-over-the-list-budget",
        ),
        pytest.param(
            Choice(size_class="small", budget=8_000, rule="equal-split", is_fallback=False),
            id="8k-equal-split-over-the-share",
        ),
    ],
)
def test_get_operation_returns_an_operation_over_4k_unexpanded_whatever_its_class_list_pair(small_pair, specs):
    # Under either pair the operation would be a stub in a list; get_operation still sends its own 4,500 words whole,
    # Report not inlined.
    small = specs["small"]
    build_list = size_class_list(small.graph, (CHOICES[0], small_pair), small.rank)
    call = ToolCall(id="call-1", name="get_operation", arguments=json.dumps({"id": REPORT_POINTER}))
    text, is_error = answer_call(call, CELLS["explicit"].tools, small.index, build_list)
    assert (is_error, HELLO_4500 in text, REPORT_WORD in text) == (False, True, False)


def rendered_texts(entries):
    """The render text of each entry that is not a stub, in rank order."""
    return [entry.render.text for entry in entries if entry.render is not None]


@pytest.mark.parametrize(
    ("spec_class", "expected"),
    [
        pytest.param("small", SMALL_LIST, id="small-4k-rank-greedy"),
        pytest.param("large", LARGE_LIST, id="large-8k-equal-split"),
    ],
)
def test_minified_list_is_built_in_minified_under_its_specifications_size_class_pair(spec_class, expected, specs):
    # The pair shows in which results are rendered; every render is minified, and each is in the text sent.
    spec = specs[spec_class]
    minified_list = size_class_list(spec.graph, CHOICES, spec.rank, serialisation="minified")
    entries = minified_list.entries(MODEL_QUERY)
    sent = minified_list(MODEL_QUERY)
    rendered = rendered_texts(entries)
    assert (
        tuple(entry.render is not None for entry in entries),
        all(is_minified(text) for text in rendered),
        all(text in sent for text in rendered),
    ) == (expected, True, True)


def test_rank_greedy_list_records_an_operation_over_4k_sent_unexpanded_as_flagged_in_its_row_with_no_mark_sent(specs):
    # annualReport is sent unexpanded and flagged in the injected list, big1 rendered and not flagged: the row names
    # annualReport alone, and the prompt holds annualReport's render as built, with no flag in the text.
    small = specs["small"]
    build_list = size_class_list(small.graph, SMALL_8K_RANK_GREEDY, report_first)
    report_render = build_list.entries(QUERY)[0].render.text
    model = ScriptedModel(PLAN)
    row = run_agent_task(model, DEEPSEEK, "implicit", TASK, QUERY, index=small.index, card=CARD, build_list=build_list)
    prompt = prompt_text(model.received[0].messages)
    assert (
        names_report(row.flagged),
        report_render in prompt,
        HELLO_4500 in prompt,
        "flag" in prompt.lower(),
    ) == ((True,), True, True, False)


def test_get_operation_records_an_operation_over_4k_as_flagged_in_its_row_with_no_mark_sent(specs):
    # Two get_operation calls: annualReport, sent unexpanded and flagged, and big1, under 4k and not flagged. The row
    # names annualReport alone; its answer is the 4,500 words whole, with no flag in the text.
    small = specs["small"]
    build_list = size_class_list(small.graph, CHOICES, small.rank)
    calls = [
        ("get_operation", json.dumps({"id": REPORT_POINTER})),
        ("get_operation", json.dumps({"id": BIG1_POINTER})),
    ]
    model = ScriptedModel(calls, PLAN)
    row = run_agent_task(model, DEEPSEEK, "explicit", TASK, QUERY, index=small.index, card=CARD, build_list=build_list)
    [answer] = tool_contents(model.received[1].messages, "call-1")
    assert (names_report(row.flagged), HELLO_4500 in answer, "flag" in answer.lower()) == ((True,), True, False)
