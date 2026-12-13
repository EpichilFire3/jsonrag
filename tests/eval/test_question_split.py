"""The minimum per kind and the tuning / held-out split of the final comparison's questions (question_sets).

A shipped format needs at least 27 confirmed questions of each kind it measures, an unseen format at least 8 (Behaviour
21). Each shipped format's questions are split 70/30 into a tuning set and a held-out set, stratified by kind, the
held-out share of each kind rounded up; both unseen formats are held out entirely (Behaviour 19). 30% of 27 is 8.1, so 27
leaves 9 held out (Addendum 1 Behaviour 13). Every held-out count below is 30% of the kind's count, rounded up by hand.

Postman and SARIF are retrieval-only (Behaviour 12) and absent or null questions run end-to-end only (Behaviour 15), so
those two formats measure no absent-or-null kind (ledger Ruling R3).
"""

import json
from collections import Counter

import pytest

from jsonrag_eval.question_gold import FieldGold, Place, Recipe
from jsonrag_eval.question_sets import (
    Candidate,
    Question,
    QuestionRecords,
    build_questions,
    reader_under,
    shortfalls,
    split_questions,
)

FIVE_KINDS = ("find_unit", "deep_fact", "count_list", "join", "absent_null")
GOLD = FieldGold(places=(Place(document="fixture/doc.json", pointer="/a"),), answer=1)


def make(fmt, counts):
    """Confirmed questions of one format, as many of each kind as counts gives."""
    return [
        Question(
            id=f"{fmt}-{kind}-{index:03d}",
            format=fmt,
            kind=kind,
            text=f"{kind} question {index}",
            document="fixture/doc.json",
            source="subagent",
            gold=GOLD,
        )
        for kind, count in counts.items()
        for index in range(count)
    ]


def short_of(questions, fmt):
    return {(row.format, row.kind, row.have, row.need) for row in shortfalls(questions) if row.format == fmt}


def test_shipped_format_at_27_in_every_kind_has_no_shortfall():
    assert short_of(make("crd", dict.fromkeys(FIVE_KINDS, 27)), "crd") == set()


def test_shipped_format_with_a_kind_one_below_27_has_a_shortfall():
    counts = {**dict.fromkeys(FIVE_KINDS, 27), "count_list": 26}
    assert short_of(make("crd", counts), "crd") == {("crd", "count_list", 26, 27)}


def test_format_with_no_questions_is_short_in_each_of_the_five_kinds():
    assert short_of([], "cyclonedx") == {
        ("cyclonedx", "find_unit", 0, 27),
        ("cyclonedx", "deep_fact", 0, 27),
        ("cyclonedx", "count_list", 0, 27),
        ("cyclonedx", "join", 0, 27),
        ("cyclonedx", "absent_null", 0, 27),
    }


def test_unseen_format_at_8_in_every_kind_has_no_shortfall():
    assert short_of(make("geojson", dict.fromkeys(FIVE_KINDS, 8)), "geojson") == set()


def test_unseen_format_with_a_kind_at_7_has_a_shortfall():
    counts = {**dict.fromkeys(FIVE_KINDS, 8), "absent_null": 7}
    assert short_of(make("geojson", counts), "geojson") == {("geojson", "absent_null", 7, 8)}


def test_retrieval_only_format_is_not_short_of_absent_or_null_questions():
    counts = dict.fromkeys(("find_unit", "deep_fact", "count_list", "join"), 27)
    assert short_of(make("postman", counts), "postman") == set()


def test_fhir_short_of_absent_or_null_questions_has_a_shortfall():
    counts = {**dict.fromkeys(FIVE_KINDS, 27), "absent_null": 26}
    assert short_of(make("fhir", counts), "fhir") == {("fhir", "absent_null", 26, 27)}


@pytest.mark.parametrize(
    ("fmt", "kind", "count", "held_out", "tuning"),
    [
        pytest.param("crd", "join", 1, 1, 0, id="1-gives-1"),
        pytest.param("crd", "count_list", 10, 3, 7, id="10-gives-exactly-3"),
        pytest.param("openapi-small", "find_unit", 27, 9, 18, id="27-gives-9"),
        pytest.param("sarif", "deep_fact", 30, 9, 21, id="30-gives-exactly-9"),
        pytest.param("fhir", "absent_null", 31, 10, 21, id="31-gives-10"),
    ],
)
def test_held_out_share_of_each_kind_is_30_percent_rounded_up(fmt, kind, count, held_out, tuning):
    split = split_questions(make(fmt, {kind: count}))
    sizes = Counter(question.split for question in split)
    assert (sizes["held_out"], sizes["tuning"]) == (held_out, tuning)


def test_split_is_stratified_by_kind():
    # Over the whole format, 30% of 28 rounded up is 9; by kind it is 9 of 27 and 1 of 1.
    split = split_questions(make("crd", {"find_unit": 27, "join": 1}))
    assert Counter((question.kind, question.split) for question in split) == Counter(
        {("find_unit", "held_out"): 9, ("find_unit", "tuning"): 18, ("join", "held_out"): 1}
    )


def test_unseen_format_questions_are_all_held_out():
    split = split_questions(make("geojson", {"find_unit": 8, "join": 9}))
    assert Counter(question.split for question in split) == Counter({"held_out": 17})


def test_no_question_lands_in_both_sets_or_is_lost():
    questions = [
        *make("crd", {"find_unit": 27, "count_list": 10}),
        *make("geojson", {"deep_fact": 8}),
    ]
    split = split_questions(questions)
    assert sorted(question.id for question in split) == sorted(question.id for question in questions)


def test_split_of_no_questions_is_empty():
    assert split_questions([]) == []


def test_split_of_built_questions_holds_no_dropped_candidate(tmp_path):
    (tmp_path / "crd").mkdir()
    (tmp_path / "crd" / "widgets.json").write_text(json.dumps({"spec": {"group": "example.com"}}), encoding="utf-8")
    candidates = [
        Candidate(
            id=identifier,
            format="crd",
            kind="deep_fact",
            text=f"question {identifier}",
            document="crd/widgets.json",
            source="subagent",
            recipe=Recipe(op="value", paths=(path,)),
        )
        for identifier, path in (("kept", "$.spec.group"), ("unconfirmed", "$.spec.scope"))
    ]
    questions, _ = build_questions(candidates, reader_under(tmp_path))
    assert [question.id for question in split_questions(questions)] == ["kept"]


def test_records_in_which_one_id_names_two_questions_are_refused_naming_the_id():
    first, second = split_questions(make("fhir", {"join": 2}))
    renamed = second.model_copy(update={"id": first.id})
    stored = {"seed": 7, "questions": [first.model_dump(), renamed.model_dump()], "dropped": []}

    with pytest.raises(ValueError, match=first.id):
        QuestionRecords.model_validate_json(json.dumps(stored))
