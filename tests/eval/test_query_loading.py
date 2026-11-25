"""Queries and gold labels load from the pinned corpus. A query's scope is its doc: one file, or for W-SOC a
domain directory whose service files are searched together. gold_ops are [METHOD, path] in the query's one
document; for W-SOC the gold comes from gold_ops_resolved.jsonl, where each gold operation names the
service file or files it may belong to (110 of 2,484 name two or three). A missing corpus is reported
rather than read as empty (.spec/p1-harness-core.md, requirement 21; ticket criterion 8).

Every behaviour is checked on hand-written corpora under tmp_path, each holding only the files its workload needs to
load: queries.jsonl; query_meta.jsonl for W-GURU, W-BIG and W-PM; gold_equiv.jsonl for W-GURU and W-BIG; sample.json for
W-GURU; gold_ops_resolved.jsonl for W-SOC. Only the built corpus itself, which lives only in the main checkout at
eval/corpus/data, is read for real, by the one real-data test: every workload's queries load from it.
"""

import json

import pytest

from jsonrag_eval.queries import CorpusNotBuiltError, load_queries

WORKLOADS = ["w-rest", "w-soc", "w-big", "w-guru", "w-pm"]


@pytest.mark.realdata
@pytest.mark.parametrize("workload", WORKLOADS)
def test_workload_queries_load_from_the_built_corpus_under_their_own_workload(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    assert {query.workload for query in queries} == {workload}


def write_rows(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_guru_query_carries_the_gold_pointer_equivalents_author_and_quartile_its_files_give(tmp_path):
    write_rows(
        tmp_path / "w-guru" / "queries.jsonl",
        [
            {
                "id": "guru-0001",
                "workload": "w-guru",
                "doc": "stripe.json",
                "style": "llm",
                "query": "refund a charge",
                "gold_ops": [["POST", "/v1/refunds"]],
                "gold_pointer": "/paths/~1v1~1refunds/post",
            },
            {
                "id": "guru-0002",
                "workload": "w-guru",
                "doc": "twilio.json",
                "style": "human",
                "query": "send a text message",
                "gold_ops": [["POST", "/Messages"]],
                "gold_pointer": None,
            },
        ],
    )
    write_rows(
        tmp_path / "w-guru" / "query_meta.jsonl",
        [
            {"id": "guru-0001", "kind": "op", "persona": "developer", "author": None},
            {"id": "guru-0002", "kind": "field", "persona": None, "author": "annotator-3"},
        ],
    )
    write_rows(
        tmp_path / "w-guru" / "gold_equiv.jsonl",
        [{"id": "guru-0001", "equiv": [[["POST", "/v2/refunds"]]]}, {"id": "guru-0002", "equiv": [[]]}],
    )
    sample = {
        "docs": [{"doc": "stripe.json", "quartile": 2}],
        "expansion_2026_11_11": {"docs": [{"doc": "twilio.json", "quartile": 4}]},
    }
    (tmp_path / "w-guru" / "sample.json").write_text(json.dumps(sample), encoding="utf-8")
    queries = load_queries("w-guru", root=tmp_path)
    assert [
        (query.id, query.gold_pointer, query.gold[0].equivalents, query.author, query.quartile, query.kind)
        for query in queries
    ] == [
        ("guru-0001", "/paths/~1v1~1refunds/post", (("POST", "/v2/refunds"),), "claude", 2, "op"),
        ("guru-0002", None, (), "annotator-3", 4, "field"),
    ]
    assert [(query.scope, [gold.files for gold in query.gold]) for query in queries] == [
        (("stripe.json",), [("stripe.json",)]),
        (("twilio.json",), [("twilio.json",)]),
    ]


def test_rest_query_carries_the_restbench_author_and_is_scoped_to_its_own_document(tmp_path):
    write_rows(
        tmp_path / "w-rest" / "queries.jsonl",
        [
            {
                "id": "rest-0001",
                "workload": "w-rest",
                "doc": "tmdb.json",
                "style": "benchmark",
                "query": "find the movie",
                "gold_ops": [["GET", "/search/movie"]],
                "gold_pointer": None,
            }
        ],
    )
    [query] = load_queries("w-rest", root=tmp_path)
    assert (query.author, query.scope, query.gold[0].files, query.quartile) == (
        "restbench",
        ("tmdb.json",),
        ("tmdb.json",),
        None,
    )


def write_soc_corpus(root, service_directories):
    """A W-SOC corpus of one domain directory, domain-a, holding the service directories given, each with an openapi.json,
    and two queries on it: soc-0001 whose gold operation names one service file, soc-0002 whose gold operation names
    two."""
    for service in service_directories:
        (root / "w-soc" / "domain-a" / service).mkdir(parents=True)
        (root / "w-soc" / "domain-a" / service / "openapi.json").write_text("{}", encoding="utf-8")
    write_rows(
        root / "w-soc" / "queries.jsonl",
        [
            {
                "id": query_id,
                "workload": "w-soc",
                "doc": "domain-a",
                "style": "benchmark",
                "query": "read the status",
                "gold_ops": [["GET", "/status"]],
                "gold_pointer": None,
            }
            for query_id in ("soc-0001", "soc-0002")
        ],
    )
    write_rows(
        root / "w-soc" / "gold_ops_resolved.jsonl",
        [
            {"id": "soc-0001", "gold": [{"op": ["GET", "/status"], "service_files": ["domain-a/svc1/openapi.json"]}]},
            {
                "id": "soc-0002",
                "gold": [
                    {
                        "op": ["GET", "/status"],
                        "service_files": ["domain-a/svc1/openapi.json", "domain-a/svc2/openapi.json"],
                    }
                ],
            },
        ],
    )


def test_soc_query_is_scoped_to_the_service_files_of_its_domain_and_takes_its_gold_files_from_the_resolved_rows(
    tmp_path,
):
    write_soc_corpus(tmp_path, ["svc1", "svc2"])
    queries = load_queries("w-soc", root=tmp_path)
    assert [(query.id, query.scope, [gold.files for gold in query.gold]) for query in queries] == [
        (
            "soc-0001",
            ("domain-a/svc1/openapi.json", "domain-a/svc2/openapi.json"),
            [("domain-a/svc1/openapi.json",)],
        ),
        (
            "soc-0002",
            ("domain-a/svc1/openapi.json", "domain-a/svc2/openapi.json"),
            [("domain-a/svc1/openapi.json", "domain-a/svc2/openapi.json")],
        ),
    ]


def test_soc_query_carries_the_socbench_author_and_neither_equivalents_nor_a_quartile(tmp_path):
    write_soc_corpus(tmp_path, ["svc1", "svc2"])
    [query, _] = load_queries("w-soc", root=tmp_path)
    assert (query.author, query.quartile, query.gold[0].equivalents) == ("socbench", None, ())


def test_soc_query_whose_domain_holds_no_service_file_fails_naming_the_query(tmp_path):
    write_soc_corpus(tmp_path, [])
    with pytest.raises(CorpusNotBuiltError, match=r"soc-0001: no service files under"):
        load_queries("w-soc", root=tmp_path)


def test_corpus_row_missing_a_field_fails_naming_the_file_and_the_line(tmp_path):
    write_rows(
        tmp_path / "w-rest" / "queries.jsonl",
        [
            {
                "id": "rest-0001",
                "workload": "w-rest",
                "doc": "spotify.json",
                "style": "benchmark",
                "query": "list my playlists",
                "gold_ops": [["GET", "/me/playlists"]],
                "gold_pointer": None,
            },
            {
                "id": "rest-0002",
                "workload": "w-rest",
                "doc": "spotify.json",
                "style": "benchmark",
                "query": "follow an artist",
                "gold_pointer": None,
            },
        ],
    )
    with pytest.raises(ValueError, match=r"queries\.jsonl, line 2: not a valid row"):
        load_queries("w-rest", root=tmp_path)


def test_query_missing_from_query_meta_fails_naming_the_file_and_the_query(tmp_path):
    write_rows(
        tmp_path / "w-pm" / "queries.jsonl",
        [
            {
                "id": "pm-0001",
                "workload": "w-pm",
                "doc": "acme.postman_collection.json",
                "style": "human",
                "query": "cancel a payment",
                "gold_ops": [["POST", "/cancels"]],
                "gold_pointer": None,
            },
            {
                "id": "pm-0002",
                "workload": "w-pm",
                "doc": "acme.postman_collection.json",
                "style": "human",
                "query": "check the service is up",
                "gold_ops": [["GET", "/health"]],
                "gold_pointer": None,
            },
        ],
    )
    write_rows(
        tmp_path / "w-pm" / "query_meta.jsonl",
        [{"id": "pm-0001", "kind": "human", "persona": None, "author": "annotator-3"}],
    )
    with pytest.raises(ValueError, match=r"query_meta\.jsonl has no row for pm-0002"):
        load_queries("w-pm", root=tmp_path)


def test_guru_query_whose_document_has_no_quartile_fails_naming_sample_json_and_the_query(tmp_path):
    write_rows(
        tmp_path / "w-guru" / "queries.jsonl",
        [
            {
                "id": "guru-0001",
                "workload": "w-guru",
                "doc": "stripe.json",
                "style": "llm",
                "query": "refund a charge",
                "gold_ops": [["POST", "/v1/refunds"]],
                "gold_pointer": None,
            },
            {
                "id": "guru-0002",
                "workload": "w-guru",
                "doc": "twilio.json",
                "style": "llm",
                "query": "send a text message",
                "gold_ops": [["POST", "/Messages"]],
                "gold_pointer": None,
            },
        ],
    )
    write_rows(
        tmp_path / "w-guru" / "query_meta.jsonl",
        [
            {"id": "guru-0001", "kind": "llm", "persona": "developer", "author": None},
            {"id": "guru-0002", "kind": "llm", "persona": "developer", "author": None},
        ],
    )
    write_rows(
        tmp_path / "w-guru" / "gold_equiv.jsonl",
        [{"id": "guru-0001", "equiv": [[]]}, {"id": "guru-0002", "equiv": [[]]}],
    )
    sample = {"docs": [{"doc": "stripe.json", "quartile": 2}], "expansion_2026_11_11": {"docs": []}}
    (tmp_path / "w-guru" / "sample.json").write_text(json.dumps(sample), encoding="utf-8")
    with pytest.raises(ValueError, match=r"sample\.json[\s\S]*guru-0002|guru-0002[\s\S]*sample\.json"):
        load_queries("w-guru", root=tmp_path)


@pytest.mark.parametrize("workload", WORKLOADS)
def test_missing_corpus_is_reported_rather_than_read_as_empty(workload, tmp_path):
    with pytest.raises(CorpusNotBuiltError):
        load_queries(workload, root=tmp_path / "corpus-not-built")


@pytest.mark.parametrize("workload", WORKLOADS)
def test_empty_corpus_directory_is_reported_rather_than_read_as_empty(workload, tmp_path):
    with pytest.raises(CorpusNotBuiltError):
        load_queries(workload, root=tmp_path)
