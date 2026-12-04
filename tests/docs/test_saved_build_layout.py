"""The architecture document describes the parts of a saved build and their layout (MVP spec, Behaviour 18).

The spec fixes no wording, so the markers are the names the parts have inside the zip."""

from pathlib import Path

import pytest

ARCHITECTURE = Path(__file__).resolve().parents[2] / "docs" / "ARCHITECTURE.md"


@pytest.mark.parametrize(
    "part",
    [
        "manifest.json",
        "card.txt",
        "diagnostics.json",
        "views.json",
        "vectors.npy",
        "document.json",
        "graph.json",
        "renders.json",
        "meta.json",
        "leaves.sqlite",
    ],
)
def test_architecture_document_names_the_part_of_a_saved_build(part):
    assert part in ARCHITECTURE.read_text(encoding="utf-8")


def test_architecture_document_places_the_parts_of_a_document_in_its_own_directory():
    assert "documents/<n>/" in ARCHITECTURE.read_text(encoding="utf-8")
