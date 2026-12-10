"""Overlapping calls of `retrieve` on one retriever, with the same and with different queries, raise nothing and return what
the same calls return one after another. The retriever keeps the vectors of the last 256 distinct
queries, so calls with more distinct queries than that insert, read and evict at once.

The hash embedder gives each query its own vector, so a Context made from another query's vector has other scores. What a
call returns alone is read from a second retriever of the same document that one thread calls.

A read that another call's eviction interrupts is made to happen rather than waited for: InterruptedQuery is a query that
runs a function when it is hashed for the nth time, and a look-up by a query hashes it.
"""

import json
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, wait

import pytest
from matching_fixtures import read

from jsonrag import OpenAPI30Retriever

PETS = json.dumps(
    {
        "openapi": "3.0.3",
        "info": {"title": "Pets", "version": "1.0.0"},
        "paths": {"/pets": read("listPets", "List every pet"), "/owners": read("listOwners", "List every owner")},
    }
)
THREADS = 8
KEPT = "find the first pet"
# A ranked list, so each Context is made from its query's vector (spec Behaviour 3 puts the whole document first).
RANKED = {"whole_document": False, "rest_unit": False, "result_cap": 10}


class InterruptedQuery(str):
    """A query that calls `interrupt` just before its nth hash in the thread that made it."""

    def __new__(cls, text, nth, interrupt):
        query = super().__new__(cls, text)
        query.left = nth
        query.interrupt = interrupt
        query.reader = threading.get_ident()
        return query

    def __hash__(self):
        if threading.get_ident() == self.reader:
            self.left -= 1
            if self.left == 0:
                self.interrupt()
        return super().__hash__()


@pytest.fixture
def build_retriever(hash_embedder, tmp_path):
    def build(**settings):
        return OpenAPI30Retriever(PETS, embedder=hash_embedder, cache_directory=tmp_path, **settings)

    return build


@pytest.fixture
def frequent_switches():
    """Threads take turns every microsecond instead of every 5 milliseconds, so short steps of two calls interleave."""
    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    yield
    sys.setswitchinterval(interval)


def test_threads_with_more_queries_than_are_kept_get_the_context_each_call_returns_alone(
    build_retriever, frequent_switches
):
    distinct = [f"find pet {number}" for number in range(300)]
    asked = distinct * 4
    random.Random(142).shuffle(asked)
    # A ranked list, so each Context is made from its query's vector (spec Behaviour 3 puts the whole document first).
    ranked = {"whole_document": False, "rest_unit": False, "result_cap": 10}
    one_by_one, shared = build_retriever(**ranked), build_retriever(**ranked)
    alone = {query: one_by_one.retrieve(query) for query in distinct}
    with ThreadPoolExecutor(THREADS) as pool:
        contexts = list(pool.map(shared.retrieve, asked))
    first = alone[distinct[0]]
    assert any(context != first for context in alone.values())
    assert [query for query, context in zip(asked, contexts, strict=True) if context != alone[query]] == []


def test_threads_that_ask_one_new_query_at_once_all_get_the_context_it_returns_alone(
    build_retriever, frequent_switches
):
    alone = build_retriever(**RANKED).retrieve(KEPT)
    assert alone.results != ()
    shared = build_retriever(**RANKED)
    together = threading.Barrier(THREADS, timeout=30)

    def ask(query):
        together.wait()
        return shared.retrieve(query)

    with ThreadPoolExecutor(THREADS) as pool:
        contexts = list(pool.map(ask, [KEPT] * THREADS))
    assert contexts == [alone] * THREADS


@pytest.mark.parametrize("nth", [1, 2, 3, 4, 5], ids=lambda nth: f"before-hash-{nth}")
def test_read_of_a_kept_query_returns_its_context_when_another_call_evicts_it_meanwhile(build_retriever, nth):
    retriever = build_retriever(**RANKED)
    alone = retriever.retrieve(KEPT)
    assert alone.results != ()
    # 256 distinct queries are kept, the first of them the oldest, so one more evicts it.
    for number in range(255):
        retriever.retrieve(f"find pet {number}")
    evicting = []
    with ThreadPoolExecutor(1) as pool:

        def evict():
            evicting.append(pool.submit(retriever.retrieve, "find one more pet"))
            # A retriever that makes the other call wait for this read lets it go on only after the read: the wait ends
            # at its timeout and the read continues.
            wait(evicting, timeout=1)

        context = retriever.retrieve(InterruptedQuery(KEPT, nth, evict))
    assert context == alone
    assert [call.exception() for call in evicting] == [None] * len(evicting)
