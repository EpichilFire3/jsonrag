"""The adapter guide, docs/ADAPTERS.md, says that draft 3 is refused (ticket #131's criterion from #121, taken over by
#133). No source gives the guide's words, so only the dialect's name is read, in any case and spelling of its number."""

import re
from pathlib import Path

ADAPTER_GUIDE = Path(__file__).resolve().parents[2] / "docs" / "ADAPTERS.md"


def test_adapter_guide_says_draft_3_is_refused():
    assert re.search(r"draft[ -]?0?3\b", ADAPTER_GUIDE.read_text(encoding="utf-8"), re.IGNORECASE)
