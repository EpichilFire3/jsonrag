"""Each of the three graph partitions passes the product package's partition strategy conformance suite
(.spec/p1-retrieval-build.md, Behaviour 8; ticket criterion 9). The suite is
jsonrag.conformance.check_partition(strategy, graph), which returns None for a conforming strategy and raises
ConformanceError otherwise (tests/contracts/test_conformance_suites.py).

It runs here over every hand document of conftest.py, whose graphs the real adapter builds: 3.0, 2.0 and 3.1
documents, reference cycles and unresolved references, keys RFC 9535 escapes, empty and null values, and a
document without operations. The same suite over every W-GURU document is in test_w_guru_partitions.py.
"""

import pytest

from jsonrag.conformance import check_partition
from p1_retrieval.partitions import LeafPartition, OperationComponentPartition, OperationPartition


@pytest.mark.parametrize(
    "strategy",
    [
        pytest.param(OperationPartition, id="operation"),
        pytest.param(OperationComponentPartition, id="operation-component"),
        pytest.param(LeafPartition, id="leaf"),
    ],
)
def test_partition_conformance_suite_passes(strategy, hand_document, build_graph):
    graph = build_graph(hand_document.document, hand_document.name)
    assert check_partition(strategy(), graph) is None
