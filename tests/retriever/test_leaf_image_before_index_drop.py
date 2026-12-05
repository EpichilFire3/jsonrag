"""A leaf-table image written before the image got smaller still loads, and answers as the table that wrote it did.

The image under fixtures/ is the bytes `LeafTable(document).to_bytes()` returned before the change (base a84ed12),
with the document beside it; the answers file holds what that table answered. Nothing here is built by the code under
test: the image is loaded with `LeafTable.from_bytes` and its answers are compared with the recorded ones.
"""

import json
from pathlib import Path

import pytest

from jsonrag.leaf_table import LeafTable

FIXTURES = Path(__file__).parent / "fixtures"
IMAGE = FIXTURES / "leaf_image_before_index_drop.sqlite"
ANSWERS = json.loads((FIXTURES / "leaf_image_before_index_drop_answers.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def old_table():
    """The table of the image the code before the change wrote."""
    return LeafTable.from_bytes(IMAGE.read_bytes())


def test_image_saved_before_the_change_loads_with_every_row(old_table):
    assert len(old_table.rows) == ANSWERS["row_count"]


def test_image_saved_before_the_change_loads_with_its_keys(old_table):
    assert sorted(old_table.keys) == ANSWERS["keys"]


def test_image_saved_before_the_change_loads_with_its_addresses(old_table):
    assert sorted(old_table.addresses) == ANSWERS["addresses"]


@pytest.mark.parametrize("key", ["kind", "name", "age"])
def test_image_saved_before_the_change_counts_values_as_it_did(old_table, key):
    recorded = [tuple(pair) for pair in ANSWERS[f"count_values_{key}"]]
    assert [tuple(pair) for pair in old_table.count_values(key)] == recorded
