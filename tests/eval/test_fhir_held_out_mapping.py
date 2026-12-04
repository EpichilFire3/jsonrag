"""The held-out FHIR test asks with a stub embedder that ranks nothing (generalization spec, Behaviour 31; ticket criterion 3).

The test of a question that needs a link, which stated the rule of Addendum 1 requirement 49, is gone: requirement 60 of
Addendum 2 replaces it, and a question is not expressed only for the reasons that requirement lists
(tests/eval/test_fhir_question_groups.py). No FHIR data is read.
"""

from jsonrag_eval.fhir_transfer import StubEmbedder


def test_stub_embedder_gives_every_text_the_same_vector():
    rows = StubEmbedder().embed(["heart rate of the patient", "glucose in the last lab"], "document")
    assert rows[0].tolist() == rows[1].tolist()
