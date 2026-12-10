"""A view recipe can state that it follows two references, and then has the values behind the second one in the view
text; the default is one.

A component's supplier is a reference to Acme, whose parent is a reference to Holding Co, so the parent's name is behind
the second reference. The view texts are read from a recording embedder, the external boundary, as
tests/retriever/test_view_text_limits.py reads them.
"""

import importlib.util
import json
from pathlib import Path

# tests/retriever is on the path only when that directory was collected first, so the shared module is loaded by file.
_SPEC = importlib.util.spec_from_file_location(
    "retriever_matching_fixtures", Path(__file__).parent.parent / "retriever" / "matching_fixtures.py"
)
_MATCHING_FIXTURES = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MATCHING_FIXTURES)
RecordingEmbedder = _MATCHING_FIXTURES.RecordingEmbedder

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
SUPPLIED = {
    "$schema": DRAFT_2020_12,
    "type": "object",
    "properties": {
        "suppliers": {"type": "object"},
        "components": {
            "type": "array",
            "items": {"type": "object", "properties": {"name": {"type": "string"}, "supplier": {"type": "object"}}},
        },
    },
}
DOCUMENT = {
    "suppliers": {
        "acme": {"name": "Acme", "parent": {"$ref": "#/suppliers/holding"}},
        "holding": {"name": "Holding Co"},
    },
    "components": [{"name": "ruler", "supplier": {"$ref": "#/suppliers/acme"}}],
}
PARENT_NAME = {"kind": "values", "path": "$.supplier.parent.name", "prefix": "Parent: "}


def list_view_texts(bind_class, mapping, part, embedder, directory, **settings):
    """The view texts a build of DOCUMENT gives the embedder, under a mapping whose one view is the name and the part.

    `settings` are further Retriever settings, given to the build as they are.
    """
    mapping["views"] = {"supplied": [{"kind": "display_name"}, part]}
    recorder = RecordingEmbedder(embedder)
    bind_class({"supplied.schema.json": SUPPLIED}, mapping, "supplied.schema.json")(
        json.dumps(DOCUMENT), embedder=recorder, cache_directory=directory, **settings
    )
    return recorder.list_texts("document")


def test_view_part_that_follows_two_references_has_the_values_behind_the_second(
    bind_class, inventory_mapping, hash_embedder, tmp_path
):
    texts = list_view_texts(bind_class, inventory_mapping, {**PARENT_NAME, "hops": 2}, hash_embedder, tmp_path)
    assert any("Holding Co" in text for text in texts if "ruler" in text), texts


def test_view_part_follows_one_reference_by_default(bind_class, inventory_mapping, hash_embedder, tmp_path):
    # The rest-of-document unit holds the suppliers, Holding Co among them, so it is off: only the view recipe is read.
    texts = list_view_texts(
        bind_class,
        inventory_mapping,
        PARENT_NAME,
        hash_embedder,
        tmp_path,
        whole_document=False,
        rest_unit=False,
        result_cap=10,
    )
    assert (any("ruler" in text for text in texts), any("Holding Co" in text for text in texts)) == (True, False)
