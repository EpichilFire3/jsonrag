"""The Postman screen's view numbers reach the derive command (generalization spec, Behaviour 6 and 33; ticket
criterion 2: "a changed view number is applied").

Behaviour 6 gives a unit with 20 or more words of prose three views and a unit with fewer one short view of at most 64
tokens; these are derive's two view numbers, which patched_numbers replaces for a block (ledger ruling). The inputs are
the catalogs of derive_cases.py: four-word summaries in the catalog, 40-word summaries in the long one. The token limit
is passed as 64 throughout, so only the word number moves. The mapping is read as the JSON the command writes.
"""

import json

from derive_cases import CATALOG, LONG_CATALOG, derive_case

from jsonrag_eval.postman_transfer import patched_numbers


def count_views(output):
    return len(json.loads(output.read_text(encoding="utf-8"))["views"])


def test_raised_word_number_gives_long_prose_units_one_view(project, no_hosted_endpoint):
    # 40 words of prose, under a threshold of 50: one short view, where the default 20 gives three.
    with patched_numbers(50, 64):
        output = derive_case(project, LONG_CATALOG)
    assert count_views(output) == 1


def test_lowered_word_number_gives_short_prose_units_three_views(project, no_hosted_endpoint):
    # Four words of prose, over a threshold of 3: three views, where the default 20 gives one.
    with patched_numbers(3, 64):
        output = derive_case(project, CATALOG)
    assert count_views(output) == 3
