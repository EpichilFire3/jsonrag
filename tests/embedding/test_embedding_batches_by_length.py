"""The local embedder embeds its texts in batches of similar length and gives the rows back in the order the texts were
given (ticket #127, CORE-08; core-promotion spec, Technical constraints, the cold-cache build budget).

The seam is LocalEmbedder.embed. The batches the model sees are read at the onnxruntime session, the third-party
boundary: a recorder passes every call on to the real session, so the vectors stay real. A text's length is its count of
tokens, the unit the ticket measures in: the ones in its attention mask row.

Every length is hand-derived from the model's WordPiece tokenizer: each word, single letter and number below 100 used
here is one token, and [CLS] and [SEP] add two. The three kinds of text are 6, 13 and 23 tokens long, and the 6-token
kind has more characters than the 13-token kind, so an order by characters is not an order by length. There are 43 of
each, an odd number, so a batch of any even size crosses from one kind to the next. No test knows the batch size; they
need only that 129 texts are more than one batch.
"""

from itertools import pairwise
from types import SimpleNamespace

import numpy as np
import pytest

# The ticket's bound for a row to equal the vector its text gets alone.
SAME_VECTOR = 1e-5

# Short and long texts alternate, as a build's view texts do.
ALTERNATING_TEXTS = [
    text
    for number in range(1, 44)
    for text in (
        f"a b c d e f g h i j {number}",
        f"a b c d e f g h i j k l m n o p q r s t {number}",
        f"information technology department {number}",
    )
]


class SessionRecorder:
    """Passes every call on to the real session and keeps each batch's padded width and its texts' token counts."""

    def __init__(self, session):
        self._session = session
        self.batches = []

    def __getattr__(self, name):
        return getattr(self._session, name)

    def run(self, output_names, input_feed, *options):
        mask = np.asarray(input_feed["attention_mask"])
        self.batches.append(
            SimpleNamespace(width=np.asarray(input_feed["input_ids"]).shape[1], lengths=mask.sum(axis=1).tolist())
        )
        return self._session.run(output_names, input_feed, *options)


@pytest.fixture(scope="module")
def batches_seen(bge_small_at_pinned_revision):
    """The batches the model saw while ALTERNATING_TEXTS were embedded in one call, in the order it saw them."""
    recorder = SessionRecorder(bge_small_at_pinned_revision._session)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(bge_small_at_pinned_revision, "_session", recorder)
        bge_small_at_pinned_revision.embed(ALTERNATING_TEXTS, "document")
    return recorder.batches


@pytest.mark.parametrize(
    "texts",
    [
        pytest.param(ALTERNATING_TEXTS, id="lengths-alternating-over-several-batches"),
        pytest.param(["pet", "find my pet", "find my pet by its owner"], id="shortest-first"),
        pytest.param(["find my pet by its owner", "find my pet", "pet"], id="longest-first"),
        pytest.param(["cat", "dog", "cat", "bird"], id="equal-lengths-with-a-duplicate"),
        pytest.param(["find my pet", "", "pet"], id="empty-text-among-others"),
    ],
)
def test_each_row_is_the_vector_its_text_gets_embedded_alone(bge_small_at_pinned_revision, texts):
    together = bge_small_at_pinned_revision.embed(texts, "document")
    alone = np.vstack([bge_small_at_pinned_revision.embed([text], "document") for text in texts])
    np.testing.assert_allclose(together, alone, rtol=0, atol=SAME_VECTOR)


def test_each_batch_holds_texts_of_neighbouring_lengths(batches_seen):
    # Neighbouring: no text of another batch has a length strictly inside this batch's range, so the ranges, in order,
    # meet at most at their ends.
    ranges = sorted((min(batch.lengths), max(batch.lengths)) for batch in batches_seen)
    assert len(ranges) > 1, "129 texts went to the model as one batch, which shows nothing about its neighbours"
    assert [(left, right) for left, right in pairwise(ranges) if left[1] > right[0]] == []


def test_each_batch_is_padded_to_its_own_longest_text(batches_seen):
    assert [batch.width for batch in batches_seen] == [max(batch.lengths) for batch in batches_seen]
