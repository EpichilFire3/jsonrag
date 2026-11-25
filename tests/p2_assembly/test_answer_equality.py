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
    pytest.param(False, 0, False, id="boolean-false-for-number-0"),
    pytest.param(1.0, True, False, id="decimal-1-for-boolean-true"),
    pytest.param(False, True, False, id="other-boolean"),
    pytest.param(1.0, 1, True, id="decimal-for-integer"),
    pytest.param(-0.0, 0, True, id="negative-zero-for-zero"),
    pytest.param(101, 100, False, id="other-integer"),
    pytest.param("1", 1, False, id="numeric-string-for-number"),
    pytest.param("true", True, False, id="string-true-for-boolean"),
    pytest.param("string", "string", True, id="same-string"),
    pytest.param("String", "string", False, id="string-in-another-case"),
    pytest.param(DECOMPOSED_CAFE, COMPOSED_CAFE, False, id="accented-string-in-another-normal-form"),
    pytest.param("", "string", False, id="empty-string"),
    pytest.param(None, False, False, id="null-for-boolean-false"),
    pytest.param(["string"], "string", False, id="list-for-string"),
    pytest.param({"answer": 1}, 1, False, id="object-for-number"),
]


@pytest.mark.parametrize(("given", "answer", "is_same"), PAIRS)
def test_is_same_answer_compares_by_json_type(given, answer, is_same):
    assert is_same_answer(given, answer) == is_same
