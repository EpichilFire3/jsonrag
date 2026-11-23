"""Render time is checked at every merge into the integration branch (.spec/p2-assembly-card.md, Addendum 9, Technical
constraints: render time, as Addendum 10 amends it; ticket #87 criteria 1, 3 and 4).

The heaviest operation of each W-BIG document, pinned by operation id, renders under all six reference policies and six
serialisations within 60 seconds per document, from a locally built reduced copy holding the operation and only the
components it reaches. The copies are derived from third-party documents and never committed: they live under the
gitignored corpus directory, eval/corpus/data/render_time/ (Addendum 10, requirement 88). The check is the timing test
here: it loads each pinned document's copy, then renders the pinned operation under every policy (one render_operation
call returns every serialisation) and fails when the renders of a document take more than 60 seconds, read on a
monotonic clock before and after them.

This module guards render time only. It is not the guard on every-pass writing: Addendum 10, requirement 89, moves
that to the pass-write test, tests/p2_assembly/test_budgeted_pass_writes.py, which observes the passes a budgeted search
writes over a made-up operation.

When this module is collected, a missing copy is built from the corpus when the corpus is present (ensure_copies,
under a lock so two xdist workers do not build the same copy at once). When neither the copies nor the corpus are
present, the tests that read the copies are skipped, naming the build command: that skip is requirement 88's own
behaviour, not a test left out.

With the copies present, the check reads nothing else of the corpus: while it runs, opening any file under the corpus
directory (the corpus_directory ini value, and eval/corpus/data under this checkout) other than a reduced copy raises
CorpusRead, so a copy that fell back on the full documents fails the check instead of reading them.

The check runs with the tests every merge runs while the reduced copies together are at most 5 MB (5,000,000 bytes, as
stored); above that this module is marked slow and runs in the reruns a merge makes over what it changes.
"""

import builtins
import io
import os
import tempfile
import time
from itertools import product
from pathlib import Path

import pytest
from filelock import FileLock

from p2_assembly.operation import render_operation
from p2_assembly.render_time import BUILD_COMMAND, COPIES, PINNED, ensure_copies, load_copy

W_BIG = ["github_api.github.com.json", "kubernetes_swagger.json", "stripe_spec3.json"]
POLICIES = ["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
CELLS = sorted(product(POLICIES, SIX))
SECONDS_PER_DOCUMENT = 60.0
SLOW_ABOVE_BYTES = 5_000_000
CHECKOUT = Path(__file__).resolve().parents[2]
BUILD_LOCK = Path(tempfile.gettempdir()) / "json-rag-render-time-copies.lock"

with FileLock(str(BUILD_LOCK)):
    COPIES_READY = ensure_copies()
REDUCED_COPIES_BYTES = sum(
    (COPIES / f"{document}.gz").stat().st_size for document in W_BIG if (COPIES / f"{document}.gz").is_file()
)
pytestmark = [pytest.mark.slow] if REDUCED_COPIES_BYTES > SLOW_ABOVE_BYTES else []


class CorpusRead(BaseException):
    """A test opened a file of the corpus other than a reduced copy while the corpus was meant to be absent. A
    BaseException, so no fallback that catches Exception can swallow it."""


@pytest.fixture
def reduced_copies():
    """The reduced copies are present, built from the corpus at collection when it was there; with neither the copies
    nor the corpus the test is skipped, naming the build command (requirement 88)."""
    if not COPIES_READY:
        pytest.skip(
            f"no reduced copies under {COPIES} and no corpus to build them from; build them with {BUILD_COMMAND}"
        )


@pytest.fixture
def corpus_absent(monkeypatch, pytestconfig):
    """For one test the corpus, the reduced copies excepted, is absent to whatever reads it: opening any file under the
    corpus directory (the corpus_directory ini value, and eval/corpus/data under this checkout) that is not under the
    copies' directory raises CorpusRead. Every other file opens as usual, the tokenizer's cached encoding among them."""
    configured = pytestconfig.getini("corpus_directory")
    roots = {os.path.realpath(path) for path in (configured, CHECKOUT / "eval" / "corpus" / "data") if path}
    copies = os.path.realpath(COPIES)
    original = builtins.open

    def guarded_open(file, *args, **kwargs):
        if isinstance(file, (str, bytes, os.PathLike)):
            target = os.path.realpath(os.fsdecode(file))
            is_copy = target.startswith(copies + os.sep)
            if not is_copy and any(target == root or target.startswith(root + os.sep) for root in roots):
                raise CorpusRead(f"opened {target} while the corpus is absent")
        return original(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(io, "open", guarded_open)


def test_an_operation_is_pinned_for_each_w_big_document():
    assert sorted(PINNED) == W_BIG


@pytest.mark.usefixtures("reduced_copies")
def test_the_check_is_marked_slow_exactly_when_the_reduced_copies_exceed_5_mb(request, pytestconfig):
    copies = Path(pytestconfig.getini("corpus_directory")) / "render_time"
    copies_bytes = sum((copies / f"{document}.gz").stat().st_size for document in W_BIG)
    is_marked_slow = request.node.get_closest_marker("slow") is not None
    assert (Path(os.path.realpath(COPIES)), is_marked_slow) == (
        Path(os.path.realpath(copies)),
        copies_bytes > 5_000_000,
    ), f"copies at {COPIES}, {copies_bytes} bytes"


@pytest.mark.usefixtures("reduced_copies", "corpus_absent")
@pytest.mark.parametrize("document", W_BIG)
def test_the_pinned_operation_renders_every_cell_within_60_seconds_from_its_reduced_copy(document):
    graph = load_copy(document)
    operation = PINNED[document]
    started = time.perf_counter()
    renders = {policy: render_operation(graph, operation, policy) for policy in POLICIES}
    elapsed = time.perf_counter() - started
    cells = sorted(
        (policy, serialisation) for policy, by_serialisation in renders.items() for serialisation in by_serialisation
    )
    assert (cells, elapsed <= SECONDS_PER_DOCUMENT) == (CELLS, True), f"{document} rendered in {elapsed:.1f} seconds"
