"""Shared by the P2-assembly tests (.spec/p2-assembly-card.md).

Stage 2a (Behaviour 7): a stand-in for the three model tokenizers. The DeepSeek v4.1 Flash, Gemma 4 31B and
gpt-oss-20b tokenizers load from Hugging Face by pinned revision, the external boundary the surface declares, so a
stage 2a test that must not reach the network gives Measurements this counter instead. It provides only
`count_others(text)`, the one call Measurements makes: a count per model name. The counts are fixed and above the
largest budget, 16,000 tokens, so a cell that took a model's count where o200k_base's belongs shows it. o200k_base
is not counted here.

read_table reads the stage's tables, which are tab-separated text with a header row first, one record per line and
a trailing newline; the table tests and the run tests both read them.

json_rows turns task rows into canonical JSON text, sorted, so two task lists compare by value and JSON type in any
order; the factual task tests and the 2b plan tests both compare task lists with it.

Factual tasks (Behaviour 14 and 15): the factual selection over the built corpus is made once per session, because
both files read it and making it reads every gold operation of W-GURU. Each specification a selected task names is
loaded once, the way the #60 request-task tests load one: the loader, named by its path relative to the W-GURU
workload, then the adapter.
"""

import json

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.factual_tasks import select_factual_tasks

MODEL_COUNTS = {"deepseek-v4.1-flash": 50_001, "gemma-4-31b": 50_002, "gpt-oss-20b": 50_003}


class FixedModelCounter:
    """Counts any text as MODEL_COUNTS under the three model tokenizers."""

    def count_others(self, text: str) -> dict[str, int]:
        return dict(MODEL_COUNTS)


@pytest.fixture(scope="module")
def model_counter():
    """A counter for Measurements that reaches no network: every text counts as MODEL_COUNTS."""
    return FixedModelCounter()


def read_table(text):
    """A stage 2a table, tab-separated with a header row first and a trailing newline, as its header (a list of
    column names) and its records (one dict per line, by column name)."""
    header, *lines = text.removesuffix("\n").split("\n")
    columns = header.split("\t")
    return columns, [dict(zip(columns, line.split("\t"), strict=True)) for line in lines]


@pytest.fixture(name="read_table", scope="session")
def read_table_fixture():
    """read_table, for tests: a stage 2a table's header and records."""
    return read_table


def json_rows(rows):
    """Rows as canonical JSON text, sorted, so two task lists compare by value and JSON type, in any order."""
    return sorted(json.dumps(row, sort_keys=True) for row in rows)


@pytest.fixture(name="json_rows", scope="session")
def json_rows_fixture():
    """json_rows, for tests: task rows as sorted canonical JSON text."""
    return json_rows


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
