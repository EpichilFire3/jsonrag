"""How a parsed answer is compared with the task's answer (.spec/p2-assembly-card.md, Behaviour 21, Addendum 8
requirement 73).

Values compare by JSON type: a boolean equals only a boolean, numbers compare numerically, a string never equals a
number, and strings compare exactly. grading.is_same_answer takes the value read from the reply's `answer` key first
and the task's answer second. These are the pairs the committed plan's answers cannot be relied on to reach, Python's
own equality among them: True == 1 and False == 0 hold in Python and must not here.
"""

import pytest

from p2_assembly.grading import is_same_answer

# "cafe" with a combining acute accent, and "caf" with the precomposed e-acute: the two normal forms of one word.
DECOMPOSED_CAFE = "cafe" + chr(0x301)
COMPOSED_CAFE = "caf" + chr(0xE9)

PAIRS = [
    pytest.param(1, True, False, id="number-1-for-boolean-true"),
    pytest.param(0, False, False, id="number-0-for-boolean-false"),
    pytest.param(True, 1, False, id="boolean-true-for-number-1"),
    pytest.param(False, 0, False, id="boolean-false-for-number-0"),
    pytest.param(1.0, True, False, id="decimal-1-for-boolean-true"),
    pytest.param(True, True, True, id="same-boolean"),
    pytest.param(False, True, False, id="other-boolean"),
    pytest.param(1.0, 1, True, id="decimal-for-integer"),
    pytest.param(1, 1.0, True, id="integer-for-decimal"),
    pytest.param(-0.0, 0, True, id="negative-zero-for-zero"),
    pytest.param(100, 100, True, id="same-integer"),
    pytest.param(101, 100, False, id="other-integer"),
    pytest.param(0.5, 0.5, True, id="same-decimal"),
    pytest.param("1", 1, False, id="numeric-string-for-number"),
    pytest.param(1, "1", False, id="number-for-numeric-string"),
    pytest.param("true", True, False, id="string-true-for-boolean"),
    pytest.param(True, "true", False, id="boolean-for-string-true"),
    pytest.param("string", "string", True, id="same-string"),
    pytest.param("String", "string", False, id="string-in-another-case"),
    pytest.param(" string", "string", False, id="string-with-a-leading-space"),
    pytest.param(DECOMPOSED_CAFE, COMPOSED_CAFE, False, id="accented-string-in-another-normal-form"),
    pytest.param("", "string", False, id="empty-string"),
    pytest.param(None, False, False, id="null-for-boolean-false"),
    pytest.param(None, 0, False, id="null-for-number-0"),
    pytest.param(None, "", False, id="null-for-empty-string"),
    pytest.param(["string"], "string", False, id="list-for-string"),
    pytest.param({"answer": 1}, 1, False, id="object-for-number"),
]


@pytest.mark.parametrize(("given", "answer", "is_same"), PAIRS)
def test_is_same_answer_compares_by_json_type(given, answer, is_same):
    assert is_same_answer(given, answer) == is_same
