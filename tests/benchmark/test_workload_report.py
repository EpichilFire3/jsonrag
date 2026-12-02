"""What the benchmark's report says of each workload, from counts given by hand (core-promotion spec, Verification and
Addenda 1 and 2): the results pruned to their cap and the lists that hold one, and for W-SOC direct search's recall@10
beside default matching and bm25-default, reported and not gated.
"""

import re

import pytest


def read_numbers(text):
    return set(re.findall(r"\d+(?:[.,]\d+)*", text))


@pytest.fixture
def read_lines(read_table_rows):
    """The rows of the report's tables, each as one lowercase line."""

    def read(report):
        return [" | ".join(cells).lower() for _, cells in read_table_rows(report)]

    return read


@pytest.mark.parametrize(
    ("workload", "dense", "hybrid"),
    [
        pytest.param("w-soc", {"37", "23"}, {"41", "29"}, id="w-soc"),
        pytest.param("w-guru", {"53", "31"}, {"59", "43"}, id="w-guru"),
        pytest.param("w-big", {"71", "61"}, {"83", "67"}, id="w-big"),
    ],
)
def test_report_counts_the_pruned_results_and_the_lists_that_hold_one_per_workload(
    report_on, count, read_lines, workload, dense, hybrid
):
    counted = [
        count("w-soc", dense=(37, 23), hybrid=(41, 29)),
        count("w-guru", dense=(53, 31), hybrid=(59, 43)),
        count("w-big", dense=(71, 61), hybrid=(83, 67)),
    ]
    lines = [line for line in read_lines(report_on(counted=counted)) if workload in line]
    of_dense = any("dense" in line and dense <= read_numbers(line) for line in lines)
    of_hybrid = any("hybrid" in line and hybrid <= read_numbers(line) for line in lines)
    assert (of_dense, of_hybrid) == (True, True)


def test_report_says_why_a_workload_was_not_counted(benchmark_script, report_on, count):
    failed = benchmark_script.Failed(document="w-big", reason="the cache lacks 12 vectors")
    report = report_on(counted=[count("w-soc"), count("w-guru"), failed])
    assert [line for line in report.splitlines() if "w-big" in line.lower() and "the cache lacks 12 vectors" in line]


def test_report_gives_the_mean_recall_of_direct_search_on_w_soc(report_on, read_lines):
    # The mean of 1.0, 0.5, 0.0 and 1.0 is 0.625. Every other figure's mean is 0.5.
    direct = [line for line in read_lines(report_on()) if "direct search" in line]
    assert [re.search(r"\b0\.62", line) is not None for line in direct] == [True]


@pytest.mark.parametrize(
    ("figure", "labels"),
    [
        pytest.param("0.806", ("hybrid", "bge-small", "equal weight"), id="bge-small-hybrid"),
        pytest.param("0.691", ("dense", "bge-small"), id="bge-small-dense"),
        pytest.param("0.755", ("hybrid", "bge-base"), id="bge-base-hybrid"),
        pytest.param("0.708", ("dense", "bge-base"), id="bge-base-dense"),
        pytest.param("0.831", ("bm25-default",), id="bm25-default"),
    ],
)
def test_report_sets_each_recorded_figure_beside_direct_search(report_on, read_lines, figure, labels):
    recorded = [line for line in read_lines(report_on()) if figure in read_numbers(line)]
    assert [[label for label in labels if label not in line] for line in recorded] == [[]]


def test_report_marks_the_w_soc_figures_as_reported_not_gated(report_on):
    text = " ".join(report_on().lower().split())
    assert re.search(r"\breported\W+(?:and\W+)?not gated\b", text) is not None
