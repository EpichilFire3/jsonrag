"""One FileEmbeddingCache instance shared by threads (Behaviour 75): get and put called at the same time from several
threads return what a one-thread run returns, and neither loses an entry the other wrote.

The threads start together behind a barrier and each puts or gets one key at a time, so their calls interleave as much
as the interpreter lets them. Keys are built by hand from their four parts; the vector stored under key n is the row
[n, 1.0, 0.5], exact in float32, so a row read back names the key it was written under. An exception in any thread
fails the test, because each thread's result is taken back through its future."""

import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import numpy as np

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.protocols import CacheKey

MODEL = "toy/table-embedder"
REVISION = "1111111111111111111111111111111111111111"
THREADS = 8
PER_THREAD = 24
GETS_PER_THREAD = 24


def key(n):
    """The cache key of the text 'text <n>' in document mode."""
    digest = hashlib.sha256(f"text {n}".encode()).hexdigest()
    return CacheKey(model=MODEL, revision=REVISION, input_mode="document", sha256=digest)


def row(n):
    return [float(n), 1.0, 0.5]


def as_lists(rows):
    """Each row the cache returned as a list of floats; a miss stays None."""
    return [None if found is None else np.asarray(found).tolist() for found in rows]


def put_each(cache, numbers):
    """Put the rows of the numbers one key at a time."""
    for n in numbers:
        cache.put([key(n)], np.array([row(n)], dtype=np.float32))


def get_repeatedly(cache, keys, times):
    """Every answer of `times` gets of the same keys."""
    return [as_lists(cache.get(keys)) for _ in range(times)]


def run_together(work):
    """Run each callable in its own thread, all released at once; their results in the order given."""
    barrier = threading.Barrier(len(work))

    def start(task):
        barrier.wait()
        return task()

    with ThreadPoolExecutor(max_workers=len(work)) as pool:
        futures = [pool.submit(start, task) for task in work]
        return [future.result() for future in futures]


def slices():
    return [range(index * PER_THREAD, (index + 1) * PER_THREAD) for index in range(THREADS)]


def test_entries_put_at_once_by_several_threads_on_one_cache_are_all_found_by_a_fresh_open(cache_root):
    shared = FileEmbeddingCache(cache_root)
    run_together([partial(put_each, shared, numbers) for numbers in slices()])
    rows = FileEmbeddingCache(cache_root).get([key(n) for n in range(THREADS * PER_THREAD)])
    assert as_lists(rows) == [row(n) for n in range(THREADS * PER_THREAD)]


def test_entries_put_at_once_by_several_threads_are_all_found_by_the_shared_cache(cache_root):
    shared = FileEmbeddingCache(cache_root)
    run_together([partial(put_each, shared, numbers) for numbers in slices()])
    rows = shared.get([key(n) for n in range(THREADS * PER_THREAD)])
    assert as_lists(rows) == [row(n) for n in range(THREADS * PER_THREAD)]


def test_get_while_other_threads_put_returns_what_a_one_thread_run_returns(cache_root):
    # Keys 0..PER_THREAD-1 are stored before the threads start; key -1 is never put, so it stays a miss.
    shared = FileEmbeddingCache(cache_root)
    put_each(shared, range(PER_THREAD))
    asked = [key(n) for n in range(PER_THREAD)] + [key(-1)]
    putters = [partial(put_each, shared, numbers) for numbers in slices()[1 : THREADS // 2 + 1]]
    getters = [partial(get_repeatedly, shared, asked, GETS_PER_THREAD) for _ in range(THREADS // 2)]
    answers = run_together(getters + putters)[: len(getters)]
    expected = [row(n) for n in range(PER_THREAD)] + [None]
    assert [answer for answers_of_one in answers for answer in answers_of_one if answer != expected] == []


def test_the_same_entries_put_at_once_by_several_threads_are_found_once_written(cache_root):
    shared = FileEmbeddingCache(cache_root)
    run_together([partial(put_each, shared, range(PER_THREAD)) for _ in range(THREADS)])
    rows = FileEmbeddingCache(cache_root).get([key(n) for n in range(PER_THREAD)])
    assert as_lists(rows) == [row(n) for n in range(PER_THREAD)]
