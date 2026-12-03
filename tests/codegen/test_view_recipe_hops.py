"""A view recipe can state that it follows two references, and then has the values behind the second one in the view
text; the default stays one (generalization spec, Failure 45).

A component's supplier is a reference to Acme, whose parent is a reference to Holding Co, so the parent's name is behind
the second reference. The view texts are read from a recording embedder, the external boundary, as
tests/retriever/test_view_text_limits.py reads them.
"""

import json

from jsonrag.protocols import Embedder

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


class RecordingEmbedder(Embedder):
    """Another embedder, with the texts of every document embed call kept."""

    def __init__(self, embedder):
        self._embedder = embedder
        self.texts = []

    @property
    def model(self):
        return self._embedder.model

    @property
    def revision(self):
        return self._embedder.revision

    @property
    def input_limit(self):
        return self._embedder.input_limit

    def count_tokens(self, texts, mode):
        return self._embedder.count_tokens(texts, mode)

    def embed(self, texts, mode):
        if mode == "document":
            self.texts.extend(texts)
        return self._embedder.embed(texts, mode)


def list_view_texts(bind_class, mapping, part, embedder, directory):
    """The view texts a build of DOCUMENT gives the embedder, under a mapping whose one view is the name and the part."""
    mapping["views"] = {"supplied": [{"kind": "display_name"}, part]}
    recorder = RecordingEmbedder(embedder)
    bind_class({"supplied.schema.json": SUPPLIED}, mapping, "supplied.schema.json")(
        json.dumps(DOCUMENT), embedder=recorder, cache_directory=directory
    )
    return recorder.texts


def test_view_part_that_follows_two_references_has_the_values_behind_the_second(
    bind_class, inventory_mapping, hash_embedder, tmp_path
):
    texts = list_view_texts(bind_class, inventory_mapping, {**PARENT_NAME, "hops": 2}, hash_embedder, tmp_path)
    assert any("Holding Co" in text for text in texts if "ruler" in text), texts


def test_view_part_follows_one_reference_by_default(bind_class, inventory_mapping, hash_embedder, tmp_path):
    texts = list_view_texts(bind_class, inventory_mapping, PARENT_NAME, hash_embedder, tmp_path)
    assert (any("ruler" in text for text in texts), any("Holding Co" in text for text in texts)) == (True, False)
