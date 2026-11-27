"""Token counts over batches larger than any one tokenizer batch: one count per text, in the order
given, each text counted in full whatever its neighbours, and the same counts whether the texts are
counted in one call or in chunks (ticket #35, PRB-12).

Every literal count is hand-derived from the model's WordPiece tokenizer the way
tests/embedding/test_local_embedder.py derives it: [CLS] and [SEP] add two tokens to every text,
and "hello" is one token, so n words of "hello" are n + 2 tokens in either mode. The batch sizes
are chosen past any plausible internal batch, so a count crosses several batch boundaries in one
call. The literal batch is 5,003 texts, a prime, so for every internal batch size from 2 to 5,002
its last batch is a partial one. The chunk-equality batch is 5,004 texts, the twelve mixed texts
repeated 417 times, and it is compared with the same texts counted in chunks of 1, 7, 1,000 and
5,003.
"""

import pytest

# 600 one-token words: 602 tokens, 90 over the 512-token input limit, counted in full.
OVER_THE_LIMIT = "hello " * 600
# 300 one-token words: 302 tokens.
LONG_TEXT = "hello " * 300
# One one-token word: 3 tokens.
SHORT_TEXT = "hello"

# "Given any texts" (ticket #35): one text each of empty, whitespace only, punctuation, precomposed
# accents, combining accents, CJK, emoji with joiners, a zero-width space, control characters, an
# SQL fragment, the literal string null, and a text over the input limit. Their counts are not
# hand-derivable, so they are only compared between one call and chunked calls.
MIXED_TEXTS = [
    "",
    "   ",
    "hello, world!",
    "na\N{LATIN SMALL LETTER I WITH DIAERESIS}ve caf\N{LATIN SMALL LETTER E WITH ACUTE}",
    "e\N{COMBINING ACUTE ACCENT}te\N{COMBINING ACUTE ACCENT} combining accents",
    "日本語のテキストを数える",
    "family \U0001f468\N{ZERO WIDTH JOINER}\U0001f469\N{ZERO WIDTH JOINER}\U0001f467 emoji with joiners",
    "zero\N{ZERO WIDTH SPACE}width",
    "tab\tand\nnewline\r\n",
    "SELECT * FROM leaves; -- not a query",
    "null",
    OVER_THE_LIMIT,
]
# 12 texts repeated 417 times: 5,004 texts.
MIXED_BATCH = MIXED_TEXTS * 417


def test_counting_no_texts_returns_no_counts(bge_small_at_pinned_revision):
    assert bge_small_at_pinned_revision.count_tokens([], "document") == []


@pytest.mark.parametrize(
    ("texts", "counts"),
    [
        pytest.param(["hello world"], [4], id="one-text"),
        pytest.param(
            [""] + ["hello world"] * 5001 + [OVER_THE_LIMIT],
            [2] + [4] * 5001 + [602],
            id="five-thousand-and-three-texts",
        ),
    ],
)
def test_counts_every_text_of_a_batch_in_order(bge_small_at_pinned_revision, texts, counts):
    assert bge_small_at_pinned_revision.count_tokens(texts, "document") == counts


@pytest.mark.parametrize("mode", ["document", "query"])
def test_counts_alternating_short_and_long_texts_each_in_full(bge_small_at_pinned_revision, mode):
    counts = bge_small_at_pinned_revision.count_tokens([SHORT_TEXT, LONG_TEXT] * 2500, mode)
    assert counts == [3, 302] * 2500


@pytest.mark.parametrize(
    "chunk_size",
    [
        pytest.param(1, id="each-text-alone"),
        pytest.param(7, id="chunks-of-seven"),
        pytest.param(1000, id="chunks-of-one-thousand"),
        pytest.param(5003, id="all-but-the-last-text-then-the-last"),
    ],
)
def test_counts_in_one_call_equal_counts_in_chunks(bge_small_at_pinned_revision, chunk_size):
    in_one_call = bge_small_at_pinned_revision.count_tokens(MIXED_BATCH, "document")
    in_chunks = [
        count
        for start in range(0, len(MIXED_BATCH), chunk_size)
        for count in bge_small_at_pinned_revision.count_tokens(MIXED_BATCH[start : start + chunk_size], "document")
    ]
    assert in_one_call == in_chunks
