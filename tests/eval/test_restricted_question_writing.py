"""Writing questions over restricted documents (question_writing.write_restricted) with a stub client.

Restricted data (FHIR, W-REST, W-PM) goes to DeepSeek V4.1 Flash on its pinned provider alone: any other model, or a
source that is not restricted, is refused before the client is called (AC10, Behaviour 16, Failure 39). With fixture
documents and a stub client, the written questions reach 27 confirmed per kind once their gold scripts run, absent or
null included for FHIR (AC6, Behaviour 21, Addendum 1 Behaviour 1); the real counts come at the attended run (Addendum 1
Behaviour 2). No paid call and no network request is made (AC11).

The stub stands in for the client agent_run.connect builds; no test calls connect or reads a key. The fixture document is
a small hand-written bundle written under the test's temporary directory. The model is named by its OpenRouter id as the
earlier agent tests name it, never by the module constant, so the test observes which model is accepted.
"""

import json
from collections import Counter

import pytest
import tiktoken

from jsonrag_eval.clients import ChatMessage
from jsonrag_eval.pinned import Completion
from jsonrag_eval.question_gold import Recipe
from jsonrag_eval.question_sets import Candidate, build_questions, reader_under, shortfalls
from jsonrag_eval.question_writing import brief, write_restricted

DEEPSEEK_FLASH = "deepseek/deepseek-v4.1-flash"
FIVE_KINDS = ("find_unit", "deep_fact", "count_list", "join", "absent_null")
ENTRIES = 27
DOCUMENT = {
    "resourceType": "Bundle",
    "id": "fixture-bundle",
    "meta": {"lastUpdated": None},
    "entry": [
        {"resource": {"resourceType": "Observation", "id": f"obs-{i:02d}", "status": "final", "code": f"code-{i:02d}"}}
        for i in range(ENTRIES)
    ],
}
TEXT = json.dumps(DOCUMENT)
NAME = "fhir/fixture.json"
RESTRICTED = [
    pytest.param("fhir", "fhir", id="fhir"),
    pytest.param("w-rest", "openapi-small", id="w-rest"),
    pytest.param("w-pm", "postman", id="w-pm"),
]


class StubClient:
    """A stand-in for the pinned DeepSeek client: every call gets the same reply, and the messages are kept."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def call(self, messages, tag="", tools=()):
        self.calls.append(list(messages))
        return Completion(content=self.reply, model=None, provider=None)


@pytest.fixture
def guarded(monkeypatch, refuse_connections):
    """Every IPv4 and IPv6 connection refused for the test; returns the refused addresses. The o200k_base encoding is
    loaded first, so a tokenizer file read from tiktoken's cache is not taken for a request the code made."""
    tiktoken.get_encoding("o200k_base")
    return refuse_connections(monkeypatch)


def draft(kind, i):
    """One draft line's object of the kind: a recipe the gold scripts confirm on DOCUMENT, never an answer."""
    entry = f"$.entry[{i}].resource"
    recipes = {
        "find_unit": {"op": "unit", "paths": [entry]},
        "deep_fact": {"op": "value", "paths": [f"{entry}.code"]},
        "count_list": {"op": "count", "paths": ["$.entry[*].resource.id"]},
        "join": {"op": "value", "paths": [f"{entry}.id", f"{entry}.code"]},
        "absent_null": (
            {"op": "absent", "paths": [], "key": "deceasedDateTime"}
            if i % 2 == 0
            else {"op": "null", "paths": [], "key": "lastUpdated"}
        ),
    }
    return {"text": f"Question {i} of kind {kind} over the fixture bundle?", **recipes[kind]}


def reply(kind, count):
    return "\n".join(json.dumps(draft(kind, i)) for i in range(count))


def write_document(root, name):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TEXT, encoding="utf-8")
    return name


def write_every_kind(fmt, source, name):
    """The candidates and the unreadable counts of one stub call per kind, each kind asked for ENTRIES questions."""
    results = [
        write_restricted(StubClient(reply(kind, ENTRIES)), DEEPSEEK_FLASH, fmt, source, kind, name, TEXT, ENTRIES)
        for kind in FIVE_KINDS
    ]
    candidates = [candidate for written, _unreadable in results for candidate in written]
    return candidates, [(len(written), unreadable) for written, unreadable in results]


@pytest.mark.parametrize(("source", "fmt"), RESTRICTED)
def test_stub_written_questions_reach_27_confirmed_in_every_kind(tmp_path, guarded, source, fmt):
    name = write_document(tmp_path, f"{source}/fixture.json")

    candidates, counts = write_every_kind(fmt, source, name)
    questions, dropped = build_questions(candidates, reader_under(tmp_path))

    assert counts == [(ENTRIES, 0)] * len(FIVE_KINDS)

    assert Counter(question.kind for question in questions) == Counter(dict.fromkeys(FIVE_KINDS, 27))
    assert [row for row in shortfalls(questions) if row.format == fmt] == []
    assert sum(row.count for row in dropped) == 0


def test_reply_lines_become_candidates_and_unreadable_drafts_are_counted(guarded):
    absent = {"text": "Is a deceased date recorded?", "op": "absent", "paths": [], "key": "deceasedDateTime"}
    null = {"text": "When was the bundle last updated?", "op": "null", "paths": [], "key": "lastUpdated"}
    lines = [
        "Here are the questions, one per line:",
        json.dumps(absent),
        "{not json",
        json.dumps({"op": "absent", "paths": [], "key": "gender"}),
        json.dumps({"text": "Is a gender recorded?", "paths": [], "key": "gender"}),
        json.dumps({"text": "What is the median code?", "op": "median", "paths": ["$.entry[*].resource.code"]}),
        json.dumps(null),
    ]

    written = write_restricted(
        StubClient("\n".join(lines)), DEEPSEEK_FLASH, "fhir", "fhir", "absent_null", NAME, TEXT, 2
    )

    expected = [
        Candidate(
            id="fhir-written-absent_null-fhir-fixture-json-001",
            format="fhir",
            kind="absent_null",
            text=absent["text"],
            document=NAME,
            source="fhir",
            recipe=Recipe(op="absent", paths=(), key="deceasedDateTime"),
        ),
        Candidate(
            id="fhir-written-absent_null-fhir-fixture-json-002",
            format="fhir",
            kind="absent_null",
            text=null["text"],
            document=NAME,
            source="fhir",
            recipe=Recipe(op="null", paths=(), key="lastUpdated"),
        ),
    ]
    assert written == (expected, 4)


def test_two_documents_questions_of_one_kind_share_no_id(guarded):
    ids = [
        each.id
        for name in (NAME, "fhir/other.json")
        for each in write_restricted(
            StubClient(reply("join", 3)), DEEPSEEK_FLASH, "fhir", "fhir", "join", name, TEXT, 3
        )[0]
    ]

    assert len(ids) == 6
    assert len(set(ids)) == 6


@pytest.mark.parametrize(("source", "fmt"), RESTRICTED)
def test_restricted_document_goes_to_deepseek_flash_in_one_call_holding_the_brief(guarded, source, fmt):
    client = StubClient(reply("join", 3))

    write_restricted(client, DEEPSEEK_FLASH, fmt, source, "join", NAME, TEXT, 3)

    assert client.calls == [[ChatMessage(role="user", content=brief(fmt, "join", TEXT, 3))]]


@pytest.mark.parametrize(
    "model",
    [
        pytest.param("deepseek/deepseek-v4.1-flash:free", id="free-tier-of-the-same-model"),
        pytest.param("deepseek/deepseek-chat", id="another-deepseek-model"),
        pytest.param("openai/gpt-oss-20b", id="answering-model-gpt-oss"),
        pytest.param("qwen/qwen3.7-flash", id="answering-model-qwen"),
        pytest.param("anthropic/claude-haiku-5.5", id="claude"),
    ],
)
def test_any_model_but_deepseek_flash_is_refused_before_a_call(guarded, model):
    client = StubClient(reply("deep_fact", 1))

    with pytest.raises(ValueError, match=r"(?i)model|pinned|only"):
        write_restricted(client, model, "fhir", "fhir", "deep_fact", NAME, TEXT, 1)

    assert client.calls == []


@pytest.mark.parametrize(
    ("source", "fmt"),
    [
        pytest.param("w-guru", "openapi-small", id="w-guru"),
        pytest.param("w-soc", "openapi-small", id="w-soc"),
        pytest.param("w-big", "openapi-large", id="w-big"),
        pytest.param("cyclonedx", "cyclonedx", id="cyclonedx"),
        pytest.param("geojson", "geojson", id="geojson"),
    ],
)
def test_a_source_that_is_not_restricted_is_refused_before_a_call(guarded, source, fmt):
    client = StubClient(reply("deep_fact", 1))

    with pytest.raises(ValueError, match=r"(?i)restricted"):
        write_restricted(client, DEEPSEEK_FLASH, fmt, source, "deep_fact", NAME, TEXT, 1)

    assert client.calls == []


def test_stub_writing_reaches_no_network(guarded):
    written, _unreadable = write_restricted(
        StubClient(reply("deep_fact", 3)), DEEPSEEK_FLASH, "fhir", "fhir", "deep_fact", NAME, TEXT, 3
    )

    assert (len(written), guarded) == (3, [])
