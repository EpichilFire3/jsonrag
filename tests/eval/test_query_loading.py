"""Queries and gold labels load from the pinned corpus. A query's scope is its doc: one file, or for W-SOC a
domain directory whose service files are searched together. gold_ops are [METHOD, path] in the query's one
document; for W-SOC the gold comes from gold_ops_resolved.jsonl, where each gold operation names the
service file or files it may belong to (110 of 2,484 name two or three). A missing corpus is reported
rather than read as empty (.spec/p1-harness-core.md, requirement 21; ticket criterion 8).

The built corpus is read-only data and is read for real. It lives only in the main checkout, at
eval/corpus/data under the parent of git's common directory, whether the tests run there or in a
worktree.
"""

import subprocess
from collections import Counter
from pathlib import Path, PurePosixPath

import pytest

from jsonrag_eval.queries import CorpusNotBuiltError, load_queries

WORKLOADS = ["w-rest", "w-soc", "w-big", "w-guru", "w-pm"]
SINGLE_DOCUMENT_WORKLOADS = ["w-rest", "w-big", "w-guru", "w-pm"]


@pytest.fixture(scope="module")
def corpus_root():
    """The built corpus directory of the main checkout."""
    common_dir = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=Path(__file__).parent,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return Path(common_dir).parent / "eval" / "corpus" / "data"


@pytest.mark.parametrize("workload", WORKLOADS)
def test_workload_queries_load_from_the_built_corpus_under_their_own_workload(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    assert {query.workload for query in queries} == {workload}


@pytest.mark.parametrize("workload", SINGLE_DOCUMENT_WORKLOADS)
def test_single_document_query_is_scoped_to_its_own_document(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    assert [query.id for query in queries if query.scope != (query.doc,)] == []


@pytest.mark.parametrize("workload", SINGLE_DOCUMENT_WORKLOADS)
def test_single_document_gold_operation_lies_in_the_query_document(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    outside = [
        (query.id, gold.method, gold.path) for query in queries for gold in query.gold if gold.files != (query.doc,)
    ]
    assert outside == []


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


def test_soc_gold_operation_names_only_files_in_the_query_scope(corpus_root):
    queries = load_queries("w-soc", root=corpus_root)
    outside = [
        (query.id, gold.method, gold.path)
        for query in queries
        for gold in query.gold
        if not set(gold.files) <= set(query.scope)
    ]
    assert outside == []


def test_soc_gold_operations_name_one_service_file_but_110_of_2484_name_two_or_three(corpus_root):
    queries = load_queries("w-soc", root=corpus_root)
    named = Counter(len(gold.files) for query in queries for gold in query.gold)
    assert (sum(named.values()), named[1], named[2] + named[3]) == (2484, 2374, 110)


@pytest.mark.parametrize("workload", WORKLOADS)
def test_every_query_carries_an_author(workload, corpus_root):
    queries = load_queries(workload, root=corpus_root)
    assert [query.id for query in queries if not query.author.strip()] == []


@pytest.mark.parametrize("workload", WORKLOADS)
def test_missing_corpus_is_reported_rather_than_read_as_empty(workload, tmp_path):
    with pytest.raises(CorpusNotBuiltError):
        load_queries(workload, root=tmp_path / "corpus-not-built")


@pytest.mark.parametrize("workload", WORKLOADS)
def test_empty_corpus_directory_is_reported_rather_than_read_as_empty(workload, tmp_path):
    with pytest.raises(CorpusNotBuiltError):
        load_queries(workload, root=tmp_path)
