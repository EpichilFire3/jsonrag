"""The per-cell summary the decision rule reads (CellSummary, one line of summaries.jsonl) and the
cell it names: a cell's id is its levels joined by dots, P.E.H.R.F, the embedded text left out where
it is null; recall@10 per 1k injected tokens is the summary's mean recall@10 over its mean injected
tokens at k = 10, times 1000; recall@5 on human-style queries comes from the human-style queries
alone (.spec/p1-retrieval-build.md, requirement 1; ticket #30, What to build; orchestrator ruling
R25 a, implementer ruling on per 1k as a ratio of means). CellSummary joins the member's CONTRACTS,
so the shared member-contract tests in test_per_query_row_contract.py run over it too."""

import pytest

from p1_retrieval.contracts import Cell


@pytest.mark.parametrize(
    ("levels", "expected"),
    [
        pytest.param(
            {
                "partition": "operation",
                "embedded_text": "full",
                "breadcrumb": "none",
                "retriever": "dense",
                "filter": "off",
            },
            "operation.full.none.dense.off",
            id="operation-cell",
        ),
        pytest.param(
            {
                "partition": "operation+component",
                "embedded_text": "terse",
                "breadcrumb": "long",
                "retriever": "bm25-ident",
                "filter": "on",
            },
            "operation+component.terse.long.bm25-ident.on",
            id="operation-component-cell",
        ),
        pytest.param(
            {
                "partition": "recursive-json",
                "embedded_text": None,
                "breadcrumb": "none",
                "retriever": "dense",
                "filter": "off",
            },
            "recursive-json.none.dense.off",
            id="null-embedded-text-left-out",
        ),
    ],
)
def test_cell_id_joins_the_levels_with_dots(levels, expected):
    assert Cell(**levels).id == expected


@pytest.mark.parametrize(
    ("recall", "tokens", "expected"),
    [
        pytest.param(0.90, 450.0, 2.0, id="recall-0.90-over-450-tokens"),
        pytest.param(0.50, 1000.0, 0.5, id="recall-0.50-over-1000-tokens"),
        pytest.param(0.0, 300.0, 0.0, id="no-recall"),
    ],
)
def test_recall_per_1k_injected_tokens(recall, tokens, expected, build_summary):
    summary = build_summary("operation.full.none.dense.off", recall=recall, tokens=tokens)
    assert summary.per_1k == pytest.approx(expected)


def test_human_recall_at_5_is_the_human_queries_recall_at_5(build_summary):
    summary = build_summary("operation.full.none.dense.off", recall=0.90, human_recall=0.60)
    assert summary.human_recall_at_5 == pytest.approx(0.60)


def test_human_recall_at_5_is_null_without_human_queries(build_summary):
    summary = build_summary("operation.full.none.dense.off", recall=0.90, human_recall=None)
    assert summary.human_recall_at_5 is None


def test_overall_row_holds_the_summarys_recall_at_10(build_summary):
    summary = build_summary("operation.full.none.dense.off", recall=0.85, human_recall=0.60)
    assert summary.overall.recall[10] == pytest.approx(0.85)
