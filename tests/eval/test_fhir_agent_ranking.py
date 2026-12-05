"""The FHIR agent run builds every product with `ranking="lexical"`, so the baseline and the after run differ only in the
epic's other changes and neither embeds anything.
"""

from jsonrag_eval.fhir_agent import RANKING


def test_agent_run_ranks_lexically():
    assert RANKING == "lexical"
