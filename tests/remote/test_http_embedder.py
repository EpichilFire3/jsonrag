"""The OpenAI-compatible HTTP embedder the product ships: provider routing is an explicit
constructor argument with no default; the embedder reports its input limit and a token count in the
model's own tokenizer, special tokens and the input prefix included; async callers use the
contract's asynchronous embed; and it passes the embedder conformance suite against a local stub
(.spec/p1-harness-core.md, requirements 14, 16 and 17; ticket criteria 1 and 8)."""

import asyncio

import numpy as np
import pytest

from jsonrag.conformance import check_embedder
from jsonrag.remote import HttpEmbedder

ROUTING = {"data_collection": "deny"}
SAMPLE_TEXTS = ["list all pets", "cancel an authorised payment", "health check"]

# The document prefix is one whitespace word; bge's query instruction is seven.
PREFIXES = {
    "document": "passage: ",
    "query": "Represent this sentence for searching relevant passages: ",
}

# Each count is the words of prefix plus text, plus the two special tokens the counter adds.
TOKEN_COUNTS = [
    pytest.param(["list all pets"], "document", [6], id="document-prefix-and-special-tokens-counted"),
    pytest.param(["list all pets"], "query", [12], id="query-prefix-counted"),
    pytest.param(["list all pets", "health check"], "document", [6, 5], id="one-count-per-text-in-order"),
    pytest.param([""], "document", [3], id="empty-text-still-counts-prefix-and-special-tokens"),
    pytest.param([], "query", [], id="no-texts"),
]


def count_words_and_special_tokens(text: str) -> int:
    """A stand-in for the model's own tokenizer: one token per whitespace-separated word, plus the two
    special tokens it adds around every input."""
    return len(text.split()) + 2


def test_http_embedder_construction_without_provider_routing_fails(embedder_arguments):
    with pytest.raises(TypeError, match="routing"):
        HttpEmbedder(**embedder_arguments)


def test_http_embedder_reports_the_input_limit_it_was_built_with(embedder_arguments):
    embedder = HttpEmbedder(**{**embedder_arguments, "input_limit": 2048}, routing=ROUTING)
    assert embedder.input_limit == 2048


@pytest.mark.parametrize(("texts", "mode", "expected"), TOKEN_COUNTS)
def test_http_embedder_counts_tokens_with_special_tokens_and_the_mode_prefix_included(
    texts, mode, expected, embedder_arguments
):
    embedder = HttpEmbedder(
        **{**embedder_arguments, "prefixes": PREFIXES, "token_counter": count_words_and_special_tokens},
        routing=ROUTING,
    )
    assert embedder.count_tokens(texts, mode) == expected


def test_http_embedder_async_embed_returns_the_provider_vectors(provider_stub, embedder_arguments):
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.0001)
    embedder = HttpEmbedder(**embedder_arguments, routing=ROUTING)
    vectors = asyncio.run(embedder.aembed(["list all pets"], "document"))
    assert np.asarray(vectors).tolist() == [[0.0, 1.0]]


def test_http_embedder_passes_the_embedder_conformance_suite(embedder_arguments):
    embedder = HttpEmbedder(**embedder_arguments, routing=ROUTING)
    assert check_embedder(embedder, SAMPLE_TEXTS) is None
