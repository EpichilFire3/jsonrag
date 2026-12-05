"""The adapter guide, docs/ADAPTERS.md, says that draft 3 is refused. The guide is free to choose its words, so only
the dialect's name is read, in any case and spelling of its number."""

import re
from pathlib import Path

ADAPTER_GUIDE = Path(__file__).resolve().parents[2] / "docs" / "ADAPTERS.md"


def test_adapter_guide_says_draft_3_is_refused():
    assert re.search(r"draft[ -]?0?3\b", ADAPTER_GUIDE.read_text(encoding="utf-8"), re.IGNORECASE)
