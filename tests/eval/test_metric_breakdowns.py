"""Metrics break down per workload, query style, size quartile, overlap bin, identifier flag, author and,
for W-BIG, specification. The overlap bin is the share of a query's content words found in its gold
operation's path, operationId or summary (0 to 0.2, 0.2 to 0.5, above 0.5); the identifier flag says the
query contains the gold operationId or a literal path. The evaluation package computes both from the
query and the document; they are not annotations. Recall@k, MRR and pointer recall (on queries with a gold
pointer) appear for every group (.spec/p1-harness-core.md, requirement 21; ticket criterion 7).

Orchestrator ruling R13 fixes the two computed strata. Overlap (R13a): the distinct content words of the
query (split at case and digit changes and non-letters, lower-cased, two or more letters, minus bm25s's
English stopwords, no plural folding) found among the words of the gold operations' path segments,
operationIds and summaries, all gold operations together. Identifier flag (R13b, Strata.has_identifier,
reported as "identifier"): a gold operationId as a whole token in any case, or a literal path matching a
gold path template, a template parameter matching one concrete segment. A share of exactly 0.5 lies in
"0.2 to 0.5", because the next bin is "above 0.5".

The gold rotation operation's words are certificates, name and rotation (path), rotate and certificate
(operationId), and rotate, signing and certificates (summary).
"""

import pytest

from jsonrag_eval.queries import GoldOp, Query
from jsonrag_eval.scoring import Score, Strata, report, stratify

CERTS = "certs.json"
ROTATION = "/certificates/{name}/rotation"
CERTIFICATE = "/certificates/{name}"

CERTS_DOCUMENT = {
    "info": {"title": "Certificate authority", "version": "2.1.0"},
    "openapi": "3.0.3",
    "paths": {
        CERTIFICATE: {
            "get": {
                "operationId": "showCertificate",
                "responses": {"200": {"description": "Found"}},
                "summary": "show issuer details",
            },
        },
        ROTATION: {
            "post": {
                "operationId": "rotateCertificate",
                "responses": {"202": {"description": "Accepted"}},
                "summary": "rotate signing certificates",
            },
        },
    },
}


def certs_query(text, **fields):
    """A query whose one gold operation is POST /certificates/{name}/rotation in certs.json; the fields
    given replace the defaults."""
    return Query(
        **{
            "id": "guru-0101",
            "workload": "w-guru",
            "doc": CERTS,
            "style": "human",
            "text": text,
            "gold": (GoldOp(method="POST", path=ROTATION, files=(CERTS,), equivalents=()),),
            "gold_pointer": None,
            "author": "annotator-7",
            "scope": (CERTS,),
            "quartile": 3,
            **fields,
        }
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("zebra quokka narwhal", "0 to 0.2", id="none-of-three-found"),
        pytest.param("rotate zebra quokka narwhal okapi axolotl", "0 to 0.2", id="one-of-six-found"),
        pytest.param("rotate zebra quokka narwhal", "0.2 to 0.5", id="one-of-four-found"),
        pytest.param("rotate zebra", "0.2 to 0.5", id="exactly-half-found"),
        pytest.param("rotate signing zebra", "above 0.5", id="two-of-three-found"),
        pytest.param("rotate signing certificates", "above 0.5", id="every-word-found"),
        pytest.param("rotation zebra", "0.2 to 0.5", id="half-found-in-the-path"),
        pytest.param("certificate zebra", "0.2 to 0.5", id="half-found-in-the-operation-id-words"),
        pytest.param("rotations zebra quokka", "0 to 0.2", id="plural-not-folded"),
        pytest.param("rotateSigning zebra", "above 0.5", id="word-split-at-a-case-change"),
        pytest.param("rotate signing zebra the and", "above 0.5", id="stopwords-left-out"),
        pytest.param("rotate signing zebra x", "above 0.5", id="one-letter-word-left-out"),
        pytest.param("rotate rotate zebra", "0.2 to 0.5", id="repeated-word-counted-once"),
    ],
)
def test_overlap_bin_is_the_share_of_query_content_words_found_in_the_gold_operation(text, expected):
    strata = stratify(certs_query(text), {CERTS: CERTS_DOCUMENT})
    assert strata.overlap == expected


def test_overlap_counts_words_found_in_any_gold_operation():
    # "issuer" is a word of the second gold operation's summary only: one of two content words found.
    query = certs_query(
        "issuer zebra",
        gold=(
            GoldOp(method="POST", path=ROTATION, files=(CERTS,), equivalents=()),
            GoldOp(method="GET", path=CERTIFICATE, files=(CERTS,), equivalents=()),
        ),
    )
    strata = stratify(query, {CERTS: CERTS_DOCUMENT})
    assert strata.overlap == "0.2 to 0.5"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("how do I call rotateCertificate", True, id="names-the-operation-id"),
        pytest.param("how do I call ROTATECERTIFICATE", True, id="names-the-operation-id-in-another-case"),
        pytest.param("how do I call rotateCertificates", False, id="operation-id-inside-a-longer-token"),
        pytest.param("post to /certificates/{name}/rotation", True, id="names-the-path-template"),
        pytest.param("post to /certificates/webtls/rotation", True, id="concrete-path-matching-the-template"),
        pytest.param("post to /certificates/web/tls/rotation", False, id="two-segments-for-one-parameter"),
        pytest.param("get /certificates/webtls", False, id="path-of-an-operation-that-is-not-gold"),
        pytest.param("rotate signing certificates", False, id="names-neither"),
    ],
)
def test_identifier_flag_is_set_by_the_gold_operation_id_or_a_literal_path(text, expected):
    strata = stratify(certs_query(text), {CERTS: CERTS_DOCUMENT})
    assert strata.has_identifier is expected


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        pytest.param("workload", "w-rest", id="workload"),
        pytest.param("style", "benchmark", id="query-style"),
        pytest.param("author", "annotator-9", id="author"),
        pytest.param("quartile", 4, id="size-quartile"),
    ],
)
def test_stratum_takes_its_value_from_the_query(field, expected):
    query = certs_query(
        "rotate signing certificates",
        workload="w-rest",
        style="benchmark",
        author="annotator-9",
        quartile=4,
    )
    strata = stratify(query, {CERTS: CERTS_DOCUMENT})
    assert getattr(strata, field) == expected


def test_query_outside_w_big_falls_in_no_specification_group():
    strata = stratify(certs_query("rotate signing certificates", workload="w-guru"), {CERTS: CERTS_DOCUMENT})
    assert strata.specification is None


@pytest.fixture
def scored():
    """Four scored queries at k 1 and 5. Two W-GURU queries without a specification, the second without a
    gold pointer; two W-BIG queries, one specification each, the first without a size quartile, the
    second without a gold pointer. Only the W-BIG queries are multi-operation, so only they carry a
    full-set measure."""
    return [
        (
            Strata(
                workload="w-guru",
                style="llm",
                quartile=1,
                overlap="0 to 0.2",
                has_identifier=False,
                author="ann",
                specification=None,
            ),
            Score(
                query="guru-1",
                recall={1: 1.0, 5: 1.0},
                full_set=None,
                reciprocal_rank=1.0,
                pointer={1: True, 5: True},
            ),
        ),
        (
            Strata(
                workload="w-guru",
                style="human",
                quartile=2,
                overlap="above 0.5",
                has_identifier=True,
                author="bo",
                specification=None,
            ),
            Score(query="guru-2", recall={1: 0.0, 5: 1.0}, full_set=None, reciprocal_rank=0.5, pointer=None),
        ),
        (
            Strata(
                workload="w-big",
                style="llm",
                quartile=None,
                overlap="0.2 to 0.5",
                has_identifier=False,
                author="ann",
                specification="kubernetes.json",
            ),
            Score(
                query="big-1",
                recall={1: 0.0, 5: 0.0},
                full_set={1: False, 5: False},
                reciprocal_rank=0.0,
                pointer={1: False, 5: True},
            ),
        ),
        (
            Strata(
                workload="w-big",
                style="benchmark",
                quartile=2,
                overlap="0 to 0.2",
                has_identifier=False,
                author="cy",
                specification="stripe.json",
            ),
            Score(
                query="big-2",
                recall={1: 1.0, 5: 1.0},
                full_set={1: True, 5: True},
                reciprocal_rank=1.0,
                pointer=None,
            ),
        ),
    ]


def breakdown(rows, by):
    """The rows of one breakdown, by group."""
    return {row.group: row for row in rows if row.by == by}


def test_report_breaks_metrics_down_by_every_stratum(scored):
    rows = report(scored)
    assert {row.by for row in rows} == {
        "workload",
        "style",
        "quartile",
        "overlap",
        "identifier",
        "author",
        "specification",
    }


@pytest.mark.parametrize(
    ("by", "expected"),
    [
        pytest.param("workload", {"w-guru": 2, "w-big": 2}, id="workload"),
        pytest.param("style", {"llm": 2, "human": 1, "benchmark": 1}, id="query-style"),
        pytest.param("overlap", {"0 to 0.2": 2, "0.2 to 0.5": 1, "above 0.5": 1}, id="overlap-bin"),
        pytest.param("author", {"ann": 2, "bo": 1, "cy": 1}, id="author"),
        pytest.param("specification", {"kubernetes.json": 1, "stripe.json": 1}, id="w-big-specification"),
    ],
)
def test_report_counts_the_queries_of_each_group(scored, by, expected):
    rows = breakdown(report(scored), by)
    assert {group: row.queries for group, row in rows.items()} == expected


@pytest.mark.parametrize(
    ("by", "expected"),
    [
        pytest.param("workload", {"w-guru": 0.75, "w-big": 0.5}, id="workload"),
        pytest.param("style", {"llm": 0.5, "human": 0.5, "benchmark": 1.0}, id="query-style"),
        pytest.param("overlap", {"0 to 0.2": 1.0, "0.2 to 0.5": 0.0, "above 0.5": 0.5}, id="overlap-bin"),
        pytest.param("author", {"ann": 0.5, "bo": 0.5, "cy": 1.0}, id="author"),
        pytest.param("specification", {"kubernetes.json": 0.0, "stripe.json": 1.0}, id="w-big-specification"),
    ],
)
def test_report_takes_the_mean_reciprocal_rank_of_each_group(scored, by, expected):
    rows = breakdown(report(scored), by)
    assert {group: row.mrr for group, row in rows.items()} == pytest.approx(expected)


@pytest.mark.parametrize(
    ("by", "expected"),
    [
        pytest.param("quartile", [(1, pytest.approx(1.0)), (2, pytest.approx(0.75))], id="size-quartile"),
        pytest.param("identifier", [(1, pytest.approx(0.5)), (3, pytest.approx(0.6666667))], id="identifier-flag"),
    ],
)
def test_report_groups_a_non_text_stratum_by_its_value(scored, by, expected):
    # The text a quartile or a flag takes as its group name is not specified. Each group here holds a
    # different number of queries, so the rows are told apart by (queries, MRR); the query without a size
    # quartile belongs to no quartile group.
    rows = breakdown(report(scored), by)
    assert sorted((row.queries, row.mrr) for row in rows.values()) == expected


def test_report_takes_the_mean_recall_at_each_k(scored):
    rows = breakdown(report(scored), "workload")
    assert rows["w-guru"].recall == pytest.approx({1: 0.5, 5: 1.0})


def test_report_takes_pointer_recall_over_queries_with_a_gold_pointer_only(scored):
    rows = breakdown(report(scored), "workload")
    assert rows["w-guru"].pointer_recall == pytest.approx({1: 1.0, 5: 1.0})


def test_report_takes_the_full_set_measure_over_multi_operation_queries_only(scored):
    rows = breakdown(report(scored), "overlap")
    assert rows["0 to 0.2"].full_set == pytest.approx({1: 1.0, 5: 1.0})
