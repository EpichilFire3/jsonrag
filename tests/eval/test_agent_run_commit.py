"""The agent run records the commit it ran on: HEAD's sha, marked `+dirty` when a tracked file differs from it.

The expected sha is read with git from the checkout this test file is in, the checkout the run's code is in. Whether the
tree is dirty when the suite runs is not fixed, so the test accepts the sha with or without the mark and nothing else.
"""

import subprocess
from pathlib import Path

from jsonrag_eval.fhir_agent import head_commit


def checkout_head():
    """The commit HEAD points at in this test file's checkout, read with git."""
    completed = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=Path(__file__).parent,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def test_recorded_commit_is_the_sha_head_points_at():
    head = checkout_head()
    assert head_commit() in {head, f"{head}+dirty"}
