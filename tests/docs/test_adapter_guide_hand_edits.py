"""The adapter guide, docs/ADAPTERS.md, lists the hand edits of each shipped mapping (generalization spec, Behaviour 11:
"Each is the output of the derive command with every hand edit listed"; ticket #139 criterion 2).

No source gives the guide's words, so only markers the ticket and the surface name are read, in any case: the phrase
"hand edit" the ticket uses, and the file name of each shipped mapping. Whether each edit states why the derive command
could not write it has no marker, and is not asserted (ledger ruling).
"""

import re
from pathlib import Path

import pytest

ADAPTER_GUIDE = Path(__file__).resolve().parents[2] / "docs" / "ADAPTERS.md"


def test_adapter_guide_lists_hand_edits():
    assert re.search(r"hand[- ]edit", ADAPTER_GUIDE.read_text(encoding="utf-8"), re.IGNORECASE)


@pytest.mark.parametrize(
    "mapping_file",
    [
        pytest.param("postman_2_1.json", id="postman-2.1"),
        pytest.param("cyclonedx_1_5.json", id="cyclonedx-1.5"),
        pytest.param("sarif_2_1_0.json", id="sarif-2.1.0"),
        pytest.param("kubernetes_crd_v1.json", id="kubernetes-crd-v1"),
    ],
)
def test_adapter_guide_names_each_shipped_mapping(mapping_file):
    assert mapping_file.lower() in ADAPTER_GUIDE.read_text(encoding="utf-8").lower()
