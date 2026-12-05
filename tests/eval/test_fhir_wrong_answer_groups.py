"""A wrong answer of the scripted FHIR test lands in one group, read by `read_group` from the product's answer, the gold
and the values the product's calls returned.

The groups are those of spec fhir-transfer, Behaviour 1: the product's answer matches the gold while the benchmark's
differs (benchmark mismatch); else the gold's values are among the values the product returned (script error) or they are
not (product error). The gold of a change rests on its two values, anything else on itself. No FHIR data is read: the
values are invented, a heart rate that went from 71 to 84 (a change of 13) and a count of 2.
"""

import pytest

from jsonrag_eval.fhir_transfer import Gold, read_group

CHANGE = Gold(value=13, inputs=(84, 71))
COUNT = Gold(value=2, inputs=(2,))
NAME = Gold(value="Heart Rate", inputs=("Heart Rate",))


@pytest.mark.parametrize(
    ("reply", "expected", "returned", "group"),
    [
        pytest.param(13, CHANGE, [71, 84], "benchmark mismatch", id="product-answer-is-the-gold"),
        pytest.param(-13, CHANGE, [71, 84], "script error", id="both-change-values-returned-subtracted-wrong"),
        pytest.param("Respiratory Rate", NAME, ["Respiratory Rate", "Heart Rate"], "script error", id="name-returned"),
        pytest.param(20, CHANGE, [90, 70], "product error", id="no-change-value-returned"),
        pytest.param(20, CHANGE, [71, 90], "product error", id="one-of-two-change-values-returned"),
        pytest.param(0, COUNT, [], "product error", id="calls-returned-nothing"),
    ],
)
def test_wrong_answer_is_in_the_group_the_returned_values_call_for(reply, expected, returned, group):
    assert read_group(reply, expected, returned) == group
