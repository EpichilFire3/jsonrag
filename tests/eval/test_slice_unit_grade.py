"""The script grade of a find-the-unit reply (jsonrag_eval.slice_reply.script_grade on UnitGold): the attended run's dry
run met OpenAPI path keys that hold "#" themselves (`/#X-Amz-Target=Service.Operation`), and a reply naming that unit's
pointer was graded wrong because "#" was read as the file-set separator."""

import json

import pytest

from jsonrag_eval.question_gold import Place, UnitGold
from jsonrag_eval.slice_reply import script_grade

POINTER = "/paths/~1#X-Amz-Target=Service.DescribeCertificate/post"
GOLD = UnitGold(places=(Place(document="w-guru/service.yaml", pointer=POINTER),))


def reply(answer):
    return json.dumps({"answer": answer, "explanation": "the operation that describes a certificate"})


@pytest.mark.parametrize(
    ("answer", "grade"),
    [
        pytest.param(POINTER, "right", id="pointer-whose-key-holds-a-hash"),
        pytest.param(f"{POINTER}/responses", "right", id="node-under-the-unit"),
        pytest.param(f"w-guru/service.yaml#{POINTER}", "right", id="file-set-form"),
        pytest.param("/paths/~1#X-Amz-Target=Service.DescribeCertificate", "wrong", id="node-above-the-unit"),
        pytest.param("/paths/~1#X-Amz-Target=Service.DeleteCertificate/post", "wrong", id="another-unit"),
    ],
)
def test_unit_reply_is_graded_by_its_pointer(answer, grade):
    assert script_grade(GOLD, reply(answer)) == grade
