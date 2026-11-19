"""Shared by the factual-task selection and re-derivation tests (.spec/p2-assembly-card.md, Behaviour 14 and 15).

The factual selection over the built corpus is made once per session, because both files read it and making it
reads every gold operation of W-GURU. Each specification a selected task names is loaded once, the way the
#60 request-task tests load one: the loader, named by its path relative to the W-GURU workload, then the adapter.
"""

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.factual_tasks import select_factual_tasks


@pytest.fixture(scope="session")
def factual_selection(corpus_root):
    """The factual tasks the generator selects from the built corpus."""
    return select_factual_tasks(corpus_root)


@pytest.fixture(scope="session")
def factual_documents(factual_selection, corpus_root, build_loaded):
    """Every specification a selected factual task names, loaded and built, by document name."""
    workload = corpus_root / "w-guru"
    return {
        name: build_loaded(workload, name, OpenApiAdapter(root=workload))
        for name in sorted({task.doc for task in factual_selection.tasks})
    }
