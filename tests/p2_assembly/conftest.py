"""Shared by the stage 2a tests: a stand-in for the three model tokenizers (.spec/p2-assembly-card.md, Behaviour 7).

The DeepSeek v4.1 Flash, Gemma 4 31B and gpt-oss-20b tokenizers load from Hugging Face by pinned revision, the
external boundary the surface declares, so a stage 2a test that must not reach the network gives Measurements this
counter instead. It has the real counter's shape: `tokenizers`, one tokenizers.Tokenizer per model name, and
`count_others(text)`, a count per model name. The counts are fixed and above the largest budget, 16,000 tokens, so a
cell that took a model's count where o200k_base's belongs shows it. o200k_base is not counted here.

read_table reads the stage's tables, which are tab-separated text with a header row first, one record per line and
a trailing newline; the table tests and the run tests both read them.
"""

import pytest
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import WhitespaceSplit

MODEL_COUNTS = {"deepseek-v4.1-flash": 50_001, "gemma-4-31b": 50_002, "gpt-oss-20b": 50_003}


def whitespace_tokenizer():
    """A local tokenizer with an unknown-token-only vocabulary, split on whitespace."""
    tokenizer = Tokenizer(WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = WhitespaceSplit()
    return tokenizer


class FixedModelCounter:
    """Counts any text as MODEL_COUNTS under the three model tokenizers."""

    def __init__(self) -> None:
        self.tokenizers = {name: whitespace_tokenizer() for name in MODEL_COUNTS}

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
