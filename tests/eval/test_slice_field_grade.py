"""The script grade of a field answer (jsonrag_eval.slice_reply.same): forms of a right answer the attended run's dry run
met from gpt-oss-20b, a list sent as its JSON text and a one-item list's item sent alone."""

import json

import pytest

from jsonrag_eval.slice_reply import same


@pytest.mark.parametrize(
    ("expected", "given", "is_same"),
    [
        pytest.param(
            ["applications", "argoproj.io"], json.dumps(["applications", "argoproj.io"]), True, id="list-as-json-text"
        ),
        pytest.param(
            ["applications", "argoproj.io"],
            json.dumps(["applications", "example.io"]),
            False,
            id="wrong-list-as-json-text",
        ),
        pytest.param(["/components/11"], "/components/11", True, id="one-item-list-given-alone"),
        pytest.param(["/components/11"], "/components/12", False, id="wrong-item-given-alone"),
        pytest.param(["a", "b"], "a", False, id="two-item-list-not-matched-by-one"),
        pytest.param(["not json ["], "not json [", True, id="text-that-is-not-json-stays-text"),
    ],
)
def test_field_answer_forms(expected, given, is_same):
    assert same(expected, given) is is_same
