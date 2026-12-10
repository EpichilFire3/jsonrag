"""What an end-to-end reply must look like and how it is graded, twice, apart: the script grade reads the answer field
as the repair parser reads it, the judge grade reads the whole reply (spec Behaviours 25, 26 and Failure 34).

A reply the repair parser cannot read gets script grade "wrong"; the judge still grades it. A gold that has no answer
text is asked for in the form its grade needs: a find-the-unit question is answered with the unit's JSON Pointer, an
absent question with "not present", a null one with null.
"""

import contextlib
import json
import math
from typing import Literal

from pydantic import JsonValue

from jsonrag.pointers import unescape
from jsonrag.repair import FENCE, read_reply
from jsonrag_eval.clients import ChatMessage
from jsonrag_eval.fhir_transfer import is_answer
from jsonrag_eval.question_gold import AbsenceGold, BenchmarkGold, FieldGold, Gold, Place, UnitGold
from jsonrag_eval.question_sets import Kind

ANSWER_KEY = "answer"
VERDICT_KEY = "verdict"
NOT_PRESENT = ("not present", "absent")
# The fields that identify an object answer, the first set an object holds: a parameter is its name and where it sits, a schema
# its pointer or its name (spec Behaviour 21).
PARAMETER_FIELDS = ("name", "in")
IDENTIFYING = (PARAMETER_FIELDS, ("$ref",), ("pointer",), ("name",))
Grade = Literal["right", "wrong"]
JudgeGrade = Literal["right", "wrong", "unreadable"]

REPLY_FORM = (
    'Reply with only a JSON object {"answer": <the answer>, "explanation": "<one sentence>"}. '
    "Put the answer itself in the answer field, nothing else."
)
KIND_FORMS: dict[Kind, str] = {
    "find_unit": 'The answer is the JSON Pointer of the one object the question asks for, such as "/paths/~1pets/get".',
    "deep_fact": "The answer is the value, written as the document writes it.",
    "count_list": "The answer is a number for a count, or a JSON array of the values for a list.",
    "join": "The answer is a JSON array holding the answer to each part of the question, in the order asked.",
    "absent_null": (
        'If the key or value does not exist in the document, the answer is "not present"; '
        "if it exists with the value null, the answer is null."
    ),
}
JUDGE_SYSTEM = (
    "You grade a reply to a question about a document against the correct answer. "
    'Reply with only a JSON object {"verdict": "right"} or {"verdict": "wrong"}. '
    "The reply is right when its answer says what the correct answer says, in any wording or order; "
    "a reply that gives no answer, or another one, is wrong."
)


def _read_object(reply: str | None, key: str) -> dict[str, JsonValue] | None:
    """The JSON object the repair parser reads from the reply. "As sent" keeps a fence the parser only stripped to test it,
    so the fence is stripped here too (as integrations/langchain.py does)."""
    text, _ = read_reply(reply, key)
    if text is None:
        return None
    fenced = FENCE.match(text.strip())
    try:
        parsed = json.loads(fenced.group(1) if fenced else text)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def read_answer(reply: str | None) -> tuple[bool, JsonValue]:
    """Whether the reply holds an answer field and what it holds, as the repair parser reads the reply."""
    parsed = _read_object(reply, ANSWER_KEY)
    if parsed is None or ANSWER_KEY not in parsed:
        return False, None
    return True, parsed[ANSWER_KEY]


def _text(value: JsonValue) -> str:
    return " ".join(str(value).split()).casefold()


def same(expected: JsonValue, given: JsonValue) -> bool:
    """A scalar is the same by its text or, for two numbers, within 1e-2; an object by its identifying fields; a list of
    scalars in any order; a list of lists (a join's one answer per part) in order. A list given as its JSON text is read as that list, and a list of one
    scalar is matched by that scalar given alone (both seen from gpt-oss-20b in the attended run's dry run)."""
    if isinstance(expected, list):
        if isinstance(given, str):
            with contextlib.suppress(ValueError):
                parsed = json.loads(given)
                given = parsed if isinstance(parsed, list) else given
        if not isinstance(given, list) and len(expected) == 1 and not isinstance(expected[0], list | dict):
            return same(expected[0], given)
        if not isinstance(given, list) or len(given) != len(expected):
            return False
        if all(not isinstance(item, list | dict) for item in expected):
            return sorted(_text(item) for item in expected) == sorted(_text(item) for item in given)
        return all(same(want, have) for want, have in zip(expected, given, strict=True))
    if isinstance(expected, dict):
        fields = next((names for names in IDENTIFYING if all(name in expected for name in names)), tuple(expected))
        return isinstance(given, dict) and all(name in given and same(expected[name], given[name]) for name in fields)
    is_number = (
        isinstance(expected, int | float)
        and isinstance(given, int | float)
        and not isinstance(expected, bool)
        and not isinstance(given, bool)
    )
    if is_number:
        return math.isclose(expected, given, rel_tol=1e-2, abs_tol=1e-2)
    return (
        expected is None
        and given is None
        or (expected is not None and given is not None and _text(expected) == _text(given))
    )


def _is_unit(pointer: str, given: JsonValue) -> bool:
    """The answer names the unit's pointer or a node under it; a file set's `<file>#<pointer>` is read by its pointer. An
    answer that starts with "/" is a pointer already, whose keys may hold "#" themselves (OpenAPI paths such as
    `/#X-Amz-Target=Service.Operation`)."""
    if not isinstance(given, str):
        return False
    named = given if given.startswith("/") or "#" not in given else given.partition("#")[2]
    return named == pointer or named.startswith(pointer + "/")


def _names_place(place: Place, given: JsonValue) -> bool:
    """A string answer names the place by its pointer (written alone, as `#<pointer>` or as `<file>#<pointer>`) or by the
    key the pointer ends at, which is a schema's name."""
    if not isinstance(given, str):
        return False
    pointer = given if given.startswith("/") or "#" not in given else given.partition("#")[2]
    return pointer == place.pointer or _text(given) == _text(unescape(place.pointer.rsplit("/", 1)[-1]))


def script_grade(gold: Gold, reply: str | None) -> Grade:
    """ "wrong" for a reply with no readable answer field, then the answer field against the gold."""
    is_read, given = read_answer(reply)
    if not is_read:
        return "wrong"
    if isinstance(gold, FieldGold):
        # A schema's gold body need not carry its pointer or name, so a string is read against the places too; a parameter
        # is answered by its name and location only.
        is_schema = isinstance(gold.answer, dict) and not all(name in gold.answer for name in PARAMETER_FIELDS)
        is_right = same(gold.answer, given) or (is_schema and any(_names_place(place, given) for place in gold.places))
    elif isinstance(gold, UnitGold):
        is_right = any(_is_unit(place.pointer, given) for place in gold.places)
    elif isinstance(gold, AbsenceGold):
        is_right = given is None if gold.state == "null" else isinstance(given, str) and _text(given) in NOT_PRESENT
    else:
        assert isinstance(gold, BenchmarkGold)
        is_right = is_answer(gold.answer, given if isinstance(given, str) else json.dumps(given))
    return "right" if is_right else "wrong"


def gold_text(gold: Gold) -> str:
    """The correct answer as the judge reads it."""
    if isinstance(gold, FieldGold):
        return json.dumps(gold.answer)
    if isinstance(gold, UnitGold):
        return "the unit at " + " or ".join(f"JSON Pointer {place.pointer}" for place in gold.places)
    if isinstance(gold, AbsenceGold):
        return f'the key "{gold.key}" is ' + (
            "nowhere in the document" if gold.state == "absent" else "null wherever it is"
        )
    return gold.answer


def judge_messages(question: str, gold: Gold, reply: str | None) -> list[ChatMessage]:
    """The judge sees the question, the correct answer and the whole reply, and nothing of the arm that produced it."""
    prompt = f"Question: {question}\nCorrect answer: {gold_text(gold)}\nReply:\n{reply or '(no reply)'}"
    return [ChatMessage(role="system", content=JUDGE_SYSTEM), ChatMessage(role="user", content=prompt)]


def read_verdict(reply: str) -> JudgeGrade:
    """The verdict field of the judge's reply, "unreadable" when the reply holds none of the two."""
    parsed = _read_object(reply, VERDICT_KEY)
    verdict = parsed.get(VERDICT_KEY) if parsed else None
    return verdict if verdict in ("right", "wrong") else "unreadable"
