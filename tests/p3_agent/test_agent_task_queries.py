"""The new W-BIG agent-task queries as committed (.epf3/spec/p3-agent-card.md, requirement 15; ticket #100 criterion 1).

About 80 new W-BIG tasks enter the corpus: 40 needing two operations and 40 needing three. The corpus README gives them
ids from -101 onward per specification (each specification's first 100 queries being the earlier ones), and the kinds
two-op and three-op. They are read from the corpus annotations (eval/corpus/annotations/w-big) through load_queries, the
built corpus not being needed. Whether eval/corpus/verify.py accepts them is a run of verify.py over the built corpus,
which writes data/VALIDATION.json, and is not a test here.
"""

import re
from collections import Counter

import pytest
from agent_task_files import ANNOTATIONS

from jsonrag_eval.queries import load_queries

FIRST_AGENT_TASK_NUMBER = 101
TRAILING_NUMBER = re.compile(r"(\d+)$")


@pytest.fixture(scope="module")
def new_w_big_queries():
    """The W-BIG queries of the annotations whose id ends in a number of 101 or more."""
    return [
        query
        for query in load_queries("w-big", root=ANNOTATIONS)
        if int(TRAILING_NUMBER.search(query.id).group(1)) >= FIRST_AGENT_TASK_NUMBER
    ]


def test_new_w_big_queries_number_40_at_two_operations_and_40_at_three(new_w_big_queries):
    assert Counter(len(query.gold) for query in new_w_big_queries) == {2: 40, 3: 40}


def test_new_w_big_queries_are_of_kind_two_op_and_three_op(new_w_big_queries):
    assert Counter(query.kind for query in new_w_big_queries) == {"two-op": 40, "three-op": 40}
