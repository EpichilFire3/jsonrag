"""The committed files the P3-agent task set tests read, by their path in the checkout: the frozen task sets, phase 0's
40 tasks, P2's 116 request tasks and the corpus annotations."""

from pathlib import Path

CHECKOUT = Path(__file__).resolve().parents[2]
FROZEN_TASK_SETS = CHECKOUT / "experiments" / "phase_3" / "P3-agent" / "task_sets.json"
PHASE_0_TASK_FILE = CHECKOUT / "experiments" / "phase_0" / "P0-llm-screen" / "harness" / "tasks.json"
P2_TASK_FILE = CHECKOUT / "experiments" / "phase_2" / "P2-assembly" / "request_tasks.json"
ANNOTATIONS = CHECKOUT / "eval" / "corpus" / "annotations"
