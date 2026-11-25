"""Queries and gold labels load from the pinned corpus. A query's scope is its doc: one file, or for W-SOC a
domain directory whose service files are searched together. gold_ops are [METHOD, path] in the query's one
document; for W-SOC the gold comes from gold_ops_resolved.jsonl, where each gold operation names the
service file or files it may belong to (110 of 2,484 name two or three). A missing corpus is reported
rather than read as empty (.spec/p1-harness-core.md, requirement 21; ticket criterion 8).

The built corpus is read-only data and is read for real. It lives only in the main checkout, at
eval/corpus/data under the parent of git's common directory, whether the tests run there or in a
worktree. Where a test compares what loads with what a corpus file says, it reads the file itself, from
the workload's one directory, found by the workload field of its queries.jsonl rows. Only W-GURU and
W-BIG have a gold_equiv.jsonl; only W-GURU, W-BIG and W-PM have a query_meta.jsonl.
"""

import json
from collections import Counter
from pathlib import PurePosixPath

import pytest

from jsonrag_eval.queries import CorpusNotBuiltError, load_queries

WORKLOADS = ["w-rest", "w-soc", "w-big", "w-guru", "w-pm"]
SINGLE_DOCUMENT_WORKLOADS = ["w-rest", "w-big", "w-guru", "w-pm"]


def read_rows(path):
    """The rows of one JSON Lines corpus file."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def workload_directory(root, workload):
    """The corpus directory whose queries.jsonl holds the workload's queries, by the rows' own workload
    field rather than the directory's name."""
    [directory] = [
        path.parent for path in sorted(root.rglob("queries.jsonl")) if read_rows(path)[0]["workload"] == workload
    ]
    return directory


def listed_equivalents(directory):
    """The equivalents gold_equiv.jsonl lists for each gold operation of queries.jsonl, by (query id, METHOD,
    path): a row's equiv holds one list per gold operation, in gold_ops order; a query without a row has
    none."""
    listed = {row["id"]: row["equiv"] for row in read_rows(directory / "gold_equiv.jsonl")}
    return {
        (row["id"], method, path): sorted(tuple(pair) for pair in equivalents)
        for row in read_rows(directory / "queries.jsonl")
        for (method, path), equivalents in zip(
            row["gold_ops"], listed.get(row["id"], [[] for _ in row["gold_ops"]]), strict=True
        )
    }


@pytest.mark.slow
@pytest.mark.parametrize("workload", WORKLOADS)
def test_workload_queries_load_from_the_built_corpus_under_their_own_workload(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    assert {query.workload for query in queries} == {workload}


@pytest.mark.slow
@pytest.mark.parametrize("workload", SINGLE_DOCUMENT_WORKLOADS)
def test_single_document_query_is_scoped_to_its_own_document(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    assert [query.id for query in queries if query.scope != (query.doc,)] == []


@pytest.mark.slow
@pytest.mark.parametrize("workload", SINGLE_DOCUMENT_WORKLOADS)
def test_single_document_gold_operation_lies_in_the_query_document(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    outside = [
        (query.id, gold.method, gold.path) for query in queries for gold in query.gold if gold.files != (query.doc,)
    ]
    assert outside == []


@pytest.mark.slow
def test_soc_query_scope_is_the_service_files_of_its_domain_directory(corpus_root):
    # Each service file sits in its own service directory under the domain directory,
    # <domain dir>/<service dir>/openapi.json, so the domain directory is an ancestor of every scope file.
    queries = load_queries("w-soc", root=corpus_root)
    outside = [
        (query.id, file)
        for query in queries
        for file in query.scope
        if PurePosixPath(query.doc) not in PurePosixPath(file).parents
    ]
    assert outside == []


@pytest.mark.slow
def test_soc_gold_operation_names_only_files_in_the_query_scope(corpus_root):
    queries = load_queries("w-soc", root=corpus_root)
    outside = [
        (query.id, gold.method, gold.path)
        for query in queries
        for gold in query.gold
        if not set(gold.files) <= set(query.scope)
    ]
    assert outside == []


@pytest.mark.slow
def test_soc_gold_operations_name_one_service_file_but_110_of_2484_name_two_or_three(corpus_root):
    queries = load_queries("w-soc", root=corpus_root)
    named = Counter(len(gold.files) for query in queries for gold in query.gold)
    assert (sum(named.values()), named[1], named[2] + named[3]) == (2484, 2374, 110)


@pytest.mark.slow
@pytest.mark.parametrize("workload", WORKLOADS)
def test_every_query_carries_an_author(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    assert [query.id for query in queries if not query.author.strip()] == []


@pytest.mark.slow
@pytest.mark.parametrize(
    ("workload", "author"),
    [
        pytest.param("w-rest", "restbench", id="w-rest"),
        pytest.param("w-soc", "socbench", id="w-soc"),
    ],
)
def test_benchmark_workload_query_carries_its_benchmark_as_author(workload, author, corpus_root):
    # Orchestrator ruling R13e: W-REST's author is "restbench" and W-SOC's "socbench".
    queries = load_queries(workload, root=corpus_root)
    assert {query.author for query in queries} == {author}


@pytest.mark.slow
@pytest.mark.parametrize("workload", WORKLOADS)
def test_query_carries_the_gold_pointer_its_queries_jsonl_row_gives(workload, corpus_root):
    rows = read_rows(workload_directory(corpus_root, workload) / "queries.jsonl")
    queries = load_queries(workload, root=corpus_root)
    assert {query.id: query.gold_pointer for query in queries} == {row["id"]: row["gold_pointer"] for row in rows}


@pytest.mark.slow
@pytest.mark.parametrize("workload", ["w-guru", "w-big"])
def test_gold_operation_carries_the_equivalents_gold_equiv_jsonl_lists_for_it(workload, corpus_root):
    # Only W-GURU and W-BIG have a gold_equiv.jsonl in the built corpus.
    expected = listed_equivalents(workload_directory(corpus_root, workload))
    queries = load_queries(workload, root=corpus_root)
    loaded = {
        (query.id, gold.method, gold.path): sorted(gold.equivalents) for query in queries for gold in query.gold
    }
    assert loaded == expected


@pytest.mark.slow
@pytest.mark.parametrize("workload", ["w-rest", "w-soc", "w-pm"])
def test_gold_operation_of_a_workload_without_gold_equiv_jsonl_carries_no_equivalents(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    with_equivalents = [(query.id, gold.method, gold.path) for query in queries for gold in query.gold if gold.equivalents]
    assert with_equivalents == []


def meta_author(row):
    """The author a query_meta.jsonl row gives: its author field, or "claude" when that is null or absent."""
    author = row.get("author")
    return "claude" if author is None else author


@pytest.mark.slow
@pytest.mark.parametrize("workload", ["w-big", "w-guru", "w-pm"])
def test_query_carries_the_author_its_query_meta_row_gives(workload, corpus_root):
    meta_rows = read_rows(workload_directory(corpus_root, workload) / "query_meta.jsonl")
    authors = {row["id"]: meta_author(row) for row in meta_rows}
    queries = load_queries(workload, root=corpus_root)
    assert {query.id: query.author for query in queries} == {query.id: authors[query.id] for query in queries}


def sample_quartiles(root):
    """Each W-GURU document's size quartile, from the two document lists of w-guru/sample.json."""
    sample = json.loads((root / "w-guru" / "sample.json").read_text(encoding="utf-8"))
    return {item["doc"]: item["quartile"] for item in [*sample["docs"], *sample["expansion_2026_11_11"]["docs"]]}


@pytest.mark.slow
def test_guru_query_carries_its_document_quartile_from_sample_json(corpus_root):
    quartiles = sample_quartiles(corpus_root)
    queries = load_queries("w-guru", root=corpus_root)
    assert {query.id: query.quartile for query in queries} == {query.id: quartiles[query.doc] for query in queries}


@pytest.mark.slow
@pytest.mark.parametrize("workload", ["w-rest", "w-soc", "w-big", "w-pm"])
def test_query_outside_w_guru_carries_no_quartile(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    assert {query.quartile for query in queries} == {None}


# Hand-written corpora under tmp_path, each holding only the files its workload needs to load:
# queries.jsonl; query_meta.jsonl for W-GURU, W-BIG and W-PM; gold_equiv.jsonl for W-GURU and W-BIG;
# sample.json for W-GURU; gold_ops_resolved.jsonl for W-SOC.


def write_rows(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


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


def test_soc_query_is_scoped_to_the_service_files_of_its_domain_and_takes_its_gold_files_from_the_resolved_rows(tmp_path):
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
