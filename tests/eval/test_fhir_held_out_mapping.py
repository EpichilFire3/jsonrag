"""The held-out FHIR test asks only what the mapping the derive command wrote can ask, as it wrote it, with a stub
embedder that ranks nothing (generalization spec, Behaviour 31 and Addendum 1 requirement 49; ticket criterion 3).

Requirement 49: a question template that needs a field the command never writes (a link, inherited context, a component
schema) counts as not expressed, with that field as its reason. A derived mapping holds no links (requirement 10), so
the mapping here is the one the command writes for the small catalog of tests/codegen/derive_cases.py, loaded from its
file unedited; no FHIR data is read. The reason is read for the field's name, in any case.
"""

import json

import pytest
from codegen.derive_cases import CATALOG

from jsonrag.derive import write_mapping
from jsonrag.mapping import load_mapping
from jsonrag_eval.fhir_transfer import StubEmbedder, needs_links
from jsonrag_eval.scripted_questions import NotExpressed


@pytest.fixture
def derived_mapping(tmp_path, no_hosted_endpoint):
    """The catalog's mapping as the derive command wrote it, loaded from the file."""
    for name, content in CATALOG.files.items():
        (tmp_path / name).write_text(json.dumps(content), encoding="utf-8")
    samples = []
    for name, document in CATALOG.samples.items():
        path = tmp_path / name
        path.write_text(json.dumps(document), encoding="utf-8")
        samples.append(path)
    output = write_mapping(str(tmp_path / CATALOG.metaschema), samples, tmp_path / "derived.mapping.json")
    return load_mapping(output)


def test_link_question_on_the_derived_mapping_is_not_expressed_naming_the_link(derived_mapping):
    with pytest.raises(NotExpressed, match=r"(?i)\blinks?\b"):
        needs_links(derived_mapping, "the encounter a lab event belongs to")


def test_stub_embedder_gives_every_text_the_same_vector():
    rows = StubEmbedder().embed(["heart rate of the patient", "glucose in the last lab"], "document")
    assert rows[0].tolist() == rows[1].tolist()
