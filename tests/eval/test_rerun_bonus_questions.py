"""The keycloak bonus's questions (jsonrag_eval.rerun_run.bonus_questions).

Spec items (final-comparison-rerun): Behaviour 20 (the bonus sends each keycloak question in run 1's sample, up to 17,
whole to DeepSeek V4.1 Flash, in a seeded order). The keycloak document is the one rerun_run.KEYCLOAK names; the other
CycloneDX document beside it is of the same format, so a question is a keycloak question by its document, not its format.
No document is read: the questions are records only.
"""

import pytest

from jsonrag_eval.question_gold import Place, UnitGold
from jsonrag_eval.question_sets import SplitQuestion
from jsonrag_eval.rerun_run import KEYCLOAK, bonus_questions

SEED = 7
OTHER_BOM = "cyclonedx/cdx_other.json"


def bom_question(identifier, document):
    return SplitQuestion(
        id=identifier,
        format="cyclonedx",
        kind="find_unit",
        text=f"which component is the identity server ({identifier})",
        document=document,
        source="subagent",
        gold=UnitGold(places=(Place(document=document, pointer="/components/0"),)),
        split="held_out",
    )


def sample(keycloak_count, other_count=1):
    """keycloak_count questions on the keycloak document and other_count on another CycloneDX document."""
    return [
        *(bom_question(f"kc-{index}", KEYCLOAK) for index in range(keycloak_count)),
        *(bom_question(f"other-{index}", OTHER_BOM) for index in range(other_count)),
    ]


@pytest.mark.parametrize(
    ("keycloak_count", "taken"),
    [
        pytest.param(1, 1, id="one"),
        pytest.param(17, 17, id="at-17"),
        pytest.param(18, 17, id="one-over-17"),
    ],
)
def test_bonus_takes_the_samples_keycloak_questions_up_to_17(keycloak_count, taken):
    assert len(bonus_questions(sample(keycloak_count), SEED)) == taken


def test_bonus_takes_no_question_on_another_document():
    assert sorted(item.id for item in bonus_questions(sample(3, other_count=2), SEED)) == ["kc-0", "kc-1", "kc-2"]


def test_bonus_takes_no_question_when_the_sample_holds_no_keycloak_question():
    assert bonus_questions(sample(0, other_count=3), SEED) == []


def test_bonus_order_is_the_same_from_the_same_seed():
    first = [item.id for item in bonus_questions(sample(10), SEED)]
    assert first == [item.id for item in bonus_questions(sample(10), SEED)]
