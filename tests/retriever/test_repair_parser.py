"""The repair parser reads a reply as P3's does, with the fallback key the caller's (core-promotion spec, requirement 26a).

An object opener is a `{` followed, after optional whitespace, by `"` or `}`, so the brace in `/render/{renderId}` is not
one. P3's parser takes phase 0's harness, which is loaded from a corpus of one hand document.
"""

import json

import pytest

from jsonrag.repair import read_reply
from p2_assembly.phase_0 import load_phase_0
from p3_agent.second_reading import read_reply as read_originally

PLAN = {"requests": [{"method": "GET", "path": "/owners", "params": {"query": {"limit": 5}}, "body": None}]}
PLAN_WITH_PLACEHOLDER = {
    "requests": [{"method": "GET", "path": "/owners", "params": {"query": {"limit": "LIMIT_VALUE"}}, "body": None}]
}
TEXT = json.dumps(PLAN)
BRACE_AFTER = f"{TEXT}\nThen call /render/{{renderId}} again."

REPLIES = {
    "as-sent": TEXT,
    "one-fence": f"```json\n{TEXT}\n```",
    "prose-around-a-fence": f"Here is the plan:\n```json\n{TEXT}\n```\nDone.",
    "prose-brace-before": f"Call GET /render/{{renderId}} first.\n{TEXT}",
    "prose-brace-after": BRACE_AFTER,
    "object-before-the-plan": f'{{"note": "a draft"}} and then {TEXT} and that is {{all}}',
    "closers-missing-at-the-end": TEXT[:-2],
    "prose-before-and-closers-missing": f"The plan: {TEXT[:-2]}",
    "one-brace-short-inside": TEXT.replace("null}]}", "null]}"),
    "bare-placeholder": TEXT.replace("5", "LIMIT_VALUE"),
    "prose-only": "I need the owner's id before I can plan this.",
    "prose-with-braces": "Call /render/{renderId} with the id, then /render/{ renderId }/status.",
    "unparseable": '{"requests": [{"method": "GET" "path"}]}',
    "empty": "",
    "array": "[1, 2]",
    "no-reply": None,
}


@pytest.fixture(scope="module")
def phase_0(tmp_path_factory):
    root = tmp_path_factory.mktemp("repair-corpus")
    document = {
        "openapi": "3.0.3",
        "info": {"title": "Owners", "version": "1.0.0"},
        "paths": {"/owners": {"get": {"operationId": "listOwners", "responses": {"200": {"description": "ok"}}}}},
    }
    (root / "w-guru").mkdir()
    (root / "w-guru" / "guru-owners.json").write_text(json.dumps(document) + "\n", encoding="utf-8")
    return load_phase_0(root)


@pytest.mark.parametrize("reply", REPLIES.values(), ids=REPLIES)
def test_reply_is_read_as_the_experiment_parser_reads_it(phase_0, reply):
    assert read_reply(reply, "requests") == read_originally(phase_0, reply)


@pytest.mark.parametrize(
    ("name", "value", "label"),
    [
        pytest.param("prose-around-a-fence", PLAN, "extracted", id="prose-around-a-fence"),
        pytest.param("prose-brace-before", PLAN, "extracted", id="prose-brace-before"),
        pytest.param("prose-brace-after", PLAN, "extracted", id="prose-brace-after"),
        pytest.param("closers-missing-at-the-end", PLAN, "closed", id="closers-missing-at-the-end"),
        pytest.param("one-brace-short-inside", PLAN, "closer inserted", id="one-brace-short-inside"),
        pytest.param("bare-placeholder", PLAN_WITH_PLACEHOLDER, "quoted", id="bare-placeholder"),
    ],
)
def test_repaired_reply_gives_back_the_object(name, value, label):
    text, reading = read_reply(REPLIES[name], "requests")
    assert (json.loads(text), reading) == (value, label)


@pytest.mark.parametrize(
    ("name", "label"),
    [
        pytest.param("as-sent", "as sent", id="as-sent"),
        pytest.param("prose-only", "prose only", id="prose-only"),
        pytest.param("prose-with-braces", "prose only", id="prose-with-braces"),
        pytest.param("unparseable", "unparseable", id="unparseable"),
        pytest.param("no-reply", "no reply", id="no-reply"),
    ],
)
def test_reply_no_step_repairs_is_returned_as_sent(name, label):
    assert read_reply(REPLIES[name], "requests") == (REPLIES[name], label)


STEPS_AFTER_A_NOTE = '{"note": "a draft"} and then {"steps": [1]}'


@pytest.mark.parametrize(
    ("reply", "key", "expected"),
    [
        pytest.param(STEPS_AFTER_A_NOTE, "steps", ('{"steps": [1]}', "extracted"), id="another-key"),
        pytest.param(
            STEPS_AFTER_A_NOTE, "requests", ('{"note": "a draft"}', "closer inserted"), id="key-not-found-falls-through"
        ),
        pytest.param(BRACE_AFTER, None, (TEXT, "closer inserted"), id="no-key-limits-only-step-2"),
        pytest.param('Use {"steps": [1]} now.', None, ('{"steps": [1]}', "extracted"), id="no-key-needed"),
    ],
)
def test_fallback_looks_for_the_key_the_caller_names(reply, key, expected):
    assert read_reply(reply, key) == expected


@pytest.mark.parametrize(
    "reply",
    [
        # Python refuses the first for its depth and the second for its digits, neither as a JSON syntax error.
        pytest.param('{"requests": ' + "[" * 20_000 + '"a" "b"' + "]" * 20_000 + "}", id="nested-too-deep"),
        pytest.param('{"requests": 1' + "0" * 5_000 + "}", id="integer-too-long"),
    ],
)
def test_reply_python_cannot_parse_does_not_raise(reply):
    # Whether it is read as sent or found unparseable, the text is the reply's own.
    assert read_reply(reply, "requests")[0] == reply
