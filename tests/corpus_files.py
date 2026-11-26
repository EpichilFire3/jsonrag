"""Hand-written corpus files shared by the eval and p2 tests."""

import json


def write_rows(path, rows):
    """One JSON Lines corpus file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
