"""Run 1's columns, shared by the tests that answer questions through them (tests/eval/test_rerun_columns.py and
test_rerun_parse_retry.py).

The columns are jsonrag_eval.rerun_columns.Columns over the small fixture documents of sweep_fixtures: the standard
choices of slice_fixtures and the shipped product setting chosen for openapi-small. No key, no network, no real corpus.
"""

from slice_fixtures import CHOICES
from sweep_fixtures import build_sweeper

from jsonrag_eval.rerun_columns import Columns
from jsonrag_eval.rerun_product import SHIPPED_SETTING
from jsonrag_eval.rerun_sweep import ProductChoice, ProductChoices

PRODUCT = ProductChoices(
    choices=(ProductChoice(format="openapi-small", setting=SHIPPED_SETTING, basis="tuned", every_field=1.0, wins=None),)
)


def build_columns(directory, embedder, class_for=None):
    """Run 1's columns over the fixture documents under directory; class_for replaces how a jsonrag rung is built."""
    sweeper = build_sweeper(directory, embedder, class_for=class_for)
    scratch = directory / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    return Columns(sweeper, CHOICES, PRODUCT, directory / "corpus", scratch)
