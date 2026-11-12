"""The local embedder: one vector per text from bge-small-en-v1.5 at a pinned revision on the CPU
provider, its input limit, token counts in the model's own tokenizer, and truncation by the model
(.spec/p1-harness-core.md, requirements 14, 15, 17 and 43).

Every token count is hand-derived from the model's WordPiece tokenizer: [CLS] and [SEP] add two
tokens to every text, whitespace and punctuation split words, and "hello" and "world" are one token
each. Neither input mode adds a prefix, so a text counts the same in both. The input limit is the
512 tokens at which requirement 17 reports bge-small-en-v1.5 truncating W-GURU operation segments.
A pinned revision is a 40-hex commit id, because a branch or tag can move.
"""

import asyncio
import re

import numpy as np
import pytest

from jsonrag.embedding_cache import flag_truncated
from jsonrag.local_embedder import LocalEmbedder

BGE_SMALL_MODEL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_PINNED_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
INPUT_LIMIT = 512
COMMIT_REVISION = re.compile(r"[0-9a-f]{40}")

# Requirement 15's bound for two embeddings of the same input to count as the same vector.
SAME_VECTOR_COSINE = 0.999

# 600 one-token words: 602 tokens with the two special tokens, 90 over the input limit.
OVER_THE_LIMIT = "hello " * 600
# The same first 600 words, then a different tail that lies wholly past the input limit.
SAME_HEAD_OTHER_TAIL = OVER_THE_LIMIT + "the quick brown fox jumps over the lazy dog. " * 30


def cosine(left, right) -> float:
    return float(np.dot(left, right) / (np.linalg.norm(left) * np.linalg.norm(right)))


@pytest.mark.parametrize(
    ("texts", "vector_count"),
    [
        pytest.param(["hello world"], 1, id="one-text"),
        pytest.param(["hello world", "hello, world!", "find this"], 3, id="three-texts"),
        pytest.param([""], 1, id="empty-text"),
        pytest.param(["hello world", "hello world"], 2, id="duplicate-texts"),
        pytest.param(
            ["hello world", OVER_THE_LIMIT, "hello, world!"],
            3,
            id="one-text-over-the-input-limit-among-three",
        ),
        pytest.param([], 0, id="no-texts"),
    ],
)
def test_local_embedder_returns_one_vector_per_text(bge_small_at_pinned_revision, texts, vector_count):
    vectors = bge_small_at_pinned_revision.embed(texts, "document")
    assert len(vectors) == vector_count


def test_local_embedder_reports_the_model_and_revision_it_is_pinned_to(bge_small_at_pinned_revision):
    reported = (bge_small_at_pinned_revision.model, bge_small_at_pinned_revision.revision)
    assert reported == (BGE_SMALL_MODEL, BGE_SMALL_PINNED_REVISION)


def test_default_local_embedder_is_pinned_to_a_commit_revision(bge_small):
    assert COMMIT_REVISION.fullmatch(bge_small.revision), bge_small.revision


@pytest.mark.parametrize(
    "revision",
    [
        pytest.param("main", id="branch-name"),
        pytest.param("v1.5", id="tag-name"),
        pytest.param("", id="empty"),
        pytest.param("5c38ec7", id="short-commit-id"),
        pytest.param("5c38ec7c405ec4b44b94cc5a9bb96e735b38267", id="one-hex-digit-short"),
        pytest.param("5c38ec7c405ec4b44b94cc5a9bb96e735b38267aa", id="one-hex-digit-long"),
        pytest.param("5c38ec7c405ec4b44b94cc5a9bb96e735b38267g", id="forty-characters-not-all-hex"),
    ],
)
def test_local_embedder_refuses_a_revision_that_is_not_a_commit_id(revision):
    with pytest.raises(ValueError):
        LocalEmbedder(BGE_SMALL_MODEL, revision, provider="cpu")


def test_local_embedder_async_embed_returns_one_vector_per_text(bge_small_at_pinned_revision):
    vectors = asyncio.run(bge_small_at_pinned_revision.aembed(["hello world", "hello, world!"], "document"))
    assert len(vectors) == 2


def test_local_embedder_reports_the_input_limit_of_bge_small(bge_small_at_pinned_revision):
    assert bge_small_at_pinned_revision.input_limit == INPUT_LIMIT


@pytest.mark.parametrize(
    ("mode", "text", "count"),
    [
        pytest.param("document", "", 2, id="empty-text-is-the-two-special-tokens"),
        pytest.param("document", "hello world", 4, id="two-words"),
        pytest.param("document", "hello, world!", 6, id="punctuation-split-by-the-model-tokenizer"),
        pytest.param("document", "  hello world  ", 4, id="leading-and-trailing-whitespace"),
        pytest.param("document", OVER_THE_LIMIT, 602, id="over-the-input-limit-counted-in-full"),
        pytest.param("query", "hello world", 4, id="query-mode-adds-no-prefix"),
        pytest.param("query", "", 2, id="query-mode-empty-text-is-the-two-special-tokens"),
    ],
)
def test_local_embedder_counts_tokens_in_the_model_tokenizer_with_special_tokens(
    bge_small_at_pinned_revision, mode, text, count
):
    assert bge_small_at_pinned_revision.count_tokens([text], mode) == [count]


def test_local_embedder_counts_each_text_in_the_order_given(bge_small_at_pinned_revision):
    counts = bge_small_at_pinned_revision.count_tokens(["hello, world!", "", "hello world"], "document")
    assert counts == [6, 2, 4]


def test_local_embedder_returns_one_vector_for_a_text_over_the_input_limit(bge_small_at_pinned_revision):
    vectors = bge_small_at_pinned_revision.embed([OVER_THE_LIMIT], "document")
    assert len(vectors) == 1


def test_local_embedder_reads_only_the_first_input_limit_tokens_of_a_longer_text(bge_small_at_pinned_revision):
    head_only, with_other_tail = bge_small_at_pinned_revision.embed(
        [OVER_THE_LIMIT, SAME_HEAD_OTHER_TAIL], "document"
    )
    assert cosine(head_only, with_other_tail) >= SAME_VECTOR_COSINE


@pytest.mark.parametrize(
    ("mode", "text", "is_truncated"),
    [
        pytest.param("document", "hello world", False, id="short-text"),
        # n words are n + 2 tokens in either mode.
        pytest.param("document", "hello " * 509, False, id="one-below-the-limit"),
        pytest.param("document", "hello " * 510, False, id="at-the-limit"),
        pytest.param("document", "hello " * 511, True, id="one-over-the-limit"),
        pytest.param("query", "hello " * 510, False, id="at-the-limit-in-query-mode"),
        pytest.param("query", "hello " * 511, True, id="one-over-the-limit-in-query-mode"),
    ],
)
def test_truncation_is_reported_by_the_model_tokenizer_count_against_the_input_limit(
    bge_small_at_pinned_revision, mode, text, is_truncated
):
    assert flag_truncated(bge_small_at_pinned_revision, [text], mode) == [is_truncated]


def test_truncation_is_reported_for_each_text_in_the_order_given(bge_small_at_pinned_revision):
    flags = flag_truncated(
        bge_small_at_pinned_revision, ["hello world", OVER_THE_LIMIT, "hello " * 510], "document"
    )
    assert flags == [False, True, False]
