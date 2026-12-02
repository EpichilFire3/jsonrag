"""The benchmark's verdict on each scale budget, from figures given by hand (core-promotion spec, Technical constraints):
cold-cache build at most 15 minutes, warm-cache build at most 3 minutes, ranking p95 at most 250 ms, retrieve p95 with a
cold memo at most 1 s, peak memory at most 3 GB, for github_api and stripe.

No build is measured here. A GB is 1024^3 bytes. The spec fixes no unit for a measured value, so a value is looked for in
each unit it could be given in.
"""

import re

import pytest

GITHUB = "github_api.github.com.json"
STRIPE = "stripe_spec3.json"

one_over_budget = pytest.mark.parametrize(
    "change",
    [
        pytest.param({"cold": 901.0}, id="cold-build-over-15-minutes"),
        pytest.param({"warm": 181.0}, id="warm-build-over-3-minutes"),
        pytest.param({"ranking": 0.251}, id="ranking-over-250-ms"),
        pytest.param({"retrieve": 1.001}, id="retrieve-over-1-s"),
        pytest.param({"peak": 3_221_225_473}, id="memory-over-3-gb"),
    ],
)


def test_figures_at_their_budgets_miss_none(benchmark_script, measure):
    assert benchmark_script.list_missed([measure(GITHUB), measure(STRIPE)]) == []


@one_over_budget
def test_figure_over_its_budget_is_the_one_missed(benchmark_script, measure, change):
    missed = benchmark_script.list_missed([measure(GITHUB), measure(STRIPE, **change)])
    assert [(STRIPE in line, GITHUB in line) for line in missed] == [(True, False)]


def test_document_that_was_not_measured_is_missed(benchmark_script, measure):
    failed = benchmark_script.Failed(document=STRIPE, reason="the worker was killed")
    missed = benchmark_script.list_missed([measure(GITHUB), failed])
    assert {(STRIPE in line, GITHUB in line) for line in missed} == {(True, False)}


@pytest.fixture
def read_verdicts(read_table_rows):
    """Every pass or fail in the report's tables, as (verdict, the documents it is for, its row and column title)."""

    def read(report):
        verdicts = []
        for header, cells in read_table_rows(report):
            for title, cell in zip(header, cells, strict=True):
                around = " | ".join([title, *cells])
                documents = tuple(document for document in (GITHUB, STRIPE) if document in around)
                verdicts += [(word, documents, around) for word in re.findall(r"\b(pass|fail)", cell.lower())]
        return verdicts

    return read


@pytest.mark.parametrize(
    ("budget", "change"),
    [
        pytest.param("Build, cold cache", {"cold": 1200.0}, id="cold-build"),
        pytest.param("Build, warm cache", {"warm": 240.0}, id="warm-build"),
        pytest.param("Ranking p95", {"ranking": 0.375}, id="ranking"),
        pytest.param("retrieve p95, cold memo", {"retrieve": 2.0}, id="retrieve"),
        pytest.param("Peak memory", {"peak": 4_294_967_296}, id="memory"),
    ],
)
def test_report_gives_each_document_its_own_verdict_on_a_budget(report_on, measure, read_verdicts, budget, change):
    verdicts = read_verdicts(report_on(results=[measure(GITHUB), measure(STRIPE, **change)]))
    on_budget = sorted((word, documents) for word, documents, around in verdicts if budget in around)
    assert on_budget == [("fail", (STRIPE,)), ("pass", (GITHUB,))]


@pytest.mark.parametrize(
    ("change", "limit", "value"),
    [
        pytest.param({"cold": 1200.0}, "at most 15 minutes", r"20|1,?200", id="cold-build-20-minutes"),
        pytest.param({"warm": 240.0}, "at most 3 minutes", r"4|240", id="warm-build-4-minutes"),
        pytest.param({"ranking": 0.375}, "at most 250 ms", r"375|0\.375|0\.38", id="ranking-375-ms"),
        pytest.param({"retrieve": 2.0}, "at most 1 s", r"2|2,?000", id="retrieve-2-s"),
        pytest.param({"peak": 4_294_967_296}, "at most 3 GB", r"4|4,?096", id="memory-4-gb"),
    ],
)
def test_report_sets_the_measured_value_beside_its_budget(report_on, measure, read_verdicts, change, limit, value):
    verdicts = read_verdicts(report_on(results=[measure(GITHUB), measure(STRIPE, **change)]))
    missed = [around for word, _, around in verdicts if word == "fail"]
    stated = re.compile(rf"(?<![\d.,])(?:{value})(?!\d)")
    assert [(limit in around, stated.search(around) is not None) for around in missed] == [(True, True)]


def test_report_passes_all_five_budgets_of_both_documents_at_their_limits(report_on, read_verdicts):
    verdicts = sorted((word, documents) for word, documents, _ in read_verdicts(report_on()))
    assert verdicts == [("pass", (GITHUB,))] * 5 + [("pass", (STRIPE,))] * 5


def test_report_gives_no_pass_to_a_document_that_was_not_measured(benchmark_script, report_on, measure, read_verdicts):
    failed = benchmark_script.Failed(document=STRIPE, reason="the worker was killed")
    verdicts = read_verdicts(report_on(results=[measure(GITHUB), failed]))
    assert [documents for word, documents, _ in verdicts if word == "pass"] == [(GITHUB,)] * 5
