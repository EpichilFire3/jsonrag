"""Spend-cap launcher for P0-llm-frontier (added at this experiment's lock; not part of the copied harness).

The copied llm.py guards spend at USD 2.00; this card's hard cap is USD 1.50 of logged cost. This sets
llm.SPEND_CAP to 1.50 and then hands over to harness/run.py unchanged, with the same arguments.
Usage: python harness/cap_launch.py <arm.json> --tasks N --workers K
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import llm  # noqa: E402

llm.SPEND_CAP = 1.50
sys.argv = [os.path.join(HERE, "run.py")] + sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
