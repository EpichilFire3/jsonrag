"""A pinned operation's reduced copy renders it as the full W-BIG document does (.spec/p2-assembly-card.md, Addendum 9,
Technical constraints: render time, as Addendum 10 replaces it: "from a locally built reduced copy, under the gitignored
corpus directory, holding the operation and only the components it reaches"; ticket #87).

The copies are never committed; they live under eval/corpus/data/render_time/ and are built from the W-BIG corpus
(Addendum 10, requirement 88). This test reads the corpus, so a copy missing there is built from it first
(ensure_copies), and with the corpus present every copy is then there.

The copy holds the operation, its path-level parameters and every component the two reach, so under every reference
policy its render of the pinned operation is the full document's, in every serialisation: a component the reduction
missed would leave the render-time check timing a smaller render than the run makes. The full document is read for real
from the built corpus through the shared corpus_root and build_loaded fixtures, the way the suite loads a workload's
document (the loader, named by its path relative to the workload, then the adapter rooted there), so its uri is the
document's own name, the name the copy is read under.
"""

import tempfile
from pathlib import Path

import pytest
from filelock import FileLock

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import render_operation
from p2_assembly.render_time import PINNED, ensure_copies, load_copy

pytestmark = pytest.mark.slow  # reads the full W-BIG documents of the built corpus

W_BIG = ["github_api.github.com.json", "kubernetes_swagger.json", "stripe_spec3.json"]
POLICIES = ["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
BUILD_LOCK = Path(tempfile.gettempdir()) / "json-rag-render-time-copies.lock"


@pytest.mark.parametrize("document", W_BIG)
def test_the_reduced_copy_renders_the_pinned_operation_as_the_full_document_does(document, corpus_root, build_loaded):
    with FileLock(str(BUILD_LOCK)):  # the lock the render-time check builds under, so no two workers build at once
        is_ready = ensure_copies()
    assert is_ready is True, "the corpus is present, so every missing copy is built from it"
    workload = corpus_root / "w-big"
    full = build_loaded(workload, document, OpenApiAdapter(root=workload)).graph
    operation = PINNED[document]
    expected = {policy: render_operation(full, operation, policy) for policy in POLICIES}
    reduced = load_copy(document)
    assert {policy: render_operation(reduced, operation, policy) for policy in POLICIES} == expected
