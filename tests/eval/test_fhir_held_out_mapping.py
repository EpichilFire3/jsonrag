"""The held-out FHIR test asks with a stub embedder that ranks nothing: every text gets the same vector.

The groups its questions fall in are tested in tests/eval/test_fhir_question_groups.py. No FHIR data is read.
"""

from jsonrag_eval.fhir_transfer import StubEmbedder


def test_stub_embedder_gives_every_text_the_same_vector():
    rows = StubEmbedder().embed(["heart rate of the patient", "glucose in the last lab"], "document")
    assert rows[0].tolist() == rows[1].tolist()
