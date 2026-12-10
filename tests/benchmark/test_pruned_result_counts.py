"""How many results of a list are pruned to their cap.

The seam is count_pruned of scripts/benchmark.py. A text of n words of "hello" is n o200k_base tokens. With no budget
the list budget is the 8,000-token budget less the card and the separators, and the results go in rank order, each up to
its cap. A result over the 4,000-token cap is pruned only when its share, or the budget left, is at least that cap;
otherwise it is sent as a stub. So the case that ranks two over-cap units alone counts one: the first is pruned to the
cap, and what is left of the list budget after it, the card and the separators is under the cap, so the second is a stub.
"""

import pytest


def read(operation_id, words):
    description = " ".join(["hello"] * words)
    return {
        "get": {"operationId": operation_id, "description": description, "responses": {"200": {"description": "Done"}}}
    }


REPORTS = {
    "openapi": "3.0.3",
    "info": {"title": "Reports", "version": "1.0.0"},
    "paths": {
        "/small": read("readSmall", 5),
        "/yearly": read("readYearly", 4500),
        "/monthly": read("readMonthly", 4500),
        "/tiny": read("readTiny", 1),
    },
}


@pytest.mark.parametrize(
    ("ranking", "pruned"),
    [
        pytest.param(("/small", "/tiny"), 0, id="none-over-the-cap"),
        pytest.param(("/small", "/yearly", "/tiny"), 1, id="one-over-the-cap"),
        pytest.param(("/yearly", "/monthly"), 1, id="two-over-the-cap"),
    ],
)
def test_results_of_a_list_pruned_to_their_cap_are_counted(benchmark_script, open_documents, ranking, pruned):
    scope = open_documents({"reports.json": REPORTS})
    positions = {entry.pointer: position for position, entry in enumerate(scope.operations)}
    ranked = [(positions[f"/paths/~1{path[1:]}/get"], 1.0 - 0.1 * rank) for rank, path in enumerate(ranking)]
    assert benchmark_script.count_pruned(scope, ranked) == pruned
