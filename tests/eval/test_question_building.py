"""Building the final comparison's questions (question_sets): candidates from the stored query sets, the scripted
questions and FHIR-AgentBench, and written candidates with a recipe, go through the gold scripts. A candidate whose gold a
script cannot confirm is dropped and counted per format and kind; FHIR-AgentBench's own questions keep the benchmark's
answer and are not put through the confirmation.

Spec items: Behaviour 16 (sources, a stored find-the-unit question keeps its unit as gold, stored field pointers serve the
deep-fact kind, scripted questions converted to field gold), Behaviour 17 (script gold, FHIR benchmark exception),
Failure 38 (dropped and counted), Addendum 1 Behaviour 6 (a stored question is one question, never two) and 8 (FHIR
top-up questions are confirmed like any written one).

Documents are small hand-written fixtures written under the test's temporary directory and read through reader_under,
so no test reads the real corpus. A Dropped row with a count of 0 is ignored (ledger Ruling R1).
"""

import json

import pytest

from jsonrag_eval.queries import GoldOp, Query
from jsonrag_eval.question_gold import BenchmarkGold, FieldGold, Place, Recipe, UnitGold
from jsonrag_eval.question_sets import (
    BENCHMARK_KINDS,
    SCRIPTED_KINDS,
    BenchmarkRow,
    Candidate,
    ScriptedRecord,
    build_questions,
    from_benchmark,
    from_scripted,
    from_stored,
    reader_under,
)

WIDGETS = "crd/widgets.json"
WIDGETS_DOCUMENT = {
    "apiVersion": "apiextensions.k8s.io/v1",
    "kind": "CustomResourceDefinition",
    "spec": {
        "group": "example.com",
        "names": {"kind": "Widget", "plural": "widgets"},
        "versions": [{"name": "v1", "served": True}, {"name": "v2", "served": False}],
    },
}

PATIENT = "fhir/patient.json"
PATIENT_DOCUMENT = {"resourceType": "Patient", "id": "p1", "gender": "female"}

CERTS = "certs.json"
CERTS_NAME = "w-guru/certs.json"
ROTATION = "/certificates/{name}/rotation"
ROTATION_POINTER = "/paths/~1certificates~1{name}~1rotation/post"
OPERATION_ID_POINTER = f"{ROTATION_POINTER}/operationId"
CERTS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Certificate authority", "version": "2.1.0"},
    "paths": {
        ROTATION: {
            "post": {
                "operationId": "rotateCertificate",
                "summary": "rotate signing certificates",
                "responses": {"202": {"description": "Accepted"}},
            }
        }
    },
}

BOM = "cyclonedx/bom.json"
BENCHMARK_KIND = next(iter(BENCHMARK_KINDS))
SCRIPTED_KIND = next(iter(SCRIPTED_KINDS))


@pytest.fixture
def read_document(tmp_path):
    """The reader of the fixture documents: the small CRD, FHIR patient and OpenAPI documents, under their corpus
    names."""
    for name, document in {WIDGETS: WIDGETS_DOCUMENT, PATIENT: PATIENT_DOCUMENT, CERTS_NAME: CERTS_DOCUMENT}.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document), encoding="utf-8")
    return reader_under(tmp_path)


def written(identifier, kind, recipe, fmt="crd", document=WIDGETS):
    """A written candidate: a question with a recipe and no gold, as a writer proposes it."""
    return Candidate(
        id=identifier,
        format=fmt,
        kind=kind,
        text=f"question {identifier}",
        document=document,
        source="subagent",
        recipe=recipe,
    )


def stored(**fields):
    """A W-GURU query on certs.json whose one gold operation is POST /certificates/{name}/rotation; the fields given
    replace the defaults."""
    return Query(
        **{
            "id": "guru-0101",
            "workload": "w-guru",
            "doc": CERTS,
            "style": "human",
            "text": "which call rotates a certificate",
            "gold": (GoldOp(method="POST", path=ROTATION, files=(CERTS,), equivalents=()),),
            "gold_pointer": None,
            "author": "annotator-7",
            "scope": (CERTS,),
            "quartile": 3,
            **fields,
        }
    )


def counted(dropped):
    return {(row.format, row.kind, row.count) for row in dropped if row.count}


def test_confirmed_recipe_question_carries_the_script_gold(read_document):
    candidate = written("q1", "deep_fact", Recipe(op="value", paths=("$.spec.group",)))
    questions, _ = build_questions([candidate], read_document)
    expected = FieldGold(places=(Place(document=WIDGETS, pointer="/spec/group"),), answer="example.com")
    assert [(question.id, question.gold) for question in questions] == [("q1", expected)]


MIXED = [
    written("kept", "deep_fact", Recipe(op="value", paths=("$.spec.names.kind",))),
    written("no-node-1", "count_list", Recipe(op="count", paths=("$.spec.missing[*]",))),
    written("no-node-2", "count_list", Recipe(op="list", paths=("$.spec.owners[*]",))),
    written("present-key", "absent_null", Recipe(op="absent", key="group")),
]


def test_only_candidates_whose_gold_a_script_confirms_become_questions(read_document):
    questions, _ = build_questions(MIXED, read_document)
    assert [question.id for question in questions] == ["kept"]


def test_candidates_whose_gold_is_not_confirmed_are_dropped_and_counted_per_format_and_kind(read_document):
    _, dropped = build_questions(MIXED, read_document)
    assert counted(dropped) == {("crd", "count_list", 2), ("crd", "absent_null", 1)}


def test_confirmed_questions_keep_the_order_given(read_document):
    candidates = [
        written("c", "deep_fact", Recipe(op="value", paths=("$.spec.group",))),
        written("a", "count_list", Recipe(op="count", paths=("$.spec.versions[*]",))),
        written("b", "absent_null", Recipe(op="absent", key="scope")),
    ]
    questions, _ = build_questions(candidates, read_document)
    assert [question.id for question in questions] == ["c", "a", "b"]


def test_find_unit_recipe_selecting_one_object_is_kept_with_unit_gold(read_document):
    candidate = written("u1", "find_unit", Recipe(op="unit", paths=("$.spec.versions[1]",)))
    questions, dropped = build_questions([candidate], read_document)
    expected = UnitGold(places=(Place(document=WIDGETS, pointer="/spec/versions/1"),))
    assert ([(question.id, question.gold) for question in questions], counted(dropped)) == ([("u1", expected)], set())


def test_find_unit_recipe_selecting_a_scalar_is_dropped_and_counted_under_find_unit(read_document):
    candidate = written("u2", "find_unit", Recipe(op="unit", paths=("$.spec.group",)))
    questions, dropped = build_questions([candidate], read_document)
    assert (questions, counted(dropped)) == ([], {("crd", "find_unit", 1)})


def test_candidate_whose_document_is_missing_is_dropped(tmp_path):
    (tmp_path / "crd").mkdir()
    assert (tmp_path / "crd" / "missing.json").exists() is False
    candidate = written("q1", "deep_fact", Recipe(op="value", paths=("$.spec.group",)), document="crd/missing.json")
    questions, dropped = build_questions([candidate], reader_under(tmp_path))
    assert (questions, counted(dropped)) == ([], {("crd", "deep_fact", 1)})


def test_candidate_whose_document_is_corrupt_is_dropped(tmp_path):
    (tmp_path / "crd").mkdir()
    (tmp_path / "crd" / "broken.json").write_text("{not json", encoding="utf-8")
    candidate = written("q1", "deep_fact", Recipe(op="value", paths=("$.spec.group",)), document="crd/broken.json")
    questions, dropped = build_questions([candidate], reader_under(tmp_path))
    assert (questions, counted(dropped)) == ([], {("crd", "deep_fact", 1)})


def test_benchmark_row_becomes_a_fhir_candidate_with_the_benchmark_answer():
    row = BenchmarkRow(
        id="fab-001", plan_kind=BENCHMARK_KIND, text="What was the heart rate?", answer="72 bpm", document=PATIENT
    )
    assert [(candidate.format, candidate.gold) for candidate in from_benchmark([row])] == [
        ("fhir", BenchmarkGold(answer="72 bpm"))
    ]


def test_benchmark_question_keeps_its_answer_without_a_readable_document(read_document):
    row = BenchmarkRow(
        id="fab-002",
        plan_kind=BENCHMARK_KIND,
        text="What was the last glucose value?",
        answer="5.4 mmol/L",
        document="fhir/patient-not-written.json",
    )
    questions, _ = build_questions(from_benchmark([row]), read_document)
    assert [question.gold for question in questions] == [BenchmarkGold(answer="5.4 mmol/L")]


def test_written_fhir_question_the_script_cannot_confirm_is_dropped(read_document):
    candidate = written("fhir-top-up-1", "absent_null", Recipe(op="absent", key="gender"), fmt="fhir", document=PATIENT)
    questions, dropped = build_questions([candidate], read_document)
    assert (questions, counted(dropped)) == ([], {("fhir", "absent_null", 1)})


def test_stored_question_with_a_field_pointer_is_a_deep_fact_on_that_field(read_document):
    candidates = from_stored([stored(gold_pointer=OPERATION_ID_POINTER)], read_document)
    assert [(c.kind, c.format, c.gold.form, c.gold.places) for c in candidates] == [
        ("deep_fact", "openapi-small", "field", (Place(document=CERTS_NAME, pointer=OPERATION_ID_POINTER),))
    ]


def test_stored_question_with_a_field_pointer_is_one_candidate(read_document):
    assert len(from_stored([stored(gold_pointer=OPERATION_ID_POINTER)], read_document)) == 1


def test_stored_question_with_only_a_unit_finds_the_unit(read_document):
    candidates = from_stored([stored()], read_document)
    assert [(c.kind, c.gold.form, c.gold.places) for c in candidates] == [
        ("find_unit", "unit", (Place(document=CERTS_NAME, pointer=ROTATION_POINTER),))
    ]


def test_stored_question_whose_operation_the_document_lacks_is_dropped(read_document):
    lacking = stored(gold=(GoldOp(method="DELETE", path=ROTATION, files=(CERTS,), equivalents=()),))
    questions, dropped = build_questions(from_stored([lacking], read_document), read_document)
    assert (questions, counted(dropped)) == ([], {("openapi-small", "find_unit", 1)})


def test_stored_question_whose_field_pointer_names_nothing_is_dropped(read_document):
    pointing_nowhere = stored(gold_pointer=f"{ROTATION_POINTER}/x-retired")
    questions, dropped = build_questions(from_stored([pointing_nowhere], read_document), read_document)
    assert (questions, counted(dropped)) == ([], {("openapi-small", "deep_fact", 1)})


def test_scripted_record_becomes_a_field_gold_candidate():
    places = (Place(document=BOM, pointer="/components/0/name"),)
    record = ScriptedRecord(
        kind=SCRIPTED_KIND, document=BOM, text="Which component is first?", places=places, answer="left-pad"
    )
    assert [(c.format, c.gold) for c in from_scripted("cyclonedx", [record])] == [
        ("cyclonedx", FieldGold(places=places, answer="left-pad"))
    ]


def test_scripted_question_whose_place_is_gone_is_dropped(tmp_path):
    (tmp_path / "cyclonedx").mkdir()
    (tmp_path / BOM).write_text(json.dumps({"bomFormat": "CycloneDX", "components": []}), encoding="utf-8")
    places = (Place(document=BOM, pointer="/components/0/name"),)
    record = ScriptedRecord(
        kind=SCRIPTED_KIND, document=BOM, text="Which component is first?", places=places, answer="left-pad"
    )
    questions, dropped = build_questions(from_scripted("cyclonedx", [record]), reader_under(tmp_path))
    assert (questions, [row.count for row in dropped if row.count]) == ([], [1])


@pytest.mark.parametrize(
    ("kind", "recipe"),
    [
        pytest.param("absent_null", Recipe(op="value", paths=("$.spec.group",)), id="absent-null-asking-a-value"),
        pytest.param("deep_fact", Recipe(op="count", paths=("$.spec.versions[*]",)), id="deep-fact-asking-a-count"),
        pytest.param("count_list", Recipe(op="value", paths=("$.spec.group",)), id="count-list-asking-one-value"),
        pytest.param("find_unit", Recipe(op="value", paths=("$.spec.group",)), id="find-unit-asking-a-value"),
        pytest.param("join", Recipe(op="value", paths=("$.spec.group",)), id="join-over-one-path"),
    ],
)
def test_recipe_whose_shape_is_another_kind_is_dropped_and_counted_under_its_label(read_document, kind, recipe):
    # Each recipe here selects a node the document holds, so only the mismatch of shape and kind can drop it.
    assert recipe.op not in ("absent", "null") and recipe.paths
    questions, dropped = build_questions([written("m1", kind, recipe)], read_document)
    assert (questions, counted(dropped)) == ([], {("crd", kind, 1)})


def test_join_with_one_path_per_part_is_kept(read_document):
    candidate = written("j1", "join", Recipe(op="value", paths=("$.spec.group", "$.spec.names.kind")))
    questions, dropped = build_questions([candidate], read_document)
    assert ([question.id for question in questions], counted(dropped)) == (["j1"], set())


def test_a_yaml_date_is_read_as_the_text_it_was_written_as(tmp_path):
    (tmp_path / "w-guru").mkdir()
    (tmp_path / "w-guru" / "dated.yaml").write_text("info:\n  released: 2024-03-01\n  stamp: 2024-03-01T10:00:00Z\n")
    document = reader_under(tmp_path)("w-guru/dated.yaml")
    assert document == {"info": {"released": "2024-03-01", "stamp": "2024-03-01T10:00:00Z"}}
    json.dumps(document)
