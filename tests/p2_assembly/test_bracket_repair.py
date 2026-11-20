"""The repair behind the repaired score (.spec/p2-assembly-card.md, Behaviour 22, Addendum 8 requirement 73).

The repaired score appends the reply's missing closing brackets at its very end and nothing else: no bracket is
inserted earlier, no whitespace is removed, no comma or value is touched, and a code fence is not closed. Brackets
inside JSON strings are text, and a backslash escapes the character after it. grading.append_closers documents what it
leaves alone: a reply cut inside a string, or whose brackets do not nest, is returned as it is, because closing it
would be a guess. A reply with nothing open is returned as it is.
"""

import pytest

from p2_assembly.grading import append_closers

# Three CJK characters, written by code point.
CJK = chr(0x65E5) + chr(0x672C) + chr(0x8A9E)
CLOSED = [
    pytest.param('{"answer": 5', '{"answer": 5}', id="one-open-object"),
    pytest.param('{"a": [1, {"b": 2', '{"a": [1, {"b": 2}]}', id="object-open-inside-an-array"),
    pytest.param("[[{", "[[{}]]", id="three-open-brackets"),
    pytest.param('{"a": 1\n', '{"a": 1\n}', id="after-a-trailing-newline"),
    pytest.param('{"a": 1,', '{"a": 1,}', id="after-a-trailing-comma"),
    pytest.param('{"a": "}"', '{"a": "}"}', id="closing-brace-inside-a-string"),
    pytest.param('{"a": "[{"', '{"a": "[{"}', id="open-brackets-inside-a-string"),
    pytest.param('{"a": "\\\\"', '{"a": "\\\\"}', id="string-ending-in-an-escaped-backslash"),
    pytest.param('{"a": "\\"]"', '{"a": "\\"]"}', id="escaped-quote-before-a-bracket-in-a-string"),
    pytest.param(f'{{"a": "{CJK}"', f'{{"a": "{CJK}"}}', id="string-of-cjk-characters"),
    pytest.param('```json\n{"a": 1', '```json\n{"a": 1}', id="open-code-fence-left-open"),
]

UNCHANGED = [
    pytest.param('{"a": 1}', id="nothing-open"),
    pytest.param("", id="empty-reply"),
    pytest.param("not json", id="no-brackets"),
    pytest.param('{"a": "cut', id="cut-inside-a-string"),
    pytest.param('{"a": "\\"', id="cut-after-an-escaped-quote"),
    pytest.param('{"a": [1}', id="brackets-that-do-not-nest"),
    pytest.param('{"a": 1}}', id="one-closer-too-many"),
    pytest.param('{"a": 1]', id="closer-of-the-wrong-kind"),
]


@pytest.mark.parametrize(("reply", "repaired"), CLOSED)
def test_append_closers_closes_open_brackets_at_the_end(reply, repaired):
    assert append_closers(reply) == repaired


@pytest.mark.parametrize("reply", UNCHANGED)
def test_append_closers_returns_a_reply_it_cannot_close_unchanged(reply):
    assert append_closers(reply) == reply
